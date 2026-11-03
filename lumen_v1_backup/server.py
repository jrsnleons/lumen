#!/usr/bin/env python3
"""Lumen: simple stage lighting control. One process: DMX output thread, engine, web server.

    caffeinate -is .venv/bin/python lumen/server.py [--sim] [--lan] [--port 8080]
"""
import argparse
import asyncio
import base64
import json
import logging
import os
import secrets
import socket
import sys
import threading
import time
import traceback

import aiohttp
from aiohttp import web

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import defaults  # noqa: E402
import follow  # noqa: E402
import ndi  # noqa: E402
from engine import Engine  # noqa: E402
from output import Output  # noqa: E402
from show import Show, clean_group  # noqa: E402

log = logging.getLogger("lumen")
# Commands whose effect shows up in the fast "live" feed, so no full state resend is needed.
LIVE_ONLY = {"master", "group", "group.config", "blackout", "setup.flash", "release", "tempo.tap", "tempo.set", "look.recall",
             "effect.start", "effect.set", "effect.stop", "seq.select", "seq.go", "seq.back", "seq.jump", "seq.reset",
             "fade.set", "fader.set", "fader.release", "fader.release_all", "follow.set", "follow.refresh"}


class UserError(Exception):
    """A problem the person can fix; the message is shown as-is."""


