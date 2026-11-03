"""Follow screen: turn a picture (a ProPresenter NDI output, say) into light colours.

Everything here is a plain function on a frame, so it can be tested without a network or a screen.
A frame is a numpy array shaped (height, width, 3) of uint8 RGB. The engine and the NDI receiver
both import this module; numpy is only needed for the frame maths.
"""
import math

try:
    import numpy as np
except ImportError:  # the lights still work without it; Follow screen reports itself unavailable
    np = None

from color import clamp01, hsv_to_rgb

# Parts of the screen a light can follow, as (left, top, right, bottom) fractions of the picture.
ZONE_RECTS = {
    "whole": [(0.0, 0.0, 1.0, 1.0)],
    "left": [(0.0, 0.0, 1 / 3, 1.0)],
    "centre": [(1 / 3, 0.0, 2 / 3, 1.0)],
    "right": [(2 / 3, 0.0, 1.0, 1.0)],
    "bottom": [(0.0, 2 / 3, 1.0, 1.0)],
    "top": [(0.0, 0.0, 1.0, 1 / 3)],
    "edges": [(0.0, 0.0, 1 / 3, 1.0), (2 / 3, 0.0, 1.0, 1.0)],
}
ZONE_LABELS = {
    "whole": "Whole screen", "left": "Left third", "centre": "Centre third", "right": "Right third",
    "bottom": "Bottom third", "top": "Top third", "edges": "Left and right edges",
}
# What a group may be assigned. "sides" splits by where each light stands; "none" leaves the group alone.
ASSIGN_CHOICES = ["whole", "left", "centre", "right", "bottom", "top", "edges", "sides", "none"]
ZONES_PRESET = {"center": "centre", "sides": "sides", "floor": "bottom"}

DEFAULTS = {
    "enabled": False,
    "source": "",
    "mapping": "whole",        # whole | zones | custom
    "assign": dict(ZONES_PRESET),
    "colour_mode": "average",  # average | dominant
    "response": 0.5,           # 0 slow and smooth .. 1 fast
    "saturation": 1.2,         # saturation boost 0.5 .. 3
    "brightness": "follow",    # follow | fixed
    "fixed_level": 0.8,
    "min_level": 0.1,
    "ignore_black": 0.08,      # pixels darker than this are ignored
    "ignore_white": 0.88,      # pixels with every channel above this (lyrics, white slides) are ignored
    "hold_dark": True,         # keep the last colour when the picture has nothing usable
    "owns": ["centre", "sides", "floor"],  # which groups the Follow playback controls
    "priority": "normal",      # base | normal | high
    "response_s": 1.5,         # seconds to settle on a new colour
    "strength": 0.6,           # how far lights move from what is underneath towards the screen colour
}
SAMPLE_FPS = 12
LOST_AFTER_SECONDS = 3.0       # no new picture for this long counts as "source gone"
MIN_USABLE_FRACTION = 0.004    # a zone needs at least this share of usable pixels


def clean_cfg(cfg, known_groups=None):
    """Validate follow settings from the browser or from show.json. Unknown keys are dropped."""
    out = dict(DEFAULTS)
    out["assign"] = dict(DEFAULTS["assign"])
    cfg = cfg or {}
    out["enabled"] = bool(cfg.get("enabled", out["enabled"]))
    out["source"] = str(cfg.get("source", out["source"]))[:120]
    if cfg.get("mapping", out["mapping"]) in ("whole", "zones", "custom"):
        out["mapping"] = cfg.get("mapping", out["mapping"])
    else:
        raise ValueError("Mapping must be whole, zones or custom.")
    if cfg.get("colour_mode", out["colour_mode"]) in ("average", "dominant"):
        out["colour_mode"] = cfg.get("colour_mode", out["colour_mode"])
    else:
        raise ValueError("Colour mode must be average or dominant.")
    if cfg.get("brightness", out["brightness"]) in ("follow", "fixed"):
        out["brightness"] = cfg.get("brightness", out["brightness"])
    else:
        raise ValueError("Brightness must be follow or fixed.")
    out["response"] = clamp01(float(cfg.get("response", out["response"])))
    out["saturation"] = max(0.5, min(3.0, float(cfg.get("saturation", out["saturation"]))))
    out["fixed_level"] = clamp01(float(cfg.get("fixed_level", out["fixed_level"])))
    out["min_level"] = clamp01(float(cfg.get("min_level", out["min_level"])))
    out["ignore_black"] = max(0.0, min(0.5, float(cfg.get("ignore_black", out["ignore_black"]))))
    out["ignore_white"] = max(0.5, min(1.0, float(cfg.get("ignore_white", out["ignore_white"]))))
    out["hold_dark"] = bool(cfg.get("hold_dark", out["hold_dark"]))
    owns = cfg.get("owns", out["owns"])
    out["owns"] = [g for g in ("centre", "sides", "floor") if g in (owns if isinstance(owns, list) else [])]
    if cfg.get("priority", out["priority"]) not in ("base", "normal", "high"):
        raise ValueError("Priority must be base, normal or high.")
    out["priority"] = cfg.get("priority", out["priority"])
    out["response_s"] = max(0.1, min(10.0, float(cfg.get("response_s", out["response_s"]))))
    out["strength"] = clamp01(float(cfg.get("strength", out["strength"])))
    assign = cfg.get("assign")
    if isinstance(assign, dict):
        for gid, zone in assign.items():
            if zone in ASSIGN_CHOICES and (known_groups is None or gid in known_groups):
                out["assign"][str(gid)] = zone
    return out


