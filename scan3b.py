import json, os, time
import numpy as np
from PIL import Image
from camsweep_lib import measure, snap
from dmx import DMX
OUT = "scan3_out"
d = DMX("/dev/cu.usbserial-10").start(); res = {}
def test(name, chans):
    d.blackout()
    for c, v in chans.items(): d.set(c, v)
    time.sleep(1.2); img = snap(); m = measure(img, base); res[name] = m
    if m["pixels"] >= 30: Image.fromarray(img.astype(np.uint8)).save(f"{OUT}/{name}.jpg")
    print(name, m, flush=True)
try:
    time.sleep(1.2); base = (snap() + snap()) / 2
    for c in range(33, 41): test(f"solo_{c}", {c: 255})
    for c in range(34, 41): test(f"33+{c}", {33: 255, c: 255})
    test("white_rgbw", {33: 255, 34: 255, 35: 255, 36: 255, 37: 255})
    for v in (10, 100, 200): test(f"white+38@{v}", {33: 255, 34: 255, 35: 255, 36: 255, 38: v})
    for v in (10, 100, 200): test(f"white+39@{v}", {33: 255, 34: 255, 35: 255, 36: 255, 39: v})
finally:
    d.close(); json.dump(res, open(f"{OUT}/results_b.json", "w"), indent=1)
