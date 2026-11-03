"""Moving looks: the factory presets, recall and stop, the speed control, and adding them to an older show."""
import asyncio
import copy
import json
import os
import tempfile
import unittest

from helpers import Clock, defaults, make

import effects as fxm
import server
import show as showmod
from aiohttp.test_utils import TestClient, TestServer

IDS = [m["id"] for m in defaults.MOVING_LOOKS]
PB = {m["id"]: "ml-" + m["id"] for m in defaults.MOVING_LOOKS}


def cycle_seconds(e, pbid):
    fx = e.pbs[pbid].d["effects"][0]
    return 1.0 / fxm.cycles_per_second(fx["template"], fx["params"], e.bpm, 1.0)


def settle(e, pbid, mode_seconds=0.0):
    """Activate with no fade and run past the effect fade-in so the look is fully on."""
    e.activate(pbid, 1000.0, fade=0.0)
    c = Clock(e, 1000.0)
    c.run(4.0, 0.1)
    return c


class PresetTests(unittest.TestCase):
    def test_between_eight_and_ten_presets_with_the_agreed_names(self):
        names = [m["name"] for m in defaults.MOVING_LOOKS]
        self.assertTrue(8 <= len(names) <= 10)
        for n in ("Gentle Breathe", "Ocean Drift", "Sunrise", "Worship Glow", "Holy Spirit", "Candlelight", "Altar Call", "Celebration", "Praise Party", "Christmas"):
            self.assertIn(n, names)

    def test_every_preset_loads_as_a_volunteer_button_in_the_moving_frame(self):
        show = defaults.default_show()
        found = {b["id"]: b for p in show["pages"] for b in p["slots"] if b}
        frame = next(f for f in show["frames"] if f["id"] == "moving-looks")
        self.assertTrue(frame["exclusive"])
        for pid in PB.values():
            b = found[pid]
            self.assertEqual((b["kind"], b["priority"], b["frame"], b["volunteer"]), ("moving", "normal", "moving-looks", True))
            self.assertTrue(b["effects"] and b["items"] and len(b["swatch"]) == 3)
            for fx in b["effects"]:
                self.assertNotEqual(fxm.TEMPLATES[fx["template"]]["kind"], "strobe")
                self.assertEqual(fx["params"]["speed_group"], "A")
        self.assertEqual(len(PB), len(set(PB.values())))

    def test_each_preset_has_motion_palettes(self):
        pal = {p["id"]: p for p in defaults.default_palettes()["motion"]}
        for m in defaults.MOVING_LOOKS:
            b = defaults.moving_button(m)
            for i, fx in enumerate(b["effects"]):
                p = pal[f"m-ml-{m['id']}-{i}"]
                self.assertEqual((p["template"], p["params"]), (fx["template"], fx["params"]))

    def test_renders_in_both_modes_without_strobe_or_program_channels_and_moves(self):
        for mode in ("grouped", "individual"):
            for mid, pbid in PB.items():
                with self.subTest(mode=mode, look=mid):
                    e = make(mode)
                    locked = e.locked_channels()
                    c = settle(e, pbid)
                    quarter = cycle_seconds(e, pbid) / 4.0
                    a = bytes(e.render(c.t))
                    seen = [a]
                    t0 = c.t
                    for k in range(1, 9):
                        frames = c.run(quarter, 0.05)
                        seen.append(bytes(frames[-1]))
                        for f in frames:
                            for n in locked:
                                self.assertEqual(f[n], 0, f"channel {n}")
                            if mode == "grouped":
                                for n in (6, 7, 21, 22, 38, 39):
                                    self.assertEqual(f[n], 0)
                    self.assertGreater(len(set(seen)), 1, "output never changed")
                    self.assertNotEqual(seen[0], seen[1], "no change after a quarter cycle")

    def test_no_light_flashes_faster_than_three_times_a_second(self):
        for mode in ("grouped", "individual"):
            for mid, pbid in PB.items():
                e = make(mode)
                c = settle(e, pbid)
                frames = c.run(6.0, 0.05)
                for u in e.units:
                    ch = u["address"]
                    vals = [f[ch] for f in frames]
                    turns = sum(1 for i in range(1, len(vals) - 1) if (vals[i] - vals[i - 1]) * (vals[i + 1] - vals[i]) < 0 and abs(vals[i] - vals[i - 1]) > 20)
                    self.assertLess(turns / 6.0, 3.0, f"{mode} {mid} {u['id']}")

    def test_individual_mode_spreads_the_motion_across_lights(self):
        e = make("individual")
        settle(e, PB["ocean-drift"])
        cols = {tuple(round(v, 2) for v in e.final[p][1:4]) for p in ("c1", "c4", "c8")}
        self.assertGreater(len(cols), 1)

    def test_grouped_mode_still_shows_a_wave_between_its_three_units(self):
        e = make("grouped")
        settle(e, PB["celebration"])
        cols = {tuple(round(v, 2) for v in e.final[p][1:4]) for p in ("c1", "l1", "u1")}
        self.assertEqual(len(cols), 3)


