"""The saved show for Lumen 2: one JSON file, written atomically. Reads a Lumen 1 show and converts it."""
import copy
import json
import os
import shutil
import time

import curves
import defaults
import follow

VERSION = 2


class Show:
    def __init__(self, path, data=None):
        self.path = path
        self.data = data if data is not None else defaults.default_show()
        self.dirty = False
        self.migrated_from = None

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
            try:
                os.replace(path, f"{path}.unreadable-{int(time.time())}")
            except OSError:
                pass
            show = cls(path, base)
            show.dirty = True
            return show
        migrated = None
        if data.get("version", 1) < VERSION:
            migrated = data.get("version", 1)
            try:
                shutil.copyfile(path, os.path.join(os.path.dirname(path) or ".", f"show.v{migrated}.json"))
            except OSError:
                pass
            data = migrate_v1(data, base)
        data = repair(data, base)
        show = cls(path, data)
        show.migrated_from = migrated
        show.dirty = migrated is not None
        return show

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


def _v1_look(look):
    names = {"center": "centre", "sides": "sides", "floor": "floor"}
    groups = {}
    for gk, g in (look.get("groups") or {}).items():
        if gk in names:
            groups[names[gk]] = (float(g.get("level", 0)), str(g.get("color", "#000000")), float(g.get("white", 0)))
    return defaults.look_from_groups(look["id"], look.get("name", "Look"), groups)


def migrate_v1(old, base):
    """Looks become Look palettes with a Base button each, run sheets become cuelists, settings carry over."""
    new = copy.deepcopy(base)
    builtin = {l["id"] for l in new["palettes"]["looks"]}
    looks = {l["id"]: _v1_look(l) for l in old.get("looks") or [] if isinstance(l, dict) and l.get("id")}
    for lid, look in looks.items():
        if lid in builtin:
            new["palettes"]["looks"] = [look if x["id"] == lid else x for x in new["palettes"]["looks"]]
        else:
            new["palettes"]["looks"].append(look)
    page = new["pages"][0]["slots"]
    free = [i for i in range(24, 32) if page[i] is None]
    for lid, look in looks.items():
        if lid not in builtin and free:
            page[free.pop(0)] = {"id": "look-" + lid, "name": look["name"], "kind": "look", "priority": "base", "items": [{"look": lid}], "effects": [],
                                 "htp": False, "frame": "base", "fade": None, "release": 2.0, "momentary": False, "volunteer": True}
    lists = []
    for seq in old.get("sequences") or []:
        cues = []
        for i, st in enumerate(seq.get("steps") or []):
            follow_on = bool(st.get("follow"))
            cues.append({"id": st.get("id") or f"q{i + 1}", "number": i + 1, "name": st.get("name", "Step"),
                         "trigger": {"mode": "follow" if follow_on else "go", "wait": float(st.get("hold") or 0.0), "at": "09:00:00"},
                         "fade_in": st.get("fade"), "fade_out": None, "delay": 0.0, "curve": "smooth", "colour_fade": None,
                         "items": [{"look": st["look_id"]}] if st.get("look_id") in looks else [], "effects": [], "releases": [], "note": ""})
        lists.append({"id": seq.get("id") or f"cl{len(lists)}", "name": seq.get("name", "Run sheet"), "cues": cues})
    if lists:
        new["cuelists"] = lists
        want = (old.get("last") or {}).get("sequence_id")
        new["main_cuelist"] = want if any(l["id"] == want for l in lists) else lists[0]["id"]
    s_old = old.get("settings") or {}
    s = new["settings"]
    for k in ("output", "lan", "bpm", "transition", "blackout_out", "blackout_in"):
        if k in s_old:
            s[k] = s_old[k]
    s["programmer_fade"] = s_old.get("manual_fade", 0.0)
    s["curve"] = {"snap": "snap_end"}.get(s_old.get("fade_curve"), s_old.get("fade_curve", "linear"))
    try:
        s["follow"] = follow.clean_cfg(s_old.get("follow"))
    except (ValueError, TypeError):
        pass
    last = old.get("last") or {}
    if last.get("look_id") in looks:
        new["last"]["look"] = "look-" + last["look_id"]
    new["last"]["master"] = float(last.get("master", 1.0))
    return new