class App:
    def __init__(self, data_dir, mode_override=None, lan_override=None, port=8080):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.show = Show.load(os.path.join(data_dir, "show.json"))
        self.lock = threading.Lock()
        self.engine = Engine(self.show)
        s = self.show.data["settings"]
        if mode_override:
            s["output"] = mode_override
        if lan_override is not None:
            s["lan"] = lan_override
        self.port = port
        self.output = Output(self.engine, self.lock, mode=s.get("output", "hardware"))
        self.rev = 1
        self.clients = {}  # ws -> {"dmx": bool}
        self.follower = ndi.Follower(self._deliver_follow)
        self.follower.configure(self.show.data["settings"]["follow"])
        self._restore_last()

    # ----- startup ------------------------------------------------------------------------------

    def _restore_last(self):
        last = self.show.data["last"]
        now = time.monotonic()
        try:
            if last.get("look_id"):
                self.engine.recall_look(last["look_id"], 0.0, now)
            fx = last.get("effect")
            if fx and fx != "strobe" and fx in defaults.EFFECT_TYPES:
                self.engine.start_effect(fx, {}, now, fade=0.0)
        except KeyError:
            pass

    def _deliver_follow(self, zones, now):
        with self.lock:
            self.engine.feed_follow(zones, now)

    # ----- documents sent to the browser --------------------------------------------------------

    def state_doc(self):
        d = self.show.data
        groups = []
        for g in d["groups"]:
            groups.append(dict(g, has_white=g["map"].get("white") is not None))
        return {
            "rev": self.rev,
            "groups": groups,
            "looks": d["looks"],
            "sequences": d["sequences"],
            "presets": d["effects"],
            "effect_types": defaults.EFFECT_TYPES,
            "swatches": defaults.SWATCHES,
            "settings": d["settings"],
            "units": self.engine.unit_docs(),
            "shortcut_actions": [{"id": a, "label": lab, "default": k} for a, lab, k in defaults.SHORTCUT_ACTIONS],
            "fade_curves": defaults.FADE_CURVES,
            "transition_chips": defaults.TRANSITION_CHIPS,
            "max_transition": defaults.MAX_TRANSITION,
            "plans": defaults.PLAN_NAMES,
            "follow_runtime": self.follower.runtime,
            "follow_zones": follow.ZONE_LABELS,
            "follow_assign": follow.ASSIGN_CHOICES,
            "network": {"url": f"http://{self.lan_ip()}:{self.port}" if d["settings"]["lan"] else None},
        }

    @staticmethod
    def lan_ip():
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("10.255.255.255", 1))
                return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"

    def live_doc(self):
        with self.lock:
            doc = self.engine.live(time.monotonic())
        doc["t"] = "live"
        doc["output"] = self.output.status()
        doc["follow"].update(self.follower.status())
        doc["follow"].pop("runtime", None)
        return doc

    def status_doc(self):
        with self.lock:
            st = self.engine.status(time.monotonic())
            seq = self.engine.sequence()
            idx = self.engine.seq_index
        out = self.output.status()
        step = seq["steps"][idx]["name"] if seq and 0 <= idx < len(seq["steps"]) else None
        return {
            "ts": time.time(),
            "online": out["connected"],
            "mode": out["mode"],
            "adapter": out["state"],
            "look": st["look"],
            "effect": st["effect"],
            "master": st["master"],
            "blackout": st["blackout"],
            "edited": st["edited"],
            "follow": st["follow"],
            "step": step,
        }

    def changed(self):
        self.rev += 1
        self.show.touch()

    # ----- commands -----------------------------------------------------------------------------

    def run_command(self, cmd, a):
        fn = getattr(self, "cmd_" + cmd.replace(".", "_"), None)
        if fn is None:
            raise UserError("Unknown command.")
        with self.lock:
            return fn(a) or {}

    def cmd_master(self, a):
        self.engine.set_master(a["value"])

    def cmd_blackout(self, a):
        on = a.get("on")
        self.engine.set_blackout((not self.engine.blackout) if on is None else bool(on), time.monotonic())

    def cmd_group(self, a):
        self.engine.set_group(a["id"], on=a.get("on"), level=a.get("level"), color=a.get("color"), white=a.get("white"), now=time.monotonic())

    def cmd_group_config(self, a):
        kw = {}
        if "fade" in a:
            kw["fade"] = None if a["fade"] in (None, "") else float(a["fade"])
        if "hold" in a:
            kw["hold"] = bool(a["hold"])
        self.engine.configure_group(a["id"], **kw)

    def cmd_release(self, a):
        self.engine.release(a.get("id"), time.monotonic())

    def cmd_look_recall(self, a):
        fade = a.get("fade")
        self.engine.recall_look(a["id"], None if fade is None else float(fade), time.monotonic())
        self.show.data["last"]["look_id"] = a["id"]
        self.show.touch()

    # fades and faders
    def cmd_fade_set(self, a):
        try:
            self.engine.set_fades(**{k: a[k] for k in ("transition", "manual_fade", "blackout_out", "blackout_in", "curve") if k in a})
        except ValueError as e:
            raise UserError(str(e))

    def cmd_fader_set(self, a):
        try:
            self.engine.fader_set(a["ch"], a["value"], bool(a.get("unlock")))
        except ValueError as e:
            raise UserError(str(e))

    def cmd_fader_release(self, a):
        self.engine.fader_release(a["ch"])

    def cmd_fader_release_all(self, a):
        self.engine.fader_release()

    # follow screen
    def cmd_follow_set(self, a):
        s = self.show.data["settings"]
        merged = dict(s["follow"])
        merged.update({k: v for k, v in a.items() if k in follow.DEFAULTS})
        if isinstance(a.get("assign"), dict):
            merged["assign"] = dict(s["follow"]["assign"], **a["assign"])
        try:
            s["follow"] = follow.clean_cfg(merged, set(self.engine.by_id))
        except (ValueError, TypeError) as e:
            raise UserError(str(e))
        if s["follow"]["enabled"] and not s["follow"]["source"]:
            s["follow"]["enabled"] = False
            raise UserError("Choose a source first. Open Setup, Follow screen, and pick one from the list.")
        if s["follow"]["enabled"] and not self.follower.runtime["available"] and s["follow"]["source"] != ndi.TEST_SOURCE:
            s["follow"]["enabled"] = False
            self.follower.configure(s["follow"])
            self.show.touch()
            raise UserError(self.follower.runtime["message"] + " Open Setup, Follow screen, for what to install.")
        self.follower.configure(s["follow"])
        self.show.touch()

    def cmd_follow_refresh(self, a):
        self.follower.refresh()

    def _new_id(self, prefix):
        return prefix + secrets.token_hex(3)

    @staticmethod
    def _name(a, what="name"):
        name = str(a.get(what, "")).strip()
        if not name:
            raise UserError("Give it a name first.")
        return name[:60]

    def cmd_look_save(self, a):
        name = self._name(a)
        look = {"id": self._new_id("u"), "name": name, "fade": None, "groups": self.engine.capture_look(time.monotonic())}
        self.show.data["looks"].append(look)
        self.changed()
        return {"new_id": look["id"]}

    def _look(self, look_id):
        look = self.engine.find_look(look_id)
        if look is None:
            raise UserError("That look no longer exists.")
        return look

    def cmd_look_update(self, a):
        look = self._look(a["id"])
        if a.get("name") is not None:
            look["name"] = self._name(a)
        if "fade" in a:
            look["fade"] = None if a["fade"] in (None, "") else max(0.0, min(60.0, float(a["fade"])))
        if a.get("from_current"):
            look["groups"] = self.engine.capture_look(time.monotonic())
        self.changed()

    def cmd_look_delete(self, a):
        look = self._look(a["id"])
        self.show.data["looks"].remove(look)
        if self.engine.look_id == look["id"]:
            self.engine.look_id = None
        self.changed()

    def cmd_look_restore_builtins(self, a):
        have = {l["id"] for l in self.show.data["looks"]}
        added = 0
        for l in defaults.BUILTIN_LOOKS:
            if l["key"] not in have:
                self.show.data["looks"].append({"id": l["key"], "key": l["key"], "name": l["name"], "fade": None, "groups": json.loads(json.dumps(l["groups"]))})
                added += 1
        self.changed()
        return {"added": added}

    def cmd_effect_start(self, a):
        kind = a["type"]
        if kind == "strobe" and not a.get("confirm_strobe"):
            raise UserError("Strobe needs a confirmation first.")
        self.engine.start_effect(kind, a.get("params"), time.monotonic())
        if kind != "strobe":
            self.show.data["last"]["effect"] = kind
        self.changed()

    def cmd_effect_set(self, a):
        self.engine.set_effect_params(a["type"], a.get("params"))
        self.changed()

    def cmd_effect_stop(self, a):
        self.engine.stop_effect(time.monotonic())
        self.show.data["last"]["effect"] = None
        self.show.touch()

    def cmd_tempo_tap(self, a):
        self.engine.tap(time.monotonic())

    def cmd_tempo_set(self, a):
        self.engine.set_bpm(a["bpm"])

    # run sheets
    def cmd_seq_select(self, a):
        if not any(s["id"] == a["id"] for s in self.show.data["sequences"]):
            raise UserError("That run sheet no longer exists.")
        self.engine.select_sequence(a["id"])

    def cmd_seq_go(self, a):
        try:
            self.engine.go(time.monotonic())
        except ValueError as e:
            raise UserError(str(e))
        except KeyError as e:
            raise UserError(e.args[0] if e.args else "That look no longer exists.")

    def cmd_seq_back(self, a):
        try:
            self.engine.back(time.monotonic())
        except ValueError as e:
            raise UserError(str(e))

    def cmd_seq_jump(self, a):
        try:
            self.engine.jump(int(a["index"]), time.monotonic())
        except ValueError as e:
            raise UserError(str(e))

    def cmd_seq_reset(self, a):
        self.engine.reset_sequence()

    def _clean_steps(self, steps):
        out = []
        for st in steps[:200]:
            fx = st.get("effect")
            out.append({
                "id": str(st.get("id") or self._new_id("s"))[:20],
                "name": str(st.get("name", "")).strip()[:60] or "Step",
                "look_id": st.get("look_id"),
                "fade": None if st.get("fade") in (None, "") else max(0.0, min(60.0, float(st["fade"]))),
                "follow": bool(st.get("follow")),
                "hold": max(0.0, min(3600.0, float(st.get("hold", 0.0)))),
                "effect": fx if fx in defaults.EFFECT_TYPES and fx != "strobe" else None,
            })
        return out

    def cmd_seq_save(self, a):
        seq = a["sequence"]
        name = self._name(seq)
        cleaned = {"id": seq.get("id") or self._new_id("q"), "name": name, "steps": self._clean_steps(seq.get("steps") or [])}
        lst = self.show.data["sequences"]
        for i, s in enumerate(lst):
            if s["id"] == cleaned["id"]:
                lst[i] = cleaned
                break
        else:
            lst.append(cleaned)
        e = self.engine
        if e.seq_id == cleaned["id"]:
            if e.seq_index >= len(cleaned["steps"]):
                e.reset_sequence()
            elif e.seq_due is not None and not (0 <= e.seq_index < len(cleaned["steps"]) and cleaned["steps"][e.seq_index]["follow"]):
                e.seq_due = None
        if e.seq_id is None:
            e.select_sequence(cleaned["id"])
        self.changed()
        return {"new_id": cleaned["id"]}

    def cmd_seq_delete(self, a):
        lst = self.show.data["sequences"]
        if len(lst) <= 1:
            raise UserError("Keep at least one run sheet.")
        self.show.data["sequences"] = [s for s in lst if s["id"] != a["id"]]
        if self.engine.seq_id == a["id"]:
            self.engine.select_sequence(self.show.data["sequences"][0]["id"])
        self.changed()

    # setup
    def cmd_setup_group(self, a):
        cfg = next((g for g in self.show.data["groups"] if g["id"] == a["id"]), None)
        if cfg is None:
            raise UserError("No such group.")
        new = {"address": a.get("address", cfg["address"]), "map": a.get("map", cfg["map"]),
               "fixtures": a["fixtures"] if "fixtures" in a else cfg.get("fixtures", [])}
        others = [g for g in self.show.data["groups"] if g is not cfg]
        try:
            clean = clean_group(new, others)
        except (ValueError, TypeError) as e:
            raise UserError(str(e))
        cfg.update(clean)
        if a.get("name"):
            cfg["name"] = str(a["name"]).strip()[:40]
        self.engine.rebuild_groups()
        self.changed()

    def cmd_setup_plan(self, a):
        """Put the groups on one of the planned addressing layouts (nothing is applied until this is called)."""
        plan = a.get("plan")
        try:
            fixtures = defaults.plan_fixtures(plan)
        except ValueError as e:
            raise UserError(str(e))
        fresh = {g["id"]: g for g in defaults.default_groups()}
        groups = []
        for g in self.show.data["groups"]:
            base = fresh.get(g["id"])
            if base is None:
                groups.append(g)
                continue
            fx = fixtures.get(g["id"], [])
            groups.append(dict(g, map=base["map"], address=fx[0]["address"] if fx else base["address"], fixtures=fx))
        for g in groups:
            try:
                clean_group(g, [o for o in groups if o is not g])
            except ValueError as e:
                raise UserError(str(e))
        self.show.data["groups"] = groups
        self.engine.rebuild_groups()
        self.changed()

    def cmd_setup_reset_groups(self, a):
        self.show.data["groups"] = defaults.default_groups()
        self.engine.rebuild_groups()
        self.changed()

    def cmd_setup_shortcuts(self, a):
        try:
            keys = defaults.default_shortcuts() if a.get("reset") else defaults.clean_shortcuts(a.get("map"))
        except ValueError as e:
            raise UserError(str(e))
        self.show.data["settings"]["shortcuts"] = keys
        self.changed()

    def cmd_setup_flash(self, a):
        self.engine.flash(a["id"], time.monotonic())

    def cmd_setup_output(self, a):
        try:
            self.output.set_mode(a["mode"])
        except ValueError as e:
            raise UserError(str(e))
        self.show.data["settings"]["output"] = a["mode"]
        self.changed()

    def cmd_setup_reconnect(self, a):
        self.output.reconnect()

    def cmd_setup_settings(self, a):
        s = self.show.data["settings"]
        if "lan" in a:
            s["lan"] = bool(a["lan"])
        self.changed()


