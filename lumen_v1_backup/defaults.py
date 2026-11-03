"""Factory settings: the measured rig, built-in looks, effect definitions, colour swatches."""
import json
import os
import re

import follow

HERE = os.path.dirname(os.path.abspath(__file__))

# Channels that must stay 0 unless someone deliberately uses a built-in strobe/program.
SAFETY_ATTRS = ("strobe", "mode")

GROUP_LABELS = {
    "center": ("Centre truss", "8 lights across the top", 8),
    "sides": ("Side lights", "3 on the left, 3 on the right", 6),
    "floor": ("Floor uplights", "Wash the wall behind the stage", None),
}

# Used only if rig.json is missing.
_FALLBACK_MAP_7 = {"dimmer": 0, "red": 1, "green": 2, "blue": 3, "white": 4, "strobe": 5, "mode": 6, "other": []}
_FALLBACK_MAP_6 = {"dimmer": 0, "red": 1, "green": 2, "blue": 3, "white": None, "strobe": 5, "mode": None, "other": [4]}

ATTR_TO_KEY = {"intensity": "dimmer", "red": "red", "green": "green", "blue": "blue", "white": "white", "strobe": "strobe", "mode": "mode"}


def _map_from_profile(profile):
    m = {"dimmer": None, "red": None, "green": None, "blue": None, "white": None, "strobe": None, "mode": None, "other": []}
    for ch in profile["channels"]:
        key = ATTR_TO_KEY.get(ch["attr"])
        if key:
            m[key] = ch["offset"]
        else:
            m["other"].append(ch["offset"])
    return m


def default_groups():
    path = os.path.join(HERE, "rig.json")
    groups = []
    try:
        with open(path) as f:
            rig = json.load(f)
        profiles = {p["id"]: p for p in rig["profiles"]}
        for fx in rig["fixtures"]:
            label = GROUP_LABELS.get(fx["id"], (fx["name"], "", None))
            groups.append({
                "id": fx["id"], "name": label[0], "hint": label[1], "count": label[2],
                "address": fx["address"], "map": _map_from_profile(profiles[fx["profileId"]]), "fixtures": [],
            })
        return groups
    except (OSError, KeyError, ValueError):
        return [
            {"id": "center", "name": "Centre truss", "hint": GROUP_LABELS["center"][1], "count": 8, "address": 1, "map": dict(_FALLBACK_MAP_7), "fixtures": []},
            {"id": "sides", "name": "Side lights", "hint": GROUP_LABELS["sides"][1], "count": 6, "address": 17, "map": dict(_FALLBACK_MAP_6), "fixtures": []},
            {"id": "floor", "name": "Floor uplights", "hint": GROUP_LABELS["floor"][1], "count": None, "address": 33, "map": dict(_FALLBACK_MAP_7), "fixtures": []},
        ]


def _g(level, color, white=0.0):
    return {"level": level, "color": color, "white": white}


BUILTIN_LOOKS = [
    {"key": "warm-worship", "name": "Warm Worship", "groups": {
        "center": _g(0.8, "#ff9a3c", 0.5), "sides": _g(0.6, "#ff7a28"), "floor": _g(0.55, "#ff6a1e", 0.2)}},
    {"key": "cool-white", "name": "Cool White", "groups": {
        "center": _g(1.0, "#a9c4ff", 0.9), "sides": _g(1.0, "#c4d6ff", 0.3), "floor": _g(0.8, "#a9c4ff", 0.8)}},
    {"key": "chill", "name": "Chill", "groups": {
        "center": _g(0.55, "#12a3b8"), "sides": _g(0.5, "#1f5fd6"), "floor": _g(0.5, "#0fa38f")}},
    {"key": "sunset", "name": "Sunset", "groups": {
        "center": _g(0.8, "#ff5a1f", 0.1), "sides": _g(0.7, "#ff2d6a"), "floor": _g(0.6, "#ff8a00")}},
    {"key": "party", "name": "Party", "groups": {
        "center": _g(1.0, "#ff1fa8"), "sides": _g(1.0, "#00c8ff"), "floor": _g(1.0, "#8a2bff")}},
    {"key": "red-alert", "name": "Red Alert", "groups": {
        "center": _g(1.0, "#ff0000"), "sides": _g(1.0, "#ff0000"), "floor": _g(1.0, "#ff0000")}},
    {"key": "focus", "name": "Focus / Preaching", "groups": {
        "center": _g(1.0, "#fff0dc", 0.9), "sides": _g(0.55, "#ffd9a8", 0.2), "floor": _g(0.25, "#ff9a3c", 0.2)}},
    {"key": "altar-call", "name": "Altar Call", "groups": {
        "center": _g(0.5, "#5a5adc"), "sides": _g(0.4, "#7a45c8"), "floor": _g(0.45, "#4b2bb0")}},
]

