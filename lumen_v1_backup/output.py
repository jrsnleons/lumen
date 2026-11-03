"""DMX output thread: renders the engine ~40 times a second and sends the frame to the adapter.

The Open DMX adapter is a plain FTDI serial chip (250000 baud, 8N2). The host makes the break by
holding the line low, as in the proven dmx.py driver.
"""
import glob
import os
import threading
import time

try:
    import serial
except ImportError:  # the simulator works without pyserial
    serial = None

RETRY_SECONDS = 2.0

MESSAGES = {
    "ok": "Connected to the lights.",
    "sim": "Practice mode: nothing is sent to the lights.",
    "no_adapter": "No USB light adapter found. Plug it in and Lumen will connect on its own.",
    "wedged": "Unplug the USB light adapter for 10 seconds and plug it back in. Lumen will keep trying every 2 seconds.",
    "busy": "Another program is using the USB light adapter. Close it and Lumen will connect on its own.",
    "lost": "The USB light adapter was unplugged. Plug it back in and Lumen will reconnect.",
    "error": "Could not talk to the USB light adapter. Lumen will keep trying every 2 seconds.",
    "no_serial": "The serial library is missing. Run: .venv/bin/pip install pyserial",
}


def find_port(preferred=None):
    ports = sorted(glob.glob("/dev/cu.usbserial-*"))
    if preferred and preferred in ports:
        return preferred
    return ports[0] if ports else None


def classify_error(exc):
    """Map an exception from opening or writing the adapter to one of the MESSAGES keys."""
    text = str(exc)
    no = getattr(exc, "errno", None)
    if isinstance(exc, FileNotFoundError) or no == 2 or "No such file" in text:
        return "no_adapter"
    if no == 16 or "Resource busy" in text or "busy" in text.lower():
        return "busy"
    # The macOS FTDI driver can wedge: even a plain configure fails with termios error 22.
    if "Could not configure port" in text or "Invalid argument" in text or "(22," in text or no == 22:
        return "wedged"
    return "error"


class OpenDMX:
    def __init__(self):
        self.ser = None
        self.port = None

    def open(self, port):
        if serial is None:
            raise RuntimeError("no pyserial")
        self.ser = serial.Serial(port, baudrate=250000, bytesize=8, parity="N", stopbits=2)
        self.port = port

    @property
    def is_open(self):
        return self.ser is not None

    def send(self, frame):
        ser = self.ser
        ser.break_condition = True
        time.sleep(0.0002)
        ser.break_condition = False
        time.sleep(0.00005)
        ser.write(frame)
        ser.flush()

    def close(self):
        ser, self.ser = self.ser, None
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass


class Output:
    """Owns the output thread. `lock` guards the engine, shared with the web server."""

    def __init__(self, engine, lock, mode="hardware", fps=40, preferred_port=None):
        self.engine = engine
        self.lock = lock
        self.mode = mode if mode in ("hardware", "sim") else "hardware"
        self.interval = 1.0 / fps
        self.preferred_port = preferred_port
        self.drv = OpenDMX()
        self.state = "sim" if self.mode == "sim" else "no_adapter"
        self.detail = ""
        self.port = None
        self.last_frame = bytes(513)
        self.frames = 0
        self._fps_t = time.monotonic()
        self._fps = 0.0
        self._next_try = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="dmx-output", daemon=True)

    # ----- control (called from the web server thread) ------------------------------------------

    def start(self):
        self._thread.start()
        return self

    def set_mode(self, mode):
        if mode not in ("hardware", "sim"):
            raise ValueError("Mode must be hardware or sim.")
        if mode == self.mode:
            return
        self._send_black()
        self.mode = mode
        self.drv.close()
        self.state = "sim" if mode == "sim" else "no_adapter"
        self._next_try = 0.0

    def reconnect(self):
        if self.mode == "hardware":
            self.drv.close()
            self.state = "no_adapter"
            self._next_try = 0.0

    @property
    def connected(self):
        return self.mode == "sim" or self.state == "ok"

    def status(self):
        return {
            "mode": self.mode,
            "state": self.state,
            "connected": self.connected,
            "message": MESSAGES.get(self.state, ""),
            "port": self.port if self.mode == "hardware" else None,
            "fps": round(self._fps, 1),
        }

    def stop(self):
        """Send a few dark frames, then stop the thread and close the adapter."""
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2)
        self._send_black()
        self.drv.close()

    # ----- thread -------------------------------------------------------------------------------

    def _send_black(self):
        if self.mode == "hardware" and self.drv.is_open:
            try:
                for _ in range(4):
                    self.drv.send(bytes(513))
                    time.sleep(0.02)
            except Exception:
                pass

    def _try_open(self, now):
        if now < self._next_try:
            return
        self._next_try = now + RETRY_SECONDS
        port = find_port(self.preferred_port)
        if port is None:
            self.state, self.port = "no_adapter", None
            return
        try:
            self.drv.open(port)
            self.state, self.port = "ok", port
        except Exception as exc:
            self.drv.close()
            self.state = "no_serial" if serial is None else classify_error(exc)
            self.port = port

    def _run(self):
        while not self._stop.is_set():
            t0 = time.perf_counter()
            with self.lock:
                frame = bytes(self.engine.render(time.monotonic()))
            self.last_frame = frame
            if self.mode == "hardware":
                if not self.drv.is_open:
                    self._try_open(time.monotonic())
                if self.drv.is_open:
                    try:
                        self.drv.send(frame)
                    except Exception:
                        self.drv.close()
                        self.state = "lost"
                        self._next_try = time.monotonic() + RETRY_SECONDS
            self.frames += 1
            now = time.monotonic()
            if now - self._fps_t >= 1.0:
                self._fps = self.frames / (now - self._fps_t)
                self.frames = 0
                self._fps_t = now
            time.sleep(max(0.0, self.interval - (time.perf_counter() - t0)))