# ----- web layer --------------------------------------------------------------------------------

@web.middleware
async def guard(request, handler):
    app = request.app["lumen"]
    host_header = request.headers.get("Host", "")
    host = host_header.rsplit(":", 1)[0] if not host_header.startswith("[") else host_header.split("]")[0] + "]"
    if not request.app["lan"] and host not in ("127.0.0.1", "localhost", "[::1]"):
        return web.json_response({"error": "Lumen only answers on this computer."}, status=403)
    origin = request.headers.get("Origin")
    if origin and (request.method != "GET" or request.path == "/ws"):
        netloc = origin.split("://", 1)[-1]
        if netloc != host_header:
            return web.json_response({"error": "Blocked: request came from another site."}, status=403)
    resp = await handler(request)
    resp.headers["Cache-Control"] = "no-store"
    return resp


async def index(request):
    return web.FileResponse(os.path.join(HERE, "web", "index.html"))


async def api_status(request):
    return web.json_response(request.app["lumen"].status_doc())


async def api_state(request):
    app = request.app["lumen"]
    return web.json_response(dict(app.state_doc(), live=app.live_doc()))


async def api_cmd(request):
    app = request.app["lumen"]
    body = await request.json()
    result = await handle_cmd(app, body.get("cmd", ""), body.get("args") or {})
    return web.json_response(result, status=200 if result.get("ok") else 400)


