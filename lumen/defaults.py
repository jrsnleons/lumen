"""Factory settings for Lumen 2: the measured rig, palettes, the Sunday page and run sheet, key map."""
import copy
import json
import os

import effects as fxm
import follow

HERE = os.path.dirname(os.path.abspath(__file__))
ATTRS = ("intensity", "red", "green", "blue", "white")
PRIORITIES = ("base", "normal", "high")
MAX_TRANSITION = 20.0
TRANSITION_CHIPS = [0, 0.5, 1, 2, 5]
SECTION_LABELS = {"C": "Centre truss", "L": "Left", "R": "Right", "U": "Floor"}

# Group pool. Ids are stable: the Quick screen uses centre, sides and floor.
GROUP_POOL = [
    ("all", "All", None),
    ("centre", "Centre", ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"]),
    ("sides", "Sides", ["l1", "l2", "l3", "r1", "r2", "r3"]),
    ("left", "Left", ["l1", "l2", "l3"]),
    ("right", "Right", ["r1", "r2", "r3"]),
    ("floor", "Floor", ["u1", "u2", "u3", "u4", "u5"]),
    ("centre-odd", "Centre odd", ["c1", "c3", "c5", "c7"]),
    ("centre-even", "Centre even", ["c2", "c4", "c6", "c8"]),
]
QUICK_GROUPS = ["centre", "sides", "floor"]
GROUPED_UNITS = [("centre", "Centre", "center", "c"), ("sides", "Sides", "sides", "lr"), ("floor", "Floor", "floor", "u")]


def load_rig():
    with open(os.path.join(HERE, "rig.json")) as f:
        return json.load(f)


def par_positions(rig):
    """Where each par sits on the stage drawing, 0..1."""
    pos = {}
    for p in rig["pars"]:
        n = int(p["id"][1:]) - 1
        if p["section"] == "C":
            pos[p["id"]] = (0.14 + 0.72 * n / 7, 0.12)
        elif p["section"] == "L":
            pos[p["id"]] = (0.04, 0.3 + 0.2 * n)
        elif p["section"] == "R":
            pos[p["id"]] = (0.96, 0.3 + 0.2 * n)
        else:
            pos[p["id"]] = (0.16 + 0.68 * n / 4, 0.88)
    return pos


def _all_pars():
    return [p["id"] for p in load_rig()["pars"]]


def default_groups():
    out = []
    for gid, name, pars in GROUP_POOL:
        out.append({"id": gid, "name": name, "pars": list(pars) if pars else _all_pars()})
    return out


# ----- palettes ---------------------------------------------------------------------------------

SWATCHES = [
    ("warm", "Warm white", "#ff9a4d", 0.6), ("cool", "Cool white", "#a9c4ff", 0.9), ("red", "Red", "#ff0a0a", 0.0),
    ("orange", "Orange", "#ff6a00", 0.0), ("amber", "Amber", "#ffb000", 0.0), ("green", "Green", "#12e04a", 0.0),
    ("teal", "Teal", "#00d0b8", 0.0), ("blue", "Blue", "#1f4dff", 0.0), ("purple", "Purple", "#8a2bff", 0.0),
    ("pink", "Pink", "#ff2da0", 0.0),
]
INTENSITY_STEPS = [("i0", "0", 0.0), ("i25", "25", 0.25), ("i50", "50", 0.5), ("i75", "75", 0.75), ("i100", "Full", 1.0)]


def _blk(group, level, hexc, white=0.0):
    return {"pars": [p for _g, _n, pars in GROUP_POOL if _g == group for p in (pars or [])], "intensity": level, "colour": {"hex": hexc, "white": white}}


BUILTIN_LOOKS = [
    ("warm-worship", "Warm Worship", {"centre": (0.8, "#ff9a3c", 0.5), "sides": (0.6, "#ff7a28", 0), "floor": (0.55, "#ff6a1e", 0.2)}),
    ("cool-white", "Cool White", {"centre": (1.0, "#a9c4ff", 0.9), "sides": (1.0, "#c4d6ff", 0.3), "floor": (0.8, "#a9c4ff", 0.8)}),
    ("chill", "Chill", {"centre": (0.55, "#12a3b8", 0), "sides": (0.5, "#1f5fd6", 0), "floor": (0.5, "#0fa38f", 0)}),
    ("sunset", "Sunset", {"centre": (0.8, "#ff5a1f", 0.1), "sides": (0.7, "#ff2d6a", 0), "floor": (0.6, "#ff8a00", 0)}),
    ("party", "Party", {"centre": (1.0, "#ff1fa8", 0), "sides": (1.0, "#00c8ff", 0), "floor": (1.0, "#8a2bff", 0)}),
    ("red-alert", "Red Alert", {"centre": (1.0, "#ff0000", 0), "sides": (1.0, "#ff0000", 0), "floor": (1.0, "#ff0000", 0)}),
    ("focus", "Focus / Preaching", {"centre": (1.0, "#fff0dc", 0.9), "sides": (0.55, "#ffd9a8", 0.2), "floor": (0.25, "#ff9a3c", 0.2)}),
    ("altar-call", "Altar Call", {"centre": (0.5, "#5a5adc", 0), "sides": (0.4, "#7a45c8", 0), "floor": (0.45, "#4b2bb0", 0)}),
]


def look_from_groups(lid, name, groups):
    """groups: {"centre"|"sides"|"floor": (level, hex, white)} to a Look palette entry."""
    return {"id": lid, "name": name, "blocks": [_blk(g, *v) for g, v in groups.items()]}


def default_looks():
    return [look_from_groups(i, n, g) for i, n, g in BUILTIN_LOOKS]


def _motion(mid, name, tid, targets, **over):
    return {"id": mid, "name": name, "template": tid, "targets": targets, "params": fxm.clean_params(tid, over)}


def default_motion():
    pink = {"hex": "#ff2d6a", "white": 0.0}
    return [
        _motion("m-sides-chase", "Warm to Rose chase", "colour_chase", "sides", colours=[{"palette": "warm"}, pink], spread=360, size=34),
        _motion("m-rainbow", "Slow rainbow", "rainbow", "centre", rate={"mode": "free", "seconds": 20}),
        _motion("m-breathe", "Breathe", "breathe", "floor"),
        _motion("m-wave", "Colour wave", "colour_wave", "all"),
        _motion("m-sparkle", "White sparkle", "colour_sparkle", "centre"),
        _motion("m-cycle", "Blue to Purple cycle", "colour_cycle", "sides", colours=[{"palette": "blue"}, {"palette": "purple"}], spread=120),
    ]



# ----- moving looks -------------------------------------------------------------------------------
# A moving look is one Live button: a static base (what each group shows) plus effects, recorded as a
# Normal-priority playback in the exclusive "Moving looks" frame. Releasing it falls back to the Base look.
# Every effect joins speed group A, so the Speed control on Quick and Run scales them together.

MOVING_FRAME = {"id": "moving-looks", "name": "Moving looks", "note": "one at a time", "exclusive": True, "always": False}
MOVING_FRAMES = ("moving", "moving-looks")
MOVING_SPEEDS = {"slow": 0.5, "normal": 1.0, "fast": 2.0}

_WARM = {"palette": "warm"}
_AMBER_WARM = {"hex": "#ff9a3c", "white": 0.5}


def _c(hexc, white=0.0):
    return {"hex": hexc, "white": white}


def _free(seconds, beats=None, mode="free"):
    r = {"mode": mode, "seconds": seconds}
    if beats is not None:
        r["beats"] = beats
    return r


def _pars(groups):
    out = []
    for g in ([groups] if isinstance(groups, str) else groups):
        out += [p for p in group_pars(g) if p not in out]
    return out


# page, slot: where the button lands. Row 2 of Sunday takes the first eight (keys shift 1 to shift 8).
# items: (groups, level, colour). effects: (label, template, groups, params).
MOVING_LOOKS = [
    {"id": "gentle-breathe", "name": "Gentle Breathe", "page": "sunday", "slot": 8,
     "swatch": [_WARM, _WARM, _WARM],
     "items": [("all", 0.75, _WARM)],
     "effects": [("Gentle Breathe", "breathe", "all", dict(size=35, spread=60, order="ltr", rate=_free(8.0), fade_in=3.0, fade_out=3.0))]},
    {"id": "ocean-drift", "name": "Ocean Drift", "page": "sunday", "slot": 9,
     "swatch": [_c("#1f7bff"), _c("#00c4b4"), _c("#0a3fb0")],
     "items": [(["centre", "sides"], 0.75, _c("#1f7bff")), ("floor", 0.65, _c("#0a3fb0"))],
     "effects": [("Ocean wave", "colour_wave", ["centre", "sides"], dict(colours=[_c("#0a2fb8"), _c("#1f7bff"), _c("#00c4b4")], spread=180, order="ltr", smoothness=100, rate=_free(12.0), fade_in=3.0, fade_out=3.0)),
                 ("Ocean floor", "colour_wave", "floor", dict(colours=[_c("#061a8a"), _c("#0a3fb0"), _c("#0a8f9a")], spread=180, order="ltr", smoothness=100, rate=_free(12.0), fade_in=3.0, fade_out=3.0))]},
    {"id": "sunrise", "name": "Sunrise", "page": "sunday", "slot": 10,
     "swatch": [_c("#ffa01a"), _c("#ff4f7a"), _c("#ff9a1f")],
     "items": [(["centre", "sides"], 0.75, _c("#ffa01a")), ("floor", 0.5, _c("#ff9a1f"))],
     "effects": [("Sunrise wave", "colour_wave", ["centre", "sides"], dict(colours=[_c("#ffa01a"), _c("#ff4f7a"), _c("#ffd060", 0.15)], spread=200, order="centre_out", smoothness=100, rate=_free(10.0), fade_in=3.0, fade_out=3.0))]},
    {"id": "worship-glow", "name": "Worship Glow", "page": "sunday", "slot": 11,
     "swatch": [_AMBER_WARM, _c("#ff4f7a"), _AMBER_WARM],
     "items": [("centre", 0.75, _AMBER_WARM), ("sides", 0.6, _AMBER_WARM), ("floor", 0.45, _AMBER_WARM)],
     "effects": [("Glow chase", "colour_chase", "sides", dict(colours=[_AMBER_WARM, _c("#ff4f7a")], spread=360, size=40, smoothness=80, order="ltr", rate=_free(12.0), fade_in=3.0, fade_out=3.0)),
                 ("Floor breathe", "breathe", "floor", dict(size=30, spread=90, order="ltr", rate=_free(8.0), fade_in=3.0, fade_out=3.0))]},
    {"id": "holy-spirit", "name": "Holy Spirit", "page": "sunday", "slot": 12,
     "swatch": [_c("#6a2bd6"), _c("#b69cff"), _c("#1b2fa8")],
     "items": [("centre", 0.6, _c("#1a2fd0")), ("sides", 0.5, _c("#b69cff")), ("floor", 0.45, _c("#1b2fa8"))],
     "effects": [("Spirit cycle", "colour_cycle", "centre", dict(colours=[_c("#1a2fd0"), _c("#7a2bd6"), _c("#3a1fa0")], spread=240, order="ltr", smoothness=100, rate=_free(18.0), fade_in=3.0, fade_out=3.0)),
                 ("Lavender breathe", "breathe", "sides", dict(size=45, spread=180, order="ltr", rate=_free(9.0), fade_in=3.0, fade_out=3.0))]},
    {"id": "candlelight", "name": "Candlelight", "page": "sunday", "slot": 13,
     "swatch": [_c("#ff8a1f"), _c("#ff7a14"), _c("#d8660f")],
     "items": [("centre", 0.5, _c("#ff8a1f", 0.1)), ("sides", 0.3, _c("#ff7a14")), ("floor", 0.3, _c("#d8660f"))],
     "effects": [("Candle flicker", "intensity_sparkle", "centre", dict(size=25, spread=360, order="random", seed=7, smoothness=100, rate=_free(4.0), fade_in=3.0, fade_out=3.0))]},
    {"id": "altar-call", "name": "Altar Call", "page": "sunday", "slot": 14,
     "swatch": [_c("#1c34d6"), _c("#7a2bd8"), _c("#7a2bd8")],
     "items": [("centre", 0.55, _c("#1c34d6")), (["sides", "floor"], 0.3, _c("#7a2bd8"))],
     "effects": [("Altar breathe", "breathe", "centre", dict(size=45, spread=80, order="centre_out", rate=_free(10.0), fade_in=3.0, fade_out=3.0))]},
    {"id": "celebration", "name": "Celebration", "page": "sunday", "slot": 15,
     "swatch": [_c("#ff3b30"), _c("#3bd04f"), _c("#2f6bff")],
     "items": [("all", 0.85, _c("#ff3b30"))],
     "effects": [("Celebration rainbow", "rainbow", "all", dict(spread=360, order="ltr", rate=_free(6.0), fade_in=2.0, fade_out=2.0))]},
    {"id": "praise-party", "name": "Praise Party", "page": "youth", "slot": 8,
     "swatch": [_c("#ff1fa8"), _c("#1f4dff"), _c("#ffb000")],
     "items": [(["centre", "sides"], 0.9, _c("#ff0a0a")), ("floor", 0.9, _c("#8a2bff"))],
     "effects": [("Party chase", "colour_chase", ["centre", "sides"], dict(colours=[_c("#ff0a0a"), _c("#ff1fa8"), _c("#1f4dff"), _c("#ffb000")], spread=360, size=45, smoothness=50, order="ltr", rate=_free(3.0, 2.0, "tempo"), fade_in=1.0, fade_out=1.0)),
                 ("Floor pulse", "breathe", "floor", dict(size=65, spread=0, rate=_free(0.9, 1.0, "tempo"), fade_in=1.0, fade_out=1.0))]},
    {"id": "christmas", "name": "Christmas", "page": "specials", "slot": 8,
     "swatch": [_c("#ff1a1a"), _c("#12e04a"), _WARM],
     "items": [("centre", 0.8, _c("#ff1a1a")), ("sides", 0.8, _c("#12e04a")), ("floor", 0.55, _WARM)],
     "effects": [("Christmas odd", "colour_cycle", "centre-odd", dict(colours=[_c("#ff1a1a"), _c("#12e04a")], spread=0, smoothness=25, rate=_free(10.0), fade_in=3.0, fade_out=3.0)),
                 ("Christmas even", "colour_cycle", "centre-even", dict(colours=[_c("#12e04a"), _c("#ff1a1a")], spread=0, smoothness=25, rate=_free(10.0), fade_in=3.0, fade_out=3.0)),
                 ("Christmas sides", "colour_cycle", "sides", dict(colours=[_c("#12e04a"), _c("#ff1a1a")], spread=180, order="ltr", smoothness=25, rate=_free(10.0), fade_in=3.0, fade_out=3.0))]},
]


def moving_button(m):
    effects = [{"id": f"fx-ml-{m['id']}-{i}", "name": label, "template": tid, "targets": _pars(groups),
                "params": fxm.clean_params(tid, dict(params, speed_group="A"))} for i, (label, tid, groups, params) in enumerate(m["effects"])]
    items = [{"pars": _pars(g), "intensity": level, "colour": copy.deepcopy(col)} for g, level, col in m["items"]]
    b = _pbdef("ml-" + m["id"], m["name"], "moving", "normal", items=items, effects=effects, frame=MOVING_FRAME["id"], volunteer=True)
    b["swatch"] = copy.deepcopy(m["swatch"])
    return b


def moving_motion(m):
    """One Motion palette per effect, so an operator can reuse the movement on any selection."""
    out = []
    for i, (label, tid, groups, params) in enumerate(m["effects"]):
        out.append({"id": f"m-ml-{m['id']}-{i}", "name": label, "template": tid, "targets": groups if isinstance(groups, str) else "all",
                    "params": fxm.clean_params(tid, dict(params, speed_group="A"))})
    return out


def default_palettes():
    return {
        "colour": [{"id": i, "name": n, "hex": h, "white": w} for i, n, h, w in SWATCHES],
        "intensity": [{"id": i, "name": n, "value": v} for i, n, v in INTENSITY_STEPS],
        "motion": default_motion() + [p for m in MOVING_LOOKS for p in moving_motion(m)],
        "looks": default_looks(),
    }


# ----- Live pages -------------------------------------------------------------------------------

FRAMES = [
    {"id": "base", "name": "Base looks", "note": "one at a time", "exclusive": True, "always": True},
    MOVING_FRAME,
    {"id": "moving", "name": "Moving colour", "note": "one at a time", "exclusive": True, "always": False},
    {"id": "accents", "name": "Accents", "note": "", "exclusive": False, "always": False},
]


def _pbdef(pid, name, kind, priority="normal", items=None, effects=None, htp=False, frame=None, fade=None, release=2.0, momentary=False, volunteer=False):
    return {"id": pid, "name": name, "kind": kind, "priority": priority, "items": items or [], "effects": effects or [], "htp": htp,
            "frame": frame, "fade": fade, "release": release, "momentary": momentary, "volunteer": volunteer}


def _fxdef(fid, name, tid, targets, **over):
    return {"id": fid, "name": name, "template": tid, "targets": targets, "params": fxm.clean_params(tid, over)}


def group_pars(gid):
    for g, _n, pars in GROUP_POOL:
        if g == gid:
            return list(pars) if pars else _all_pars()
    raise KeyError(gid)


def default_pages():
    slots = [None] * 32
    for i, (lid, name, _g) in enumerate(BUILTIN_LOOKS):
        slots[i] = _pbdef("look-" + lid, name, "look", "base", [{"look": lid}], frame="base", fade=None, volunteer=True)
    for m in MOVING_LOOKS:
        if m["page"] == "sunday":
            slots[m["slot"]] = moving_button(m)
    for i, m in enumerate(default_motion()[:6]):
        pars = group_pars(m["targets"])
        slots[24 + i] = _pbdef("mv-" + m["id"], f"{m['targets'].capitalize()} · {m['name']}", "live", "normal",
                              effects=[{"id": "fx-" + m["id"], "name": m["name"], "template": m["template"], "targets": pars, "params": copy.deepcopy(m["params"])}], frame="moving")
    for i, (gid, label) in enumerate([("centre", "Centre"), ("sides", "Sides"), ("floor", "Floor")]):
        slots[16 + i] = _pbdef(f"flash-{gid}", f"Flash {label}", "flash", "high", [{"pars": group_pars(gid), "intensity": 1.0}], htp=True, release=0.2, momentary=True, frame="accents")
    slots[19] = _pbdef("off-floor", "Floor off", "off", "high", [{"pars": group_pars("floor"), "intensity": 0.0}], frame="accents", release=1.0)
    slots[20] = _pbdef("off-sides", "Sides off", "off", "high", [{"pars": group_pars("sides"), "intensity": 0.0}], frame="accents", release=1.0)
    slots[21] = _pbdef("strobe-all", "Strobe All · 8 Hz", "strobe", "high", effects=[_fxdef("fx-strobe", "Strobe", "strobe", group_pars("all"), rate={"mode": "free", "seconds": 0.125})], frame="accents", release=0.0)
    pages = [{"id": "sunday", "name": "Sunday", "slots": slots}, {"id": "youth", "name": "Youth", "slots": [None] * 32}, {"id": "specials", "name": "Specials", "slots": [None] * 32}]
    for m in MOVING_LOOKS:
        if m["page"] != "sunday":
            next(p for p in pages if p["id"] == m["page"])["slots"][m["slot"]] = moving_button(m)
    return pages


# ----- cue lists --------------------------------------------------------------------------------

def _cue(cid, num, name, look=None, trig="go", wait=0.0, fin=3.0, fout=None, items=None, effects=None, releases=None, note=""):
    return {"id": cid, "number": num, "name": name, "trigger": {"mode": trig, "wait": wait, "at": "09:00:00"},
            "fade_in": fin, "fade_out": fout, "delay": 0.0, "curve": "smooth", "colour_fade": None,
            "items": ([{"look": look}] if look else []) + (items or []), "effects": effects or [], "releases": releases or [], "note": note}


def default_cuelists():
    chase = _fxdef("fx-sides-chase", "Sides chase", "colour_chase", group_pars("sides"), colours=[{"palette": "warm"}, {"hex": "#ff2d6a", "white": 0}], spread=360, size=34)
    return [{"id": "sunday", "name": "Sunday service", "cues": [
        _cue("q1", 1, "Walk-in", "warm-worship", fin=4.0),
        _cue("q2", 2, "Worship", "sunset", fin=3.0),
        _cue("q3", 2.5, "Worship: fast song", None, "follow", 0.0, 2.0, effects=[chase], note="Adds Sides chase"),
        _cue("q4", 3, "Preaching", "focus", fin=3.0, releases=["fx-sides-chase"], note="Releases Sides chase"),
        _cue("q5", 4, "Altar Call", "altar-call", fin=5.0),
        _cue("q6", 5, "Dismissal", "cool-white", fin=3.0),
    ]}, {"id": "youth", "name": "Youth night", "cues": []}]


# ----- settings and keys ------------------------------------------------------------------------

def default_settings():
    return {
        "output": "hardware", "lan": False, "bpm": 72.0, "theme": "dark",
        "transition": 2.0, "curve": "linear", "programmer_fade": 0.0, "blackout_out": 0.0, "blackout_in": 1.0,
        "pin": "", "follow": follow.clean_cfg({}), "keys": {},
    }


def default_show():
    return {
        "version": 2,
        "rig": {"mode": "grouped", "addresses": {}},
        "groups": default_groups(),
        "palettes": default_palettes(),
        "frames": copy.deepcopy(FRAMES),
        "pages": default_pages(),
        "cuelists": default_cuelists(),
        "main_cuelist": "sunday",
        "executors": [{"pb": p} for p in ("cl:sunday", "mv-m-sides-chase", "mv-m-rainbow", "mv-m-breathe", "mv-m-wave", "flash-centre", "flash-sides", "flash-floor")],
        "settings": default_settings(),
        "last": {"look": "look-warm-worship", "master": 1.0, "page": "sunday"},
        "builtins_added": ["ml-" + m["id"] for m in MOVING_LOOKS],
    }


# Keyboard map (spec section 7). id, label, group, default keys in tinykeys syntax ($mod = command).
KEY_ACTIONS = [
    ("go", "GO", "Show", ["Space"]), ("back", "Back", "Show", ["Shift+Space"]), ("pause", "Pause fade", "Show", ["Alt+Space"]),
    ("blackout", "Blackout", "Show", ["b"]), ("master_up", "Master up", "Show", ["ArrowUp"]), ("master_down", "Master down", "Show", ["ArrowDown"]),
    ("master_full", "Master full", "Show", ["Shift+ArrowUp"]), ("trans_down", "Shorter transition", "Show", ["["]), ("trans_up", "Longer transition", "Show", ["]"]),
    ("freeze", "Freeze", "Show", ["f"]), ("blind", "Blind", "Show", ["k"]),
    *[(f"btn{i}", f"Row 1 button {i}", "Live", [str(i)]) for i in range(1, 9)],
    *[(f"btn_r2_{i}", f"Row 2 button {i}", "Live", [f"Shift+Digit{i}"]) for i in range(1, 9)],
    *[(f"page{i}", f"Page {i}", "Live", [f"Alt+Digit{i}"]) for i in range(1, 4)],
    *[(f"exec{i}", f"Executor {i} toggle", "Live", [f"F{i}"]) for i in range(1, 9)],
    ("release_all", "Release all except Base", "Live", ["$mod+0"]),
    ("select_all", "Select all", "Select", ["$mod+a"]), ("next_fixture", "Next fixture", "Select", ["ArrowRight"]), ("prev_fixture", "Previous fixture", "Select", ["ArrowLeft"]),
    ("highlight", "Highlight", "Select", ["h"]), ("clear", "Clear", "Select", ["Backspace"]), ("clear_all", "Clear everything", "Select", ["$mod+Backspace"]),
    ("record", "Record", "Select", ["r"]), ("record_next", "Record to next free slot", "Select", ["$mod+r"]), ("update_cue", "Update active cue", "Select", ["u"]),
    ("save_group", "Save group", "Select", ["$mod+g"]), ("undo", "Undo", "Select", ["$mod+z"]),
    ("tap", "Tap tempo", "App", ["t"]), ("resync", "Re-sync downbeat", "App", ["Shift+t"]),
    ("speed_half", "Speed A half", "App", ["Alt+Minus"]), ("speed_double", "Speed A double", "App", ["Alt+Equal"]),
    *[(f"ws{i}", f"Workspace {i}", "App", [f"$mod+Digit{i}"]) for i in range(1, 9)],
    ("lock", "Lock", "App", ["$mod+l"]), ("save", "Save show", "App", ["$mod+s"]), ("help", "Help", "App", ["Shift+Slash"]),
]
