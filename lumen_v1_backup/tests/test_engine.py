"""Engine tests. Run from the folder above lumen/:  .venv/bin/python -m unittest discover -s lumen/tests -v"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import defaults  # noqa: E402
from engine import Engine, effect_rate, strobe_hz  # noqa: E402
from output import classify_error  # noqa: E402
from show import Show, clean_group_config  # noqa: E402

DIM = {"center": 1, "sides": 17, "floor": 33}
SAFETY = (6, 7, 21, 22, 38, 39)


def make_engine(**settings):
    """An engine on factory defaults, except that fades are instant unless a test asks for them."""
    tmp = tempfile.mkdtemp()
    show = Show(os.path.join(tmp, "show.json"))
    show.data["settings"].update({"transition": 0.0, "blackout_in": 0.0}, **settings)
    return Engine(show), show


def look(engine, look_id, now=0.0, fade=0.0):
    engine.recall_look(look_id, fade, now)
    return engine.render(now)


class ChannelLayout(unittest.TestCase):
    def test_warm_worship_values_per_group(self):
        e, _ = make_engine()
        f = look(e, "warm-worship")
        # centre truss, address 1: dimmer, R, G, B, W
        self.assertEqual(f[1], round(0.8 * 255))
        self.assertEqual((f[2], f[3], f[4]), (0xff, 0x9a, 0x3c))
        self.assertEqual(f[5], round(0.5 * 255))
        # side pars, address 17: dimmer, R, G, B
        self.assertEqual(f[17], round(0.6 * 255))
        self.assertEqual((f[18], f[19], f[20]), (0xff, 0x7a, 0x28))
        # floor uplights, address 33
        self.assertEqual(f[33], round(0.55 * 255))
        self.assertEqual((f[34], f[35], f[36]), (0xff, 0x6a, 0x1e))
        self.assertEqual(f[37], round(0.2 * 255))

    def test_strobe_and_program_channels_stay_zero_everywhere(self):
        e, _ = make_engine()
        t = 0.0
        for look_id in [l["id"] for l in e.show.data["looks"]]:
            for kind in [None] + list(defaults.EFFECT_TYPES):
                look(e, look_id, t)
                if kind:
                    e.start_effect(kind, {"speed": 1.0}, t)
                else:
                    e.stop_effect()
                e.set_group("sides", color="#ffffff", white=1.0)
                e.set_group("center", level=1.0, white=1.0)
                e.set_group("floor", level=1.0, white=1.0)
                for _ in range(30):
                    t += 0.025
                    f = e.render(t)
                    for ch in SAFETY:
                        self.assertEqual(f[ch], 0, f"channel {ch} not zero with {look_id}/{kind}")
                    self.assertFalse(any(f[40:]), "something wrote past channel 39")
                    self.assertFalse(any(f[:1]))
                e.release()
        e.set_master(1.0)

    def test_group_without_white_folds_white_into_rgb_and_leaves_unknown_channel_off(self):
        e, _ = make_engine()
        look(e, "chill")
        e.set_group("sides", color="#000000", white=1.0)
        f = e.render(1.0)
        self.assertGreater(f[18], 240)  # red
        self.assertGreater(f[19], 240)
        self.assertGreater(f[20], 200)
        self.assertEqual(f[21], 0)  # unknown channel
        self.assertEqual(f[22], 0)  # strobe / kill

    def test_dimmer_channels_follow_level(self):
        e, _ = make_engine()
        look(e, "party")
        e.set_group("floor", level=0.5)
        f = e.render(1.0)
        self.assertEqual(f[33], round(0.5 * 255))
        self.assertEqual(f[1], 255)


class MasterAndBlackout(unittest.TestCase):
    def test_master_scales_dimmers_not_colour(self):
        e, _ = make_engine()
        f = look(e, "party")
        full = (f[1], f[2], f[17], f[18])
        e.set_master(0.5)
        f = e.render(1.0)
        self.assertEqual(f[1], round(255 * 0.5))
        self.assertEqual(f[17], round(255 * 0.5))
        self.assertEqual((f[2], f[18]), (full[1], full[3]))

    def test_blackout_zeroes_everything_and_restores(self):
        e, _ = make_engine()
        look(e, "red-alert")
        e.set_blackout(True)
        self.assertFalse(any(e.render(1.0)))
        e.set_blackout(False)
        f = e.render(1.1)
        self.assertEqual((f[1], f[2]), (255, 255))

    def test_blackout_beats_master_effects_and_hand_edits(self):
        e, _ = make_engine()
        look(e, "party")
        e.start_effect("rainbow", {}, 0.0)
        e.set_group("center", level=1.0)
        e.set_blackout(True)
        for i in range(10):
            self.assertFalse(any(e.render(i * 0.1)))


class Crossfade(unittest.TestCase):
    def test_midpoint_is_halfway(self):
        e, _ = make_engine()
        a = look(e, "red-alert", 10.0)
        a = bytes(a)
        e.recall_look("chill", 2.0, 10.0)
        start = bytes(e.render(10.0))
        mid = bytes(e.render(11.0))
        end = bytes(e.render(12.0))
        self.assertEqual(start, a)
        b = bytes(look_after(e))
        self.assertEqual(end, b)
        for ch in (1, 2, 3, 4, 17, 18, 33, 34):
            self.assertAlmostEqual(mid[ch], (a[ch] + b[ch]) / 2, delta=1, msg=f"channel {ch}")

    def test_instant_recall_with_zero_fade(self):
        e, _ = make_engine()
        look(e, "red-alert", 0.0)
        e.recall_look("chill", 0.0, 1.0)
        self.assertEqual(e.render(1.0)[1], round(0.55 * 255))

    def test_recall_clears_hand_edits_and_fades_from_what_was_shown(self):
        e, _ = make_engine()
        look(e, "chill", 0.0)
        e.set_group("center", level=1.0)
        self.assertEqual(e.render(1.0)[1], 255)
        e.recall_look("chill", 2.0, 5.0)
        self.assertEqual(e.render(5.0)[1], 255)  # starts from the edited value
        self.assertAlmostEqual(e.render(6.0)[1], (255 + round(0.55 * 255)) / 2, delta=1)
        self.assertEqual(e.render(7.0)[1], round(0.55 * 255))
        self.assertFalse(e.status()["edited"])


def look_after(e):
    return e.render(100.0)


class Layers(unittest.TestCase):
    def test_hand_edit_wins_over_effect_and_release_restores(self):
        e, _ = make_engine()
        look(e, "chill")
        e.start_effect("rainbow", {"groups": ["sides", "center", "floor"]}, 0.0)
        e.set_group("center", color="#112233")
        for t in (0.5, 1.0, 1.5):
            f = e.render(t)
            self.assertEqual((f[2], f[3], f[4]), (0x11, 0x22, 0x33))
        e.release("center")
        f = e.render(2.0)
        self.assertNotEqual((f[2], f[3], f[4]), (0x11, 0x22, 0x33))

    def test_effect_only_touches_chosen_groups(self):
        e, _ = make_engine()
        look(e, "chill")
        base = bytes(e.render(0.0))
        e.start_effect("rainbow", {"groups": ["center"]}, 0.0)
        e.render(0.0)
        f = e.render(3.0)
        self.assertEqual(f[17:23], base[17:23])
        self.assertEqual(f[33:40], base[33:40])
        self.assertNotEqual(f[2:5], base[2:5])

    def test_off_group_can_be_turned_on_again(self):
        e, _ = make_engine()
        look(e, "party")
        e.set_group("center", on=False)
        self.assertEqual(e.render(1.0)[1], 0)
        e.set_group("center", on=True)
        self.assertEqual(e.render(1.1)[1], 255)

    def test_flash_identifies_one_group_even_in_blackout(self):
        e, _ = make_engine()
        look(e, "chill")
        e.set_blackout(True)
        e.flash("sides", 10.0)
        f = e.render(10.5)
        self.assertEqual((f[17], f[18], f[19], f[20]), (255, 255, 255, 255))
        self.assertEqual(f[1], 0)
        self.assertEqual(f[22], 0)
        self.assertEqual(e.render(13.0)[17], 0)


class Effects(unittest.TestCase):
    def setUp(self):
        self.e, _ = make_engine()
        look(self.e, "chill")

    def colours(self, f):
        return [tuple(f[a + 1:a + 4]) for a in (17, 1, 33)]  # sides, centre, floor

    def test_wave_without_delay_moves_groups_together(self):
        self.e.start_effect("wave", {"offset": 0.0, "fade": 1.0}, 0.0)
        self.e.render(0.0)
        cs = self.colours(self.e.render(2.0))
        self.assertEqual(cs[0], cs[1])
        self.assertEqual(cs[1], cs[2])

    def test_wave_delay_spreads_colours_across_groups_in_order(self):
        self.e.start_effect("wave", {"offset": 1.0, "fade": 1.0}, 0.0)
        self.e.render(0.0)
        cs = self.colours(self.e.render(0.5))
        self.assertEqual(len(set(cs)), 3)

    def test_rainbow_hue_spacing_follows_offset(self):
        import colorsys
        self.e.start_effect("rainbow", {"offset": 0.6}, 0.0)
        self.e.render(0.0)
        f = self.e.render(0.0)
        hues = [colorsys.rgb_to_hsv(*(c / 255 for c in col))[0] for col in self.colours(f)]
        step = 0.6 / 3
        self.assertAlmostEqual((hues[0] - hues[1]) % 1.0, step, delta=0.01)
        self.assertAlmostEqual((hues[1] - hues[2]) % 1.0, step, delta=0.01)

    def test_reverse_flips_which_group_leads(self):
        self.e.start_effect("rainbow", {"offset": 0.6, "reverse": False}, 0.0)
        a = self.colours(self.e.render(0.0))
        self.e.stop_effect()
        self.e.start_effect("rainbow", {"offset": 0.6, "reverse": True}, 0.0)
        b = self.colours(self.e.render(0.0))
        self.assertEqual(a[0], b[2])
        self.assertEqual(a[2], b[0])

    def test_chase_lights_one_group_at_a_time_in_order(self):
        self.e.start_effect("chase", {"speed": 0.5, "fade": 0.0}, 0.0)
        seen = []
        t = 0.0
        for _ in range(400):
            t += 0.025
            f = self.e.render(t)
            lit = [name for name, ch in (("sides", 17), ("center", 1), ("floor", 33)) if f[ch] > 0]
            self.assertLessEqual(len(lit), 1)
            if lit and (not seen or seen[-1] != lit[0]):
                seen.append(lit[0])
        self.assertGreaterEqual(len(seen), 4)
        self.assertEqual(seen[:3], ["sides", "center", "floor"])

    def test_pulse_dips_and_recovers(self):
        self.e.start_effect("pulse", {"depth": 1.0, "fade": 1.0, "speed": 0.5, "groups": ["center"]}, 0.0)
        levels = []
        t = 0.0
        for _ in range(600):
            t += 0.025
            levels.append(self.e.render(t)[1])
        self.assertLess(min(levels), 15)
        self.assertGreater(max(levels), round(0.55 * 255) - 5)

    def test_strobe_rate_is_capped_at_10_hz(self):
        self.assertLessEqual(strobe_hz({"speed": 1.0}, 100), 10.0)
        self.assertLessEqual(strobe_hz({"speed": 99.0}, 100), 10.0)
        self.assertLessEqual(strobe_hz({"sync": True}, 240), 10.0)
        self.e.set_bpm(100000)
        self.assertEqual(self.e.bpm, 240.0)
        self.assertLessEqual(effect_rate("strobe", {"sync": True}, 240.0, 3), 10.0)

    def test_strobe_flashes_dimmer_only_and_never_exceeds_10_per_second(self):
        self.e.start_effect("strobe", {"speed": 1.0}, 0.0)
        t = 0.0
        ons = 0
        prev = None
        for _ in range(40):  # one second at 40 frames per second
            t += 0.025
            f = self.e.render(t)
            self.assertEqual(f[6], 0)
            on = f[1] > 0
            if prev is not None and on and not prev:
                ons += 1
            prev = on
        self.assertLessEqual(ons, 10)
        self.assertGreaterEqual(ons, 8)

    def test_speed_change_does_not_jump_the_phase(self):
        self.e.start_effect("rainbow", {"speed": 0.1, "offset": 0.0}, 0.0)
        self.e.render(0.0)
        a = tuple(self.e.render(1.0)[2:5])
        self.e.set_effect_params("rainbow", {"speed": 1.0})
        b = tuple(self.e.render(1.025)[2:5])
        self.assertTrue(all(abs(x - y) < 40 for x, y in zip(a, b)))

    def test_bad_effect_params_are_clamped_or_rejected(self):
        self.e.start_effect("pulse", {"speed": 7, "colors": ["#fff", "#00ff00"], "groups": ["center", "nope"]}, 0.0)
        p = self.e.show.data["effects"]["pulse"]
        self.assertEqual(p["speed"], 1.0)
        self.assertEqual(p["groups"], ["center"])
        with self.assertRaises(ValueError):
            self.e.set_effect_params("pulse", {"colors": ["not-a-colour"]})


class Tempo(unittest.TestCase):
    def test_tap_tempo(self):
        e, _ = make_engine()
        for i in range(5):
            e.tap(i * 0.5)
        self.assertAlmostEqual(e.bpm, 120.0, delta=0.5)

    def test_long_gap_restarts_tapping(self):
        e, _ = make_engine()
        e.tap(0.0)
        e.tap(0.5)
        e.tap(10.0)
        e.tap(10.6)
        self.assertAlmostEqual(e.bpm, 100.0, delta=0.5)


class RunSheet(unittest.TestCase):
    def test_go_back_and_end(self):
        e, _ = make_engine()
        self.assertEqual(e.go(0.0)["name"], "Walk-in")
        self.assertEqual(e.go(1.0)["name"], "Worship")
        self.assertEqual(e.back(2.0)["name"], "Walk-in")
        with self.assertRaises(ValueError):
            e.back(3.0)
        for t in range(4):
            e.go(10 + t)
        self.assertEqual(e.seq_index, 4)
        with self.assertRaises(ValueError):
            e.go(20.0)

    def test_go_fades_to_the_step_look(self):
        e, _ = make_engine()
        e.go(0.0)
        e.render(0.0)
        self.assertEqual(e.render(10.0)[1], round(0.8 * 255))
        e.go(10.0)
        self.assertEqual(e.look_id, "sunset")

    def test_auto_follow_after_fade_plus_hold(self):
        e, show = make_engine()
        steps = show.data["sequences"][0]["steps"]
        steps[0].update(follow=True, hold=5.0, fade=2.0)
        e.go(0.0)
        e.render(6.9)
        self.assertEqual(e.seq_index, 0)
        e.render(7.1)
        self.assertEqual(e.seq_index, 1)

    def test_deleted_look_does_not_crash_auto_follow(self):
        e, show = make_engine()
        steps = show.data["sequences"][0]["steps"]
        steps[0].update(follow=True, hold=0.0, fade=0.0)
        steps[1]["look_id"] = "gone"
        e.go(0.0)
        e.render(1.0)  # must not raise
        self.assertEqual(e.seq_index, 0)


class Persistence(unittest.TestCase):
    def test_roundtrip_and_atomic_file(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "show.json")
        s = Show.load(path)
        self.assertTrue(s.dirty)
        s.data["looks"].append({"id": "x", "name": "Mine", "groups": {}})
        s.save()
        self.assertFalse(os.path.exists(path + ".tmp"))
        again = Show.load(path)
        self.assertEqual(again.data["looks"][-1]["name"], "Mine")
        self.assertEqual(len(again.data["looks"]), 9)

    def test_corrupt_file_is_kept_aside_and_defaults_return(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "show.json")
        with open(path, "w") as f:
            f.write("{not json")
        s = Show.load(path)
        self.assertEqual(len(s.data["looks"]), 8)
        self.assertTrue([n for n in os.listdir(tmp) if n.startswith("show.json.unreadable")])

    def test_old_file_missing_keys_gets_filled_in(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "show.json")
        with open(path, "w") as f:
            json.dump({"version": 1, "looks": [], "settings": {"lan": True}}, f)
        s = Show.load(path)
        self.assertEqual(len(s.data["groups"]), 3)
        self.assertTrue(s.data["settings"]["lan"])
        self.assertNotIn("camera_host", s.data["settings"])
        self.assertEqual(s.data["settings"]["transition"], 2.0)
        self.assertIn("strobe", s.data["effects"])


class GroupSetup(unittest.TestCase):
    def groups(self):
        return defaults.default_groups()

    def test_defaults_come_from_the_measured_rig(self):
        g = {x["id"]: x for x in self.groups()}
        self.assertEqual([g["center"]["address"], g["sides"]["address"], g["floor"]["address"]], [1, 17, 33])
        self.assertEqual(g["center"]["map"]["strobe"], 5)
        self.assertEqual(g["center"]["map"]["mode"], 6)
        self.assertIsNone(g["sides"]["map"]["white"])
        self.assertEqual(g["sides"]["map"]["other"], [4])
        self.assertEqual(g["floor"]["map"]["mode"], 6)

    def test_moving_a_group_onto_another_is_refused(self):
        gs = self.groups()
        with self.assertRaises(ValueError):
            clean_group_config({"address": 17, "map": gs[0]["map"]}, [gs[1], gs[2]])

    def test_colour_channel_cannot_sit_on_a_strobe_channel(self):
        gs = self.groups()
        bad = dict(gs[0]["map"], white=5)
        with self.assertRaises(ValueError):
            clean_group_config({"address": 1, "map": bad}, [gs[1], gs[2]])

    def test_address_out_of_range(self):
        gs = self.groups()
        with self.assertRaises(ValueError):
            clean_group_config({"address": 0, "map": gs[0]["map"]}, [])
        with self.assertRaises(ValueError):
            clean_group_config({"address": 510, "map": gs[0]["map"]}, [])

    def test_changing_address_moves_the_output(self):
        e, show = make_engine()
        look(e, "party")
        cfg = show.data["groups"][0]
        cfg["address"], _ = 101, None
        e.rebuild_groups()
        f = e.render(1.0)
        self.assertEqual(f[101], 255)
        self.assertEqual(f[1], 0)


class AdapterErrors(unittest.TestCase):
    def test_wedged_driver_is_recognised(self):
        self.assertEqual(classify_error(OSError("Could not configure port: (22, 'Invalid argument')")), "wedged")
        self.assertEqual(classify_error(Exception("termios.error: (22, 'Invalid argument')")), "wedged")

    def test_missing_and_busy(self):
        self.assertEqual(classify_error(FileNotFoundError(2, "No such file")), "no_adapter")
        self.assertEqual(classify_error(OSError(16, "Resource busy")), "busy")
        self.assertEqual(classify_error(RuntimeError("boom")), "error")


class StatusLine(unittest.TestCase):
    def test_lines(self):
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
        import statusline
        now = 1000.0
        ok = {"ts": now - 1, "online": True, "look": "Warm Worship", "effect": "Slow pulse", "master": 80, "blackout": False}
        self.assertEqual(statusline.format_line(ok, now), "Lumen ● Warm Worship · fx Slow pulse · 80%")
        self.assertEqual(statusline.format_line(dict(ok, effect=None), now), "Lumen ● Warm Worship · 80%")
        self.assertEqual(statusline.format_line(dict(ok, blackout=True), now), "Lumen ● BLACKOUT · 80%")
        self.assertEqual(statusline.format_line(dict(ok, online=False, effect=None), now), "Lumen ○ no adapter · Warm Worship · 80%")
        self.assertEqual(statusline.format_line(dict(ok, ts=now - 6), now), "Lumen: offline")
        self.assertEqual(statusline.format_line(None, now), "Lumen: offline")


if __name__ == "__main__":
    unittest.main()
