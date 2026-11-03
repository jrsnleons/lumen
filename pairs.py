import json, os, time
import numpy as np
from PIL import Image
from camsweep_lib import measure, snap
from dmx import DMX
OUT = "pairs_out"; os.makedirs(OUT, exist_ok=True)
d = DMX("/dev/cu.usbserial-10").start(); res = {}
try:
    time.sleep(1.2); base = (snap() + snap()) / 2
    for b in (1, 17):
        for n in range(b + 1, b + 16):
            d.blackout(); d.set(b, 255); d.set(n, 255); time.sleep(1.2)
            img = snap(); m = measure(img, base); res[f"{b}+{n}"] = m
            if m["pixels"] >= 30: Image.fromarray(img.astype(np.uint8)).resize((320, 180)).save(f"{OUT}/{b:02d}_{n:02d}.jpg")
            print(b, n, m, flush=True)
finally:
    d.close(); json.dump(res, open(f"{OUT}/results.json", "w"), indent=1)