async def handle_cmd(app, cmd, args):
    try:
        res = app.run_command(cmd, args)
        if cmd not in LIVE_ONLY:
            await broadcast_state(app)
        return dict(res, ok=True)
    except UserError as e:
        return {"ok": False, "error": str(e)}
    except KeyError as e:
        msg = e.args[0] if e.args and isinstance(e.args[0], str) and " " in e.args[0] else "Something in that request was missing."
        return {"ok": False, "error": msg}
    except (ValueError, TypeError) as e:
        return {"ok": False, "error": f"That value is not allowed ({e})."}
    except Exception:
        log.error("command failed: %s\n%s", cmd, traceback.format_exc())
        return {"ok": False, "error": "Something went wrong inside Lumen. See the Terminal window for details."}


async def broadcast(app, payload):
    text = json.dumps(payload)
    for ws in list(app.clients):
        try:
            await ws.send_str(text)
        except Exception:
            app.clients.pop(ws, None)


async def broadcast_state(app):
    await broadcast(app, dict(app.state_doc(), t="state"))


async def ws_handler(request):
    app = request.app["lumen"]
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    app.clients[ws] = {"dmx": False}
    await ws.send_str(json.dumps(dict(app.state_doc(), t="state")))
    await ws.send_str(json.dumps(app.live_doc()))
    try:
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue
            try:
                data = json.loads(msg.data)
            except ValueError:
                continue
            if data.get("cmd") == "dmx.subscribe":
                app.clients[ws]["dmx"] = bool(data.get("args", {}).get("on"))
                res = {"ok": True}
            else:
                res = await handle_cmd(app, str(data.get("cmd", "")), data.get("args") or {})
            await ws.send_str(json.dumps({**res, "t": "ack", "id": data.get("id")}))
    finally:
        app.clients.pop(ws, None)
    return ws


