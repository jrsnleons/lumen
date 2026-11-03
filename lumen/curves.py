"""Fade curves. A curve maps progress 0..1 to a mix 0..1. Same maths as the bezier-easing library the browser uses."""

NAMED = {
    "linear": None,
    "smooth": None,
    "ease_in": (0.42, 0.0, 1.0, 1.0),
    "ease_out": (0.0, 0.0, 0.58, 1.0),
    "snap_start": None,
    "snap_end": None,
}
CURVE_LABELS = {
    "linear": "Linear", "smooth": "Smooth", "ease_in": "Ease in", "ease_out": "Ease out",
    "snap_start": "Snap at start", "snap_end": "Snap at end",
}
_cache = {}


def bezier(x1, y1, x2, y2):
    """cubic-bezier(x1, y1, x2, y2) as a function of progress. Newton steps with a bisection fallback."""
    ax, bx, cx = 3 * x1 - 3 * x2 + 1, 3 * x2 - 6 * x1, 3 * x1
    ay, by, cy = 3 * y1 - 3 * y2 + 1, 3 * y2 - 6 * y1, 3 * y1

    def bx_at(t):
        return ((ax * t + bx) * t + cx) * t

    def by_at(t):
        return ((ay * t + by) * t + cy) * t

    def dx_at(t):
        return (3 * ax * t + 2 * bx) * t + cx

    def fn(x):
        if x <= 0.0:
            return 0.0
        if x >= 1.0:
            return 1.0
        t = x
        for _ in range(8):
            err = bx_at(t) - x
            if abs(err) < 1e-7:
                return by_at(t)
            d = dx_at(t)
            if abs(d) < 1e-6:
                break
            t -= err / d
        lo, hi, t = 0.0, 1.0, x
        for _ in range(40):
            err = bx_at(t) - x
            if abs(err) < 1e-7:
                break
            if err > 0:
                hi = t
            else:
                lo = t
            t = (lo + hi) / 2
        return by_at(t)

    return fn


def clean_curve(spec):
    """Return a storable curve: a name from NAMED or [x1, y1, x2, y2] with x in 0..1."""
    if isinstance(spec, dict):
        spec = spec.get("bezier")
    if isinstance(spec, (list, tuple)):
        if len(spec) != 4:
            raise ValueError("A bezier curve needs four numbers.")
        x1, y1, x2, y2 = (float(v) for v in spec)
        return [max(0.0, min(1.0, x1)), max(-1.0, min(2.0, y1)), max(0.0, min(1.0, x2)), max(-1.0, min(2.0, y2))]
    if spec in NAMED:
        return spec
    raise ValueError("Unknown fade curve.")


def ease(spec, f):
    if f <= 0.0:
        return 0.0
    if f >= 1.0:
        return 1.0
    if spec is None or spec == "linear":
        return f
    if spec == "smooth":
        return f * f * (3.0 - 2.0 * f)
    if spec == "snap_start":
        return 1.0
    if spec == "snap_end":
        return 0.0
    pts = NAMED.get(spec) if isinstance(spec, str) else tuple(spec)
    if pts is None:
        return f
    fn = _cache.get(pts)
    if fn is None:
        if len(_cache) > 64:
            _cache.clear()
        fn = _cache[pts] = bezier(*pts)
    return fn(f)
