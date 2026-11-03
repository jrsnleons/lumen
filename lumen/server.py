#!/usr/bin/env python3
"""Lumen 2: stage lighting control. One process: DMX output thread, engine, web server.

    caffeinate -is .venv/bin/python lumen/server.py [--sim] [--lan] [--port 8080]
"""
import argparse
import asyncio
import base64
import copy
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

import curves  # noqa: E402
import defaults  # noqa: E402
import effects as fxm  # noqa: E402
import follow  # noqa: E402
import ndi  # noqa: E402
from color import clamp01, hex_to_rgb  # noqa: E402
from engine import Engine, EngineError  # noqa: E402
from output import Output  # noqa: E402
from show import Show  # noqa: E402

log = logging.getLogger("lumen")

# Commands whose result is visible in the 15 per second live feed, so no full state resend is needed.
LIVE_ONLY = {
    "select", "select.group", "select.all", "select.step", "select.clear", "prog.colour", "prog.intensity", "prog.attr", "prog.fan",
    "prog.palette", "prog.clear", "prog.clear_all", "prog.undo", "highlight", "quick.group", "quick.release", "quick.look",
    "live.press", "live.flash", "live.release", "release_all", "cue.go", "cue.back", "cue.jump", "cue.pause", "master", "blackout",
    "freeze", "blind", "transition", "tempo.tap", "tempo.set", "tempo.resync", "tempo.scale", "speed", "fade_rate", "exec.level",
    "exec.press", "exec.flash", "exec.release", "exec.go", "fader.set", "fader.release", "effect.start", "effect.stop", "setup.flash",
    "follow.refresh", "mode.unlock", "mode.lock", "hello", "effect.preview", "show.save", "moving.speed", "moving.stop",
}
# What a Volunteer screen may do. Everything else needs Operator.
VOLUNTEER_OK = {"quick.group", "quick.release", "quick.look", "live.press", "moving.speed", "moving.stop", "cue.go", "cue.back", "master", "blackout", "transition", "mode.unlock", "mode.lock", "hello", "dmx.subscribe"}


class UserError(Exception):
    """A problem the person can fix; the message is shown as it is."""


def num(a, key, lo, hi, default=None):
    v = a.get(key, default)
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        raise UserError(f"{key} must be a number.")