async def api_follow_thumb(request):
    png = request.app["lumen"].follower.thumb
    if png is None:
        return web.Response(status=204)
    return web.Response(body=png, content_type="image/png")


async def background(app_):
    app = app_["lumen"]
    status_path = os.path.join(app.data_dir, "status.json")

    async def live_loop():
        prev = None
        prev_dmx = None
        while True:
            await asyncio.sleep(1 / 15)
            if not app.clients:
                continue
            doc = app.live_doc()
            text = json.dumps(doc)
            if text != prev:
                prev = text
                await broadcast_text(app, text)
            frame = app.output.last_frame
            if frame != prev_dmx and any(c["dmx"] for c in app.clients.values()):
                prev_dmx = frame
                msg = json.dumps({"t": "dmx", "v": base64.b64encode(frame[1:]).decode()})
                for ws, c in list(app.clients.items()):
                    if c["dmx"]:
                        try:
                            await ws.send_str(msg)
                        except Exception:
                            app.clients.pop(ws, None)

    async def housekeeping():
        while True:
            await asyncio.sleep(1.0)
            try:
                doc = app.status_doc()
                tmp = status_path + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(doc, f)
                os.replace(tmp, status_path)
                if app.show.dirty:
                    with app.lock:
                        app.show.save()
            except Exception:
                log.error("housekeeping failed\n%s", traceback.format_exc())

    tasks = [asyncio.create_task(live_loop()), asyncio.create_task(housekeeping())]
    yield
    for t in tasks:
        t.cancel()


