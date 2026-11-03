"""Effect templates and their maths. Pure functions: no engine state, so they are easy to test.

A colour effect writes colours. An intensity effect is relative: it returns a factor 0..1 that the
engine multiplies into the brightness underneath. Strobe is an intensity effect capped at 10 Hz.
"""
import math
import random

from color import hsv_to_rgb, hex_to_rgb, clamp01

MAX_STROBE_HZ = 10.0
ORDERS = ("ltr", "rtl", "centre_out", "outside_in", "random")
DIRECTIONS = ("forward", "back", "bounce")
BEAT_CHOICES = [0.25, 0.5, 1, 2, 4, 8]

WARM = {"hex": "#ff9a4d", "white": 0.6}
ROSE = {"hex": "#ff2d6a", "white": 0.0}

BASE = {
    "rate": {"mode": "free", "seconds": 4.0, "beats": 2.0},
    "size": 100.0, "spread": 0.0, "order": "ltr", "seed": 1, "wings": 0, "blocks": 1,
    "colours": [WARM, ROSE], "smoothness": 50.0, "direction": "forward",
    "fade_in": 2.0, "fade_out": 2.0, "speed_group": None,
}

TEMPLATES = {
    "colour_cycle": {"label": "Colour cycle", "kind": "colour", "glyph": "cycle", "over": {"spread": 0.0, "smoothness": 100.0, "rate": {"mode": "free", "seconds": 8.0, "beats": 4.0}}},
    "colour_chase": {"label": "Colour chase", "kind": "colour", "glyph": "chase", "over": {"spread": 360.0, "size": 34.0, "smoothness": 40.0, "rate": {"mode": "free", "seconds": 4.0, "beats": 2.0}}},
    "colour_wave": {"label": "Colour wave", "kind": "colour", "glyph": "wave", "over": {"spread": 180.0, "smoothness": 100.0, "rate": {"mode": "free", "seconds": 6.0, "beats": 4.0},
                                                                                 "colours": [WARM, ROSE, {"hex": "#8a2bff", "white": 0.0}]}},
    "rainbow": {"label": "Rainbow", "kind": "colour", "glyph": "rainbow", "over": {"spread": 360.0, "rate": {"mode": "free", "seconds": 12.0, "beats": 8.0}}},
    "colour_sparkle": {"label": "Colour sparkle", "kind": "colour", "glyph": "sparkle", "over": {"spread": 360.0, "smoothness": 30.0, "rate": {"mode": "free", "seconds": 3.0, "beats": 2.0},
                                                                                         "colours": [{"hex": "#ffffff", "white": 1.0}, {"hex": "#ff9a4d", "white": 0.6}, {"hex": "#a9c4ff", "white": 0.9}]}},
    "breathe": {"label": "Breathe", "kind": "intensity", "glyph": "sine", "over": {"size": 60.0, "spread": 0.0, "rate": {"mode": "free", "seconds": 5.0, "beats": 4.0}}},
    "intensity_chase": {"label": "Intensity chase", "kind": "intensity", "glyph": "chase", "over": {"size": 100.0, "spread": 360.0, "smoothness": 40.0, "rate": {"mode": "free", "seconds": 3.0, "beats": 2.0}}},
    "sine_wave": {"label": "Sine wave", "kind": "intensity", "glyph": "wave", "over": {"size": 70.0, "spread": 360.0, "rate": {"mode": "free", "seconds": 5.0, "beats": 4.0}}},
    "intensity_sparkle": {"label": "Sparkle", "kind": "intensity", "glyph": "sparkle", "over": {"size": 80.0, "spread": 360.0, "smoothness": 30.0, "rate": {"mode": "free", "seconds": 2.0, "beats": 1.0}}},
    "strobe": {"label": "Strobe", "kind": "strobe", "glyph": "strobe", "over": {"size": 100.0, "spread": 0.0, "rate": {"mode": "free", "seconds": 0.125, "beats": 0.25}, "fade_in": 0.0, "fade_out": 0.0}},
}


def template_defaults(tid):
    if tid not in TEMPLATES:
        raise ValueError("Unknown effect template.")
    p = _copy(BASE)
    p.update(_copy(TEMPLATES[tid]["over"]))
    return p


