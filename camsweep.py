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
OUT = sys.argv[1] if len(sys.argv) > 1 else "sweep_out"
BLOCK = int(os.environ.get("BLOCK", 8))
MAXCH = int(os.environ.get("MAXCH", 192))
SETTLE = float(os.environ.get("SETTLE", 1.2))
os.makedirs(OUT, exist_ok=True)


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


d = DMX("/dev/cu.usbserial-10").start()
results = []
try:
    time.sleep(SETTLE)
    base = (snap() + snap()) / 2
    Image.fromarray(base.astype(np.uint8)).save(f"{OUT}/base.jpg")
    d.fill(255)
    time.sleep(SETTLE)
    img = snap()
    Image.fromarray(img.astype(np.uint8)).save(f"{OUT}/all_on.jpg")
    print("ALL ON", measure(img, base), flush=True)
    d.blackout()
    time.sleep(SETTLE)
    for lo in range(1, MAXCH + 1, BLOCK):
        hi = lo + BLOCK - 1
        d.blackout()
        d.fill(255, lo, hi)
        time.sleep(SETTLE)
        img = snap()
        m = measure(img, base)
        m["block"] = [lo, hi]
        results.append(m)
        if m["pixels"] >= 30:
            Image.fromarray(img.astype(np.uint8)).save(f"{OUT}/ch{lo:03d}-{hi:03d}.jpg")
        print(m, flush=True)
finally:
    d.close()
    json.dump(results, open(f"{OUT}/results.json", "w"), indent=1)