DEFAULT_SEQUENCE = {
    "id": "sunday", "name": "Sunday service", "steps": [
        {"id": "s1", "name": "Walk-in", "look_id": "warm-worship", "fade": 4.0, "follow": False, "hold": 0.0, "effect": None},
        {"id": "s2", "name": "Worship", "look_id": "sunset", "fade": 3.0, "follow": False, "hold": 0.0, "effect": None},
        {"id": "s3", "name": "Preaching", "look_id": "focus", "fade": 3.0, "follow": False, "hold": 0.0, "effect": None},
        {"id": "s4", "name": "Altar Call", "look_id": "altar-call", "fade": 5.0, "follow": False, "hold": 0.0, "effect": None},
        {"id": "s5", "name": "Dismissal", "look_id": "cool-white", "fade": 3.0, "follow": False, "hold": 0.0, "effect": None},
    ]}

# Canonical order for effects that travel across the stage.
GROUP_ORDER = ["sides", "center", "floor"]

EFFECT_TYPES = {
    "rainbow": {"label": "Rainbow", "blurb": "Colours drift around the whole colour wheel.",
                "controls": ["speed", "offset", "groups", "sync"],
                "defaults": {"speed": 0.35, "offset": 0.6, "fade": 1.0, "depth": 1.0, "colors": [], "reverse": False, "sync": False}},
    "pulse": {"label": "Slow pulse", "blurb": "Brightness swells and settles, like breathing.",
              "controls": ["speed", "depth", "fade", "offset", "colors", "groups", "sync"],
              "defaults": {"speed": 0.4, "offset": 0.0, "fade": 1.0, "depth": 0.6, "colors": [], "reverse": False, "sync": False}},
    "wave": {"label": "Colour wave", "blurb": "A set of colours rolls across the stage, one group after another.",
             "controls": ["speed", "offset", "fade", "colors", "groups", "sync"],
             "defaults": {"speed": 0.35, "offset": 1.0, "fade": 0.8, "depth": 1.0, "colors": ["#ff3b6b", "#ff9f0a", "#2f7bff"], "reverse": False, "sync": False}},
    "chase": {"label": "Chase", "blurb": "One group lights up at a time and steps along.",
              "controls": ["speed", "fade", "colors", "groups", "sync"],
              "defaults": {"speed": 0.5, "offset": 0.0, "fade": 0.3, "depth": 1.0, "colors": ["#ff9f0a", "#2f7bff"], "reverse": False, "sync": False}},
    "strobe": {"label": "Strobe", "blurb": "Fast flashing. Never faster than 10 flashes a second.",
               "controls": ["speed", "colors", "groups", "sync"],
               "defaults": {"speed": 0.3, "offset": 0.0, "fade": 0.0, "depth": 1.0, "colors": [], "reverse": False, "sync": False}},
}
for _t in EFFECT_TYPES.values():
    _t["defaults"]["groups"] = list(GROUP_ORDER)

# Slowest and fastest cycle in seconds (chase: seconds per step). Beats per cycle when following the tempo.
SPEED_RANGE = {"rainbow": (60.0, 2.0), "pulse": (12.0, 0.8), "wave": (20.0, 1.0), "chase": (4.0, 0.2)}
BEATS = {"rainbow": 16.0, "pulse": 2.0, "wave": 8.0, "chase": 1.0}
MAX_STROBE_HZ = 10.0

# name, rgb at full strength, extra white LED (0..1)
SWATCHES = [
    {"name": "Warm white", "color": "#ff9a4d", "white": 0.6},
    {"name": "Cool white", "color": "#a9c4ff", "white": 0.9},
    {"name": "Red", "color": "#ff0a0a", "white": 0.0},
    {"name": "Orange", "color": "#ff6a00", "white": 0.0},
    {"name": "Amber", "color": "#ffb000", "white": 0.0},
    {"name": "Green", "color": "#12e04a", "white": 0.0},
    {"name": "Teal", "color": "#00d0b8", "white": 0.0},
    {"name": "Blue", "color": "#1f4dff", "white": 0.0},
    {"name": "Purple", "color": "#8a2bff", "white": 0.0},
    {"name": "Pink", "color": "#ff2da0", "white": 0.0},
]


def default_show():
    return {
        "version": 1,
        "groups": default_groups(),
        "looks": [{"id": l["key"], "key": l["key"], "name": l["name"], "fade": None, "groups": json.loads(json.dumps(l["groups"]))} for l in BUILTIN_LOOKS],
        "sequences": [json.loads(json.dumps(DEFAULT_SEQUENCE))],
        "effects": {t: json.loads(json.dumps(v["defaults"])) for t, v in EFFECT_TYPES.items()},
        "settings": default_settings(),
        "last": {"look_id": "warm-worship", "master": 1.0, "sequence_id": "sunday"},
    }


# ----- fades --------------------------------------------------------------------------------------

FADE_CURVES = {"linear": "Linear", "smooth": "Smooth (ease in and out)", "snap": "Snap at the end"}
MAX_TRANSITION = 20.0
TRANSITION_CHIPS = [0, 0.5, 1, 2, 5]


