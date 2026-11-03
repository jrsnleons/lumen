"""Receive a picture from an NDI source (or the built-in test pattern) and turn it into zone colours.

All of this runs on its own thread, about 12 times a second at a small picture size, so it can never
hold up the DMX output. It talks to the rest of Lumen through one callback: deliver(zones, now).

NDI itself comes from the `cyndilib` package, which ships the NDI runtime inside its wheel, so
`pip install cyndilib` is enough. If it is missing, runtime_status() says exactly what to install.
"""
import logging
import threading
import time

import follow

log = logging.getLogger("lumen")

TEST_SOURCE = "Test pattern (built in)"
INSTALL_HINT = ".venv/bin/pip install cyndilib numpy"
NO_PICTURE_AFTER = 3.0
RECONNECT_EVERY = 4.0
DISCOVER_FOR = 40.0

try:
    import cyndilib
    from cyndilib.finder import Finder
    from cyndilib.receiver import Receiver
    from cyndilib.video_frame import VideoRecvFrame
    from cyndilib.wrapper.ndi_recv import RecvBandwidth, RecvColorFormat
    from cyndilib.wrapper.ndi_structs import FrameType
    _NDI_ERROR = None
except Exception as exc:  # ImportError, or a wheel that cannot load its runtime
    cyndilib = None
    _NDI_ERROR = str(exc)


def runtime_status():
    """What is installed, in words a person can act on."""
    has_np = follow.np is not None
    has_ndi = cyndilib is not None
    version = None
    if has_ndi:
        try:
            version = str(cyndilib.get_ndi_version())
        except Exception:
            version = None
    steps = []
    if not has_np or not has_ndi:
        steps.append(f"In Terminal, from the folder that holds the lumen folder, run:  {INSTALL_HINT}")
        steps.append("Then quit Lumen and start it again. That one package includes the NDI runtime, so nothing else is needed.")
        steps.append("If that fails on this Mac, install NDI Tools from https://ndi.video/tools/ (free) and start Lumen again.")
    return {
        "available": has_np and has_ndi,
        "numpy": has_np,
        "ndi": has_ndi,
        "version": version,
        "error": None if has_ndi else _NDI_ERROR,
        "steps": steps,
        "message": "Ready to receive NDI." if has_np and has_ndi else "NDI receiving is not installed yet.",
    }


