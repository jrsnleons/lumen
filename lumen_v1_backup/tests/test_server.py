"""Server tests: HTTP and WebSocket round trips in practice (simulator) mode, with a throwaway data folder."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

import server  # noqa: E402


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp()
        self.lumen = server.App(self.tmp, mode_override="sim")
        self.client = TestClient(TestServer(server.make_web_app(self.lumen, lan=False)))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def cmd(self, command, **args):
        r = await self.client.post("/api/cmd", json={"cmd": command, "args": args})
        return r.status, await r.json()

    async def test_status_shape(self):
        r = await self.client.get("/api/status")
        s = await r.json()
        for k in ("online", "look", "effect", "master", "blackout", "mode", "ts"):
            self.assertIn(k, s)
        self.assertTrue(s["online"])
        self.assertEqual(s["mode"], "sim")

    async def test_index_and_static_files_are_served(self):
        for path in ("/", "/css/app.css", "/js/main.js", "/js/views/home.js"):
            r = await self.client.get(path)
            self.assertEqual(r.status, 200, path)

    async def test_blackout_and_master_show_in_status(self):
        await self.cmd("master", value=0.4)
        await self.cmd("blackout", on=True)
        s = await (await self.client.get("/api/status")).json()
        self.assertEqual(s["master"], 40)
        self.assertTrue(s["blackout"])

    async def test_strobe_needs_confirmation(self):
        status, body = await self.cmd("effect.start", type="strobe")
        self.assertEqual(status, 400)
        self.assertIn("confirmation", body["error"])
        status, body = await self.cmd("effect.start", type="strobe", confirm_strobe=True)
        self.assertEqual(status, 200)
        self.assertEqual((await (await self.client.get("/api/status")).json())["effect"], "Strobe")

    async def test_save_look_then_delete(self):
        await self.cmd("group", id="center", color="#123456", level=0.5)
        status, body = await self.cmd("look.save", name="Test look")
        self.assertEqual(status, 200)
        look = next(l for l in self.lumen.show.data["looks"] if l["id"] == body["new_id"])
        self.assertEqual(look["groups"]["center"]["color"], "#123456")
        self.assertEqual(look["groups"]["center"]["level"], 0.5)
        status, _ = await self.cmd("look.delete", id=body["new_id"])
        self.assertEqual(status, 200)
        self.assertFalse([l for l in self.lumen.show.data["looks"] if l["id"] == body["new_id"]])

    async def test_empty_name_is_refused_in_plain_words(self):
        status, body = await self.cmd("look.save", name="  ")
        self.assertEqual(status, 400)
        self.assertEqual(body["error"], "Give it a name first.")

    async def test_other_sites_and_hostnames_are_blocked(self):
        r = await self.client.post("/api/cmd", json={"cmd": "blackout"}, headers={"Origin": "http://evil.example"})
        self.assertEqual(r.status, 403)
        r = await self.client.get("/api/status", headers={"Host": "evil.example:8080"})
        self.assertEqual(r.status, 403)

    async def test_websocket_state_live_and_ack_ids_survive_commands_that_return_ids(self):
        ws = await self.client.ws_connect("/ws")
        seen = set()
        for _ in range(2):
            seen.add((await ws.receive_json())["t"])
        self.assertEqual(seen, {"state", "live"})
        await ws.send_json({"id": 41, "cmd": "look.save", "args": {"name": "Via socket"}})
        while True:
            m = await ws.receive_json()
            if m["t"] == "ack":
                break
        self.assertEqual(m["id"], 41)
        self.assertTrue(m["ok"])
        self.assertIn("new_id", m)
        await ws.close()

    async def test_camera_is_gone(self):
        r = await self.client.get("/api/camera.jpg")
        self.assertEqual(r.status, 404)
        status, _ = await self.cmd("setup.settings", camera_host="localhost")
        self.assertEqual(status, 200)
        self.assertNotIn("camera_host", self.lumen.show.data["settings"])

    async def test_settings_persist_to_disk(self):
        await self.cmd("setup.settings", lan=True)
        self.lumen.show.save()
        from show import Show
        self.assertTrue(Show.load(os.path.join(self.tmp, "show.json")).data["settings"]["lan"])


if __name__ == "__main__":
    unittest.main()
