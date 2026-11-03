"""Lighting engine for Lumen 2. No I/O and no threads: call render(now) and read the frame.

Every light is a "par" (19 of them). In grouped mode the pars of a group share one DMX address and the
engine drives them as one unit; in individual mode each par is its own unit. Everything recorded is
stored per par, so switching modes loses nothing.

Layers, bottom to top, merged per (par, attribute):
  Home (dark, white) < Base < Normal < High < Programmer
Inside one priority the playback activated last wins (LTP). A playback may be intensity HTP.
A playback owns only what it recorded; everything else shows through from below.
Then Grand master and Blackout scale intensity. Strobe, program and spare channels are never written.
"""
import math
import time

import curves
import defaults
import effects as fxm
from color import WHITE_TINT, clamp01, hex_to_rgb

ATTRS = defaults.ATTRS
COLOUR_ATTRS = ("red", "green", "blue", "white")
ATTR_INDEX = {a: i for i, a in enumerate(ATTRS)}
RANK = {"base": 0, "normal": 1, "high": 2, "programmer": 3}
FLASH_SECONDS = 2.0
MAX_DT = 0.25
MIN_BPM, MAX_BPM = 30.0, 240.0
UNDO_DEPTH = 40


class EngineError(ValueError):
    """A problem the person can fix; the message is shown as it is."""


# ----- the rig ------------------------------------------------------------------------------------

class Rig:
    def __init__(self, data, mode="grouped", addresses=None):
        self.data = data
        self.profiles = {p["id"]: p for p in data["profiles"]}
        self.pars = []
        pos = defaults.par_positions(data)
        for p in data["pars"]:
            x, y = pos[p["id"]]
            self.pars.append(dict(p, x=x, y=y, has_white=any(c["attr"] == "white" for c in self.profiles[p["profileId"]]["channels"])))
        self.by_id = {p["id"]: p for p in self.pars}
        self.ids = [p["id"] for p in self.pars]
        self.mode = mode
        self.addresses = dict(addresses or {})
        self.grouped_fixtures = {f["id"]: f for f in data["fixtures"]}

    def address_of(self, par_id):
        return int(self.addresses.get(par_id, self.by_id[par_id]["address"]))

    def units(self):
        """The things the engine drives. Each: id, name, pars, address, profile, x, y, has_white."""
        out = []
        if self.mode == "individual":
            for p in self.pars:
                out.append({"id": p["id"], "name": p["name"], "pars": [p["id"]], "address": self.address_of(p["id"]),
                            "profile": p["profileId"], "x": p["x"], "y": p["y"], "has_white": p["has_white"]})
            return out
        for uid, name, fid, _sec in defaults.GROUPED_UNITS:
            f = self.grouped_fixtures[fid]
            members = [pid for pid in defaults.group_pars(uid)]
            xs = [self.by_id[m]["x"] for m in members]
            ys = [self.by_id[m]["y"] for m in members]
            prof = self.profiles[f["profileId"]]
            out.append({"id": uid, "name": name, "pars": members, "address": f["address"], "profile": f["profileId"],
                        "x": sum(xs) / len(xs), "y": sum(ys) / len(ys), "has_white": any(c["attr"] == "white" for c in prof["channels"])})
        return out

    def channels(self, unit):
        return self.profiles[unit["profile"]]["channels"]

    def check_addresses(self):
        """Raise EngineError if two units use the same DMX channel or one runs past 512."""
        used = {}
        for u in self.units():
            for c in self.channels(u):
                ch = u["address"] + c["offset"]
                if not 1 <= ch <= 512:
                    raise EngineError(f"{u['name']} would use channel {ch}, outside 1 to 512.")
                if ch in used:
                    raise EngineError(f"{u['name']} and {used[ch]} share channel {ch}. Give each light its own address.")
                used[ch] = u["name"]


# ----- keys and playbacks ---------------------------------------------------------------------------

class Key:
    """One owned value that glides from v0 to v1. Releasing a key fades its weight to zero."""
    __slots__ = ("v0", "v1", "t0", "dur", "delay", "curve", "rel_t0", "rel_dur")

    def __init__(self, v):
        self.v0 = self.v1 = v
        self.t0 = 0.0
        self.dur = self.delay = 0.0
        self.curve = "linear"
        self.rel_t0 = None
        self.rel_dur = 0.0

    def value(self, f):
        if self.dur <= 0.0:
            return self.v1 if f >= self.t0 + self.delay else self.v0
        p = (f - self.t0 - self.delay) / self.dur
        if p <= 0.0:
            return self.v0
        if p >= 1.0:
            return self.v1
        return self.v0 + (self.v1 - self.v0) * curves.ease(self.curve, p)

    def weight(self, f):
        if self.rel_t0 is None:
            return 1.0
        if self.rel_dur <= 0.0:
            return 0.0 if f >= self.rel_t0 else 1.0
        return 1.0 - clamp01((f - self.rel_t0) / self.rel_dur)

    def done(self, f):
        return self.rel_t0 is not None and f >= self.rel_t0 + self.rel_dur


class Ramp:
    __slots__ = ("a", "b", "t0", "dur", "curve")

    def __init__(self, v=0.0):
        self.a = self.b = float(v)
        self.t0 = 0.0
        self.dur = 0.0
        self.curve = "linear"

    def at(self, f):
        if self.dur <= 0.0 or f >= self.t0 + self.dur:
            return self.b
        if f <= self.t0:
            return self.a
        return self.a + (self.b - self.a) * curves.ease(self.curve, (f - self.t0) / self.dur)

    def to(self, f, b, dur, curve="linear"):
        self.a, self.b, self.t0, self.dur, self.curve = self.at(f), float(b), f, max(0.0, dur), curve

    def settled(self, f):
        return self.dur <= 0.0 or f >= self.t0 + self.dur


class FxInst:
    def __init__(self, d, f):
        self.d = d
        self.id = d["id"]
        self.clock = 0.0
        self.w = Ramp(0.0)
        self.releasing = False