class OrderTieBreakTests(unittest.TestCase):
    def test_lights_at_the_same_x_are_ordered_top_to_bottom(self):
        p = fxm.clean_params("rainbow", {"spread": 360, "order": "ltr"})
        off = fxm.unit_offsets([("a", 0.5, 0.12), ("b", 0.5, 0.5), ("c", 0.5, 0.88)], p)
        self.assertLess(off["a"], off["b"])
        self.assertLess(off["b"], off["c"])
        rev = fxm.unit_offsets([("a", 0.5, 0.12), ("b", 0.5, 0.5), ("c", 0.5, 0.88)], fxm.clean_params("rainbow", {"spread": 360, "order": "rtl"}))
        self.assertGreater(rev["a"], rev["c"])

    def test_two_value_units_behave_as_before(self):
        p = fxm.clean_params("rainbow", {"spread": 360})
        self.assertEqual(set(fxm.unit_offsets([("a", 0.5), ("b", 0.5)], p).values()), {0.0})


class RecallTests(unittest.TestCase):
    def test_recall_replaces_the_previous_moving_look(self):
        e = make("grouped", transition=0.0)
        e.activate(PB["ocean-drift"], 1000.0, fade=0.0)
        e.activate(PB["sunrise"], 1001.0, fade=0.0)
        self.assertFalse(e.pbs[PB["ocean-drift"]].active)
        self.assertTrue(e.pbs[PB["sunrise"]].active)
        self.assertEqual(e.moving_active(), [PB["sunrise"]])

    def test_recall_across_pages_with_a_fade_crossfades_then_drops_the_old_one(self):
        e = make("grouped", transition=2.0)
        e.activate(PB["ocean-drift"], 1000.0, fade=0.0)
        c = Clock(e, 1000.0)
        c.run(1.0)
        e.activate(PB["christmas"], c.t)
        self.assertTrue(e.pbs[PB["ocean-drift"]].active)
        c.run(2.5)
        self.assertFalse(e.pbs[PB["ocean-drift"]].active)
        self.assertTrue(e.pbs[PB["christmas"]].active)

    def test_stop_returns_to_the_static_look(self):
        for mode in ("grouped", "individual"):
            e = make(mode, transition=1.0)
            e.activate("look-warm-worship", 1000.0, fade=0.0)
            c = Clock(e, 1000.0)
            still = bytes(c.run(0.5)[-1])
            e.activate(PB["ocean-drift"], c.t, fade=0.0)
            c.run(5.0)
            self.assertNotEqual(bytes(e.render(c.t)), still)
            e.stop_moving(c.t, 1.0)
            c.run(1.5)
            self.assertEqual(bytes(e.render(c.t)), still, mode)
            self.assertEqual(e.moving_active(), [])
            self.assertFalse(e.pbs[PB["ocean-drift"]].active)

    def test_stop_fades_over_the_given_time_not_instantly(self):
        e = make("grouped")
        e.activate("look-warm-worship", 1000.0, fade=0.0)
        e.activate(PB["gentle-breathe"], 1000.0, fade=0.0)
        c = Clock(e, 1000.0)
        c.run(3.0)
        e.stop_moving(c.t, 4.0)
        c.run(1.0)
        self.assertTrue(e.pbs[PB["gentle-breathe"]].active)
        c.run(4.0)
        self.assertFalse(e.pbs[PB["gentle-breathe"]].active)


