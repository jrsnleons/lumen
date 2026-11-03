"""Sweep DMX channels in blocks and measure what the Canon PTZ camera sees for each block."""
import io
import json
import os
import sys
import time
import urllib.request

import numpy as np
from PIL import Image

from dmx import DMX

CAM = "http://192.168.254.122/-wvhttp-01-/image.cgi"
BLOCK = int(os.environ.get("BLOCK", 8))
MAXCH = int(os.environ.get("MAXCH", 192))
SETTLE = float(os.environ.get("SETTLE", 1.2))


def snap():
    with urllib.request.urlopen(CAM, timeout=5) as r:
        return np.asarray(Image.open(io.BytesIO(r.read())).convert("RGB"), dtype=np.float32)


def measure(img, base):
    d = np.clip(img - base, 0, None)
    luma = d.mean(axis=2)
    mask = luma > 25
    n = int(mask.sum())
    if n < 30:
        return {"pixels": n}
    ys, xs = np.nonzero(mask)
    w = luma[mask]
    rgb = d[mask].mean(axis=0)
    return {
        "pixels": n,
        "score": round(float(luma.sum()) / 1e3, 1),
        "x": round(float((xs * w).sum() / w.sum()) / img.shape[1], 3),
        "y": round(float((ys * w).sum() / w.sum()) / img.shape[0], 3),
        "rgb": [int(v) for v in rgb],
    }