class Follower:
    def __init__(self, deliver):
        self.deliver = deliver
        self.cfg = follow.clean_cfg({})
        self.enabled = False
        self.source = ""
        self.state = "off"       # off | searching | connecting | live | lost | unavailable | error
        self.message = ""
        self.sources = []
        self.fps = 0.0
        self.size = None
        self.thumb = None
        self._thread = None
        self._stop = threading.Event()
        self._discover_until = 0.0
        self._rescan = True
        self._thumb_t = 0.0
        self.runtime = runtime_status()

    # ----- control (web server thread) ----------------------------------------------------------

    def configure(self, cfg):
        self.cfg = cfg
        self.enabled = bool(cfg["enabled"])
        self.source = cfg["source"]
        if self.enabled or self.state in ("live", "lost", "searching", "connecting"):
            self._ensure()
        if not self.enabled:
            self.state, self.message, self.thumb = "off", "", self.thumb

    def refresh(self):
        self._discover_until = time.monotonic() + DISCOVER_FOR
        self._rescan = True
        self._ensure()

    def _ensure(self):
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="follow-screen", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def status(self):
        names = [TEST_SOURCE] + [s for s in self.sources if s != TEST_SOURCE]
        return {"state": self.state, "message": self.message, "sources": names, "fps": round(self.fps, 1),
                "size": self.size, "runtime": self.runtime, "has_picture": self.thumb is not None and self.state in ("live", "lost")}

    # ----- thread -------------------------------------------------------------------------------

    def _set(self, state, message=""):
        self.state, self.message = state, message

    def _run(self):
        finder = receiver = vf = buf = None
        connected_to = None
        last_frame = last_proc = last_scan = last_try = last_reconnect = 0.0
        frames = 0
        fps_t = time.monotonic()
        ndi_ok = self.runtime["available"]
        try:
            while not self._stop.is_set():
                now = time.monotonic()
                want = self.source if self.enabled else ""
                discovering = now < self._discover_until or bool(want and want != TEST_SOURCE)

                if ndi_ok and discovering and finder is None:
                    try:
                        finder = Finder()
                        finder.open()
                        self._rescan = True
                    except Exception as exc:
                        log.error("NDI finder failed: %s", exc)
                        finder = None
                        ndi_ok = False
                        self.runtime = dict(self.runtime, available=False, error=str(exc), message="NDI could not start.")
                if finder is not None and not discovering:
                    try:
                        finder.close()
                    except Exception:
                        pass
                    finder = None
                if finder is not None and (self._rescan or now - last_scan > 2.0):
                    self._rescan = False
                    last_scan = now
                    try:
                        self.sources = sorted(finder.get_source_names())
                    except Exception:
                        pass

                if not want:
                    if receiver is not None:
                        self._close(receiver)
                        receiver = vf = None
                        connected_to = None
                    self._set("off")
                    self.fps = 0.0
                    if not discovering:
                        break
                    time.sleep(0.2)
                    continue

                if want == TEST_SOURCE:
                    if receiver is not None:
                        self._close(receiver)
                        receiver = vf = None
                        connected_to = None
                    frame = follow.demo_frame(now)
                    last_frame = now
                    self._process(frame, now)
                    self._set("live", "Showing the built-in test pattern.")
                    self._count_fps(now)
                    time.sleep(1.0 / follow.SAMPLE_FPS)
                    continue

                if not ndi_ok:
                    self._set("unavailable", self.runtime["message"])
                    time.sleep(0.5)
                    continue

                if connected_to != want:
                    if receiver is not None:
                        self._close(receiver)
                        receiver = vf = None
                    connected_to = None
                    src = None
                    if finder is not None and want in self.sources and now - last_try >= 0.5:
                        last_try = now
                        try:
                            src = finder.get_source(want)
                        except Exception:
                            src = None
                    if src is None:
                        self._set("searching", f"Looking for “{want}” on the network. It will connect by itself when it appears.")
                        time.sleep(0.3)
                        continue
                    try:
                        receiver = Receiver(color_format=RecvColorFormat.RGBX_RGBA, bandwidth=RecvBandwidth.lowest)
                        vf = VideoRecvFrame()
                        receiver.set_video_frame(vf)
                        receiver.set_source(src)
                    except Exception as exc:
                        log.error("NDI connect failed: %s", exc)
                        self._set("error", "Could not open that source. Lumen will try again.")
                        receiver = vf = None
                        time.sleep(1.0)
                        continue
                    connected_to = want
                    last_frame = last_reconnect = now
                    buf = None
                    self._set("connecting", f"Connecting to “{want}”.")

                ft = receiver.receive(FrameType.video, 100)
                now = time.monotonic()
                if ft & FrameType.video:
                    size = vf.get_buffer_size()
                    if buf is None or buf.size != size:
                        buf = follow.np.empty(size, dtype=follow.np.uint8)
                    vf.fill_p_data(buf)
                    last_frame = now
                    frames += 1
                    if now - last_proc >= 1.0 / follow.SAMPLE_FPS:
                        h, w = vf.yres, vf.xres
                        if h * w * 4 == size:
                            small = follow.shrink(buf.reshape(h, w, 4)[:, :, :3])
                            self.size = [w, h]
                            self._process(small, now)
                            last_proc = now
                            self._set("live", f"Receiving “{want}”.")
                    if now - fps_t >= 1.0:
                        self.fps = frames / (now - fps_t)
                        frames = 0
                        fps_t = now
                elif now - last_frame > NO_PICTURE_AFTER:
                    self._set("lost", f"No picture from “{want}”. Lumen keeps the last colours for a moment, then goes back to the look.")
                    self.fps = 0.0
                    if now - last_reconnect >= RECONNECT_EVERY:
                        last_reconnect = now
                        connected_to = None  # build a fresh receiver
        except Exception as exc:  # never let this thread die quietly
            log.error("follow screen thread stopped: %s", exc, exc_info=True)
            self._set("error", "Follow screen stopped because of an error. Turn it off and on again.")
        finally:
            if receiver is not None:
                self._close(receiver)
            if finder is not None:
                try:
                    finder.close()
                except Exception:
                    pass

    @staticmethod
    def _close(receiver):
        try:
            receiver.disconnect()
        except Exception:
            pass

    def _count_fps(self, now):
        self.fps = float(follow.SAMPLE_FPS)

    def _process(self, small, now):
        zones = follow.extract_zones(small, self.cfg)
        if now - self._thumb_t >= 0.25 or self.thumb is None:
            self._thumb_t = now
            self.thumb = follow.png_bytes(small)
        self.deliver(zones, now)
