"""Lighting engine. No I/O and no threads: call render(now) and read the frame.

Layers, bottom to top:
  1. look     (crossfaded when a new look is recalled)
  2. follow   (colours taken from a screen, see follow.py; fades in and out)
  3. effect   (rainbow, pulse, wave, chase, strobe; fades in and out)
  4. by hand  (manual edits, which fade at the "manual fade" time, until released)
then master brightness, then blackout (which fades), then the fader overrides on individual channels.

A group has one or more units. A unit is one DMX address: either a real fixture the person added in
Setup, or, while a group has none, a single stand-in at the group's own address. Looks, follow and
hand edits are decided per group. Effects work per unit, ordered left to right when fixtures exist.

Strobe and program channels are never written by the engine. Strobe is done by flashing the dimmer.
Only an unlocked fader can write them.
"""
import math

import defaults
import follow
from color import WHITE_TINT, clamp01, hex_to_rgb, hsv_to_rgb, rgb_to_hex
from defaults import BEATS, MAX_STROBE_HZ, SPEED_RANGE

LEVEL, R, G, B, W = range(5)
TWO_PI = 2.0 * math.pi
FLASH_SECONDS = 2.0
MIN_BPM, MAX_BPM = 30.0, 240.0
DEFAULT_EFFECT_LEVEL = 0.8
ZERO_FRAME = bytes(513)
SAFE_KINDS = ("strobe", "mode", "other")
CHANNEL_LABELS = {"dimmer": "Dim", "red": "R", "green": "G", "blue": "B", "white": "W", "strobe": "Strobe", "mode": "Prog"}


def shape(name, f):
    """Map fade progress 0..1 through the chosen curve."""
    if f <= 0.0:
        return 0.0
    if f >= 1.0:
        return 1.0
    if name == "smooth":
        return f * f * (3.0 - 2.0 * f)
    if name == "snap":
        return 0.0
    return f


class Ramp:
    """A number that glides to a new value over some seconds."""
    __slots__ = ("v0", "v1", "t0", "dur")

    def __init__(self, v=0.0):
        self.v0 = self.v1 = float(v)
        self.t0 = 0.0
        self.dur = 0.0

    def at(self, now, curve="linear"):
        if self.dur <= 0.0 or now >= self.t0 + self.dur:
            return self.v1
        return self.v0 + (self.v1 - self.v0) * shape(curve, (now - self.t0) / self.dur)

    def to(self, target, dur, now, curve="linear"):
        self.v0 = self.at(now, curve)
        self.v1 = float(target)
        self.t0 = now
        self.dur = max(0.0, float(dur))

    def done(self, now):
        return self.dur <= 0.0 or now >= self.t0 + self.dur


class UnitRT:
    """One DMX address with the group's channel layout."""
    __slots__ = ("id", "name", "group", "address", "x", "y", "pars", "pts", "ch", "has_white", "channels",
                 "eff", "fx", "out", "fol", "fol_has", "flash_until")

    def __init__(self, uid, name, group, address, x, y, pars, pts, m):
        self.id, self.name, self.group, self.address = uid, name, group, address
        self.x, self.y, self.pars, self.pts = x, y, pars, pts
        self.eff = [0.0] * 5
        self.fx = [0.0] * 5
        self.out = [0.0] * 5
        self.fol = [0.0] * 4          # r, g, b, level as followed
        self.fol_has = False
        self.flash_until = -1.0
        self.has_white = m.get("white") is not None
        self.ch = (address + m["dimmer"], address + m["red"], address + m["green"], address + m["blue"],
                   (address + m["white"]) if self.has_white else 0)
        chans = []
        for key in ("dimmer", "red", "green", "blue", "white", "strobe", "mode"):
            if m.get(key) is not None:
                chans.append({"ch": address + m[key], "label": CHANNEL_LABELS[key], "kind": key, "locked": key in SAFE_KINDS})
        for off in m.get("other") or []:
            chans.append({"ch": address + off, "label": "Aux", "kind": "other", "locked": True})
        self.channels = chans