# ----- reading a picture ------------------------------------------------------------------------

def _region(frame, rect):
    h, w = frame.shape[0], frame.shape[1]
    x0, y0, x1, y1 = rect
    xa, xb = int(round(x0 * w)), max(int(round(x1 * w)), int(round(x0 * w)) + 1)
    ya, yb = int(round(y0 * h)), max(int(round(y1 * h)), int(round(y0 * h)) + 1)
    return frame[ya:yb, xa:xb, :3]


def _pixels(frame, zone):
    parts = [_region(frame, r).reshape(-1, 3) for r in ZONE_RECTS[zone]]
    return parts[0] if len(parts) == 1 else np.concatenate(parts, axis=0)


def _hue_sat_value(rgb):
    r, g, b = rgb
    mx, mn = max(rgb), min(rgb)
    d = mx - mn
    if d <= 1e-9:
        return 0.0, 0.0, mx
    if mx == r:
        hh = ((g - b) / d) % 6.0
    elif mx == g:
        hh = (b - r) / d + 2.0
    else:
        hh = (r - g) / d + 4.0
    return hh / 6.0, d / mx, mx


def pick_colour(px, cfg):
    """px: (N, 3) floats 0..1. Returns (rgb, level, usable_fraction), or None if nothing usable is in view."""
    n = px.shape[0]
    if n == 0:
        return None
    mx = px.max(axis=1)
    mn = px.min(axis=1)
    keep = mx >= cfg["ignore_black"]
    if cfg["ignore_white"] < 1.0:
        keep &= ~(mn >= cfg["ignore_white"])
    used = int(keep.sum())
    if used < max(1, int(n * MIN_USABLE_FRACTION)):
        return None
    sel = px[keep]
    if cfg["colour_mode"] == "dominant":
        smax, smin = sel.max(axis=1), sel.min(axis=1)
        d = smax - smin
        hue = np.zeros(len(sel))
        nz = d > 1e-9
        r, g, b = sel[:, 0], sel[:, 1], sel[:, 2]
        hue[nz & (smax == r)] = (((g - b)[nz & (smax == r)] / d[nz & (smax == r)]) % 6.0)
        gm = nz & (smax == g) & (smax != r)
        hue[gm] = (b - r)[gm] / d[gm] + 2.0
        bm = nz & (smax == b) & (smax != r) & (smax != g)
        hue[bm] = (r - g)[bm] / d[bm] + 4.0
        weight = np.where(smax > 0, d / np.maximum(smax, 1e-9), 0.0) * smax + 0.002
        bins = np.minimum(23, (hue / 6.0 * 24).astype(int))
        score = np.bincount(bins, weights=weight, minlength=24)
        score = score + np.roll(score, 1) + np.roll(score, -1)
        top = int(score.argmax())
        near = (np.abs(((bins - top + 12) % 24) - 12) <= 1)
        w = weight[near]
        mean = (sel[near] * w[:, None]).sum(axis=0) / w.sum()
    else:
        mean = sel.mean(axis=0)
    hh, ss, _vv = _hue_sat_value((float(mean[0]), float(mean[1]), float(mean[2])))
    sat = min(1.0, ss * cfg["saturation"])
    rgb = hsv_to_rgb(hh, sat, 1.0)
    level = float(sel.max(axis=1).mean())
    return rgb, clamp01(level), used / n