class Playback:
    def __init__(self, d):
        self.d = d
        self.id = d["id"]
        self.active = False
        self.order = 0
        self.level = 1.0
        self.w = Ramp(0.0)
        self.keys = {}
        self.fx = {}
        self.kill_at = None
        self.releasing = False
        self.flash_was_active = False

    @property
    def rank(self):
        return RANK[self.d.get("priority", "normal")]

    @property
    def htp(self):
        return bool(self.d.get("htp"))

    def weight(self, f):
        return self.w.at(f)


class Cuelist:
    def __init__(self, d, pb):
        self.d = d
        self.pb = pb
        self.index = -1
        self.t0 = 0.0
        self.total = 0.0
        self.due = None
        self.time_fired = set()
        self.last_tod = 0

    @property
    def cues(self):
        return self.d["cues"]


# ----- the engine -----------------------------------------------------------------------------------

class Engine:
    def __init__(self, show, wall=time.time):
        self.show = show
        self.wall = wall
        self.rig = Rig(defaults.load_rig(), show["rig"]["mode"], show["rig"].get("addresses"))
        self.pbs = {}
        self.cuelists = {}
        self.prog = Playback({"id": "programmer", "name": "Programmer", "priority": "programmer", "items": [], "effects": []})
        self.prog.active = True
        self.prog.w = Ramp(1.0)
        self.follow_pb = Playback({"id": "follow", "name": "Follow screen", "priority": "normal", "kind": "follow", "items": [], "effects": []})
        self.follow_state = {}
        self.follow_t = None
        self.follow_cfg = {"owns": [], "response_s": 1.5, "strength": 0.6, "brightness": "fixed", "fixed_level": 0.8, "min_level": 0.1, "hold_dark": True}
        self.prog.sources = {}
        self.prog_fx_defs = []
        self.selection = []
        self.undo_stack = []
        self.highlight = False
        self.blind = False
        self.freeze = False
        self.blackout = False
        self._bo = Ramp(0.0)
        self.master = float(show["last"].get("master", 1.0))
        self.f = 0.0
        self._last = None
        self._order = 0
        self.beat = 0.0
        self.bpm = float(show["settings"].get("bpm", 72.0))
        self.tempo_scale = 1.0
        self.taps = []
        self.speed_a = self.speed_b = 1.0
        self.fade_rate = 1.0
        self.paused = False
        self.overrides = {}
        self.flashes = {}
        self.merged = {p: [0.0, 1.0, 1.0, 1.0, 0.0] for p in self.rig.ids}
        self.final = {p: [0.0, 1.0, 1.0, 1.0, 0.0] for p in self.rig.ids}
        self.src = {p: {} for p in self.rig.ids}
        self.frame = bytes(513)
        self.rebuild()

    # ----- settings shortcuts ---------------------------------------------------------------------

    @property
    def st(self):
        return self.show["settings"]

    def unit_map(self):
        units = self.rig.units()
        return units, {p: u for u in units for p in u["pars"]}

    def rebuild(self):
        """Create or refresh playbacks after the show data changed. Running state is kept."""
        self.units, self.unit_of = self.unit_map()
        wanted = {}
        for page in self.show["pages"]:
            for b in page["slots"]:
                if b:
                    wanted[b["id"]] = b
        for pid in list(self.pbs):
            if pid not in wanted:
                self.drop(self.pbs.pop(pid))
        for pid, d in wanted.items():
            pb = self.pbs.get(pid)
            if pb is None:
                self.pbs[pid] = Playback(d)
            else:
                pb.d = d
        for cl in self.show["cuelists"]:
            c = self.cuelists.get(cl["id"])
            if c is None:
                pb = Playback({"id": "cl:" + cl["id"], "name": cl["name"], "priority": "base", "kind": "cuelist", "items": [], "effects": []})
                self.cuelists[cl["id"]] = Cuelist(cl, pb)
            else:
                c.d = cl
                c.pb.d["name"] = cl["name"]
                c.index = min(c.index, len(cl["cues"]) - 1)
        for cid in list(self.cuelists):
            if not any(cl["id"] == cid for cl in self.show["cuelists"]):
                self.drop(self.cuelists.pop(cid).pb)
        self.selection = [p for p in self.selection if p in self.rig.by_id]
        self.refresh_all()

    def drop(self, pb):
        pb.active = False
        pb.keys.clear()
        pb.fx.clear()

    def refresh_all(self):
        """Re-resolve palettes into running playbacks (editing a palette updates every cue and button)."""
        f = self.f
        for pb in self.pbs.values():
            if pb.active and not pb.releasing:
                self._retarget(pb, self.resolve_items(pb.d["items"]), 0.0, 0.0, 0.0, "linear")
                self._sync_fx(pb, pb.d["effects"], keep_new=False)
        for cl in self.cuelists.values():
            if cl.pb.active and cl.index >= 0:
                tgt, fxs = self.tracked(cl, cl.index)
                self._retarget(cl.pb, tgt, 0.0, 0.0, 0.0, "linear")
                self._sync_fx(cl.pb, fxs, keep_new=False)

    # ----- palettes -----------------------------------------------------------------------------

    def palette(self, kind, pid):
        for p in self.show["palettes"][kind]:
            if p["id"] == pid:
                return p
        return None

    def colour_of(self, ref):
        """A colour reference to (r, g, b, w) in 0..1, or None if the palette entry is gone."""
        if ref is None:
            return None
        if ref.get("palette"):
            p = self.palette("colour", ref["palette"])
            if p is None:
                return None
            ref = p
        r, g, b = hex_to_rgb(ref["hex"])
        return (r, g, b, clamp01(float(ref.get("white", 0.0))))

    def intensity_of(self, ref):
        if ref is None:
            return None
        if isinstance(ref, dict):
            p = self.palette("intensity", ref.get("palette"))
            return None if p is None else float(p["value"])
        return clamp01(float(ref))

    def resolve_items(self, items):
        """Recorded contents to {(par, attr): value}. Later items win."""
        out = {}
        for it in items:
            if "look" in it:
                look = self.palette("looks", it["look"])
                blocks = look["blocks"] if look else []
            else:
                blocks = [it]
            for b in blocks:
                iv = self.intensity_of(b.get("intensity"))
                cv = self.colour_of(b.get("colour"))
                for p in b.get("pars") or []:
                    if p not in self.rig.by_id:
                        continue
                    if iv is not None:
                        out[(p, "intensity")] = iv
                    if cv is not None:
                        for a, v in zip(COLOUR_ATTRS, cv):
                            out[(p, a)] = v
        return out

    # ----- time -------------------------------------------------------------------------------------

    def advance(self, now):
        """Move every clock to `now` and run the automatic cue triggers."""
        if self._last is None:
            self._last = now
            return
        dt = max(0.0, min(now - self._last, MAX_DT if not self.freeze else 0.0))
        self._last = now
        if self.freeze or dt == 0.0:
            return
        if not self.paused:
            self.f += dt
        self.beat += dt * self.bpm * self.tempo_scale / 60.0
        for pb in self._all_pbs():
            if not pb.active:
                continue
            for fx in pb.fx.values():
                fx.clock += dt * fxm.cycles_per_second(fx.d["template"], fx.d["params"], self.bpm * self.tempo_scale, self._speed(fx.d["params"]))
        self._triggers(now)

    def _speed(self, params):
        return {"A": self.speed_a, "B": self.speed_b}.get(params.get("speed_group"), 1.0)

    def _all_pbs(self):
        yield from self.pbs.values()
        for c in self.cuelists.values():
            yield c.pb
        yield self.follow_pb
        yield self.prog

    def _dur(self, seconds):
        return max(0.0, float(seconds)) / self.fade_rate

    # ----- retargeting (the only way values change) -------------------------------------------------

    def _retarget(self, pb, target, fin, fout, delay, curve, cfin=None, direct=False):
        f = self.f
        for k, v in target.items():
            key = pb.keys.get(k)
            if key is None or key.rel_t0 is not None:
                key = Key(v)
                if not direct:
                    key.v0 = self.merged[k[0]][ATTR_INDEX[k[1]]]
                    key.v1 = v
                    key.t0, key.dur, key.delay, key.curve = f, self._dur(self._pick(k[1], key.v0, v, fin, fout, cfin)), self._dur(delay), curve
                pb.keys[k] = key
            elif abs(key.v1 - v) > 1e-9:
                key.v0 = key.value(f)
                key.v1 = v
                key.t0, key.dur, key.delay, key.curve = f, self._dur(self._pick(k[1], key.v0, v, fin, fout, cfin)), self._dur(delay), curve
        for k, key in pb.keys.items():
            if k not in target and key.rel_t0 is None:
                key.rel_t0, key.rel_dur = f, self._dur(fout if fout is not None else fin)

    @staticmethod
    def _pick(attr, old, new, fin, fout, cfin):
        if attr == "intensity":
            return fout if (new < old and fout is not None) else fin
        return cfin if cfin is not None else fin

    def _sync_fx(self, pb, defs, fin=None, fout=None, keep_new=True):
        """Start effects that are new, stop ones that are gone, update the params of ones that stay."""
        ids = set()
        for d in defs:
            ids.add(d["id"])
            fx = pb.fx.get(d["id"])
            if fx is None or fx.releasing:
                fx = pb.fx[d["id"]] = FxInst(d, self.f)
                fi = d["params"]["fade_in"] if fin is None else fin
                fx.w.to(self.f, 1.0, self._dur(fi), "linear")
            else:
                fx.d = d
        for fid, fx in list(pb.fx.items()):
            if fid not in ids and not fx.releasing:
                fx.releasing = True
                fo = fx.d["params"]["fade_out"] if fout is None else fout
                fx.w.to(self.f, 0.0, self._dur(fo), "linear")

    # ----- playbacks ------------------------------------------------------------------------------------

    def get_pb(self, pid):
        if pid in self.pbs:
            return self.pbs[pid]
        if pid.startswith("cl:") and pid[3:] in self.cuelists:
            return self.cuelists[pid[3:]].pb
        raise EngineError("That button no longer exists.")

    def frame_of(self, pb):
        fid = pb.d.get("frame")
        return next((f for f in self.show["frames"] if f["id"] == fid), None)

    @staticmethod
    def has_strobe(defs):
        return any(fx["template"] == "strobe" for fx in defs)

    def activate(self, pid, now, fade=None, confirm_strobe=False):
        self.advance(now)
        pb = self.get_pb(pid)
        d = pb.d
        if self.has_strobe(d.get("effects", [])) and not confirm_strobe:
            raise EngineError("Strobe needs a confirmation first.")
        fade = d.get("fade") if fade is None else fade
        if fade is None:
            fade = self.st["transition"]
        dur = self._dur(fade)
        frame = self.frame_of(pb)
        if frame and frame["exclusive"]:
            for other in self.pbs.values():
                if other is not pb and other.active and not other.releasing and other.d.get("frame") == frame["id"]:
                    if dur > 0 and other.rank == pb.rank and not other.htp:
                        other.kill_at = self.f + dur
                        other.releasing = True
                    else:
                        self.drop(other)
        self._order += 1
        pb.order = self._order
        pb.kill_at = None
        pb.releasing = False
        if not pb.active:
            pb.keys.clear()
            pb.fx.clear()
            pb.w.a = pb.w.b = 0.0
            pb.w.dur = 0.0
        pb.active = True
        pb.w.to(self.f, 1.0, dur, self.st["curve"])
        self._retarget(pb, self.resolve_items(d["items"]), 0.0, 0.0, 0.0, "linear", direct=True)
        self._sync_fx(pb, d["effects"], fin=0.0 if dur == 0 else None)
        return pb

    def release(self, pid, now, fade=None):
        self.advance(now)
        pb = self.get_pb(pid)
        if not pb.active:
            return
        frame = self.frame_of(pb)
        if frame and frame.get("always") and fade is None:
            raise EngineError("Base looks always have one on. Pick another look instead.")
        self._release_pb(pb, pb.d.get("release", 2.0) if fade is None else fade)

    def _release_pb(self, pb, fade):
        pb.releasing = True
        pb.w.to(self.f, 0.0, self._dur(fade), "linear")
        for fx in pb.fx.values():
            if not fx.releasing:
                fx.releasing = True
                fx.w.to(self.f, 0.0, self._dur(fade), "linear")

    def stop_moving(self, now, fade):
        """Fade out every running moving look (and Moving colour button); the static look underneath shows again."""
        self.advance(now)
        for pb in self.pbs.values():
            if pb.active and not pb.releasing and pb.d.get("frame") in defaults.MOVING_FRAMES:
                self._release_pb(pb, fade)

    def moving_active(self):
        return [pb.id for pb in self.pbs.values() if pb.active and not pb.releasing and pb.d.get("frame") in defaults.MOVING_FRAMES]

    def toggle(self, pid, now, confirm_strobe=False):
        pb = self.get_pb(pid)
        if pb.active and not pb.releasing:
            self.release(pid, now)
        else:
            self.activate(pid, now, confirm_strobe=confirm_strobe)

    def flash(self, pid, on, now, confirm_strobe=False):
        """Hold-to-flash: on while pressed, then back to what it was."""
        self.advance(now)
        pb = self.get_pb(pid)
        if on:
            pb.flash_was_active = pb.active and not pb.releasing
            self.activate(pid, now, fade=0.0, confirm_strobe=confirm_strobe)
        elif not pb.flash_was_active:
            self._release_pb(pb, 0.0 if pb.d.get("kind") == "strobe" else pb.d.get("release", 0.2))

    def release_all(self, now, keep_base=True):
        self.advance(now)
        for pb in self.pbs.values():
            if pb.active and not pb.releasing and not (keep_base and pb.rank == 0):
                self._release_pb(pb, pb.d.get("release", 2.0))

    def set_level(self, pid, value, now):
        pb = self.get_pb(pid)
        pb.level = clamp01(float(value))
        if pb.level > 0 and not pb.active and pb.d.get("kind") != "cuelist":
            self.activate(pid, now)
        elif pb.level <= 0 and pb.active and pb.d.get("kind") != "cuelist":
            self._release_pb(pb, pb.d.get("release", 2.0))

    # ----- follow screen (a playback whose values come from a picture) ------------------------------------

    def follow_configure(self, cfg, active, now):
        self.advance(now)
        pb = self.follow_pb
        self.follow_cfg = cfg
        pb.d["priority"] = cfg["priority"]
        if active and cfg["owns"]:
            if not pb.active or pb.releasing:
                self._order += 1
                pb.order = self._order
                if not pb.active:
                    pb.keys.clear()
                    pb.w.a = pb.w.b = 0.0
                    pb.w.dur = 0.0
                pb.active, pb.releasing = True, False
            pb.w.to(self.f, cfg["strength"], 1.0, "linear")
        elif pb.active and not pb.releasing:
            self._release_pb(pb, 2.0)

    def follow_feed(self, results, now):
        """results: {par: {"rgb", "level"} or None}. Smooths towards the picture and writes the playback's keys."""
        pb, cfg = self.follow_pb, self.follow_cfg
        if not pb.active or pb.releasing:
            return
        dt = 0.0 if self.follow_t is None else max(0.0, min(now - self.follow_t, 0.5))
        self.follow_t = now
        owned = set()
        for gid in cfg["owns"]:
            owned |= set(defaults.group_pars(gid))
        a = 1.0 - math.exp(-dt / max(cfg["response_s"] / 3.0, 0.02)) if dt > 0 else 1.0
        done = set()
        for u in self.units:
            members = [p for p in u["pars"] if p in owned]
            if not members:
                continue
            got = [results.get(p) for p in members if results.get(p)]
            if not got and not cfg["hold_dark"]:
                continue
            if not got:
                continue
            n = len(got)
            rgb = tuple(sum(g["rgb"][i] for g in got) / n for i in range(3))
            lvl = sum(g["level"] for g in got) / n
            cur = self.follow_state.get(u["id"])
            if cur is None:
                cur = (rgb, lvl)
            new = (tuple(cur[0][i] + (rgb[i] - cur[0][i]) * a for i in range(3)), cur[1] + (lvl - cur[1]) * a)
            self.follow_state[u["id"]] = new
            inten = cfg["fixed_level"] if cfg["brightness"] == "fixed" else max(cfg["min_level"], new[1])
            for p in members:
                for at, v in zip(COLOUR_ATTRS, (*new[0], 0.0)):
                    pb.keys[(p, at)] = Key(v)
                pb.keys[(p, "intensity")] = Key(inten)

    # ----- cuelist ------------------------------------------------------------------------------------

    def tracked(self, cl, idx):
        """Values and effects as they stand after cue idx: each cue only changes what it records."""
        target, fxs = {}, {}
        for cue in cl.cues[: idx + 1]:
            target.update(self.resolve_items(cue["items"]))
            for fid in cue.get("releases") or []:
                fxs.pop(fid, None)
            for fd in cue.get("effects") or []:
                if fd["template"] != "strobe":
                    fxs[fd["id"]] = fd
        return target, list(fxs.values())

    def cue_times(self, cue):
        fin = float(cue["fade_in"] if cue.get("fade_in") is not None else self.st["transition"])
        fout = cue.get("fade_out")
        return fin, (fin if fout is None else float(fout)), float(cue.get("delay") or 0.0)

    def goto(self, cid, idx, now):
        self.advance(now)
        cl = self.cuelists[cid]
        if not -1 <= idx < len(cl.cues):
            raise EngineError("There is no cue there.")
        pb = cl.pb
        cue = cl.cues[idx] if idx >= 0 else None
        if cue:
            fin, fout, delay = self.cue_times(cue)
            curve, cfin = cue.get("curve") or "linear", cue.get("colour_fade")
        else:
            fin = fout = self.st["transition"]
            delay, curve, cfin = 0.0, "linear", None
        tgt, fxs = self.tracked(cl, idx)
        self._order += 1
        pb.order = self._order
        pb.active, pb.releasing, pb.kill_at = True, False, None
        pb.w.a = pb.w.b = 1.0
        pb.w.dur = 0.0
        self._retarget(pb, tgt, fin, fout, delay, curve, cfin)
        self._sync_fx(pb, fxs)
        cl.index = idx
        cl.t0 = self.f
        cl.total = self._dur(delay + max(fin, fout))
        cl.due = None
        nxt = cl.cues[idx + 1] if idx + 1 < len(cl.cues) else None
        if nxt and nxt["trigger"]["mode"] == "follow":
            cl.due = now + cl.total + float(nxt["trigger"].get("wait") or 0.0)
        return cue

    def go(self, cid, now):
        cl = self.cuelists[cid]
        if cl.index + 1 >= len(cl.cues):
            raise EngineError("That was the last cue. Press Back to step back, or choose a cue to start again.")
        return self.goto(cid, cl.index + 1, now)

    def back(self, cid, now):
        cl = self.cuelists[cid]
        if cl.index < 0:
            raise EngineError("Already at the start.")
        return self.goto(cid, cl.index - 1, now)

    def pause_fades(self, on=None):
        self.paused = (not self.paused) if on is None else bool(on)

    def _triggers(self, now):
        for cid, cl in self.cuelists.items():
            if not cl.pb.active or cl.index + 1 >= len(cl.cues):
                continue
            nxt = cl.cues[cl.index + 1]
            tr = nxt["trigger"]
            if tr["mode"] == "follow" and cl.due is not None and now >= cl.due and not self.paused:
                cl.due = None
                self.goto(cid, cl.index + 1, now)
            elif tr["mode"] == "time":
                tod = _tod(self.wall())
                if tod < cl.last_tod:
                    cl.time_fired.clear()
                cl.last_tod = tod
                at = _parse_tod(tr.get("at", "00:00:00"))
                if at is not None and 0 <= tod - at < 60 and nxt["id"] not in cl.time_fired:
                    cl.time_fired.add(nxt["id"])
                    self.goto(cid, cl.index + 1, now)

    # ----- selection and programmer --------------------------------------------------------------------

    def expand(self, pars):
        """In grouped mode a par stands for its whole group."""
        out, seen = [], set()
        for p in pars:
            if p not in self.rig.by_id:
                raise EngineError("No such light.")
            for q in self.unit_of[p]["pars"]:
                if q not in seen:
                    seen.add(q)
                    out.append(q)
        return out

    def select(self, pars, mode="set"):
        pars = self.expand(pars)
        if mode == "set":
            self.selection = pars
        elif mode == "add":
            self.selection += [p for p in pars if p not in self.selection]
        elif mode == "toggle":
            gone = set(pars)
            if all(p in self.selection for p in pars):
                self.selection = [p for p in self.selection if p not in gone]
            else:
                self.selection += [p for p in pars if p not in self.selection]
        else:
            raise EngineError("Unknown selection mode.")

    def select_step(self, delta):
        units = self.units
        if not units:
            return
        ids = [u["id"] for u in units]
        cur = -1
        if self.selection:
            cur = ids.index(self.unit_of[self.selection[-1]]["id"])
        nxt = units[(cur + delta) % len(units)]
        self.selection = list(nxt["pars"])

    def _snapshot(self):
        self.undo_stack.append(({k: (v.v1, v.rel_t0) for k, v in self.prog.keys.items()}, dict(self.prog.sources),
                                [dict(d) for d in self.prog_fx_defs], list(self.selection)))
        del self.undo_stack[:-UNDO_DEPTH]

    def undo(self, now):
        if not self.undo_stack:
            raise EngineError("Nothing to undo.")
        vals, srcs, fxs, sel = self.undo_stack.pop()
        self.advance(now)
        self.prog.sources = srcs
        self.selection = sel
        self._retarget(self.prog, {k: v for k, (v, rel) in vals.items() if rel is None}, self._pfade(), 0.0, 0.0, "linear")
        self.prog_fx_defs = fxs
        self._sync_fx(self.prog, fxs)

    def _pfade(self):
        return float(self.st.get("programmer_fade", 0.0))

    def _prog_target(self):
        return {k: v.v1 for k, v in self.prog.keys.items() if v.rel_t0 is None}

    def prog_set(self, pars, now, intensity=None, colour=None, attrs=None, src=None):
        """Write values to the Programmer. colour is (r, g, b, w). attrs is {attr: value}. src: palette refs."""
        self.advance(now)
        pars = self.expand(pars) if pars else []
        if not pars:
            raise EngineError("Select a light or a group first.")
        self._snapshot()
        tgt = self._prog_target()
        for p in pars:
            if intensity is not None:
                tgt[(p, "intensity")] = clamp01(intensity)
                self._src(p, "intensity", (src or {}).get("intensity"), clamp01(intensity))
            if colour is not None:
                for a, v in zip(COLOUR_ATTRS, colour):
                    tgt[(p, a)] = clamp01(v)
                self._src(p, "colour", (src or {}).get("colour"), tuple(colour))
            for a, v in (attrs or {}).items():
                if a not in ATTR_INDEX:
                    raise EngineError("Unknown attribute.")
                tgt[(p, a)] = clamp01(v)
                if a != "intensity":
                    self.prog.sources.pop((p, "colour"), None)
        self._retarget(self.prog, tgt, self._pfade(), self._pfade(), 0.0, "linear")

    def _src(self, par, group, ref, literal):
        self.prog.sources[(par, group)] = ref if ref else None

    def prog_fan(self, a, b, now):
        """Spread colour a to colour b (r, g, b, w each) across the selection, in selection order."""
        sel = self.selection
        if len(sel) < 2:
            raise EngineError("Select two or more lights to fan across.")
        units = []
        for p in sel:
            u = self.unit_of[p]["id"]
            if u not in units:
                units.append(u)
        self._snapshot()
        self.advance(now)
        tgt = self._prog_target()
        for i, u in enumerate(units):
            t = i / max(len(units) - 1, 1)
            col = fxm.mix(a, b, t)
            for p in self.selection:
                if self.unit_of[p]["id"] == u:
                    for at, v in zip(COLOUR_ATTRS, col):
                        tgt[(p, at)] = clamp01(v)
                    self.prog.sources.pop((p, "colour"), None)
        self._retarget(self.prog, tgt, self._pfade(), self._pfade(), 0.0, "linear")

    def prog_effect(self, d, now, confirm_strobe=False):
        """Start (or replace) an effect in the Programmer. d: {id, name, template, params, targets}."""
        self.advance(now)
        if d.get("template") == "strobe" and not confirm_strobe:
            raise EngineError("Strobe needs a confirmation first.")
        d = self.make_fx(d)
        self._snapshot()
        defs = [x for x in self.prog_fx_defs if x["id"] != d["id"]]
        self.prog_fx_defs = defs + [d]
        self._sync_fx(self.prog, self.prog_fx_defs)

    def make_fx(self, d):
        tid = d["template"]
        params = fxm.clean_params(tid, d.get("params"))
        targets = self.expand(d.get("targets") or self.selection)
        if not targets:
            raise EngineError("Select the lights this effect should run on.")
        return {"id": d.get("id") or "fx%d" % (self._order + 1), "name": d.get("name") or fxm.TEMPLATES[tid]["label"], "template": tid, "targets": targets, "params": params}

    def prog_effect_stop(self, now, fid=None):
        self.advance(now)
        self._snapshot()
        self.prog_fx_defs = [x for x in self.prog_fx_defs if fid and x["id"] != fid]
        self._sync_fx(self.prog, self.prog_fx_defs)

    def prog_clear(self, now):
        """First press clears the selection; the second releases the Programmer's values."""
        self.advance(now)
        if self.selection:
            self.selection = []
            return "selection"
        self.prog_clear_all(now)
        return "values"

    def prog_clear_all(self, now):
        self.advance(now)
        self._snapshot()
        self.selection = []
        self.prog.sources = {}
        self.prog_fx_defs = []
        self._retarget(self.prog, {}, self.st["transition"], self.st["transition"], 0.0, self.st["curve"])
        self._sync_fx(self.prog, [], fout=self.st["transition"])

    def prog_discard(self, now):
        """Empty the Programmer at once (after recording, when its values now live in a button or cue)."""
        self.advance(now)
        self.selection = []
        self.prog.sources = {}
        self.prog_fx_defs = []
        self.prog.keys.clear()
        self.prog.fx.clear()

    def prog_release(self, pars, now, fade=None):
        """Release the Programmer's values on some lights only (Quick screen release)."""
        self.advance(now)
        pars = set(self.expand(pars))
        tgt = {k: v for k, v in self._prog_target().items() if k[0] not in pars}
        for k in [k for k in self.prog.sources if k[0] in pars]:
            del self.prog.sources[k]
        fade = self.st["transition"] if fade is None else fade
        self._retarget(self.prog, tgt, fade, fade, 0.0, self.st["curve"])
        self.prog_fx_defs = [d for d in self.prog_fx_defs if not set(d["targets"]) <= pars]
        self._sync_fx(self.prog, self.prog_fx_defs)

    @property
    def prog_empty(self):
        return not self._prog_target() and not self.prog_fx_defs

    # ----- recording ---------------------------------------------------------------------------------

    def programmer_items(self, which="changed"):
        """The Programmer as recordable blocks, merging lights that carry the same values or palette refs.
        which: "changed" (only what was set) or "selected" (current output of the selected lights too)."""
        vals = self._prog_target()
        pars = set(p for p, _a in vals)
        if which == "selected":
            pars |= set(self.selection)
        groups = {}
        for p in [x for x in self.rig.ids if x in pars]:
            def get(a):
                return vals[(p, a)] if (p, a) in vals else self.merged[p][ATTR_INDEX[a]]
            iv = ref = None
            if (p, "intensity") in vals or which == "selected":
                iv = self.prog.sources.get((p, "intensity")) or round(get("intensity"), 4)
            cv = None
            if any((p, a) in vals for a in COLOUR_ATTRS) or which == "selected":
                cv = self.prog.sources.get((p, "colour"))
                if cv is None:
                    from color import rgb_to_hex
                    cv = {"hex": rgb_to_hex(get("red"), get("green"), get("blue")), "white": round(get("white"), 4)}
            key = (repr(iv), repr(cv))
            groups.setdefault(key, {"pars": [], "intensity": iv, "colour": cv})["pars"].append(p)
        blocks = []
        for g in groups.values():
            b = {"pars": g["pars"]}
            if g["intensity"] is not None:
                b["intensity"] = g["intensity"]
            if g["colour"] is not None:
                b["colour"] = g["colour"]
            blocks.append(b)
        return blocks, [dict(d) for d in self.prog_fx_defs]

    # ----- global controls --------------------------------------------------------------------------

    def set_master(self, v):
        self.master = clamp01(float(v))

    def set_blackout(self, on, now):
        self.advance(now)
        on = bool(on)
        if on == self.blackout:
            return
        self.blackout = on
        self._bo.to(self.f, 1.0 if on else 0.0, float(self.st["blackout_out"] if on else self.st["blackout_in"]), "linear")

    def set_bpm(self, bpm):
        self.bpm = max(MIN_BPM, min(MAX_BPM, float(bpm)))
        self.st["bpm"] = self.bpm

    def tap(self, now):
        if self.taps and now - self.taps[-1] > 2.0:
            self.taps = []
        self.taps.append(now)
        self.taps = self.taps[-5:]
        if len(self.taps) >= 2:
            gaps = [b - a for a, b in zip(self.taps, self.taps[1:])]
            self.set_bpm(60.0 / (sum(gaps) / len(gaps)))
        self.resync()

    def resync(self):
        self.beat = 0.0
        for pb in self._all_pbs():
            for fx in pb.fx.values():
                if fx.d["params"]["rate"]["mode"] == "tempo":
                    fx.clock = 0.0

    def set_speed(self, a=None, b=None):
        if a is not None:
            self.speed_a = max(0.25, min(4.0, float(a)))
        if b is not None:
            self.speed_b = max(0.25, min(4.0, float(b)))

    def set_fade_rate(self, v):
        self.fade_rate = max(0.25, min(4.0, float(v)))

    def locked_channels(self):
        out = set()
        for u in self.units:
            for c in self.rig.channels(u):
                if c["attr"] not in ("intensity", "red", "green", "blue", "white"):
                    out.add(u["address"] + c["offset"])
        return out

    def set_override(self, ch, value):
        ch = int(ch)
        if not 1 <= ch <= 512:
            raise EngineError("Channel must be 1 to 512.")
        if ch in self.locked_channels():
            raise EngineError("That channel is locked. Strobe and program channels stay off; Lumen makes strobe by flashing the dimmer.")
        self.overrides[ch] = max(0, min(255, int(value)))

    def release_override(self, ch=None):
        if ch is None:
            self.overrides.clear()
        else:
            self.overrides.pop(int(ch), None)

    def flash_unit(self, uid, now):
        if not any(u["id"] == uid for u in self.units):
            raise EngineError("No such light.")
        self.flashes[uid] = now + FLASH_SECONDS

    def set_mode(self, mode):
        if mode not in ("grouped", "individual"):
            raise EngineError("Mode must be grouped or individual.")
        old = self.rig.mode
        self.rig.mode = mode
        try:
            self.rig.check_addresses()
        except EngineError:
            self.rig.mode = old
            raise
        self.show["rig"]["mode"] = mode
        self.overrides.clear()
        self.units, self.unit_of = self.unit_map()
        self.selection = self.expand(self.selection)
        self.undo_stack.clear()

    def set_address(self, par_id, address):
        if par_id not in self.rig.by_id:
            raise EngineError("No such light.")
        old = dict(self.rig.addresses)
        self.rig.addresses[par_id] = int(address)
        try:
            orig = self.rig.mode
            self.rig.mode = "individual"
            self.rig.check_addresses()
        except EngineError:
            self.rig.addresses = old
            raise
        finally:
            self.rig.mode = orig
        self.show["rig"]["addresses"] = dict(self.rig.addresses)
        self.units, self.unit_of = self.unit_map()

    # ----- render ---------------------------------------------------------------------------------------

    def render(self, now):
        """Merge everything at time `now` and return the 513-byte DMX frame (start code first)."""
        if self.freeze:
            self._last = now
            return self.frame
        self.advance(now)
        self._merge()
        self._finish(now)
        self.frame = self._dmx(now)
        return self.frame

    def _merge(self):
        f = self.f
        merged = {p: [0.0, 1.0, 1.0, 1.0, 0.0] for p in self.rig.ids}
        src = {p: {} for p in self.rig.ids}
        pre = {}
        stack = [pb for pb in self._all_pbs() if pb.active and pb is not self.prog]
        for pb in stack:
            if pb.kill_at is not None and f >= pb.kill_at:
                self.drop(pb)
            elif pb.releasing and pb.w.settled(f) and pb.w.b == 0.0:
                self.drop(pb)
        stack = sorted((pb for pb in stack if pb.active), key=lambda p: (p.rank, p.order))
        if not self.blind:
            stack.append(self.prog)
        for pb in stack:
            w = pb.weight(f)
            if w <= 0.0:
                continue
            for k in list(pb.keys):
                if pb.keys[k].done(f):
                    del pb.keys[k]
            for (par, attr), key in pb.keys.items():
                v = key.value(f)
                ww = w * key.weight(f)
                if ww <= 0.0:
                    continue
                m = merged[par]
                i = ATTR_INDEX[attr]
                if attr == "intensity":
                    v *= pb.level
                    m[0] = max(m[0], v * ww) if pb.htp else m[0] + (v - m[0]) * ww
                    if not pb.htp:
                        pre.pop(par, None)
                    src[par]["intensity"] = pb.id
                else:
                    m[i] += (v - m[i]) * ww
                    src[par]["colour"] = pb.id
            self._apply_fx(pb, w, merged, src, pre)
        self.merged, self.src = merged, src

    def _apply_fx(self, pb, w, merged, src, pre):
        f = self.f
        for fid in list(pb.fx):
            fx = pb.fx[fid]
            if fx.releasing and fx.w.settled(f) and fx.w.b == 0.0:
                del pb.fx[fid]
                continue
            fw = fx.w.at(f) * w
            if fw <= 0.0:
                continue
            d = fx.d
            tid, params = d["template"], d["params"]
            kind = fxm.TEMPLATES[tid]["kind"]
            units = []
            seen = set()
            for p in d["targets"]:
                u = self.unit_of[p]
                if u["id"] not in seen:
                    seen.add(u["id"])
                    units.append(u)
            offs = fxm.unit_offsets([(u["id"], u["x"], u["y"]) for u in units], params)
            cols = None
            if kind == "colour":
                cols = [c for c in (self.colour_of(c) for c in params["colours"]) if c is not None] or [(1.0, 1.0, 1.0, 0.0)] * 2
                if len(cols) < 2:
                    cols = cols * 2
            members = set(d["targets"])
            for idx, u in enumerate(units):
                ph = fxm.phase(params, fx.clock, offs[u["id"]])
                if kind == "colour":
                    c = fxm.colour_value(tid, params, ph, cols, idx, params["seed"])
                    for par in u["pars"]:
                        if par not in members:
                            continue
                        m = merged[par]
                        for j in range(4):
                            m[1 + j] += (c[j] - m[1 + j]) * fw
                        src[par]["colour"] = pb.id
                else:
                    fac = fxm.intensity_factor(tid, params, ph, idx, params["seed"])
                    fac = 1.0 - fw * (1.0 - fac)
                    for par in u["pars"]:
                        if par not in members:
                            continue
                        if pb is self.prog and "intensity" in src[par] and src[par]["intensity"] == "programmer":
                            continue
                        base = pre.get(par, merged[par][0])
                        pre[par] = base
                        merged[par][0] = base * fac
                        src[par]["fx"] = pb.id

    def _finish(self, now):
        f = self.f
        bo = self._bo.at(f)
        gain = self.master * (1.0 - bo)
        final = {}
        for p, m in self.merged.items():
            final[p] = [clamp01(m[0]) * gain] + [clamp01(v) for v in m[1:]]
        if self.highlight and not self.blind:
            for p in self.selection:
                final[p] = [1.0 * self.master * (1.0 - bo), 1.0, 1.0, 1.0, 1.0]
        self.final = final

    def _dmx(self, now):
        buf = bytearray(513)
        for u in self.units:
            rep = self.final[u["pars"][0]]
            flashing = self.flashes.get(u["id"], 0) > now
            vals = {"intensity": rep[0], "red": rep[1], "green": rep[2], "blue": rep[3], "white": rep[4]}
            if flashing:
                vals = {k: 1.0 for k in vals}
            if not u["has_white"]:
                w = vals["white"]
                for a, t in zip(("red", "green", "blue"), WHITE_TINT):
                    vals[a] = clamp01(vals[a] + w * t)
            for c in self.rig.channels(u):
                if c["attr"] in vals:
                    ch = u["address"] + c["offset"]
                    if 1 <= ch <= 512:
                        buf[ch] = int(clamp01(vals[c["attr"]]) * 255 + 0.5)
        for ch, v in self.overrides.items():
            buf[ch] = v
        for uid in [k for k, t in self.flashes.items() if t <= now]:
            del self.flashes[uid]
        return bytes(buf)

    # ----- what the browser needs --------------------------------------------------------------------

    def lens(self, par):
        """Colour a lens shows: the final colour scaled by brightness, as hex, plus brightness."""
        from color import rgb_to_hex
        i, r, g, b, w = self.final[par]
        r, g, b = (clamp01(r + w * WHITE_TINT[0]), clamp01(g + w * WHITE_TINT[1]), clamp01(b + w * WHITE_TINT[2]))
        return [rgb_to_hex(r * i, g * i, b * i), round(i, 3)]

    def live(self, now):
        f = self.f
        pbs = {}
        for pid, pb in self.pbs.items():
            if pb.active:
                pbs[pid] = {"w": round(pb.weight(f), 3), "level": round(pb.level, 3), "releasing": pb.releasing}
            elif pb.level != 1.0:
                pbs[pid] = {"w": 0, "level": round(pb.level, 3), "releasing": False, "off": True}
        cls = {}
        for cid, cl in self.cuelists.items():
            prog = 1.0 if cl.total <= 0 else clamp01((f - cl.t0) / cl.total)
            cls[cid] = {"index": cl.index, "progress": round(prog, 3), "active": cl.pb.active, "level": round(cl.pb.level, 3),
                        "due": None if cl.due is None else round(max(0.0, cl.due - now), 1)}
        running = []
        for pb in self._all_pbs():
            if pb.active:
                for fx in pb.fx.values():
                    if not fx.releasing:
                        running.append({"pb": pb.id, "id": fx.id, "name": fx.d["name"], "template": fx.d["template"], "kind": fxm.TEMPLATES[fx.d["template"]]["kind"], "targets": fx.d["targets"]})
        return {
            "lens": {p: self.lens(p) for p in self.rig.ids},
            "vals": {p: [round(v, 3) for v in self.final[p]] for p in self.rig.ids},
            "src": {p: self.src[p] for p in self.rig.ids if self.src[p]},
            "pbs": pbs, "cuelists": cls, "fx": running, "moving": self.moving_active(),
            "selection": self.selection, "prog_fx": [dict(d) for d in self.prog_fx_defs], "prog": {"empty": self.prog_empty, "fade": self._pfade(), "values": len({k[0] for k in self._prog_target()}), "fx": len(self.prog_fx_defs)},
            "master": round(self.master, 3), "blackout": self.blackout, "bo": round(self._bo.at(f), 3), "freeze": self.freeze, "blind": self.blind,
            "paused": self.paused, "highlight": self.highlight,
            "bpm": round(self.bpm, 1), "beat": round(self.beat % 4.0, 3), "tempo_scale": self.tempo_scale, "speed_a": self.speed_a, "speed_b": self.speed_b, "fade_rate": self.fade_rate,
            "mode": self.rig.mode, "overrides": dict(self.overrides),
        }

    def unit_docs(self):
        return [{k: u[k] for k in ("id", "name", "pars", "address", "profile", "x", "y", "has_white")} for u in self.units]

    def rig_doc(self):
        return {"pars": self.rig.pars, "units": self.unit_docs(), "mode": self.rig.mode,
                "profiles": {pid: [{"offset": c["offset"], "attr": c["attr"]} for c in p["channels"]] for pid, p in self.rig.profiles.items()},
                "profile_names": {pid: p["name"] for pid, p in self.rig.profiles.items()},
                "locked": sorted(self.locked_channels())}

    def label_for(self, pars):
        pars = set(pars)
        for g in self.show["groups"]:
            if set(g["pars"]) == pars:
                return g["name"]
        return f"{len(pars)} lights"

    def effect_preview(self, tid, params, targets, samples=32):
        """One cycle of an effect for each unit, for the phase timeline: colour hex or brightness 0..1 per sample."""
        from color import rgb_to_hex
        params = fxm.clean_params(tid, params)
        targets = self.expand(targets)
        units, seen = [], set()
        for p in targets:
            u = self.unit_of[p]
            if u["id"] not in seen:
                seen.add(u["id"])
                units.append(u)
        offs = fxm.unit_offsets([(u["id"], u["x"], u["y"]) for u in units], params)
        kind = fxm.TEMPLATES[tid]["kind"]
        cols = [c for c in (self.colour_of(c) for c in params["colours"]) if c is not None] or [(1.0, 1.0, 1.0, 0.0)] * 2
        rows = []
        for idx, u in enumerate(units):
            row = []
            for s in range(samples):
                ph = fxm.phase(params, s / samples, offs[u["id"]])
                if kind == "colour":
                    r, g, b, w = fxm.colour_value(tid, params, ph, cols, idx, params["seed"])
                    row.append(rgb_to_hex(clamp01(r + w * WHITE_TINT[0]), clamp01(g + w * WHITE_TINT[1]), clamp01(b + w * WHITE_TINT[2])))
                else:
                    row.append(round(fxm.intensity_factor(tid, params, ph, idx, params["seed"]), 3))
            rows.append({"unit": u["id"], "name": u["name"], "order": sorted(offs, key=offs.get).index(u["id"]) + 1, "samples": row})
        return {"kind": kind, "rows": rows, "per_light_deg": round(params["spread"] / max(len(units), 1), 1)}


def _tod(t):
    lt = time.localtime(t)
    return lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec


def _parse_tod(s):
    try:
        parts = [int(x) for x in str(s).split(":")]
        while len(parts) < 3:
            parts.append(0)
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    except ValueError:
        return None