def _copy(v):
    if isinstance(v, dict):
        return {k: _copy(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_copy(x) for x in v]
    return v


def _num(v, lo, hi, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


def clean_colour_ref(c):
    if isinstance(c, str):
        hex_to_rgb(c)
        return {"hex": c.lower(), "white": 0.0}
    if isinstance(c, dict) and c.get("palette"):
        return {"palette": str(c["palette"])}
    if isinstance(c, dict) and c.get("hex"):
        hex_to_rgb(c["hex"])
        return {"hex": str(c["hex"]).lower(), "white": clamp01(float(c.get("white", 0.0)))}
    raise ValueError("A colour needs a hex value or a palette.")


def clean_params(tid, given):
    """Defaults for the template with the caller's values on top, clamped to what the engine accepts."""
    p = template_defaults(tid)
    given = given or {}
    r = given.get("rate")
    if isinstance(r, dict):
        p["rate"]["mode"] = "tempo" if r.get("mode") == "tempo" else "free"
        p["rate"]["seconds"] = _num(r.get("seconds", p["rate"]["seconds"]), 0.1, 600.0, p["rate"]["seconds"])
        p["rate"]["beats"] = _num(r.get("beats", p["rate"]["beats"]), 0.125, 64.0, p["rate"]["beats"])
    if tid == "strobe":
        p["rate"]["seconds"] = max(p["rate"]["seconds"], 1.0 / MAX_STROBE_HZ)
    p["size"] = _num(given.get("size", p["size"]), 0.0, 100.0, p["size"])
    p["spread"] = _num(given.get("spread", p["spread"]), 0.0, 360.0, p["spread"])
    p["smoothness"] = _num(given.get("smoothness", p["smoothness"]), 0.0, 100.0, p["smoothness"])
    p["fade_in"] = _num(given.get("fade_in", p["fade_in"]), 0.0, 60.0, p["fade_in"])
    p["fade_out"] = _num(given.get("fade_out", p["fade_out"]), 0.0, 60.0, p["fade_out"])
    p["seed"] = int(_num(given.get("seed", p["seed"]), 0, 10 ** 6, 1))
    p["blocks"] = int(_num(given.get("blocks", p["blocks"]), 1, 6, 1))
    w = int(_num(given.get("wings", p["wings"]), 0, 3, 0))
    p["wings"] = 0 if w < 2 else w
    p["order"] = given.get("order", p["order"]) if given.get("order", p["order"]) in ORDERS else "ltr"
    p["direction"] = given.get("direction", p["direction"]) if given.get("direction", p["direction"]) in DIRECTIONS else "forward"
    sg = given.get("speed_group", p["speed_group"])
    p["speed_group"] = sg if sg in ("A", "B") else None
    if "colours" in given:
        cols = [clean_colour_ref(c) for c in (given["colours"] or [])][:8]
        if TEMPLATES[tid]["kind"] == "colour" and tid != "rainbow" and len(cols) < 2:
            raise ValueError("A colour effect needs at least two colours.")
        if cols:
            p["colours"] = cols
    return p


# ----- rate and phase ------------------------------------------------------------------------

def cycles_per_second(tid, params, bpm, speed_mult=1.0):
    r = params["rate"]
    cps = (bpm / 60.0 / max(r["beats"], 1e-6)) if r["mode"] == "tempo" else 1.0 / max(r["seconds"], 1e-6)
    cps *= speed_mult
    if tid == "strobe":
        cps = min(cps, MAX_STROBE_HZ)
    return cps


def unit_offsets(units, params):
    """units: list of (key, x) or (key, x, y) in rig order. Returns {key: offset in cycles}. Each step of the
    order is spread/360 of a cycle divided by the number of steps, so 360 degrees spans one full cycle.
    Lights at the same x are told apart by y (top of the stage first); in grouped mode all three units share
    one x, so this is what lets a wave travel from the truss to the sides to the floor."""
    if not units:
        return {}
    order = params["order"]
    keys = [u[0] for u in units]
    xs = {u[0]: u[1] for u in units}
    ys = {u[0]: (u[2] if len(u) > 2 else 0.0) for u in units}
    if order == "random":
        rnd = random.Random(params["seed"])
        shuffled = keys[:]
        rnd.shuffle(shuffled)
        rank = {k: i for i, k in enumerate(shuffled)}
        n = len(keys)
    else:
        if order in ("ltr", "rtl"):
            dist = {k: xs[k] for k in keys}
        else:
            dist = {k: abs(xs[k] - 0.5) for k in keys}
        tag = {k: (round(dist[k], 3), round(ys[k], 3)) for k in keys}
        levels = sorted(set(tag.values()))
        if order in ("rtl", "outside_in"):
            levels.reverse()
        rank = {k: levels.index(tag[k]) for k in keys}
        n = len(levels)
    blocks = params["blocks"]
    if blocks > 1 and n > 1:
        b = min(blocks, n)
        rank = {k: min(b - 1, int(r * b / n)) for k, r in rank.items()}
        n = b
    wings = params["wings"]
    if wings >= 2 and n > 1:
        if wings == 2:
            rank = {k: min(r, n - 1 - r) for k, r in rank.items()}
            n = (n + 1) // 2
        else:
            seg = -(-n // wings)
            rank = {k: r % seg for k, r in rank.items()}
            n = seg
    spread = params["spread"] / 360.0
    return {k: spread * rank[k] / max(n, 1) for k in keys}


def _tri(x):
    f = x % 2.0
    return f if f <= 1.0 else 2.0 - f


def phase(params, clock, offset):
    """Position in the cycle for one light. clock is the accumulated cycles of the effect."""
    d = params["direction"]
    if d == "back":
        return (-clock - offset)
    if d == "bounce":
        return _tri(clock) - offset
    return clock - offset


# ----- colour maths -----------------------------------------------------------------------------

def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(len(a)))


def _blend(u, smooth):
    """Position inside a colour step (0..1) to how far across to the next colour. smooth 0 cuts, 1 blends fully."""
    if smooth <= 0.0:
        return 0.0
    return clamp01((u - (1.0 - smooth)) / smooth)


def _hash01(*vals):
    h = 2166136261
    for v in vals:
        h = ((h ^ (int(v) & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
        h ^= h >> 13
    return (h % 100000) / 100000.0


def colour_value(tid, params, ph, cols, unit_index, seed):
    """One light's colour (r, g, b, w) at phase ph (any real number). cols are resolved (r, g, b, w) tuples."""
    p = ph - math.floor(ph)
    cyc = int(math.floor(ph))
    smooth = params["smoothness"] / 100.0
    size = params["size"] / 100.0
    k = len(cols)
    if tid == "rainbow":
        r, g, b = hsv_to_rgb(p * max(size, 0.01), 1.0, 1.0)
        return (r, g, b, 0.0)
    if tid == "colour_cycle":
        pos = p * k
        i = int(pos)
        return mix(cols[i % k], cols[(i + 1) % k], _blend(pos - i, smooth))
    if tid == "colour_wave":
        s = 0.5 - 0.5 * math.cos(2 * math.pi * p)
        pos = s * (k - 1)
        i = min(int(pos), k - 2)
        return mix(cols[i], cols[i + 1], _blend(pos - i, smooth))
    if tid == "colour_chase":
        width = max(size, 0.02)
        edge = max(smooth * 0.25, 1e-6)
        if p < width:
            a = clamp01(p / edge) if smooth > 0 else 1.0
        else:
            a = clamp01(1.0 - (p - width) / edge) if smooth > 0 else 0.0
        lit = cols[1 + (cyc % (k - 1))]
        return mix(cols[0], lit, a)
    if tid == "colour_sparkle":
        steps = 6
        pos = p * steps
        s = int(pos)
        cur = cols[int(_hash01(seed, unit_index, cyc * steps + s) * k) % k]
        prev = cols[int(_hash01(seed, unit_index, cyc * steps + s - 1) * k) % k]
        return mix(prev, cur, _blend(pos - s, smooth))
    raise ValueError("Not a colour effect.")


def intensity_factor(tid, params, ph, unit_index, seed):
    """Relative brightness 0..1 to multiply into what is underneath."""
    p = ph - math.floor(ph)
    cyc = int(math.floor(ph))
    size = params["size"] / 100.0
    smooth = params["smoothness"] / 100.0
    if tid == "breathe":
        w = 0.5 - 0.5 * math.cos(2 * math.pi * p)
    elif tid == "sine_wave":
        w = 0.5 + 0.5 * math.sin(2 * math.pi * p)
    elif tid == "intensity_chase":
        width = 0.3
        edge = max(smooth * 0.2, 1e-6)
        w = clamp01(p / edge) if smooth > 0 and p < width else (1.0 if p < width else (clamp01(1.0 - (p - width) / edge) if smooth > 0 else 0.0))
    elif tid == "intensity_sparkle":
        steps = 6
        pos = p * steps
        s = int(pos)
        cur = 1.0 if _hash01(seed, unit_index, cyc * steps + s) < 0.5 else 0.1
        prev = 1.0 if _hash01(seed, unit_index, cyc * steps + s - 1) < 0.5 else 0.1
        w = prev + (cur - prev) * _blend(pos - s, smooth)
    elif tid == "strobe":
        return 1.0 if p < 0.5 else 0.0
    else:
        raise ValueError("Not an intensity effect.")
    return 1.0 - size * (1.0 - w)