def extract_zones(frame, cfg, zones=None):
    """frame: uint8 (H, W, 3). Returns {zone: {"rgb": (r, g, b), "level": 0..1} or None}."""
    if np is None:
        raise RuntimeError("numpy is not installed")
    cfg = clean_cfg(cfg) if "assign" not in cfg or "ignore_black" not in cfg else cfg
    out = {}
    for zone in (zones or ZONE_RECTS):
        px = _pixels(frame, zone).astype(np.float32) / 255.0
        res = pick_colour(px, cfg)
        out[zone] = None if res is None else {"rgb": res[0], "level": res[1]}
    return out


# What each light looks at: 8 columns across the top for C1-C8, a band each side for L and R, the bottom strip for U.
def _par_rects():
    r = {}
    for i in range(8):
        r[f"c{i + 1}"] = (i / 8, 0.0, (i + 1) / 8, 1 / 3)
    for i in range(3):
        r[f"l{i + 1}"] = (0.0, 0.0, 1 / 6, 1.0)
        r[f"r{i + 1}"] = (5 / 6, 0.0, 1.0, 1.0)
    for i in range(5):
        r[f"u{i + 1}"] = (i / 5, 2 / 3, (i + 1) / 5, 1.0)
    return r


PAR_RECTS = _par_rects()


def extract_rects(frame, cfg, rects=None):
    """Like extract_zones, but for any rectangles: {key: (l, t, r, b)} to {key: {"rgb", "level"} or None}."""
    if np is None:
        raise RuntimeError("numpy is not installed")
    out = {}
    for key, rect in (rects or PAR_RECTS).items():
        px = _region(frame, rect).reshape(-1, 3).astype(np.float32) / 255.0
        res = pick_colour(px, cfg)
        out[key] = None if res is None else {"rgb": res[0], "level": res[1]}
    return out


def whole_average_rgb(frame):
    """Plain average of every pixel, 0..1. Handy for tests and quick looks."""
    m = frame[:, :, :3].reshape(-1, 3).astype(np.float64).mean(axis=0) / 255.0
    return (float(m[0]), float(m[1]), float(m[2]))


# ----- which part of the screen a light follows ---------------------------------------------------

def unit_zone(mapping, assign, group_id, x):
    """The screen zone for one light (or None for 'leave this one alone')."""
    if mapping == "whole":
        return "whole"
    a = ZONES_PRESET.get(group_id, "whole") if mapping == "zones" else assign.get(group_id, "whole")
    if a == "none":
        return None
    if a == "sides":
        return "left" if x < 0.4 else "right" if x > 0.6 else "edges"
    return a if a in ZONE_RECTS else "whole"


# ----- smoothing ----------------------------------------------------------------------------------

def response_tau(response):
    """Seconds to close about 63 percent of a colour change: 4 s at response 0, 0.03 s at response 1."""
    return 4.0 * (0.03 / 4.0) ** clamp01(response)


def smooth_value(prev, new, dt, response):
    if dt <= 0:
        return prev
    a = 1.0 - math.exp(-dt / response_tau(response))
    return prev + (new - prev) * a


def smooth_colour(prev, new, dt, response):
    if dt <= 0:
        return prev
    a = 1.0 - math.exp(-dt / response_tau(response))
    return (prev[0] + (new[0] - prev[0]) * a, prev[1] + (new[1] - prev[1]) * a, prev[2] + (new[2] - prev[2]) * a)


# ----- helpers for the receiver -------------------------------------------------------------------

def shrink(frame, out_w=96, out_h=54):
    """Block-average a big picture down to about out_w x out_h (uint8 RGB). Crops the odd edge pixels."""
    h, w = frame.shape[0], frame.shape[1]
    sy, sx = max(1, h // out_h), max(1, w // out_w)
    hh, ww = (h // sy) * sy, (w // sx) * sx
    small = frame[:hh, :ww, :3].reshape(hh // sy, sy, ww // sx, sx, 3).mean(axis=(1, 3))
    return small.astype(np.uint8)


def png_bytes(rgb):
    """Encode a uint8 (H, W, 3) array as a PNG, with no imaging library."""
    import struct
    import zlib
    h, w = rgb.shape[0], rgb.shape[1]
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def demo_frame(t, w=96, h=54):
    """A built-in stand-in for a screen: three colour panels that drift, a black margin and a white lyric bar."""
    f = np.zeros((h, w, 3), dtype=np.uint8)
    third = w // 3
    for i in range(3):
        rgb = hsv_to_rgb((t * 0.04 + i * 0.28) % 1.0, 0.9, 0.9)
        f[6:h - 12, i * third + 3:(i + 1) * third - 3] = [int(c * 255) for c in rgb]
    f[h - 10:h - 4, third:2 * third] = 250
    return f