class App:
    def __init__(self, data_dir, mode_override=None, lan_override=None, port=8080):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.show = Show.load(os.path.join(data_dir, "show.json"))
        self.lock = threading.Lock()
        self.engine = Engine(self.show.data)
        s = self.show.data["settings"]
        if mode_override:
            s["output"] = mode_override
        if lan_override is not None:
            s["lan"] = lan_override
        self.port = port
        self.output = Output(self.engine, self.lock, mode=s.get("output", "hardware"))
        self.rev = 1
        self.clients = {}
        self.tokens = set()
        self.quick_last = {}
        self.follower = ndi.Follower(self._deliver_follow)
        self.follower.configure(s["follow"])
        self._sync_follow(time.monotonic())
        self._restore_last()

    def _restore_last(self):
        last = self.show.data["last"]
        try:
            if last.get("look") in self.engine.pbs:
                self.engine.activate(last["look"], time.monotonic(), fade=0.0)
        except EngineError:
            pass

    def _deliver_follow(self, zones, now):
        with self.lock:
            self.engine.follow_feed(zones, time.monotonic())

    def _sync_follow(self, now):
        cfg = self.show.data["settings"]["follow"]
        live = self.follower.state in ("live",) or (cfg["enabled"] and self.follower.state in ("searching", "connecting", "lost"))
        self.engine.follow_configure(cfg, bool(cfg["enabled"]) and live, now)

    # ----- documents ---------------------------------------------------------------------------

    def state_doc(self):
        d = self.show.data
        settings = dict(d["settings"])
        settings["pin_set"] = bool(settings.pop("pin", ""))
        return {
            "rev": self.rev, "rig": self.engine.rig_doc(), "groups": d["groups"], "palettes": d["palettes"], "frames": d["frames"],
            "pages": d["pages"], "cuelists": d["cuelists"], "main_cuelist": d["main_cuelist"], "executors": d["executors"],
            "settings": settings,
            "templates": {k: {"label": v["label"], "kind": v["kind"], "glyph": v["glyph"], "defaults": fxm.template_defaults(k)} for k, v in fxm.TEMPLATES.items()},
            "curves": curves.CURVE_LABELS, "transition_chips": defaults.TRANSITION_CHIPS, "max_transition": defaults.MAX_TRANSITION,
            "key_actions": [{"id": i, "label": l, "group": g, "keys": k} for i, l, g, k in defaults.KEY_ACTIONS],
            "follow_runtime": self.follower.runtime, "beat_choices": fxm.BEATS if hasattr(fxm, "BEATS") else fxm.BEAT_CHOICES,
            "network": {"url": f"http://{self.lan_ip()}:{self.port}" if d["settings"]["lan"] else None},
            "migrated_from": self.show.migrated_from,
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
            s = self.show.data["settings"]
            doc["tr"] = {k: s[k] for k in ("transition", "curve", "programmer_fade", "blackout_out", "blackout_in")}
        doc["t"] = "live"
        doc["output"] = self.output.status()
        doc["follow"] = dict(self.follower.status(), cfg=self.show.data["settings"]["follow"])
        doc["follow"].pop("runtime", None)
        return doc

    def status_doc(self):
        with self.lock:
            e = self.engine
            now = time.monotonic()
            live = e.live(now)
            cl = e.cuelists.get(self.show.data["main_cuelist"])
            step = cl.cues[cl.index]["name"] if cl and 0 <= cl.index < len(cl.cues) else None
            base = [pb for pb in e.pbs.values() if pb.active and pb.rank == 0 and pb.d.get("kind") == "look"]
            base.sort(key=lambda p: p.order)
            look = base[-1].d["name"] if base else step
        out = self.output.status()
        return {"ts": time.time(), "online": out["connected"], "mode": out["mode"], "adapter": out["state"], "look": look,
                "effect": ", ".join(sorted({f["name"] for f in live["fx"]})) or None, "master": round(live["master"] * 100),
                "blackout": live["blackout"], "edited": not live["prog"]["empty"],
                "follow": self.follower.state if self.show.data["settings"]["follow"]["enabled"] else None, "step": step}

    def changed(self):
        self.rev += 1
        self.show.touch()
        self.engine.rebuild()

    # ----- commands ------------------------------------------------------------------------------

    def run_command(self, cmd, a):
        fn = getattr(self, "cmd_" + cmd.replace(".", "_"), None)
        if fn is None:
            raise UserError("Unknown command.")
        with self.lock:
            return fn(a) or {}

    @property
    def now(self):
        return time.monotonic()

    # selection and programmer
    def cmd_select(self, a):
        self.engine.select(a.get("pars") or [], a.get("mode", "set"))

    def cmd_select_group(self, a):
        g = next((g for g in self.show.data["groups"] if g["id"] == a.get("id")), None)
        if g is None:
            raise UserError("That group no longer exists.")
        self.engine.select(g["pars"], a.get("mode", "set"))

    def cmd_select_all(self, a):
        self.engine.select(self.engine.rig.ids, "set")

    def cmd_select_step(self, a):
        self.engine.select_step(int(a.get("delta", 1)))

    def cmd_select_clear(self, a):
        self.engine.selection = []

    def _pars(self, a):
        return a.get("pars") or self.engine.selection

    @staticmethod
    def _colour(a):
        r, g, b = hex_to_rgb(a["hex"])
        return (r, g, b, clamp01(float(a.get("white", 0.0))))

    def cmd_prog_colour(self, a):
        src = {"colour": {"palette": a["palette"]}} if a.get("palette") else None
        self.engine.prog_set(self._pars(a), self.now, colour=self._colour(a), src=src)

    def cmd_prog_intensity(self, a):
        src = {"intensity": {"palette": a["palette"]}} if a.get("palette") else None
        self.engine.prog_set(self._pars(a), self.now, intensity=num(a, "value", 0, 1), src=src)

    def cmd_prog_attr(self, a):
        self.engine.prog_set(self._pars(a), self.now, attrs={a["attr"]: num(a, "value", 0, 1)})

    def cmd_prog_fan(self, a):
        self.engine.prog_fan(self._colour(a["from"]), self._colour(a["to"]), self.now)

    def cmd_prog_palette(self, a):
        """Apply a palette entry to the selection: colour, intensity, motion or a whole look."""
        e = self.engine
        kind, pid = a["kind"], a["id"]
        p = e.palette(kind, pid)
        if p is None:
            raise UserError("That palette entry no longer exists.")
        if kind == "colour":
            e.prog_set(self._pars(a), self.now, colour=e.colour_of({"palette": pid}), src={"colour": {"palette": pid}})
        elif kind == "intensity":
            e.prog_set(self._pars(a), self.now, intensity=p["value"], src={"intensity": {"palette": pid}})
        elif kind == "motion":
            targets = e.selection or defaults.group_pars(p["targets"] or "all")
            e.prog_effect({"id": "pm-" + pid, "name": p["name"], "template": p["template"], "params": copy.deepcopy(p["params"]), "targets": targets,
                           "origin": pid}, self.now, confirm_strobe=bool(a.get("confirm_strobe")))
        else:
            raise UserError("Looks are played from the Looks buttons, not into the Programmer.")

    def cmd_prog_clear(self, a):
        return {"cleared": self.engine.prog_clear(self.now)}

    def cmd_prog_clear_all(self, a):
        self.engine.prog_clear_all(self.now)

    def cmd_prog_undo(self, a):
        self.engine.undo(self.now)

    def cmd_highlight(self, a):
        self.engine.highlight = bool(a.get("on", not self.engine.highlight))

    # Quick screen: everything goes through the Programmer
    def _group(self, gid):
        g = next((g for g in self.show.data["groups"] if g["id"] == gid), None)
        if g is None:
            raise UserError("That group no longer exists.")
        return g["pars"]

    def _group_level(self, pars):
        return max(self.engine.merged[p][0] for p in pars)

    def cmd_quick_group(self, a):
        e, gid = self.engine, a["id"]
        pars = self._group(gid)
        cur = self._group_level(pars)
        if "level" in a:
            lvl = num(a, "level", 0, 1)
            if lvl > 0:
                self.quick_last[gid] = lvl
            e.prog_set(pars, self.now, intensity=lvl)
        if a.get("on") is not None:
            if a["on"]:
                e.prog_set(pars, self.now, intensity=self.quick_last.get(gid, 0.8) if cur < 0.02 else cur)
            else:
                if cur >= 0.02:
                    self.quick_last[gid] = cur
                e.prog_set(pars, self.now, intensity=0.0)
        if a.get("hex"):
            e.prog_set(pars, self.now, colour=self._colour(a), src={"colour": {"palette": a["palette"]}} if a.get("palette") else None)
            if self._group_level(pars) < 0.02 and "level" not in a and a.get("on") is None:
                e.prog_set(pars, self.now, intensity=self.quick_last.get(gid, 0.8))

    def cmd_quick_release(self, a):
        pars = self._group(a["id"]) if a.get("id") else self.engine.rig.ids
        self.engine.prog_release(pars, self.now, a.get("fade"))

    def cmd_quick_look(self, a):
        """A look tile on the Quick screen: drop hand changes, then bring the look up."""
        e = self.engine
        fade = None if a.get("fade") is None else num(a, "fade", 0, defaults.MAX_TRANSITION)
        pid = "look-" + a["id"]
        if pid not in e.pbs:
            raise UserError("That look has no button yet. Add it on the Live screen first.")
        e.prog_release(e.rig.ids, self.now, fade)
        e.stop_moving(self.now, self.show.data["settings"]["transition"] if fade is None else fade)
        e.activate(pid, self.now, fade=fade)
        self.show.data["last"]["look"] = pid
        self.show.touch()

    # Live buttons
    def _button(self, bid):
        for page in self.show.data["pages"]:
            for b in page["slots"]:
                if b and b["id"] == bid:
                    return b
        raise UserError("That button no longer exists.")

    def cmd_live_press(self, a):
        e = self.engine
        pb = e.get_pb(a["id"])
        fade = None if a.get("fade") is None else num(a, "fade", 0, defaults.MAX_TRANSITION)
        confirm = bool(a.get("confirm_strobe"))
        if pb.active and not pb.releasing:
            frame = e.frame_of(pb)
            if frame and frame.get("always"):
                return
            e.release(a["id"], self.now)
        else:
            if a.get("stop_moving") and pb.d.get("kind") == "look":
                e.stop_moving(self.now, self.show.data["settings"]["transition"] if fade is None else fade)
            e.activate(a["id"], self.now, fade=fade, confirm_strobe=confirm)
            if pb.d.get("kind") == "look":
                self.show.data["last"]["look"] = pb.id
                self.show.touch()

    def cmd_moving_speed(self, a):
        v = defaults.MOVING_SPEEDS.get(a.get("value"))
        if v is None:
            raise UserError("Speed must be slow, normal or fast.")
        self.engine.set_speed(a=v)

    def cmd_moving_stop(self, a):
        """Fade every moving look out over the transition time, back to the static look underneath."""
        fade = self.show.data["settings"]["transition"] if a.get("fade") is None else num(a, "fade", 0, defaults.MAX_TRANSITION)
        self.engine.stop_moving(self.now, fade)

    def cmd_live_flash(self, a):
        self.engine.flash(a["id"], bool(a.get("on")), self.now, confirm_strobe=bool(a.get("confirm_strobe")))

    def cmd_live_release(self, a):
        self.engine.release(a["id"], self.now, a.get("fade"))

    def cmd_release_all(self, a):
        self.engine.release_all(self.now)

    def cmd_live_button_save(self, a):
        page = self._page(a["page"])
        slot = int(a["slot"])
        b = page["slots"][slot]
        if b is None:
            raise UserError("There is no button in that slot.")
        for k in ("name",):
            if k in a["button"]:
                b[k] = str(a["button"][k]).strip()[:40] or b[k]
        if a["button"].get("priority") in defaults.PRIORITIES:
            b["priority"] = a["button"]["priority"]
        for k in ("htp", "volunteer", "momentary"):
            if k in a["button"]:
                b[k] = bool(a["button"][k])
        for k in ("fade",):
            if k in a["button"]:
                b[k] = None if a["button"][k] in (None, "") else num(a["button"], k, 0, 60)
        if "release" in a["button"]:
            b["release"] = num(a["button"], "release", 0, 60)
        self.changed()

    def cmd_live_button_delete(self, a):
        page = self._page(a["page"])
        b = page["slots"][int(a["slot"])]
        if b:
            self.engine.drop(self.engine.pbs[b["id"]])
        page["slots"][int(a["slot"])] = None
        for ex in self.show.data["executors"]:
            if b and ex["pb"] == b["id"]:
                ex["pb"] = None
        self.changed()

    def cmd_live_button_move(self, a):
        page = self._page(a["page"])
        i, j = int(a["from"]), int(a["to"])
        page["slots"][i], page["slots"][j] = page["slots"][j], page["slots"][i]
        self.changed()

    def _page(self, pid):
        p = next((p for p in self.show.data["pages"] if p["id"] == pid), None)
        if p is None:
            raise UserError("That page no longer exists.")
        return p

    # recording
    def _free_slot(self, page):
        for i, s in enumerate(page["slots"]):
            if s is None:
                return i
        raise UserError("This page is full. Delete a button or use another page.")

    def _new_id(self, prefix):
        return prefix + secrets.token_hex(3)

    def cmd_record(self, a):
        e = self.engine
        blocks, fxs = e.programmer_items(a.get("which", "changed"))
        if not blocks and not fxs:
            raise UserError("Nothing to record yet. Select lights, set a colour or start an effect, then press Record.")
        for d in fxs:
            d["id"] = self._new_id("fx")
            d.pop("origin", None)
        tgt = a.get("target") or {"type": "live"}
        label = None
        if fxs:
            label = f"{e.label_for(fxs[0]['targets'])} · {fxs[0]['name']}"
        elif blocks:
            label = f"{e.label_for([p for b in blocks for p in b['pars']])}"
        name = (str(a.get("name") or "").strip() or label or "Recorded")[:40]
        if tgt["type"] == "cue":
            cl = next((c for c in self.show.data["cuelists"] if c["id"] == tgt.get("cuelist", self.show.data["main_cuelist"])), None)
            if cl is None:
                raise UserError("That cuelist no longer exists.")
            if e.has_strobe(fxs):
                raise UserError("Strobe cannot be recorded into a cue. Put it on a Live button instead.")
            nxt = max([c["number"] for c in cl["cues"]] + [0])
            cue = {"id": self._new_id("q"), "number": int(nxt) + 1, "name": name, "trigger": {"mode": "go", "wait": 0.0, "at": "09:00:00"},
                   "fade_in": None, "fade_out": None, "delay": 0.0, "curve": "smooth", "colour_fade": None, "items": blocks, "effects": fxs, "releases": [], "note": ""}
            cl["cues"].append(cue)
            result = {"cue": cue["id"]}
        else:
            page = self._page(tgt.get("page") or self.show.data["last"].get("page", "sunday"))
            slot = int(tgt["slot"]) if tgt.get("slot") is not None else self._free_slot(page)
            if page["slots"][slot] is not None and not tgt.get("replace"):
                raise UserError("That slot already has a button.")
            pr = a.get("priority", "normal")
            if pr not in defaults.PRIORITIES:
                raise UserError("Priority must be base, normal or high.")
            b = {"id": self._new_id("pb"), "name": name, "kind": "live", "priority": pr, "items": blocks, "effects": fxs, "htp": False,
                 "frame": a.get("frame") or ("moving" if fxs else None), "fade": None if a.get("fade") in (None, "") else num(a, "fade", 0, 60), "release": 2.0, "momentary": False, "volunteer": False}
            if e.has_strobe(fxs):
                b["kind"], b["release"] = "strobe", 0.0
            page["slots"][slot] = b
            result = {"id": b["id"], "slot": slot}
        self.changed()
        e.prog_discard(self.now)
        if tgt["type"] != "cue" and not e.has_strobe(fxs):
            e.activate(b["id"], self.now, fade=0.0)
        return result

    def cmd_update_cue(self, a):
        e = self.engine
        cl = next((c for c in self.show.data["cuelists"] if c["id"] == self.show.data["main_cuelist"]), None)
        run = e.cuelists[cl["id"]]
        if run.index < 0:
            raise UserError("No cue is active. Press GO first.")
        blocks, fxs = e.programmer_items("changed")
        if not blocks and not fxs:
            raise UserError("The Programmer is empty. Change something first.")
        if e.has_strobe(fxs):
            raise UserError("Strobe cannot be recorded into a cue.")
        cue = cl["cues"][run.index]
        cue["items"] += blocks
        for d in fxs:
            d["id"] = self._new_id("fx")
            d.pop("origin", None)
        cue["effects"] += fxs
        self.changed()
        e.prog_discard(self.now)
        e.goto(cl["id"], run.index, self.now)
        return {"cue": cue["id"]}

    def cmd_look_save_current(self, a):
        """Save what the lights are doing now as a Look palette entry (and a Base button when there is room)."""
        e = self.engine
        name = str(a.get("name", "")).strip()[:40]
        if not name:
            raise UserError("Give the look a name first.")
        from color import rgb_to_hex
        groups = {}
        for p in e.rig.ids:
            m = e.merged[p]
            key = (round(m[0], 3), rgb_to_hex(m[1], m[2], m[3]), round(m[4], 3))
            groups.setdefault(key, []).append(p)
        blocks = [{"pars": pars, "intensity": k[0], "colour": {"hex": k[1], "white": k[2]}} for k, pars in groups.items()]
        lid = self._new_id("u")
        self.show.data["palettes"]["looks"].append({"id": lid, "name": name, "blocks": blocks})
        page = self.show.data["pages"][0]["slots"]
        free = [i for i in range(24, 32) if page[i] is None] + [i for i in range(0, 32) if page[i] is None]
        if free:
            page[free[0]] = {"id": "look-" + lid, "name": name, "kind": "look", "priority": "base", "items": [{"look": lid}], "effects": [], "htp": False,
                             "frame": "base", "fade": None, "release": 2.0, "momentary": False, "volunteer": True}
        self.changed()
        return {"id": lid}

    # groups and palettes
    def cmd_group_save(self, a):
        e = self.engine
        pars = e.expand(a.get("pars") or e.selection)
        if not pars:
            raise UserError("Select some lights first.")
        name = str(a.get("name", "")).strip()[:30]
        if not name:
            raise UserError("Give the group a name.")
        groups = self.show.data["groups"]
        g = next((g for g in groups if g["id"] == a.get("id")), None)
        if g is None:
            g = {"id": self._new_id("g"), "name": name, "pars": pars}
            groups.append(g)
        else:
            g["name"], g["pars"] = name, pars
        self.changed()
        return {"id": g["id"]}

    def cmd_group_delete(self, a):
        if a["id"] in {"all", "centre", "sides", "floor"}:
            raise UserError("Lumen keeps this group because the Quick screen uses it. You can rename it.")
        self.show.data["groups"] = [g for g in self.show.data["groups"] if g["id"] != a["id"]]
        self.changed()

    def cmd_group_rename(self, a):
        g = next((g for g in self.show.data["groups"] if g["id"] == a["id"]), None)
        if g is None:
            raise UserError("That group no longer exists.")
        name = str(a.get("name", "")).strip()[:30]
        if not name:
            raise UserError("Give the group a name.")
        g["name"] = name
        self.changed()

    def cmd_palette_save(self, a):
        kind, ent = a["kind"], a["entry"]
        lst = self.show.data["palettes"].get(kind)
        if lst is None:
            raise UserError("Unknown palette type.")
        name = str(ent.get("name", "")).strip()[:30]
        if not name:
            raise UserError("Give it a name.")
        if kind == "colour":
            hex_to_rgb(ent["hex"])
            clean = {"name": name, "hex": ent["hex"].lower(), "white": clamp01(float(ent.get("white", 0.0)))}
        elif kind == "intensity":
            clean = {"name": name, "value": clamp01(float(ent["value"]))}
        elif kind == "motion":
            tid = ent["template"]
            clean = {"name": name, "template": tid, "targets": ent.get("targets") or "all", "params": fxm.clean_params(tid, ent.get("params"))}
        else:
            raise UserError("Looks are made with Save current as look.")
        old = next((p for p in lst if p["id"] == ent.get("id")), None)
        if old:
            old.update(clean)
            pid = old["id"]
        else:
            pid = self._new_id(kind[0])
            lst.append(dict(clean, id=pid))
        self.changed()
        return {"id": pid}

    def cmd_palette_delete(self, a):
        lst = self.show.data["palettes"].get(a["kind"])
        if lst is None:
            raise UserError("Unknown palette type.")
        self.show.data["palettes"][a["kind"]] = [p for p in lst if p["id"] != a["id"]]
        self.changed()

    # executors
    def _exec(self, a):
        i = int(a["slot"])
        if not 0 <= i < 8:
            raise UserError("Executors are 1 to 8.")
        return i, self.show.data["executors"][i]

    def cmd_exec_assign(self, a):
        i, ex = self._exec(a)
        pid = a.get("pb") or None
        if pid:
            self.engine.get_pb(pid)
        ex["pb"] = pid
        self.changed()

    def _exec_pb(self, a):
        i, ex = self._exec(a)
        if not ex["pb"]:
            raise UserError("This executor is empty. Assign a button or the cuelist to it first.")
        return ex["pb"]

    def cmd_exec_level(self, a):
        self.engine.set_level(self._exec_pb(a), num(a, "value", 0, 1), self.now)

    def cmd_exec_press(self, a):
        pid = self._exec_pb(a)
        if pid.startswith("cl:"):
            cl = self.engine.cuelists[pid[3:]]
            if cl.pb.active:
                self.engine._release_pb(cl.pb, 2.0)
            else:
                self.engine.goto(pid[3:], max(cl.index, 0), self.now)
        else:
            self.engine.toggle(pid, self.now, bool(a.get("confirm_strobe")))

    def cmd_exec_flash(self, a):
        self.engine.flash(self._exec_pb(a), bool(a.get("on")), self.now, bool(a.get("confirm_strobe")))

    def cmd_exec_release(self, a):
        pid = self._exec_pb(a)
        pb = self.engine.get_pb(pid)
        if pb.active:
            self.engine._release_pb(pb, pb.d.get("release", 2.0))

    def cmd_exec_go(self, a):
        pid = self._exec_pb(a)
        if pid.startswith("cl:"):
            self.engine.go(pid[3:], self.now)
        else:
            self.engine.activate(pid, self.now, confirm_strobe=bool(a.get("confirm_strobe")))

    # cue lists
    def _cuelist(self, cid=None):
        cid = cid or self.show.data["main_cuelist"]
        cl = next((c for c in self.show.data["cuelists"] if c["id"] == cid), None)
        if cl is None:
            raise UserError("That cuelist no longer exists.")
        return cl

    def cmd_cue_go(self, a):
        self.engine.go(self._cuelist(a.get("cuelist"))["id"], self.now)

    def cmd_cue_back(self, a):
        self.engine.back(self._cuelist(a.get("cuelist"))["id"], self.now)

    def cmd_cue_jump(self, a):
        self.engine.goto(self._cuelist(a.get("cuelist"))["id"], int(a["index"]), self.now)

    def cmd_cue_pause(self, a):
        self.engine.pause_fades(a.get("on"))

    def _clean_cue(self, c, old=None):
        trig = c.get("trigger") or {}
        mode = trig.get("mode", "go")
        if mode not in ("go", "follow", "time"):
            raise UserError("A trigger is Wait for GO, Follow, or At time.")
        at = str(trig.get("at", "09:00:00"))
        if mode == "time" and not all(p.isdigit() for p in at.split(":")):
            raise UserError("Write the time like 09:30:00.")
        fxs = c.get("effects") or []
        if self.engine.has_strobe(fxs):
            raise UserError("Strobe cannot be part of a cue. Put it on a Live button instead.")
        opt = lambda k: None if c.get(k) in (None, "") else num(c, k, 0, 600)  # noqa: E731
        for it in c.get("items") or []:
            if "look" in it and self.engine.palette("looks", it["look"]) is None:
                raise UserError("That look no longer exists.")
        try:
            number = float(c.get("number", 1))
        except (TypeError, ValueError):
            raise UserError("The cue number must be a number like 3 or 2.5.")
        return {
            "id": c.get("id") or self._new_id("q"), "number": number if number != int(number) else int(number),
            "name": str(c.get("name", "")).strip()[:60] or "Cue", "trigger": {"mode": mode, "wait": num(trig, "wait", 0, 3600, 0), "at": at},
            "fade_in": opt("fade_in"), "fade_out": opt("fade_out"), "delay": num(c, "delay", 0, 600, 0), "curve": curves.clean_curve(c.get("curve") or "smooth"),
            "colour_fade": opt("colour_fade"), "items": c.get("items") or [], "effects": fxs,
            "releases": [str(x) for x in c.get("releases") or []], "note": str(c.get("note", ""))[:200],
        }

    def cmd_cue_save(self, a):
        cl = self._cuelist(a.get("cuelist"))
        try:
            clean = self._clean_cue(a["cue"])
        except ValueError as e:
            raise UserError(str(e))
        for i, c in enumerate(cl["cues"]):
            if c["id"] == clean["id"]:
                cl["cues"][i] = clean
                break
        else:
            cl["cues"].append(clean)
        cl["cues"].sort(key=lambda c: c["number"])
        self.changed()
        return {"id": clean["id"]}

    def cmd_cue_delete(self, a):
        cl = self._cuelist(a.get("cuelist"))
        cl["cues"] = [c for c in cl["cues"] if c["id"] != a["id"]]
        self.changed()

    def cmd_cue_order(self, a):
        """After a drag: the new order of cue ids. Numbers keep their order position."""
        cl = self._cuelist(a.get("cuelist"))
        by = {c["id"]: c for c in cl["cues"]}
        if set(a["ids"]) != set(by):
            raise UserError("The cue list changed. Reload and try again.")
        nums = sorted(c["number"] for c in cl["cues"])
        cl["cues"] = [by[i] for i in a["ids"]]
        for c, n in zip(cl["cues"], nums):
            c["number"] = n
        self.changed()

    def cmd_cuelist_save(self, a):
        name = str(a.get("name", "")).strip()[:40]
        if not name:
            raise UserError("Give the cuelist a name.")
        lst = self.show.data["cuelists"]
        cl = next((c for c in lst if c["id"] == a.get("id")), None)
        if cl is None:
            cl = {"id": self._new_id("cl"), "name": name, "cues": []}
            lst.append(cl)
        cl["name"] = name
        self.changed()
        return {"id": cl["id"]}

    def cmd_cuelist_delete(self, a):
        lst = self.show.data["cuelists"]
        if len(lst) <= 1:
            raise UserError("Keep at least one cuelist.")
        self.show.data["cuelists"] = [c for c in lst if c["id"] != a["id"]]
        if self.show.data["main_cuelist"] == a["id"]:
            self.show.data["main_cuelist"] = self.show.data["cuelists"][0]["id"]
        self.changed()

    def cmd_cuelist_main(self, a):
        self._cuelist(a["id"])
        self.show.data["main_cuelist"] = a["id"]
        self.changed()

    # effects
    def cmd_effect_start(self, a):
        tid = a["template"]
        d = {"id": a.get("id") or self._new_id("fx"), "name": a.get("name"), "template": tid, "params": a.get("params"), "targets": a.get("targets") or []}
        self.engine.prog_effect(d, self.now, confirm_strobe=bool(a.get("confirm_strobe")))
        return {"id": self.engine.prog_fx_defs[-1]["id"]}

    def cmd_effect_stop(self, a):
        e = self.engine
        if a.get("pb"):
            pb = e.get_pb(a["pb"])
            if a.get("id"):
                defs = [d for d in pb.d["effects"] if d["id"] != a["id"]]
                pb.d["effects"] = defs
                e._sync_fx(pb, defs)
                self.show.touch()
            else:
                e.release(a["pb"], self.now, 0.5)
        else:
            e.prog_effect_stop(self.now, a.get("id"))

    def cmd_effect_set(self, a):
        """Edit an effect where it lives: in the Programmer, on a Live button, in a cue, or a Motion palette."""
        e = self.engine
        t = a["target"]
        params = fxm.clean_params(a.get("template") or t.get("template") or "colour_cycle", a.get("params")) if a.get("params") is not None else None

        def patch(d):
            if params is not None:
                d["params"] = params
            if a.get("targets") is not None:
                d["targets"] = e.expand(a["targets"])
            if a.get("name"):
                d["name"] = str(a["name"])[:40]
            return d
        kind = t["type"]
        if kind == "programmer":
            d = next((d for d in e.prog_fx_defs if d["id"] == t["id"]), None)
            if d is None:
                raise UserError("That effect is not running any more.")
            patch(d)
            e._sync_fx(e.prog, e.prog_fx_defs)
            return {"quiet": True}
        elif kind == "live":
            b = self._button(t["pb"])
            d = next((d for d in b["effects"] if d["id"] == t["id"]), None)
            if d is None:
                raise UserError("That effect no longer exists.")
            patch(d)
            self.changed()
        elif kind == "cue":
            cue = next((c for c in self._cuelist(t.get("cuelist"))["cues"] if c["id"] == t["cue"]), None)
            d = next((d for d in (cue or {}).get("effects", []) if d["id"] == t["id"]), None)
            if d is None:
                raise UserError("That effect no longer exists.")
            patch(d)
            self.changed()
        elif kind == "motion":
            p = e.palette("motion", t["id"])
            if p is None:
                raise UserError("That Motion palette no longer exists.")
            if params is not None:
                p["params"] = params
            if a.get("name"):
                p["name"] = str(a["name"])[:30]
            self.changed()
        else:
            raise UserError("Unknown effect location.")

    def cmd_effect_preview(self, a):
        return {"preview": self.engine.effect_preview(a["template"], a.get("params"), a.get("targets") or self.engine.selection or self.engine.rig.ids)}

    def cmd_effect_save_motion(self, a):
        tid = a["template"]
        name = str(a.get("name", "")).strip()[:30]
        if not name:
            raise UserError("Give the Motion palette a name.")
        entry = {"id": self._new_id("m"), "name": name, "template": tid, "targets": a.get("targets_group") or "all", "params": fxm.clean_params(tid, a.get("params"))}
        self.show.data["palettes"]["motion"].append(entry)
        self.changed()
        return {"id": entry["id"]}

    # globals
    def cmd_master(self, a):
        self.engine.set_master(num(a, "value", 0, 1))
        self.show.data["last"]["master"] = self.engine.master
        self.show.touch()

    def cmd_blackout(self, a):
        on = a.get("on")
        self.engine.set_blackout((not self.engine.blackout) if on is None else bool(on), self.now)

    def cmd_freeze(self, a):
        e = self.engine
        e.freeze = (not e.freeze) if a.get("on") is None else bool(a["on"])
        e._last = self.now

    def cmd_blind(self, a):
        e = self.engine
        e.blind = (not e.blind) if a.get("on") is None else bool(a["on"])

    def cmd_transition(self, a):
        s = self.show.data["settings"]
        if "transition" in a:
            s["transition"] = num(a, "transition", 0, defaults.MAX_TRANSITION)
        for k in ("programmer_fade", "blackout_out", "blackout_in"):
            if k in a:
                s[k] = num(a, k, 0, 60)
        if "curve" in a:
            try:
                s["curve"] = curves.clean_curve(a["curve"])
            except ValueError as e:
                raise UserError(str(e))
        self.show.touch()

    def cmd_fade_rate(self, a):
        self.engine.set_fade_rate(num(a, "value", 0.25, 4))

    def cmd_tempo_tap(self, a):
        self.engine.tap(self.now)
        self.show.touch()

    def cmd_tempo_set(self, a):
        self.engine.set_bpm(num(a, "bpm", 30, 240))
        self.show.touch()

    def cmd_tempo_resync(self, a):
        self.engine.resync()

    def cmd_tempo_scale(self, a):
        self.engine.tempo_scale = max(0.25, min(4.0, float(a["value"])))

    def cmd_speed(self, a):
        self.engine.set_speed(a.get("a"), a.get("b"))

    def cmd_fader_set(self, a):
        self.engine.set_override(a["ch"], a["value"])

    def cmd_fader_release(self, a):
        self.engine.release_override(a.get("ch"))

    # follow screen
    def cmd_follow_set(self, a):
        s = self.show.data["settings"]
        merged = dict(s["follow"])
        merged.update({k: v for k, v in a.items() if k in follow.DEFAULTS})
        try:
            cfg = follow.clean_cfg(merged)
        except (ValueError, TypeError) as e:
            raise UserError(str(e))
        if cfg["enabled"] and not cfg["source"]:
            cfg["enabled"] = False
            s["follow"] = cfg
            self.show.touch()
            raise UserError("Choose a source first.")
        if cfg["enabled"] and not self.follower.runtime["available"] and cfg["source"] != ndi.TEST_SOURCE:
            cfg["enabled"] = False
            s["follow"] = cfg
            self.follower.configure(cfg)
            self.show.touch()
            raise UserError("NDI runtime not found. Install NDI Tools from ndi.video, then start Lumen again.")
        s["follow"] = cfg
        self.follower.configure(cfg)
        self._sync_follow(self.now)
        self.show.touch()
        self.rev += 1

    def cmd_follow_refresh(self, a):
        self.follower.refresh()

    # modes (Operator and Volunteer are per browser, handled in the web layer)
    def cmd_mode_unlock(self, a):
        return {}

    cmd_mode_lock = cmd_hello = cmd_mode_unlock

    # setup
    def cmd_setup_mode(self, a):
        try:
            self.engine.set_mode(a["mode"])
        except EngineError as e:
            raise UserError(str(e))
        self.changed()

    def cmd_setup_address(self, a):
        try:
            self.engine.set_address(a["par"], int(a["address"]))
        except EngineError as e:
            raise UserError(str(e))
        self.changed()

    def cmd_setup_flash(self, a):
        self.engine.flash_unit(a["id"], self.now)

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
        if a.get("theme") in ("dark", "light"):
            s["theme"] = a["theme"]
        if "pin" in a:
            pin = str(a["pin"])
            if pin and not (pin.isdigit() and len(pin) == 4):
                raise UserError("The PIN is four digits.")
            s["pin"] = pin
        self.changed()

    def cmd_setup_keys(self, a):
        valid = {i for i, *_ in defaults.KEY_ACTIONS}
        if a.get("reset"):
            self.show.data["settings"]["keys"] = {}
        else:
            keys = {}
            for k, v in (a.get("map") or {}).items():
                if k in valid and isinstance(v, list) and all(isinstance(x, str) and 0 < len(x) < 40 for x in v):
                    keys[k] = v
            self.show.data["settings"]["keys"] = keys
        self.changed()

    def cmd_show_save(self, a):
        self.show.save()


# ----- web layer ------------------------------------------------------------------------------------

@web.middleware
async def guard(request, handler):
    host_header = request.headers.get("Host", "")
    host = host_header.rsplit(":", 1)[0] if not host_header.startswith("[") else host_header.split("]")[0] + "]"
    if not request.app["lan"] and host not in ("127.0.0.1", "localhost", "[::1]"):
        return web.json_response({"error": "Lumen only answers on this computer."}, status=403)
    origin = request.headers.get("Origin")
    if origin and (request.method != "GET" or request.path == "/ws"):
        if origin.split("://", 1)[-1] != host_header:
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


async def api_dmx(request):
    app = request.app["lumen"]
    return web.json_response({"channels": list(app.output.last_frame[1:])})


async def api_cmd(request):
    app = request.app["lumen"]
    body = await request.json()
    result = await handle_cmd(app, body.get("cmd", ""), body.get("args") or {})
    return web.json_response(result, status=200 if result.get("ok") else 400)


async def handle_cmd(app, cmd, args, client=None):
    try:
        if client is not None and client["role"] != "operator" and cmd not in VOLUNTEER_OK:
            return {"ok": False, "error": "Unlock Operator mode to do that."}
        if cmd == "mode.unlock":
            return handle_unlock(app, args, client)
        if cmd == "mode.lock":
            if client is not None:
                app.tokens.discard(client.get("token"))
                client["role"], client["token"] = "volunteer", None
            return {"ok": True, "role": "volunteer"}
        if cmd == "hello":
            if client is not None and args.get("token") in app.tokens:
                client["role"], client["token"] = "operator", args["token"]
            return {"ok": True, "role": client["role"] if client else "operator"}
        if cmd == "live.press" and client is not None and client["role"] != "operator":
            with app.lock:
                b = next((b for p in app.show.data["pages"] for b in p["slots"] if b and b["id"] == args.get("id")), None)
            if b is None or not b.get("volunteer"):
                return {"ok": False, "error": "That button is not shown to volunteers."}
        res = app.run_command(cmd, args)
        if cmd not in LIVE_ONLY and not res.pop("quiet", False):
            await broadcast_state(app)
        return dict(res, ok=True)
    except UserError as e:
        return {"ok": False, "error": str(e)}
    except EngineError as e:
        return {"ok": False, "error": str(e)}
    except KeyError as e:
        return {"ok": False, "error": "Something in that request was missing (" + str(e.args[0] if e.args else "") + ")."}
    except (ValueError, TypeError) as e:
        return {"ok": False, "error": f"That value is not allowed ({e})."}
    except Exception:
        log.error("command failed: %s\n%s", cmd, traceback.format_exc())
        return {"ok": False, "error": "Something went wrong inside Lumen. See the Terminal window for details."}


def handle_unlock(app, args, client):
    pin = app.show.data["settings"].get("pin", "")
    if not args.get("hold"):
        if not pin:
            return {"ok": False, "error": "No PIN is set. Hold the lock button for 2 seconds instead."}
        if str(args.get("pin", "")) != pin:
            return {"ok": False, "error": "That PIN is not right."}
    token = secrets.token_urlsafe(16)
    app.tokens.add(token)
    if client is not None:
        client["role"], client["token"] = "operator", token
    return {"ok": True, "role": "operator", "token": token}


async def broadcast_text(app, text):
    for ws in list(app.clients):
        try:
            await ws.send_str(text)
        except Exception:
            app.clients.pop(ws, None)


async def broadcast_state(app):
    await broadcast_text(app, json.dumps(dict(app.state_doc(), t="state")))


async def ws_handler(request):
    app = request.app["lumen"]
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    client = {"dmx": False, "role": "volunteer", "token": None}
    app.clients[ws] = client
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
            cmd = str(data.get("cmd", ""))
            if cmd == "dmx.subscribe":
                client["dmx"] = bool(data.get("args", {}).get("on"))
                res = {"ok": True}
            else:
                res = await handle_cmd(app, cmd, data.get("args") or {}, client)
            await ws.send_str(json.dumps({**res, "t": "ack", "rid": data.get("id"), "role": client["role"]}))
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
        prev = prev_dmx = None
        while True:
            await asyncio.sleep(1 / 15)
            if not app.clients:
                continue
            text = json.dumps(app.live_doc())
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
                with app.lock:
                    app._sync_follow(time.monotonic())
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


def make_web_app(lumen, lan):
    app = web.Application(middlewares=[guard])
    app["lumen"] = lumen
    app["lan"] = lan

    async def shutdown(app_):
        for ws in list(lumen.clients):
            await ws.close()

    async def cleanup(app_):
        lumen.follower.stop()
        lumen.output.stop()
        with lumen.lock:
            lumen.show.save()

    app.on_shutdown.append(shutdown)
    app.on_cleanup.append(cleanup)
    app.cleanup_ctx.append(background)
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/api/status", api_status)
    app.router.add_get("/api/state", api_state)
    app.router.add_get("/api/dmx", api_dmx)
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
