"""Small colour helpers. All channel values are floats in 0..1 unless a name says otherwise."""

# What the separate white LED looks like, used to fold white into RGB for lights without a white channel.
WHITE_TINT = (1.0, 0.96, 0.90)


def clamp01(v):
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def hex_to_rgb(h):
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"bad colour {h!r}")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def rgb_to_hex(r, g, b):
    return "#%02x%02x%02x" % (int(clamp01(r) * 255 + 0.5), int(clamp01(g) * 255 + 0.5), int(clamp01(b) * 255 + 0.5))


def hsv_to_rgb(h, s, v):
    h = (h % 1.0) * 6.0
    i = int(h)
    f = h - i
    p = v * (1 - s)
    q = v * (1 - s * f)
    t = v * (1 - s * (1 - f))
    if i == 0:
        return v, t, p
    if i == 1:
        return q, v, p
    if i == 2:
        return p, v, t
    if i == 3:
        return p, q, v
    if i == 4:
        return t, p, v
    return v, p, q