def _place(data, pref_page, slot, button):
    """Put a built-in button in its home slot, else the first free slot on that page (bottom row first), else any page."""
    pages = data["pages"]
    if not pages:
        return False
    page = next((p for p in pages if p["id"] == pref_page), pages[0])
    if page["slots"][slot] is None:
        page["slots"][slot] = button
        return True
    for p in [page] + [q for q in pages if q is not page]:
        for i in list(range(24, 32)) + list(range(0, 24)):
            if p["slots"][i] is None:
                p["slots"][i] = button
                return True
    return False


def _clear_default_row(page, row_slots):
    """Move the factory Moving colour buttons off row 2 so the moving looks can take it, but only when
    nothing else the user made sits there. Returns True when the row is free."""
    row = page["slots"][row_slots[0]:row_slots[-1] + 1]
    if any(b is not None and not str(b.get("id", "")).startswith("mv-m-") for b in row):
        return all(b is None for b in row)
    free = [i for i in range(24, 32) if page["slots"][i] is None]
    movers = [i for i in row_slots if page["slots"][i] is not None]
    if len(free) < len(movers):
        return False
    for i, dest in zip(movers, free):
        page["slots"][dest], page["slots"][i] = page["slots"][i], None
    return True


def add_builtin_moving(data, seen):
    """Add the factory moving looks a show does not have yet. `seen` is the ids already offered, so a look the
    person deleted does not come back. Nothing the person made is changed or removed."""
    palettes = data["palettes"]["motion"]
    if not any(f.get("id") == defaults.MOVING_FRAME["id"] for f in data["frames"]):
        data["frames"].append(copy.deepcopy(defaults.MOVING_FRAME))
    row_free = None
    for m in defaults.MOVING_LOOKS:
        bid = "ml-" + m["id"]
        if bid in seen:
            continue
        have = {p["id"] for p in palettes}
        palettes.extend(p for p in defaults.moving_motion(m) if p["id"] not in have)
        if any(b and b["id"] == bid for p in data["pages"] for b in p["slots"]):
            seen.append(bid)
            continue
        if m["page"] == "sunday" and m["slot"] in range(8, 16):
            sunday = next((p for p in data["pages"] if p["id"] == "sunday"), None)
            if sunday is not None and row_free is None:
                row_free = _clear_default_row(sunday, list(range(8, 16)))
        if _place(data, m["page"], m["slot"], defaults.moving_button(m)):
            seen.append(bid)


def repair(data, base):
    """Fill anything missing or malformed from the factory show, so one bad edit never stops start-up."""
    seen = data.get("builtins_added")
    seen = [x for x in seen if isinstance(x, str)] if isinstance(seen, list) else []
    for k, v in base.items():
        if k not in data or type(data[k]) is not type(v):
            data[k] = copy.deepcopy(v)
    data["version"] = VERSION
    for k, v in base["settings"].items():
        data["settings"].setdefault(k, copy.deepcopy(v))
    try:
        data["settings"]["follow"] = follow.clean_cfg(data["settings"].get("follow"))
    except (ValueError, TypeError):
        data["settings"]["follow"] = follow.clean_cfg({})
    for key in ("transition", "programmer_fade", "blackout_out", "blackout_in"):
        try:
            data["settings"][key] = max(0.0, min(defaults.MAX_TRANSITION if key == "transition" else 60.0, float(data["settings"][key])))
        except (TypeError, ValueError):
            data["settings"][key] = base["settings"][key]
    try:
        data["settings"]["curve"] = curves.clean_curve(data["settings"].get("curve"))
    except ValueError:
        data["settings"]["curve"] = "linear"
    for k in base["palettes"]:
        if not isinstance(data["palettes"].get(k), list):
            data["palettes"][k] = copy.deepcopy(base["palettes"][k])
    if data["rig"].get("mode") not in ("grouped", "individual"):
        data["rig"]["mode"] = "grouped"
    data["rig"].setdefault("addresses", {})
    for page in data["pages"]:
        slots = page.get("slots") or []
        page["slots"] = (slots + [None] * 32)[:32]
    ex = (data["executors"] + [{"pb": None}] * 8)[:8]
    data["executors"] = [e if isinstance(e, dict) else {"pb": None} for e in ex]
    if not any(c["id"] == data.get("main_cuelist") for c in data["cuelists"]) and data["cuelists"]:
        data["main_cuelist"] = data["cuelists"][0]["id"]
    add_builtin_moving(data, seen)
    data["builtins_added"] = seen
    return data