async def broadcast_text(app, text):
    for ws in list(app.clients):
        try:
            await ws.send_str(text)
        except Exception:
            app.clients.pop(ws, None)


def make_web_app(lumen, lan):
    app = web.Application(middlewares=[guard])
    app["lumen"] = lumen
    app["lan"] = lan
    async def shutdown(app_):
        for ws in list(lumen.clients):
            await ws.close()

    async def cleanup(app_):
        lumen.follower.stop()
        lumen.output.stop()  # sends dark frames before closing the adapter
        with lumen.lock:
            lumen.show.save()

    app.on_shutdown.append(shutdown)
    app.on_cleanup.append(cleanup)
    app.cleanup_ctx.append(background)
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/api/status", api_status)
    app.router.add_get("/api/state", api_state)
    app.router.add_post("/api/cmd", api_cmd)
    app.router.add_get("/api/follow/thumb.png", api_follow_thumb)
    app.router.add_static("/", os.path.join(HERE, "web"))
    return app


def main():
    ap = argparse.ArgumentParser(description="Lumen stage lighting control")
    ap.add_argument("--sim", action="store_true", help="practice mode: no USB adapter needed")
    ap.add_argument("--hardware", action="store_true", help="send to the real USB adapter")
    ap.add_argument("--lan", action="store_true", help="let other devices on the network (an iPad) open Lumen")
    ap.add_argument("--port", type=int, default=int(os.environ.get("LUMEN_PORT", 8080)))
    ap.add_argument("--data", default=os.environ.get("LUMEN_DATA", os.path.join(HERE, "data")))
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    mode = "sim" if args.sim else "hardware" if args.hardware else None
    lumen = App(args.data, mode_override=mode, lan_override=True if args.lan else None, port=args.port)
    lan = lumen.show.data["settings"]["lan"]
    host = "0.0.0.0" if lan else "127.0.0.1"
    lumen.output.start()
    web_app = make_web_app(lumen, lan)
    print(f"\nLumen is running. Open http://127.0.0.1:{args.port}")
    if lan:
        print(f"Other devices on this network can open http://{lumen.lan_ip()}:{args.port}")
    print("Press Control-C to stop. The lights go dark when Lumen quits.\n")
    try:
        web.run_app(web_app, host=host, port=args.port, print=None, handle_signals=True)
    except OSError as e:
        print(f"Could not start on port {args.port}: {e}. Is Lumen already running?")
        lumen.output.stop()
        sys.exit(1)


if __name__ == "__main__":
    main()
