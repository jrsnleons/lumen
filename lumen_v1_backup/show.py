"""The saved show: looks, run sheets, light groups, settings. One JSON file, written atomically."""
import copy
import json
import os
import time

import defaults
import follow

COLOUR_KEYS = ("dimmer", "red", "green", "blue", "white")


class Show:
    def __init__(self, path, data=None):
        self.path = path
        self.data = data if data is not None else defaults.default_show()
        self.dirty = False

    @classmethod
    def load(cls, path):
        base = defaults.default_show()
        try:
            with open(path) as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("show file is not an object")
        except FileNotFoundError:
            show = cls(path, base)
            show.dirty = True
            return show
        except (ValueError, OSError):
            # Keep the unreadable file so nothing is lost, then start fresh.
            try:
                os.replace(path, f"{path}.unreadable-{int(time.time())}")
            except OSError:
                pass
            show = cls(path, base)
            show.dirty = True
            return show
        for key in ("groups", "looks", "sequences"):
            if not isinstance(data.get(key), list) or (key == "groups" and not data[key]):
                data[key] = base[key]
        for key in ("effects", "settings", "last"):
            merged = copy.deepcopy(base[key])
            if isinstance(data.get(key), dict):
                merged.update(data[key])
            data[key] = merged
        for t, d in base["effects"].items():
            filled = copy.deepcopy(d)
            filled.update(data["effects"].get(t) or {})
            data["effects"][t] = filled
        cls._migrate(data, base)
        return cls(path, data)

    @staticmethod
    def _migrate(data, base):
        """Bring a show saved by an older Lumen up to date without losing anything."""
        st = data["settings"]
        st.pop("camera_host", None)
        for k in ("transition", "manual_fade", "blackout_out", "blackout_in"):
            try:
                st[k] = max(0.0, min(defaults.MAX_TRANSITION if k == "transition" else 60.0, float(st.get(k, base["settings"][k]))))
            except (TypeError, ValueError):
                st[k] = base["settings"][k]
        if st.get("fade_curve") not in defaults.FADE_CURVES:
            st["fade_curve"] = "linear"
        try:
            st["shortcuts"] = defaults.clean_shortcuts(st.get("shortcuts"))
        except ValueError:
            st["shortcuts"] = defaults.default_shortcuts()
        try:
            st["follow"] = follow.clean_cfg(st.get("follow"))
        except (ValueError, TypeError):
            st["follow"] = follow.clean_cfg({})
        for g in data["groups"]:
            if not isinstance(g.get("fixtures"), list):
                g["fixtures"] = []
        for look in data["looks"]:
            look.setdefault("fade", None)

    def touch(self):
        self.dirty = True

    def save(self):
        tmp = f"{self.path}.tmp"
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)
        self.dirty = False


def _offsets(m):
    out = [m[k] for k in COLOUR_KEYS + ("strobe", "mode") if m.get(k) is not None]
    out.extend(m.get("other") or [])
    return out


def group_addresses(g):
    """Every address a group sends to: one per fixture, or the group's own address while it has none."""
    fx = g.get("fixtures") or []
    return [f["address"] for f in fx] if fx else [g["address"]]


def occupied(g):
    return {a + off for a in group_addresses(g) for off in _offsets(g["map"])}


def _clean_map(cfg):
    try:
        address = int(cfg["address"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("The starting address must be a number from 1 to 512.")
    if not 1 <= address <= 512:
        raise ValueError("The starting address must be a number from 1 to 512.")
    m = cfg.get("map") or {}
    out = {"dimmer": None, "red": None, "green": None, "blue": None, "white": None, "strobe": None, "mode": None, "other": []}
    used = {}
    for key in COLOUR_KEYS:
        v = m.get(key)
        if v in (None, ""):
            if key in ("dimmer", "red", "green", "blue"):
                raise ValueError(f"This light needs a channel for {key}.")
            continue
        v = int(v)
        if v < 0 or address + v > 512:
            raise ValueError("A channel falls outside 1 to 512. Check the starting address.")
        out[key] = v
        used[key] = v
    safety = []
    for key in ("strobe", "mode"):
        v = m.get(key)
        if v not in (None, ""):
            v = int(v)
            if v < 0 or address + v > 512:
                raise ValueError("A channel falls outside 1 to 512. Check the starting address.")
            out[key] = v
            safety.append(v)
    for v in m.get("other") or []:
        v = int(v)
        if v < 0 or address + v > 512:
            raise ValueError("A channel falls outside 1 to 512. Check the starting address.")
        out["other"].append(v)
        safety.append(v)
    if len(set(used.values())) != len(used):
        raise ValueError("Two colour channels share the same number. Each one needs its own.")
    if set(used.values()) & set(safety):
        raise ValueError("A colour channel was set to a channel that must stay off (strobe or program). Pick a different number.")
    return address, out


def clean_fixtures(raw, taken_ids=()):
    """Tidy the fixture list of one group. Addresses are checked against channels by clean_group."""
    out, ids = [], set(taken_ids)
    for i, f in enumerate((raw or [])[:64]):
        try:
            address = int(f["address"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("Every fixture needs an address from 1 to 512.")
        if not 1 <= address <= 512:
            raise ValueError("Every fixture needs an address from 1 to 512.")
        fid = str(f.get("id") or "")[:20]
        while not fid or fid in ids:
            fid = "f" + os.urandom(3).hex()
        ids.add(fid)
        try:
            x = max(0.0, min(1.0, float(f.get("x", 0.5))))
            y = max(0.0, min(1.0, float(f.get("y", 0.5))))
            pars = max(1, min(16, int(f.get("pars", 1))))
        except (TypeError, ValueError):
            raise ValueError("Stage position and number of pars must be numbers.")
        out.append({"id": fid, "name": (str(f.get("name", "")).strip() or f"Light {i + 1}")[:40], "address": address, "x": round(x, 3), "y": round(y, 3), "pars": pars})
    return out


def clean_group(cfg, others):
    """Validate one light group: channel layout, fixtures and overlaps. Returns {"address", "map", "fixtures"}."""
    fx_in = cfg.get("fixtures") or []
    taken = {f["id"] for o in others for f in (o.get("fixtures") or [])}
    probe = dict(cfg)
    if fx_in:
        probe["address"] = fx_in[0].get("address", cfg.get("address"))
    address, cmap = _clean_map(probe)
    fixtures = clean_fixtures(fx_in, taken)
    if fixtures:
        address = fixtures[0]["address"]
    offsets = _offsets(cmap)
    mine = {}
    for name, a in ([(f["name"], f["address"]) for f in fixtures] or [("This group", address)]):
        for off in offsets:
            ch = a + off
            if ch > 512:
                raise ValueError(f"{name} would use a channel past 512. Lower its address.")
            if ch in mine:
                raise ValueError(f"{name} overlaps {mine[ch]}. Give each light its own address, with room for all its channels.")
            mine[ch] = name
    for o in others:
        clash = set(mine) & occupied(o)
        if clash:
            raise ValueError(f"These channels overlap with {o['name']} (channel {min(clash)}). Pick a different address.")
    return {"address": address, "map": cmap, "fixtures": fixtures}


def clean_group_config(cfg, others):
    """Older entry point: address and channel layout only. Raises ValueError with a plain message."""
    g = clean_group(cfg, others)
    return g["address"], g["map"]
