import json, os, time
import numpy as np
from PIL import Image
from camsweep_lib import measure, snap
from dmx import DMX
OUT = "scan3_out"; os.makedirs(OUT, exist_ok=True)
LO, HI = 33, 48
d = DMX("/dev/cu.usbserial-10").start(); res = {}
def test(name, chans):
    d.blackout()
    for c, v in chans.items(): d.set(c, v)
    time.sleep(1.2); img = snap(); m = measure(img, base); res[name] = m
    if m["pixels"] >= 30: Image.fromarray(img.astype(np.uint8)).save(f"{OUT}/{name}.jpg")
    print(name, m, flush=True)
try:
    time.sleep(1.2); base = (snap() + snap()) / 2
    Image.fromarray(base.astype(np.uint8)).save(f"{OUT}/base.jpg")
    test("block_full", {c: 255 for c in range(LO, HI + 1)})
    for ch in range(LO, HI + 1):
        test(f"loo_{ch}", {c: 255 for c in range(LO, HI + 1) if c != ch})
    for k in (3, 4, 5, 6, 7, 8):
        test(f"first{k}", {c: 255 for c in range(LO, LO + k)})
    for k in (4, 7, 8):
        test(f"half_first{k}", {c: 128 for c in range(LO, LO + k)})
finally:
    d.close(); json.dump(res, open(f"{OUT}/results.json", "w"), indent=1)
