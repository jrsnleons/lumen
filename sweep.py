import sys
import time

from dmx import DMX

port = "/dev/cu.usbserial-10"
d = DMX(port).start()
log = lambda m: print(f"{time.strftime('%H:%M:%S')} {m}", flush=True)
try:
    log("blackout 2s")
    time.sleep(2)
    log("STAGE 1: ALL 512 channels = 255 for 3s")
    d.fill(255)
    time.sleep(3)
    d.blackout()
    time.sleep(1.5)
    log("STAGE 2: blocks of 8 channels at 255, 1.2s each")
    for lo in range(1, 193, 8):
        d.blackout()
        d.fill(255, lo, lo + 7)
        log(f"channels {lo}-{lo + 7}")
        time.sleep(1.2)
    d.blackout()
    log("done")
finally:
    d.close()