def default_settings():
    return {
        "output": "hardware", "lan": False, "bpm": 100.0,
        "transition": 2.0,       # seconds: look recalls, run sheet steps, colour changes, effects in and out
        "manual_fade": 0.0,      # seconds: edits made by hand on Home or the faders screen's Home controls
        "blackout_out": 0.0,     # seconds to go dark
        "blackout_in": 1.0,      # seconds to come back
        "fade_curve": "linear",
        "shortcuts": default_shortcuts(),
        "follow": follow.clean_cfg({}),
    }


# ----- keyboard shortcuts -------------------------------------------------------------------------

# id, label, default key. Look 1 to 9 follow the order on the Looks screen.
SHORTCUT_ACTIONS = [
    ("go", "GO (next run sheet step)", "Space"),
    ("back", "Back (previous step)", "Backspace"),
    ("blackout", "Blackout on or off", "b"),
    *[(f"look{i}", f"Bring up look {i}", str(i)) for i in range(1, 10)],
    ("release", "Release hand edits", "0"),
    ("stop_effect", "Stop the effect", "e"),
    ("flash", "Flash a group (press this, then 1, 2 or 3)", "f"),
    ("trans_down", "Shorter transition", "["),
    ("trans_up", "Longer transition", "]"),
    ("master_up", "Master up 5%", "ArrowUp"),
    ("master_down", "Master down 5%", "ArrowDown"),
    ("tap", "Tap tempo", "t"),
    ("save_look", "Save current as a look", "Mod+s"),
    ("help", "Show the shortcut list", "?"),
]
_KEY_RE = re.compile(r"^((Mod|Shift|Alt)\+)*(.|Space|Backspace|Enter|Arrow(Up|Down|Left|Right)|F\d{1,2}|Home|End|PageUp|PageDown)$")


def default_shortcuts():
    return {a: k for a, _l, k in SHORTCUT_ACTIONS}


def clean_shortcuts(given):
    """Defaults, then the person's choices on top. Raises ValueError with a plain message."""
    labels = {a: lab for a, lab, _k in SHORTCUT_ACTIONS}
    out = default_shortcuts()
    for action, key in (given or {}).items():
        if action not in labels:
            continue
        key = str(key).strip()
        if not _KEY_RE.match(key) or key in ("Escape", "Tab"):
            raise ValueError(f"“{key}” cannot be used as a shortcut.")
        out[action] = key
    seen = {}
    for action, key in out.items():
        norm = key.lower()
        if norm in seen:
            raise ValueError(f"“{key}” is already used for “{labels[seen[norm]]}”. Pick a different key for “{labels[action]}”.")
        seen[norm] = action
    return out


# ----- how the lights are laid out on the stage diagram -------------------------------------------

# Used while a group has no individual fixtures: the group shares one address, so these are only for drawing.
def implicit_layout(group_id):
    if group_id == "center":
        return [[0.07 + 0.86 * i / 7, 0.07] for i in range(8)]
    if group_id == "sides":
        return [[0.03, y] for y in (0.3, 0.5, 0.7)] + [[0.97, y] for y in (0.3, 0.5, 0.7)]
    if group_id == "floor":
        return [[x, 0.86] for x in (0.15, 0.38, 0.62, 0.85)]
    return [[0.5, 0.5]]


def fixture_points(x, y, pars, group_id):
    pars = max(1, int(pars))
    if pars == 1:
        return [[x, y]]
    vertical = x < 0.15 or x > 0.85
    step = 0.17 if vertical else 0.05
    start = -step * (pars - 1) / 2
    return [[x, y + start + step * i] if vertical else [x + start + step * i, y] for i in range(pars)]


def fixture(fid, name, address, x, y, pars=1):
    return {"id": fid, "name": name, "address": address, "x": round(x, 3), "y": round(y, 3), "pars": pars}


# One-click addressing plans from the planned re-addressing. Neither is applied by default.
def plan_fixtures(plan):
    """{group_id: [fixtures]} for the groups the plan touches; other groups go back to one shared address."""
    if plan == "per_par":
        return {
            "center": [fixture(f"c{i + 1}", f"Centre {i + 1}", 1 + 7 * i, 0.07 + 0.86 * i / 7, 0.07) for i in range(8)],
            "sides": [fixture(f"l{i + 1}", f"Left {i + 1}", 57 + 6 * i, 0.03, (0.3, 0.5, 0.7)[i]) for i in range(3)]
                     + [fixture(f"r{i + 1}", f"Right {i + 1}", 75 + 6 * i, 0.97, (0.3, 0.5, 0.7)[i]) for i in range(3)],
            "floor": [fixture(f"u{i + 1}", f"Uplight {i + 1}", 93 + 7 * i, 0.1 + 0.8 * i / 4, 0.86) for i in range(5)],
        }
    if plan == "split_sides":
        return {
            "center": [], "floor": [],
            "sides": [fixture("sl", "Left side pars", 17, 0.03, 0.5, 3), fixture("sr", "Right side pars", 49, 0.97, 0.5, 3)],
        }
    raise ValueError("Unknown addressing plan.")


PLAN_NAMES = {"per_par": "Every par on its own address", "split_sides": "Right side pars on address 49"}
