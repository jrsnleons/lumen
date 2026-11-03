"""Server and persistence tests: HTTP and WebSocket round trips in practice mode, a throwaway data folder."""
import asyncio
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

import defaults  # noqa: E402
import server  # noqa: E402
import show as showmod  # noqa: E402

V1_SHOW = {
    "version": 1,
    "groups": [],
    "looks": [
        {"id": "warm-worship", "key": "warm-worship", "name": "Warm Worship", "fade": None,
         "groups": {"center": {"level": 0.5, "color": "#ff0000", "white": 0.0}, "sides": {"level": 0.5, "color": "#ff0000", "white": 0.0}, "floor": {"level": 0.5, "color": "#ff0000", "white": 0.0}}},
        {"id": "ucafe", "name": "Cafe", "fade": None, "groups": {"center": {"level": 0.9, "color": "#00ff00", "white": 0.2}, "sides": {"level": 0.9, "color": "#00ff00", "white": 0}, "floor": {"level": 0.9, "color": "#00ff00", "white": 0}}},
    ],
    "sequences": [{"id": "sunday", "name": "Sunday service", "steps": [
        {"id": "s1", "name": "Walk-in", "look_id": "warm-worship", "fade": 4.0, "follow": False, "hold": 0.0, "effect": None},
        {"id": "s2", "name": "Worship", "look_id": "ucafe", "fade": 3.0, "follow": True, "hold": 5.0, "effect": None}]}],
    "effects": {}, "settings": {"output": "sim", "bpm": 90.0, "transition": 3.0, "manual_fade": 0.5, "fade_curve": "smooth", "camera_host": "1.2.3.4"},
    "last": {"look_id": "ucafe", "master": 0.7, "sequence_id": "sunday"},
}


