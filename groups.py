import os, time
import numpy as np
from PIL import Image
from camsweep_lib import snap
from dmx import DMX
OUT = "groups_out"; os.makedirs(OUT, exist_ok=True)
d = DMX("/dev/cu.usbserial-10").start()
looks = {"dark": {}, "s1_white": {1: 255, 2: 255, 3: 255, 4: 255}, "s2_white": {17: 255, 18: 255, 19: 255, 20: 255},
         "both_white": {1: 255, 2: 255, 3: 255, 4: 255, 17: 255, 18: 255, 19: 255, 20: 255}}
try:
    for name, chans in looks.items():
        d.blackout()
        for c, v in chans.items(): d.set(c, v)
        time.sleep(1.5)
        Image.fromarray(snap().astype(np.uint8)).save(f"{OUT}/{name}.jpg"); print(name, flush=True)
finally:
    d.close()