class SpeedTests(unittest.TestCase):
    def clock_after(self, speed, seconds=4.0):
        e = make("grouped")
        e.set_speed(a=speed)
        e.activate(PB["ocean-drift"], 1000.0, fade=0.0)
        c = Clock(e, 1000.0)
        c.run(seconds)
        return next(iter(e.pbs[PB["ocean-drift"]].fx.values())).clock

    def test_speed_scales_the_rate_of_every_preset_effect(self):
        normal = self.clock_after(1.0)
        self.assertAlmostEqual(self.clock_after(0.5), normal * 0.5, places=2)
        self.assertAlmostEqual(self.clock_after(2.0), normal * 2.0, places=2)

    def test_speed_scales_tempo_synced_presets_too(self):
        def run(speed):
            e = make("grouped")
            e.set_speed(a=speed)
            e.activate(PB["praise-party"], 1000.0, fade=0.0)
            c = Clock(e, 1000.0)
            c.run(3.0)
            return next(iter(e.pbs[PB["praise-party"]].fx.values())).clock
        self.assertAlmostEqual(run(2.0), run(1.0) * 2.0, places=2)

    def test_praise_party_is_tempo_synced_with_a_free_rate_fallback(self):
        fx = defaults.moving_button(next(m for m in defaults.MOVING_LOOKS if m["id"] == "praise-party"))["effects"]
        self.assertEqual(fx[0]["params"]["rate"]["mode"], "tempo")
        self.assertEqual(fx[0]["params"]["rate"]["beats"], 2.0)
        self.assertGreater(fx[0]["params"]["rate"]["seconds"], 0)
        self.assertEqual(fx[1]["params"]["rate"]["beats"], 1.0)


