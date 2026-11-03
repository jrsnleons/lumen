"""Per-channel tests: solo (one channel at 255) and leave-one-out (block at 255 minus one channel)."""
import json
import os
import time

import numpy as np
from PIL import Image

from camsweep_lib import measure, snap
from dmx import DMX

OUT = "refine_out"
SETTLE = 1.2
BLOCKS = [(1, 16), (17, 32)]
os.makedirs(OUT, exist_ok=True)

d = DMX("/dev/cu.usbserial-10").start()
res = {"solo": {}, "loo": {}, "high": []}
try:
    time.sleep(SETTLE)
    base = (snap() + snap()) / 2
    for lo, hi in BLOCKS:
        for ch in range(lo, hi + 1):
            d.blackout()
            d.set(ch, 255)
            time.sleep(SETTLE)
            img = snap()
            m = measure(img, base)
            res["solo"][ch] = m
            if m["pixels"] >= 30:
                Image.fromarray(img.astype(np.uint8)).save(f"{OUT}/solo{ch:03d}.jpg")
            print("solo", ch, m, flush=True)
        for ch in range(lo, hi + 1):
            d.blackout()
            d.fill(255, lo, hi)
            d.set(ch, 0)
            time.sleep(SETTLE)
            m = measure(snap(), base)
            res["loo"][ch] = m
            print("loo ", ch, m, flush=True)
    for lo in range(193, 513, 16):
        d.blackout()
        d.fill(255, lo, lo + 15)
        time.sleep(SETTLE)
        m = measure(snap(), base)
        m["block"] = [lo, lo + 15]
        res["high"].append(m)
        print("high", m, flush=True)
finally:
    d.close()
    json.dump(res, open(f"{OUT}/results.json", "w"), indent=1)