class GroupRT:
    """Runtime state for one group of lights."""

    def __init__(self, cfg):
        self.frm = [0.0] * 5
        self.to = [0.0] * 5
        self.cur = [0.0] * 5
        self.t0 = 0.0
        self.dur = 0.0
        self.man = [Ramp() for _ in range(5)]
        self.man_a = [Ramp() for _ in range(5)]
        self.man_has = [False] * 5
        self.man_rel = [False] * 5
        self.eff = [0.0] * 5
        self.out = [0.0] * 5
        self.last_level = DEFAULT_EFFECT_LEVEL
        self.hold = False
        self.fade = None             # per-group fade override in seconds, or None for "use the global time"
        self.units = []
        self.configure(cfg, {})

    @property
    def id(self):
        return self.cfg["id"]

    def configure(self, cfg, old_units):
        self.cfg = cfg
        m = cfg["map"]
        fixtures = cfg.get("fixtures") or []
        units = []
        if fixtures:
            for f in fixtures:
                units.append(UnitRT(f["id"], f["name"], cfg["id"], f["address"], f["x"], f["y"], f.get("pars", 1),
                                    defaults.fixture_points(f["x"], f["y"], f.get("pars", 1), cfg["id"]), m))
        else:
            pts = defaults.implicit_layout(cfg["id"])
            units.append(UnitRT(cfg["id"], cfg["name"], cfg["id"], cfg["address"], 0.5, pts[0][1], len(pts), pts, m))
        for u in units:
            o = old_units.get(u.id)
            if o is not None:
                u.fol, u.fol_has = o.fol, o.fol_has
        self.units = units
        if cfg.get("fade") is not None and self.fade is None:
            self.fade = float(cfg["fade"])


def strobe_hz(params, bpm):
    hz = bpm / 60.0 if params.get("sync") else 1.0 + 9.0 * clamp01(float(params.get("speed", 0.3)))
    return min(MAX_STROBE_HZ, max(0.5, hz))


def effect_rate(kind, params, bpm, n_groups):
    """Cycles per second for the effect's phase."""
    if kind == "strobe":
        return strobe_hz(params, bpm)
    slow, fast = SPEED_RANGE[kind]
    if params.get("sync"):
        span = 60.0 / bpm * BEATS[kind]
    else:
        span = slow * (fast / slow) ** clamp01(float(params.get("speed", 0.5)))
    if kind == "chase":
        span *= max(1, n_groups)
    return 1.0 / span


def clean_effect_params(kind, params, known_groups):
    base = dict(defaults.EFFECT_TYPES[kind]["defaults"])
    out = {}
    for k, v in (params or {}).items():
        if k in ("speed", "offset", "fade", "depth"):
            out[k] = clamp01(float(v))
        elif k in ("reverse", "sync"):
            out[k] = bool(v)
        elif k == "colors":
            cols = []
            for c in list(v)[:6]:
                hex_to_rgb(c)
                cols.append(c.lower() if c.startswith("#") else "#" + c.lower())
            out[k] = cols
        elif k == "groups":
            ids = [x for x in v if x in known_groups]
            out[k] = ids
    base.update(out)
    return base