class PersistenceTests(unittest.TestCase):
    def test_atomic_save_and_reload(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "show.json")
            s = showmod.Show.load(path)
            s.data["settings"]["bpm"] = 99.0
            s.save()
            self.assertFalse(os.path.exists(path + ".tmp"))
            self.assertEqual(showmod.Show.load(path).data["settings"]["bpm"], 99.0)

    def test_unreadable_file_is_kept_aside(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "show.json")
            with open(path, "w") as f:
                f.write("{not json")
            s = showmod.Show.load(path)
            self.assertEqual(s.data["version"], 2)
            self.assertTrue(any(n.startswith("show.json.unreadable") for n in os.listdir(d)))

    def test_v1_show_is_migrated_and_backed_up(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "show.json")
            with open(path, "w") as f:
                json.dump(V1_SHOW, f)
            s = showmod.Show.load(path)
            data = s.data
            self.assertEqual(s.migrated_from, 1)
            self.assertTrue(os.path.exists(os.path.join(d, "show.v1.json")))
            self.assertEqual(data["version"], 2)
            ids = [l["id"] for l in data["palettes"]["looks"]]
            self.assertIn("ucafe", ids)
            cafe = next(l for l in data["palettes"]["looks"] if l["id"] == "ucafe")
            self.assertEqual(sorted(p for b in cafe["blocks"] for p in b["pars"]), sorted(defaults.group_pars("all")))
            warm = next(l for l in data["palettes"]["looks"] if l["id"] == "warm-worship")
            self.assertEqual(warm["blocks"][0]["colour"]["hex"], "#ff0000")
            cues = data["cuelists"][0]["cues"]
            self.assertEqual([c["name"] for c in cues], ["Walk-in", "Worship"])
            self.assertEqual(cues[1]["trigger"], {"mode": "follow", "wait": 5.0, "at": "09:00:00"})
            self.assertEqual(cues[1]["items"], [{"look": "ucafe"}])
            self.assertEqual(data["settings"]["transition"], 3.0)
            self.assertEqual(data["settings"]["curve"], "smooth")
            self.assertEqual(data["settings"]["programmer_fade"], 0.5)
            self.assertEqual(data["last"]["look"], "look-ucafe")
            self.assertEqual(data["last"]["master"], 0.7)
            self.assertNotIn("camera_host", data["settings"])
            self.assertTrue(any(b and b["id"] == "look-ucafe" for p in data["pages"] for b in p["slots"]))
            s.save()
            again = showmod.Show.load(path)
            self.assertIsNone(again.migrated_from)

    def test_repair_fills_gaps(self):
        base = defaults.default_show()
        broken = {"version": 2, "pages": [{"id": "x", "name": "x", "slots": [None]}], "settings": {"transition": "banana"}}
        fixed = showmod.repair(broken, base)
        self.assertEqual(len(fixed["pages"][0]["slots"]), 32)
        self.assertEqual(fixed["settings"]["transition"], base["settings"]["transition"])
        self.assertEqual(len(fixed["executors"]), 8)


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.lumen = server.App(self.dir.name, mode_override="sim")
        self.lumen.output.start()
        self.client = TestClient(TestServer(server.make_web_app(self.lumen, False)))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        self.dir.cleanup()

    async def cmd(self, name, **args):
        r = await self.client.post("/api/cmd", json={"cmd": name, "args": args})
        return r.status, await r.json()

    async def test_state_and_status(self):
        r = await self.client.get("/api/state")
        doc = await r.json()
        self.assertEqual(len(doc["rig"]["pars"]), 19)
        self.assertEqual(len(doc["rig"]["units"]), 3)
        self.assertEqual(len(doc["executors"]), 8)
        self.assertNotIn("pin", doc["settings"])
        r = await self.client.get("/api/status")
        st = await r.json()
        self.assertTrue(st["online"])
        self.assertIn("look", st)

    async def test_three_click_sides_chase_while_centre_holds_warm(self):
        await self.cmd("quick.look", id="warm-worship", fade=0)
        await asyncio.sleep(0.15)
        _, base = await (await self.client.get("/api/dmx")).json(), None
        await self.cmd("select.group", id="sides")
        s, res = await self.cmd("prog.palette", kind="motion", id="m-sides-chase")
        self.assertEqual(s, 200, res)
        s, res = await self.cmd("record")
        self.assertEqual(s, 200, res)
        self.assertTrue(res["id"])
        state = await (await self.client.get("/api/state")).json()
        btn = next(b for p in state["pages"] for b in p["slots"] if b and b["id"] == res["id"])
        self.assertEqual(btn["name"], "Sides · Warm to Rose chase")
        self.assertEqual(btn["priority"], "normal")
        seen = set()
        for _ in range(30):
            await asyncio.sleep(0.1)
            ch = (await (await self.client.get("/api/dmx")).json())["channels"]
            seen.add(tuple(ch[16:20]))
            self.assertEqual(ch[0:5], [204, 255, 154, 60, 128])
            self.assertEqual(ch[32:36], [140, 255, 106, 30])
        self.assertGreater(len(seen), 3, "sides should be moving")
        live = (await (await self.client.get("/api/state")).json())["live"]
        self.assertTrue(live["prog"]["empty"])

    async def test_quick_group_goes_through_programmer_and_mixes_with_playbacks(self):
        await self.cmd("quick.look", id="cool-white", fade=0)
        await self.cmd("quick.group", id="sides", hex="#ff0000", white=0)
        await self.cmd("quick.group", id="sides", level=0.5)
        await asyncio.sleep(0.15)
        ch = (await (await self.client.get("/api/dmx")).json())["channels"]
        self.assertEqual(ch[16:20], [128, 255, 0, 0])
        self.assertEqual(ch[0], 255)
        live = (await (await self.client.get("/api/state")).json())["live"]
        self.assertFalse(live["prog"]["empty"])
        await self.cmd("quick.group", id="sides", on=False)
        await asyncio.sleep(0.15)
        self.assertEqual((await (await self.client.get("/api/dmx")).json())["channels"][16], 0)
        await self.cmd("quick.group", id="sides", on=True)
        await asyncio.sleep(0.15)
        self.assertEqual((await (await self.client.get("/api/dmx")).json())["channels"][16], 128)
        await self.cmd("quick.release", id="sides")
        await asyncio.sleep(2.4)
        self.assertEqual((await (await self.client.get("/api/dmx")).json())["channels"][16:20], [255, 255, 255, 255])

    async def test_quick_look_drops_hand_changes(self):
        await self.cmd("quick.group", id="floor", hex="#00ff00", white=0, level=1.0)
        await self.cmd("quick.look", id="chill", fade=0)
        await asyncio.sleep(0.2)
        live = (await (await self.client.get("/api/state")).json())["live"]
        self.assertTrue(live["prog"]["empty"])

    async def test_strobe_needs_confirmation_and_never_writes_locked_channels(self):
        s, res = await self.cmd("live.press", id="strobe-all")
        self.assertEqual(s, 400)
        self.assertIn("confirm", res["error"].lower())
        s, res = await self.cmd("live.press", id="strobe-all", confirm_strobe=True)
        self.assertEqual(s, 200)
        for _ in range(12):
            await asyncio.sleep(0.05)
            ch = (await (await self.client.get("/api/dmx")).json())["channels"]
            for n in (6, 7, 21, 22, 38, 39):
                self.assertEqual(ch[n - 1], 0)
        s, res = await self.cmd("fader.set", ch=6, value=255)
        self.assertEqual(s, 400)

    async def test_websocket_roles(self):
        async with self.client.ws_connect("/ws") as ws:
            first = json.loads((await ws.receive()).data)
            self.assertEqual(first["t"], "state")
            await ws.send_json({"cmd": "setup.mode", "args": {"mode": "individual"}, "id": 1})
            ack = await self._ack(ws, 1)
            self.assertFalse(ack["ok"])
            self.assertIn("Unlock", ack["error"])
            await ws.send_json({"cmd": "master", "args": {"value": 0.4}, "id": 2})
            self.assertTrue((await self._ack(ws, 2))["ok"])
            await ws.send_json({"cmd": "live.press", "args": {"id": "mv-m-wave"}, "id": 3})
            self.assertFalse((await self._ack(ws, 3))["ok"])
            await ws.send_json({"cmd": "live.press", "args": {"id": "look-chill"}, "id": 4})
            self.assertTrue((await self._ack(ws, 4))["ok"])
            await ws.send_json({"cmd": "mode.unlock", "args": {"pin": "1234"}, "id": 5})
            self.assertFalse((await self._ack(ws, 5))["ok"])
            await ws.send_json({"cmd": "mode.unlock", "args": {"hold": True}, "id": 6})
            ack = await self._ack(ws, 6)
            self.assertEqual(ack["role"], "operator")
            token = ack["token"]
            await ws.send_json({"cmd": "setup.mode", "args": {"mode": "individual"}, "id": 7})
            self.assertTrue((await self._ack(ws, 7))["ok"])
            await ws.send_json({"cmd": "mode.lock", "args": {}, "id": 8})
            self.assertEqual((await self._ack(ws, 8))["role"], "volunteer")
        async with self.client.ws_connect("/ws") as ws:
            await ws.send_json({"cmd": "hello", "args": {"token": token}, "id": 1})
            self.assertEqual((await self._ack(ws, 1))["role"], "volunteer", "token was revoked by the lock")

    async def test_pin_unlock(self):
        await self.cmd("setup.settings", pin="4321")
        async with self.client.ws_connect("/ws") as ws:
            await ws.send_json({"cmd": "mode.unlock", "args": {"pin": "1111"}, "id": 1})
            self.assertFalse((await self._ack(ws, 1))["ok"])
            await ws.send_json({"cmd": "mode.unlock", "args": {"pin": "4321"}, "id": 2})
            self.assertEqual((await self._ack(ws, 2))["role"], "operator")

    async def _ack(self, ws, i):
        for _ in range(50):
            msg = json.loads((await ws.receive()).data)
            if msg.get("t") == "ack" and msg.get("rid") == i:
                return msg
        self.fail("no ack")

    async def test_cuelist_go_and_edit(self):
        s, res = await self.cmd("cue.go")
        self.assertEqual(s, 200)
        live = (await (await self.client.get("/api/state")).json())["live"]
        self.assertEqual(live["cuelists"]["sunday"]["index"], 0)
        s, res = await self.cmd("cue.save", cue={"name": "Extra", "number": 6, "trigger": {"mode": "bogus"}})
        self.assertEqual(s, 400)
        s, res = await self.cmd("cue.save", cue={"name": "Extra", "number": 6, "trigger": {"mode": "time", "at": "10:30:00"}, "items": [{"look": "chill"}]})
        self.assertEqual(s, 200)
        s, res = await self.cmd("cue.save", cue={"name": "Bad", "number": 7, "effects": [{"id": "x", "name": "x", "template": "strobe", "targets": ["c1"], "params": {}}]})
        self.assertEqual(s, 400)

    async def test_mode_switch_and_address_edit(self):
        s, res = await self.cmd("setup.mode", mode="individual")
        self.assertEqual(s, 200)
        state = await (await self.client.get("/api/state")).json()
        self.assertEqual(len(state["rig"]["units"]), 19)
        s, res = await self.cmd("setup.address", par="c2", address=3)
        self.assertEqual(s, 400)
        s, res = await self.cmd("setup.mode", mode="nonsense")
        self.assertEqual(s, 400)
        self.lumen.show.save()
        again = showmod.Show.load(os.path.join(self.dir.name, "show.json"))
        self.assertEqual(again.data["rig"]["mode"], "individual")

    async def test_status_json_is_written_for_the_statusline(self):
        await self.client.get("/")
        st = self.lumen.status_doc()
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
        import statusline
        line = statusline.format_line(dict(st, ts=__import__("time").time()), __import__("time").time())
        self.assertTrue(line.startswith("Lumen"))

    async def test_foreign_origin_is_blocked(self):
        r = await self.client.post("/api/cmd", json={"cmd": "master", "args": {"value": 0}}, headers={"Origin": "http://evil.example"})
        self.assertEqual(r.status, 403)


if __name__ == "__main__":
    unittest.main()