class MigrationTests(unittest.TestCase):
    def old_show(self):
        """A show as saved before moving looks existed."""
        d = copy.deepcopy(defaults.default_show())
        d.pop("builtins_added")
        d["frames"] = [f for f in d["frames"] if f["id"] != "moving-looks"]
        d["palettes"]["motion"] = [p for p in d["palettes"]["motion"] if not p["id"].startswith("m-ml-")]
        for p in d["pages"]:
            p["slots"] = [b if b and not b["id"].startswith("ml-") else None for b in p["slots"]]
        sunday = d["pages"][0]["slots"]
        for i in range(24, 32):
            sunday[i] = None
        for i, m in enumerate(defaults.default_motion()[:6]):
            sunday[8 + i] = next(b for b in copy.deepcopy(defaults.default_pages()[0]["slots"]) if b and b["id"] == "mv-" + m["id"])
        return d

    def test_old_show_gains_every_preset_and_keeps_user_data(self):
        old = self.old_show()
        old["palettes"]["colour"].append({"id": "mine", "name": "Mine", "hex": "#123456", "white": 0.0})
        old["pages"][1]["slots"][0] = {"id": "user1", "name": "My button", "kind": "live", "priority": "normal", "items": [], "effects": [], "htp": False,
                                        "frame": None, "fade": None, "release": 2.0, "momentary": False, "volunteer": False}
        old["cuelists"][0]["name"] = "My service"
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "show.json")
            with open(path, "w") as f:
                json.dump(old, f)
            s = showmod.Show.load(path)
            data = s.data
            ids = {b["id"] for p in data["pages"] for b in p["slots"] if b}
            for pid in PB.values():
                self.assertIn(pid, ids)
            self.assertIn("user1", ids)
            self.assertTrue(all(("mv-" + m["id"]) in ids for m in defaults.default_motion()[:6]))
            self.assertEqual(data["cuelists"][0]["name"], "My service")
            self.assertIn("mine", [c["id"] for c in data["palettes"]["colour"]])
            self.assertTrue(any(f["id"] == "moving-looks" for f in data["frames"]))
            mids = {p["id"] for p in data["palettes"]["motion"]}
            self.assertTrue(all(f"m-ml-{m['id']}-0" in mids for m in defaults.MOVING_LOOKS))
            row2 = [b["id"] for b in data["pages"][0]["slots"][8:16]]
            self.assertEqual(row2, [PB[i] for i in IDS[:8]])
            from engine import Engine
            Engine(data)

    def test_old_show_with_a_custom_row_two_keeps_it_and_uses_free_slots(self):
        old = self.old_show()
        old["pages"][0]["slots"][14] = {"id": "user2", "name": "Mine", "kind": "live", "priority": "normal", "items": [], "effects": [], "htp": False,
                                         "frame": "moving", "fade": None, "release": 2.0, "momentary": False, "volunteer": False}
        data = showmod.repair(old, defaults.default_show())
        slots = data["pages"][0]["slots"]
        self.assertEqual(slots[14]["id"], "user2")
        self.assertTrue(slots[8]["id"].startswith("mv-m-"))
        placed = [b["id"] for b in slots[24:32] if b]
        self.assertEqual(len(placed), 7)
        self.assertTrue(all(b.startswith("ml-") for b in placed))
        self.assertEqual(slots[15]["id"], PB["celebration"])
        self.assertTrue(all(slots[i]["id"].startswith("mv-m-") for i in range(8, 14)))

    def test_deleted_preset_does_not_come_back_and_load_is_stable(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "show.json")
            s = showmod.Show.load(path)
            for p in s.data["pages"]:
                p["slots"] = [None if b and b["id"] == PB["sunrise"] else b for b in p["slots"]]
            s.save()
            again = showmod.Show.load(path)
            ids = [b["id"] for p in again.data["pages"] for b in p["slots"] if b]
            self.assertNotIn(PB["sunrise"], ids)
            self.assertEqual(len(ids), len(set(ids)))
            before = json.dumps(again.data, sort_keys=True)
            again.save()
            self.assertEqual(json.dumps(showmod.Show.load(path).data, sort_keys=True), before)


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

    async def test_press_speed_and_stop_commands(self):
        _, r = await self.cmd("quick.look", id="warm-worship", fade=0)
        self.assertTrue(r["ok"])
        _, r = await self.cmd("live.press", id=PB["ocean-drift"], fade=0)
        self.assertTrue(r["ok"])
        e = self.lumen.engine
        self.assertEqual(e.moving_active(), [PB["ocean-drift"]])
        for word, v in (("slow", 0.5), ("normal", 1.0), ("fast", 2.0)):
            _, r = await self.cmd("moving.speed", value=word)
            self.assertTrue(r["ok"])
            self.assertEqual(e.speed_a, v)
        _, r = await self.cmd("moving.speed", value="warp")
        self.assertFalse(r["ok"])
        _, r = await self.cmd("moving.stop", fade=0)
        self.assertTrue(r["ok"])
        await asyncio.sleep(0.2)
        self.assertEqual(e.moving_active(), [])

    async def test_stop_uses_the_transition_time_by_default(self):
        await self.cmd("transition", transition=3)
        await self.cmd("live.press", id=PB["gentle-breathe"], fade=0)
        await self.cmd("moving.stop")
        pb = self.lumen.engine.pbs[PB["gentle-breathe"]]
        self.assertTrue(pb.releasing)
        self.assertAlmostEqual(pb.w.dur, 3.0)

    async def test_a_static_look_from_quick_stops_the_moving_look(self):
        await self.cmd("live.press", id=PB["sunrise"], fade=0)
        await self.cmd("quick.look", id="cool-white", fade=0)
        self.assertEqual(self.lumen.engine.moving_active(), [])

    async def test_volunteers_may_use_the_moving_controls(self):
        for c in ("moving.speed", "moving.stop", "live.press", "quick.look"):
            self.assertIn(c, server.VOLUNTEER_OK)
        client = {"role": "volunteer", "token": None}
        r = await server.handle_cmd(self.lumen, "moving.speed", {"value": "slow"}, client)
        self.assertTrue(r["ok"])
        r = await server.handle_cmd(self.lumen, "live.press", {"id": PB["celebration"]}, client)
        self.assertTrue(r["ok"])
        r = await server.handle_cmd(self.lumen, "moving.stop", {"fade": 0}, client)
        self.assertTrue(r["ok"])
        r = await server.handle_cmd(self.lumen, "effect.start", {"template": "breathe"}, client)
        self.assertFalse(r["ok"])


if __name__ == "__main__":
    unittest.main()