class Engine:
    def __init__(self, show):
        self.show = show
        d = show.data
        self.frame = bytearray(513)
        self.master = clamp01(float(d["last"].get("master", 1.0)))
        self.blackout = False
        self.bo = Ramp(1.0)           # 1 lit, 0 dark
        self.bpm = max(MIN_BPM, min(MAX_BPM, float(d["settings"].get("bpm", 100.0))))
        self.taps = []
        self.groups = []
        self.by_id = {}
        self.units = []
        self.chan_kind = {}
        self.faders = {}
        self.look_id = None
        self.fx_kind = None
        self.fx_on = False
        self.fx_w = Ramp(0.0)
        self.fx_order = []
        self.fx_colors = []
        self.fx_phase = 0.0
        self.follow_w = Ramp(0.0)
        self.follow_zones = {}
        self.follow_t = None
        self._follow_want = 0.0
        self.seq_id = d["last"].get("sequence_id")
        self.seq_index = -1
        self.seq_due = None
        self._last_now = None
        self.rebuild_groups()

    # ----- settings the engine reads ------------------------------------------------------------

    @property
    def _settings(self):
        return self.show.data["settings"]

    @property
    def transition(self):
        return max(0.0, float(self._settings.get("transition", 2.0)))

    @property
    def manual_fade(self):
        return max(0.0, float(self._settings.get("manual_fade", 0.0)))

    @property
    def curve(self):
        c = self._settings.get("fade_curve", "linear")
        return c if c in defaults.FADE_CURVES else "linear"

    @property
    def follow_cfg(self):
        return self._settings["follow"]

    def fades_doc(self):
        s = self._settings
        return {"transition": self.transition, "manual_fade": self.manual_fade, "curve": self.curve,
                "blackout_out": float(s.get("blackout_out", 0.0)), "blackout_in": float(s.get("blackout_in", 1.0))}

    def set_fades(self, **kw):
        s = self._settings
        if "transition" in kw:
            s["transition"] = max(0.0, min(defaults.MAX_TRANSITION, float(kw["transition"])))
        for k in ("manual_fade", "blackout_out", "blackout_in"):
            if k in kw:
                s[k] = max(0.0, min(60.0, float(kw[k])))
        if "curve" in kw:
            if kw["curve"] not in defaults.FADE_CURVES:
                raise ValueError("The fade curve must be linear, smooth or snap.")
            s["fade_curve"] = kw["curve"]
        self.show.touch()

    def _t(self, now):
        if now is not None:
            return now
        return self._last_now if self._last_now is not None else 0.0

    # ----- groups and units ---------------------------------------------------------------------

    def rebuild_groups(self):
        old = self.by_id
        old_units = {u.id: u for g in self.groups for u in g.units}
        self.groups = []
        for cfg in self.show.data["groups"]:
            g = old.get(cfg["id"])
            if g is None:
                g = GroupRT(cfg)
            else:
                g.configure(cfg, old_units)
            self.groups.append(g)
        self.by_id = {g.id: g for g in self.groups}
        self.units = [u for g in self.groups for u in g.units]
        self.chan_kind = {}
        for u in self.units:
            for c in u.channels:
                self.chan_kind[c["ch"]] = (c["kind"], c["locked"])
        self.faders = {ch: v for ch, v in self.faders.items() if ch in self.chan_kind}
        if self.fx_kind:
            self._refresh_fx()

    def _group(self, gid):
        g = self.by_id.get(gid)
        if g is None:
            raise KeyError(f"No such light group: {gid}")
        return g

    def unit_docs(self):
        out = []
        for u in self.units:
            out.append({"id": u.id, "name": u.name, "group": u.group, "address": u.address, "x": u.x, "y": u.y,
                        "pars": u.pars, "pts": u.pts, "channels": u.channels})
        return out

    # ----- looks --------------------------------------------------------------------------------

    def find_look(self, look_id):
        for l in self.show.data["looks"]:
            if l["id"] == look_id:
                return l
        return None

    def look_fade(self, look):
        """The time a look takes on its own: its own setting, or the global transition."""
        f = look.get("fade") if look else None
        return self.transition if f is None else max(0.0, float(f))

    def _update_group_look(self, g, now):
        cur, frm, to = g.cur, g.frm, g.to
        if g.dur <= 0 or now >= g.t0 + g.dur:
            for k in range(5):
                cur[k] = to[k]
            return
        c = shape(self.curve, (now - g.t0) / g.dur)
        for k in range(5):
            cur[k] = frm[k] + (to[k] - frm[k]) * c

    def _manual_weight(self, g, k, now):
        """(weight, value) of the hand-edit layer on channel k, or None when there is none."""
        if not g.man_has[k]:
            return None
        curve = self.curve
        a = g.man_a[k].at(now, curve)
        if g.man_rel[k] and a <= 0.0005 and g.man_a[k].done(now):
            g.man_has[k] = False
            g.man_rel[k] = False
            return None
        return a, g.man[k].at(now, curve)

    def _shown_in_look_layer(self, g, k, now):
        v = g.cur[k]
        m = self._manual_weight(g, k, now)
        if m is not None:
            v = v * (1.0 - m[0]) + m[1] * m[0]
        return v

    def recall_look(self, look_id, fade=None, now=None):
        look = self.find_look(look_id)
        if look is None:
            raise KeyError("That look no longer exists.")
        now = self._t(now)
        base = self.look_fade(look) if fade is None else max(0.0, float(fade))
        for g in self.groups:
            self._update_group_look(g, now)
            if g.hold:
                continue
            for k in range(5):
                g.frm[k] = self._shown_in_look_layer(g, k, now)
                g.man_has[k] = False
                g.man_rel[k] = False
            spec = look["groups"].get(g.id)
            to = g.to
            if spec is None:
                to[LEVEL] = 0.0
                to[R], to[G], to[B], to[W] = g.frm[R], g.frm[G], g.frm[B], g.frm[W]
            else:
                to[LEVEL] = clamp01(float(spec.get("level", 0.0)))
                to[R], to[G], to[B] = hex_to_rgb(spec.get("color", "#ffffff"))
                to[W] = clamp01(float(spec.get("white", 0.0)))
            g.t0 = now
            g.dur = base if g.fade is None else g.fade
        self.look_id = look_id

    def capture_look(self, now=None):
        """The stage as it is now (look plus hand edits, effects and follow left out), ready to store as a look."""
        now = self._t(now)
        groups = {}
        for g in self.groups:
            self._update_group_look(g, now)
            v = [self._shown_in_look_layer(g, k, now) for k in range(5)]
            groups[g.id] = {"level": round(v[LEVEL], 3), "color": rgb_to_hex(v[R], v[G], v[B]), "white": round(v[W], 3)}
        return groups

    # ----- by hand ------------------------------------------------------------------------------

    def _man_dur(self, g):
        return self.manual_fade if g.fade is None else g.fade

    def _man_set(self, g, k, target, now):
        dur, curve = self._man_dur(g), self.curve
        if not g.man_has[k]:
            g.man[k] = Ramp(target)
            g.man_a[k] = Ramp(0.0)
            g.man_a[k].to(1.0, dur, now, curve)
        else:
            g.man[k].to(target, dur, now, curve)
            if g.man_rel[k]:
                g.man_a[k].to(1.0, dur, now, curve)
        g.man_has[k] = True
        g.man_rel[k] = False

    def set_group(self, gid, on=None, level=None, color=None, white=None, now=None):
        g = self._group(gid)
        now = self._t(now)
        if level is not None:
            self._man_set(g, LEVEL, clamp01(float(level)), now)
        elif on is False:
            self._man_set(g, LEVEL, 0.0, now)
        elif on is True:
            self._man_set(g, LEVEL, g.last_level if g.last_level > 0.01 else DEFAULT_EFFECT_LEVEL, now)
        if color is not None:
            r, gr, b = hex_to_rgb(color)
            self._man_set(g, R, r, now)
            self._man_set(g, G, gr, now)
            self._man_set(g, B, b, now)
        if white is not None:
            self._man_set(g, W, clamp01(float(white)), now)

    def release(self, gid=None, now=None):
        now = self._t(now)
        for g in ([self._group(gid)] if gid else self.groups):
            dur, curve = self._man_dur(g), self.curve
            for k in range(5):
                if not g.man_has[k] or g.man_rel[k]:
                    continue
                if dur <= 0:
                    g.man_has[k] = False
                else:
                    g.man_a[k].to(0.0, dur, now, curve)
                    g.man_rel[k] = True

    def configure_group(self, gid, fade="keep", hold=None):
        g = self._group(gid)
        if fade != "keep":
            g.fade = None if fade is None else max(0.0, min(60.0, float(fade)))
            g.cfg["fade"] = g.fade
            self.show.touch()
        if hold is not None:
            g.hold = bool(hold)

    def set_master(self, v):
        self.master = clamp01(float(v))
        self.show.data["last"]["master"] = self.master
        self.show.touch()

    def set_blackout(self, on, now=None):
        now = self._t(now)
        self.blackout = bool(on)
        s = self._settings
        self.bo.to(0.0 if self.blackout else 1.0, float(s.get("blackout_out", 0.0)) if self.blackout else float(s.get("blackout_in", 1.0)), now, self.curve)

    def flash(self, target, now):
        if target in self.by_id:
            for u in self.by_id[target].units:
                u.flash_until = now + FLASH_SECONDS
            return
        for u in self.units:
            if u.id == target:
                u.flash_until = now + FLASH_SECONDS
                return
        raise KeyError(f"No such light: {target}")

    # ----- faders (override single DMX channels) ------------------------------------------------

    def fader_set(self, ch, value, unlock=False):
        info = self.chan_kind.get(int(ch))
        if info is None:
            raise ValueError("No light uses that channel.")
        if info[1] and not unlock:
            raise ValueError("That channel can turn the light off completely. Unlock the Strobe and Prog faders first.")
        self.faders[int(ch)] = max(0, min(255, int(round(float(value)))))

    def fader_release(self, ch=None):
        if ch is None:
            self.faders.clear()
        else:
            self.faders.pop(int(ch), None)

    # ----- follow screen ------------------------------------------------------------------------

    def feed_follow(self, zones, now):
        self.follow_zones = zones
        self.follow_t = now

    def follow_state(self, now):
        if not self.follow_cfg.get("enabled"):
            return "off"
        if self.follow_t is None:
            return "waiting"
        return "lost" if now - self.follow_t > follow.LOST_AFTER_SECONDS else "live"

    def follow_zone_doc(self):
        out = {}
        for zone, z in self.follow_zones.items():
            out[zone] = None if z is None else {"hex": rgb_to_hex(*z["rgb"]), "level": round(z["level"], 3)}
        return out

    def _follow_units(self, cfg, dt):
        zones = self.follow_zones
        mapping, assign = cfg["mapping"], cfg["assign"]
        follow_level = cfg["brightness"] == "follow"
        for u in self.units:
            zone = follow.unit_zone(mapping, assign, u.group, u.x)
            if zone is None:
                u.fol_has = False
                continue
            z = zones.get(zone)
            fol = u.fol
            if z is not None:
                tgt = z["rgb"]
                lvl = max(cfg["min_level"], z["level"]) if follow_level else cfg["fixed_level"]
            elif u.fol_has and not cfg["hold_dark"]:
                tgt, lvl = (fol[0], fol[1], fol[2]), cfg["min_level"] if follow_level else cfg["fixed_level"]
            else:
                continue
            if not u.fol_has:
                fol[0], fol[1], fol[2], fol[3] = tgt[0], tgt[1], tgt[2], lvl
                u.fol_has = True
            else:
                nc = follow.smooth_colour((fol[0], fol[1], fol[2]), tgt, dt, cfg["response"])
                fol[0], fol[1], fol[2] = nc
                fol[3] = follow.smooth_value(fol[3], lvl, dt, cfg["response"])

    # ----- effects ------------------------------------------------------------------------------

    def start_effect(self, kind, params, now=None, fade=None):
        if kind not in defaults.EFFECT_TYPES:
            raise KeyError("Unknown effect.")
        now = self._t(now)
        presets = self.show.data["effects"]
        merged = dict(presets.get(kind) or defaults.EFFECT_TYPES[kind]["defaults"])
        merged.update(params or {})
        presets[kind] = clean_effect_params(kind, merged, self.by_id)
        self.show.touch()
        if self.fx_kind != kind:
            self.fx_phase = 0.0
        if self.fx_kind is None:
            self.fx_w = Ramp(0.0)
        self.fx_kind = kind
        self.fx_on = True
        self.fx_w.to(1.0, self.transition if fade is None else fade, now, self.curve)
        self._refresh_fx()
        self._last_now = now

    def set_effect_params(self, kind, params):
        presets = self.show.data["effects"]
        merged = dict(presets.get(kind) or defaults.EFFECT_TYPES[kind]["defaults"])
        merged.update(params or {})
        presets[kind] = clean_effect_params(kind, merged, self.by_id)
        self.show.touch()
        if self.fx_kind == kind:
            self._refresh_fx()

    def stop_effect(self, now=None, fade=None):
        if not self.fx_kind:
            return
        now = self._t(now)
        self.fx_on = False
        dur = self.transition if fade is None else fade
        if dur <= 0:
            self.fx_kind = None
            self.fx_order = []
            self.fx_w = Ramp(0.0)
        else:
            self.fx_w.to(0.0, dur, now, self.curve)

    @property
    def effect_active(self):
        return self.fx_kind if self.fx_on else None

    def _refresh_fx(self):
        p = self.show.data["effects"][self.fx_kind]
        gids = [i for i in p["groups"] if i in self.by_id]
        ids = [i for i in defaults.GROUP_ORDER if i in gids] + [i for i in gids if i not in defaults.GROUP_ORDER]
        units = [u for i in ids for u in self.by_id[i].units]
        if any(self.by_id[i].cfg.get("fixtures") for i in ids):
            # Real fixtures exist: the effect travels across them by where they stand, left to right.
            units.sort(key=lambda u: (u.x, ids.index(u.group), u.y, u.id))
        if p.get("reverse"):
            units.reverse()
        self.fx_order = units
        self.fx_colors = [hex_to_rgb(c) for c in p.get("colors") or []]

    def _apply_effect(self, dt):
        kind = self.fx_kind
        p = self.show.data["effects"][kind]
        order = self.fx_order
        n = len(order)
        if n == 0:
            return
        self.fx_phase = (self.fx_phase + dt * effect_rate(kind, p, self.bpm, n)) % 4096.0
        phase = self.fx_phase
        spread = float(p.get("offset", 0.0)) / n
        fade = float(p.get("fade", 1.0))
        colors = self.fx_colors
        ncol = len(colors)
        for idx, u in enumerate(order):
            e = u.fx
            e[0], e[1], e[2], e[3], e[4] = u.eff
            base = e[LEVEL] if e[LEVEL] > 0.01 else DEFAULT_EFFECT_LEVEL
            ph = phase - idx * spread if kind != "chase" else phase
            if kind == "rainbow":
                e[R], e[G], e[B] = hsv_to_rgb(ph % 1.0, 1.0, 1.0)
                e[W] = 0.0
                e[LEVEL] = base
            elif kind == "pulse":
                s = 0.5 - 0.5 * math.cos(TWO_PI * ph)
                v = clamp01((s - 0.5) / max(0.05, fade) + 0.5)
                d = float(p.get("depth", 0.6))
                e[LEVEL] = base * (1.0 - d + d * v)
                if ncol:
                    e[R], e[G], e[B] = colors[0]
                    e[W] = 0.0
            elif kind == "wave":
                e[LEVEL] = base
                if ncol:
                    pos = (ph % 1.0) * ncol
                    i0 = int(pos)
                    frac = pos - i0
                    k = max(0.001, fade)
                    f2 = clamp01((frac - (1.0 - k)) / k)
                    c0, c1 = colors[i0 % ncol], colors[(i0 + 1) % ncol]
                    e[R] = c0[0] + (c1[0] - c0[0]) * f2
                    e[G] = c0[1] + (c1[1] - c0[1]) * f2
                    e[B] = c0[2] + (c1[2] - c0[2]) * f2
                    e[W] = 0.0
            elif kind == "chase":
                pos = phase * n
                step = int(pos)
                d = (pos - idx) % n
                fw = max(0.001, fade * 0.5)
                a = min(clamp01(d / fw), clamp01((1.0 - d) / fw)) if d < 1.0 else 0.0
                e[LEVEL] = base * a
                if ncol:
                    e[R], e[G], e[B] = colors[step % ncol]
                    e[W] = 0.0
            elif kind == "strobe":
                e[LEVEL] = base if (ph % 1.0) < 0.5 else 0.0
                if ncol:
                    e[R], e[G], e[B] = colors[0]
                    e[W] = 0.0

    # ----- tempo --------------------------------------------------------------------------------

    def tap(self, now):
        if self.taps and now - self.taps[-1] > 2.0:
            self.taps = []
        self.taps.append(now)
        self.taps = self.taps[-6:]
        if len(self.taps) >= 2:
            span = (self.taps[-1] - self.taps[0]) / (len(self.taps) - 1)
            self.set_bpm(60.0 / span)
        return self.bpm

    def set_bpm(self, bpm):
        self.bpm = max(MIN_BPM, min(MAX_BPM, float(bpm)))
        self.show.data["settings"]["bpm"] = round(self.bpm, 1)
        self.show.touch()

    # ----- run sheet ----------------------------------------------------------------------------

    def sequence(self):
        for s in self.show.data["sequences"]:
            if s["id"] == self.seq_id:
                return s
        return None

    def select_sequence(self, seq_id):
        self.seq_id = seq_id
        self.seq_index = -1
        self.seq_due = None
        self.show.data["last"]["sequence_id"] = seq_id
        self.show.touch()

    def step_fade(self, step):
        """A step's own fade, else its look's own time, else the global transition."""
        if step.get("fade") is not None:
            return max(0.0, float(step["fade"]))
        return self.look_fade(self.find_look(step.get("look_id")))

    def _enter_step(self, i, now):
        seq = self.sequence()
        step = seq["steps"][i]
        fade = self.step_fade(step)
        if step.get("look_id"):
            self.recall_look(step["look_id"], fade, now)
        fx = step.get("effect")
        if fx and fx in defaults.EFFECT_TYPES and fx != "strobe":
            self.start_effect(fx, {}, now)
        else:
            self.stop_effect(now)
        self.seq_index = i
        more = i + 1 < len(seq["steps"])
        self.seq_due = now + fade + float(step.get("hold", 0)) if step.get("follow") and more else None
        return step

    def go(self, now):
        seq = self.sequence()
        if not seq or not seq["steps"]:
            raise ValueError("This run sheet has no steps yet.")
        if self.seq_index + 1 >= len(seq["steps"]):
            raise ValueError("That was the last step.")
        return self._enter_step(self.seq_index + 1, now)

    def back(self, now):
        seq = self.sequence()
        if not seq or not seq["steps"]:
            raise ValueError("This run sheet has no steps yet.")
        if self.seq_index <= 0:
            raise ValueError("Already at the first step.")
        return self._enter_step(self.seq_index - 1, now)

    def jump(self, i, now):
        seq = self.sequence()
        if not seq or not 0 <= i < len(seq["steps"]):
            raise ValueError("No such step.")
        return self._enter_step(i, now)

    def reset_sequence(self):
        self.seq_index = -1
        self.seq_due = None

    # ----- render -------------------------------------------------------------------------------

    def render(self, now):
        """Compute the DMX frame for time `now` (seconds, any monotonic clock). Returns the shared frame."""
        last = self._last_now
        dt = 0.0 if last is None else min(1.0, max(0.0, now - last))
        self._last_now = now
        if self.seq_due is not None and now >= self.seq_due:
            try:
                self.go(now)
            except (ValueError, KeyError):
                self.seq_due = None
        curve = self.curve
        cfg = self.follow_cfg

        # follow: fade in when frames are arriving, hold for a moment when they stop, then fade out
        want = 1.0 if self.follow_state(now) == "live" else 0.0
        if want != self._follow_want:
            self._follow_want = want
            self.follow_w.to(want, self.transition, now, curve)
        fw = self.follow_w.at(now, curve)
        if fw > 0.0 or want > 0.0:
            self._follow_units(cfg, dt)

        # effect weight
        fxw = self.fx_w.at(now, curve) if self.fx_kind else 0.0
        if self.fx_kind and not self.fx_on and fxw <= 0.0005 and self.fx_w.done(now):
            self.fx_kind = None
            self.fx_order = []
            fxw = 0.0

        # layers 1 and 2
        for g in self.groups:
            self._update_group_look(g, now)
            cur = g.cur
            for u in g.units:
                e = u.eff
                e[0], e[1], e[2], e[3], e[4] = cur
                if fw > 0.0 and u.fol_has:
                    f = u.fol
                    if fw >= 1.0:
                        e[LEVEL], e[R], e[G], e[B], e[W] = f[3], f[0], f[1], f[2], 0.0
                    else:
                        e[LEVEL] += (f[3] - e[LEVEL]) * fw
                        e[R] += (f[0] - e[R]) * fw
                        e[G] += (f[1] - e[G]) * fw
                        e[B] += (f[2] - e[B]) * fw
                        e[W] -= e[W] * fw

        # layer 3
        if self.fx_kind:
            self._apply_effect(dt)
            if fxw > 0.0:
                for u in self.fx_order:
                    e, x = u.eff, u.fx
                    if fxw >= 1.0:
                        e[0], e[1], e[2], e[3], e[4] = x
                    else:
                        for k in range(5):
                            e[k] += (x[k] - e[k]) * fxw

        # layer 4, output and the frame
        bo = self.bo.at(now, curve)
        dark = bo <= 0.0005
        master = 0.0 if dark else self.master * bo
        fr = self.frame
        fr[:] = ZERO_FRAME
        for g in self.groups:
            for k in range(5):
                m = self._manual_weight(g, k, now)
                if m is None:
                    continue
                a, v = m
                for u in g.units:
                    e = u.eff
                    e[k] = v if a >= 1.0 else e[k] * (1.0 - a) + v * a
            n = len(g.units)
            ge, go_ = g.eff, g.out
            for k in range(5):
                ge[k] = 0.0
                go_[k] = 0.0
            for u in g.units:
                e, o = u.eff, u.out
                if dark:
                    o[0] = o[1] = o[2] = o[3] = o[4] = 0.0
                else:
                    o[LEVEL] = e[LEVEL] * master
                    if u.has_white:
                        o[R], o[G], o[B], o[W] = e[R], e[G], e[B], e[W]
                    else:
                        w = e[W]
                        o[R] = min(1.0, e[R] + w * WHITE_TINT[0])
                        o[G] = min(1.0, e[G] + w * WHITE_TINT[1])
                        o[B] = min(1.0, e[B] + w * WHITE_TINT[2])
                        o[W] = 0.0
                if now < u.flash_until:
                    o[0] = o[1] = o[2] = o[3] = 1.0
                    o[4] = 1.0 if u.has_white else 0.0
                ch = u.ch
                fr[ch[0]] = int(o[0] * 255 + 0.5)
                fr[ch[1]] = int(o[1] * 255 + 0.5)
                fr[ch[2]] = int(o[2] * 255 + 0.5)
                fr[ch[3]] = int(o[3] * 255 + 0.5)
                if u.has_white:
                    fr[ch[4]] = int(o[4] * 255 + 0.5)
                for k in range(5):
                    ge[k] += e[k] / n
                    go_[k] += o[k] / n
            if ge[LEVEL] > 0.01:
                g.last_level = ge[LEVEL]
        for ch, val in self.faders.items():
            kind = self.chan_kind.get(ch)
            if kind is None:
                continue
            if dark:
                fr[ch] = 0
            elif kind[0] == "dimmer":
                fr[ch] = int(val * master + 0.5)
            else:
                fr[ch] = val
        return fr

    # ----- read-only views ----------------------------------------------------------------------

    def group_live(self, g):
        o = g.out
        shown = rgb_to_hex(o[R] + o[W] * WHITE_TINT[0], o[G] + o[W] * WHITE_TINT[1], o[B] + o[W] * WHITE_TINT[2])
        e = g.eff
        fx_groups = {u.group for u in self.fx_order} if self.fx_on else set()
        return {
            "id": g.id,
            "level": round(e[LEVEL], 3),
            "color": rgb_to_hex(e[R], e[G], e[B]),
            "white": round(e[W], 3),
            "lit": round(o[LEVEL], 3),
            "shown": shown,
            "man": any(h and not r for h, r in zip(g.man_has, g.man_rel)),
            "fx": g.id in fx_groups,
            "hold": g.hold,
            "fade": g.fade,
        }

    def unit_live(self):
        fr = self.frame
        out = []
        for u in self.units:
            ch = u.ch
            r, gr, b = fr[ch[1]] / 255.0, fr[ch[2]] / 255.0, fr[ch[3]] / 255.0
            w = fr[ch[4]] / 255.0 if u.has_white else 0.0
            out.append({"id": u.id, "lit": round(fr[ch[0]] / 255.0, 3),
                        "shown": rgb_to_hex(r + w * WHITE_TINT[0], gr + w * WHITE_TINT[1], b + w * WHITE_TINT[2])})
        return out

    def active_look_name(self):
        look = self.find_look(self.look_id) if self.look_id else None
        return look["name"] if look else None

    def live(self, now):
        seq = self.sequence()
        steps = seq["steps"] if seq else []
        countdown = None if self.seq_due is None else max(0.0, self.seq_due - now)
        fading = any(g.dur > 0 and now - g.t0 < g.dur for g in self.groups)
        cfg = self.follow_cfg
        return {
            "groups": [self.group_live(g) for g in self.groups],
            "units": self.unit_live(),
            "master": round(self.master, 3),
            "blackout": self.blackout,
            "look_id": self.look_id if self.find_look(self.look_id) else None,
            "fading": fading,
            "effect": {"active": self.effect_active, "params": self.show.data["effects"].get(self.fx_kind) if self.effect_active else None},
            "tempo": round(self.bpm, 1),
            "seq": {"id": self.seq_id, "index": self.seq_index, "count": len(steps), "countdown": None if countdown is None else round(countdown, 1)},
            "fades": self.fades_doc(),
            "faders": {str(ch): v for ch, v in self.faders.items()},
            "follow": {"enabled": bool(cfg.get("enabled")), "state": self.follow_state(now), "cfg": cfg, "zones": self.follow_zone_doc()},
        }

    def status(self, now=None):
        now = self._t(now)
        label = defaults.EFFECT_TYPES[self.effect_active]["label"] if self.effect_active else None
        fstate = self.follow_state(now)
        return {
            "look": self.active_look_name(),
            "effect": label,
            "master": int(round(self.master * 100)),
            "blackout": self.blackout,
            "edited": any(any(h and not r for h, r in zip(g.man_has, g.man_rel)) for g in self.groups) or bool(self.faders),
            "follow": None if fstate == "off" else fstate,
        }
