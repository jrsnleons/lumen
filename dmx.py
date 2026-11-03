"""Minimal Open-DMX driver for FTDI USB-serial dongles (250000 baud, 8N2, host-generated break)."""
import threading
import time

import serial


class DMX:
    def __init__(self, port, fps=40):
        self.port = port
        self.interval = 1 / fps
        self.data = bytearray(513)  # [0] is the start code
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.ser = serial.Serial(port, baudrate=250000, bytesize=8, parity="N", stopbits=2)
        self._t = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self._t.start()
        return self

    def _loop(self):
        while not self._stop.is_set():
            t0 = time.perf_counter()
            self.ser.break_condition = True
            time.sleep(0.0002)
            self.ser.break_condition = False
            time.sleep(0.00005)
            with self._lock:
                frame = bytes(self.data)
            self.ser.write(frame)
            self.ser.flush()
            time.sleep(max(0, self.interval - (time.perf_counter() - t0)))

    def set(self, ch, value):
        with self._lock:
            self.data[ch] = value

    def fill(self, value, lo=1, hi=512):
        with self._lock:
            for c in range(lo, hi + 1):
                self.data[c] = value

    def blackout(self):
        self.fill(0)

    def close(self):
        self.blackout()
        time.sleep(0.2)
        self._stop.set()
        self._t.join()
        self.ser.close()
