"""Engine tests: merging, priorities, fades, effects, cuelists, modes, safety. No hardware and no network."""
import unittest

from helpers import Clock, STROBE_PROGRAM_GROUPED, defaults, make

import curves
import effects as fxm
from engine import EngineError


def lit(e, par):
    return e.final[par]


class CurveTests(unittest.TestCase):
    def test_endpoints_and_named_shapes(self):
        for name in curves.NAMED:
            self.assertEqual(curves.ease(name, 0.0), 0.0)
            self.assertEqual(curves.ease(name, 1.0), 1.0)
        self.assertAlmostEqual(curves.ease("linear", 0.3), 0.3)
        self.assertAlmostEqual(curves.ease("smooth", 0.5), 0.5)
        self.assertLess(curves.ease("smooth", 0.25), 0.25)
        self.assertEqual(curves.ease("snap_start", 0.01), 1.0)
        self.assertEqual(curves.ease("snap_end", 0.99), 0.0)
        self.assertLess(curves.ease("ease_in", 0.5), 0.5)
        self.assertGreater(curves.ease("ease_out", 0.5), 0.5)

    def test_bezier_matches_known_css_ease(self):
        self.assertAlmostEqual(curves.ease([0.25, 0.1, 0.25, 1.0], 0.5), 0.8024, places=3)
        values = [curves.ease([0.7, 0.0, 0.3, 1.0], i / 20) for i in range(21)]
        self.assertEqual(values, sorted(values))

    def test_clean_curve_rejects_junk(self):
        with self.assertRaises(ValueError):
            curves.clean_curve("wobble")
        with self.assertRaises(ValueError):
            curves.clean_curve([1, 2, 3])
        self.assertEqual(curves.clean_curve({"bezier": [2, 0, 0.5, 1]})[0], 1.0)


class EffectMathTests(unittest.TestCase):
    def units(self, n=6):
        return [(f"u{i}", i / (n - 1)) for i in range(n)]

    def test_spread_is_degrees_per_step(self):
        p = fxm.clean_params("colour_chase", {"spread": 360})
        off = fxm.unit_offsets(self.units(), p)
        self.assertAlmostEqual(off["u1"] - off["u0"], 1 / 6)
        p = fxm.clean_params("colour_chase", {"spread": 0})
        self.assertEqual(set(fxm.unit_offsets(self.units(), p).values()), {0.0})

    def test_order_modes(self):
        ltr = fxm.unit_offsets(self.units(), fxm.clean_params("breathe", {"spread": 360, "order": "ltr"}))
        rtl = fxm.unit_offsets(self.units(), fxm.clean_params("breathe", {"spread": 360, "order": "rtl"}))
        self.assertLess(ltr["u0"], ltr["u5"])
        self.assertGreater(rtl["u0"], rtl["u5"])
        out = fxm.unit_offsets(self.units(), fxm.clean_params("breathe", {"spread": 360, "order": "centre_out"}))
        self.assertAlmostEqual(out["u2"], out["u3"])
        self.assertLess(out["u2"], out["u0"])
        inn = fxm.unit_offsets(self.units(), fxm.clean_params("breathe", {"spread": 360, "order": "outside_in"}))
        self.assertLess(inn["u0"], inn["u2"])

    def test_random_order_is_repeatable_and_shuffles(self):
        a = fxm.unit_offsets(self.units(), fxm.clean_params("breathe", {"spread": 360, "order": "random", "seed": 3}))
        b = fxm.unit_offsets(self.units(), fxm.clean_params("breathe", {"spread": 360, "order": "random", "seed": 3}))
        c = fxm.unit_offsets(self.units(), fxm.clean_params("breathe", {"spread": 360, "order": "random", "seed": 4}))
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertNotEqual(list(a.values()), sorted(a.values()))

    def test_wings_mirror_and_blocks_group(self):
        w = fxm.unit_offsets(self.units(), fxm.clean_params("breathe", {"spread": 360, "wings": 2}))
        self.assertAlmostEqual(w["u0"], w["u5"])
        self.assertAlmostEqual(w["u1"], w["u4"])
        w3 = fxm.unit_offsets(self.units(), fxm.clean_params("breathe", {"spread": 360, "wings": 3}))
        self.assertAlmostEqual(w3["u0"], w3["u2"])
        b = fxm.unit_offsets(self.units(), fxm.clean_params("breathe", {"spread": 360, "blocks": 3}))
        self.assertEqual(len(set(b.values())), 3)
        self.assertAlmostEqual(b["u0"], b["u1"])

    def test_direction_flips_travel(self):
        p = fxm.clean_params("breathe", {})
        fwd = fxm.phase(dict(p, direction="forward"), 0.25, 0.1)
        back = fxm.phase(dict(p, direction="back"), 0.25, 0.1)
        self.assertNotAlmostEqual(fwd % 1, back % 1)
        bounce = [fxm.phase(dict(p, direction="bounce"), c / 10, 0) for c in range(0, 21)]
        self.assertAlmostEqual(max(bounce), 1.0)
        self.assertAlmostEqual(bounce[-1], 0.0)

    def test_tempo_rate(self):
        p = fxm.clean_params("breathe", {"rate": {"mode": "tempo", "beats": 2}})
        self.assertAlmostEqual(fxm.cycles_per_second("breathe", p, 120.0), 1.0)
        self.assertAlmostEqual(fxm.cycles_per_second("breathe", p, 120.0, 2.0), 2.0)

    def test_smoothness_cuts_or_blends(self):
        cols = [(1, 0, 0, 0), (0, 0, 1, 0)]
        cut = fxm.clean_params("colour_cycle", {"smoothness": 0})
        soft = fxm.clean_params("colour_cycle", {"smoothness": 100})
        self.assertEqual(fxm.colour_value("colour_cycle", cut, 0.2, cols, 0, 1), (1, 0, 0, 0))
        mid = fxm.colour_value("colour_cycle", soft, 0.25, cols, 0, 1)
        self.assertTrue(0.0 < mid[0] < 1.0)

    def test_strobe_rate_is_capped_in_params_and_math(self):
        p = fxm.clean_params("strobe", {"rate": {"mode": "free", "seconds": 0.01}})
        self.assertGreaterEqual(p["rate"]["seconds"], 0.1)
        self.assertEqual(fxm.cycles_per_second("strobe", {"rate": {"mode": "tempo", "beats": 0.125}}, 240.0), 10.0)

    def test_colour_effect_needs_two_colours(self):
        with self.assertRaises(ValueError):
            fxm.clean_params("colour_chase", {"colours": [{"hex": "#ff0000"}]})


class MergeTests(unittest.TestCase):
    def test_home_is_dark_white(self):
        e = make()
        e.render(1.0)
        self.assertEqual(lit(e, "c1")[0], 0.0)

    def test_look_applies_to_groups(self):
        e = make()
        e.activate("look-warm-worship", 1.0, fade=0)
        e.render(1.0)
        e.render(1.1)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.8)
        self.assertAlmostEqual(lit(e, "l1")[0], 0.6)

    def test_programmer_beats_every_priority(self):
        e = make()
        e.activate("look-warm-worship", 1.0, fade=0)
        e.activate("flash-centre", 1.0, fade=0)
        e.render(1.0)
        e.select(["c1"])
        e.prog_set(["c1"], 1.1, intensity=0.1)
        e.render(1.2)
        e.render(1.3)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.1)

    def test_ltp_latest_activated_wins_within_priority(self):
        e = make()
        e.activate("look-warm-worship", 1.0, fade=0)
        e.activate("look-red-alert", 1.0, fade=0)
        e.render(1.1)
        e.render(1.2)
        self.assertEqual(lit(e, "c1")[1:4], [1.0, 0.0, 0.0])

    def test_ltp_across_priorities_high_over_normal_even_if_older(self):
        e = make()
        d = {"id": "n", "name": "n", "kind": "live", "priority": "normal", "items": [{"pars": ["c1"], "intensity": 0.3}], "effects": [], "htp": False, "frame": None, "fade": None, "release": 0.0}
        h = dict(d, id="h", priority="high", items=[{"pars": ["c1"], "intensity": 0.9}])
        e.show["pages"][0]["slots"][31] = h
        e.show["pages"][0]["slots"][30] = d
        e.rebuild()
        e.activate("h", 1.0, fade=0)
        e.activate("n", 1.0, fade=0)
        e.render(1.0)
        e.render(1.1)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.9)

    def test_htp_intensity_takes_the_higher_value(self):
        e = make()
        e.activate("look-chill", 1.0, fade=0)
        e.flash("flash-centre", True, 1.0)
        e.render(1.1)
        e.render(1.2)
        self.assertAlmostEqual(lit(e, "c1")[0], 1.0)
        self.assertAlmostEqual(lit(e, "l1")[0], 0.5)
        e.flash("flash-centre", False, 1.3)
        c = Clock(e, 1.3)
        c.run(0.5)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.55)

    def test_playback_owns_only_what_it_recorded(self):
        e = make()
        e.activate("look-warm-worship", 1.0, fade=0)
        e.activate("off-sides", 1.0, fade=0)
        e.render(1.0)
        e.render(1.1)
        self.assertEqual(lit(e, "l1")[0], 0.0)
        self.assertEqual(lit(e, "l1")[1:4], [1.0, 122 / 255, 40 / 255][0:1] + lit(e, "l1")[2:4])
        self.assertAlmostEqual(lit(e, "l1")[2], 122 / 255, places=2)

    def test_release_falls_back_to_lower_layer_then_home(self):
        e = make()
        e.activate("look-warm-worship", 1.0, fade=0)
        e.activate("off-sides", 1.0, fade=0)
        e.render(1.0)
        e.render(1.1)
        self.assertEqual(lit(e, "l1")[0], 0.0)
        e.release("off-sides", 1.2)
        c = Clock(e, 1.2)
        c.run(1.5)
        self.assertAlmostEqual(lit(e, "l1")[0], 0.6, places=2)
        d = Clock(e, c.t)
        e.release_all(d.t)
        d.run(2.5)
        self.assertAlmostEqual(lit(e, "l1")[0], 0.6, places=2)

    def test_release_non_base_look_falls_to_home(self):
        e = make()
        e.activate("mv-m-breathe", 1.0, fade=0)
        e.render(1.1)
        e.release("mv-m-breathe", 1.2, fade=1.0)
        c = Clock(e, 1.2)
        c.run(1.5)
        self.assertFalse(e.pbs["mv-m-breathe"].active)
        self.assertEqual(lit(e, "u1")[0], 0.0)

    def test_base_looks_are_exclusive_and_always_one(self):
        e = make(transition=1.0)
        e.activate("look-chill", 1.0)
        c = Clock(e, 1.0)
        c.run(0.5)
        e.activate("look-party", c.t)
        c.run(1.5)
        self.assertFalse(e.pbs["look-chill"].active)
        self.assertTrue(e.pbs["look-party"].active)
        with self.assertRaises(EngineError):
            e.release("look-party", c.t)

    def test_exclusive_frame_crossfade_does_not_dip(self):
        e = make(transition=2.0)
        e.activate("look-cool-white", 1.0, fade=0)
        c = Clock(e, 1.0)
        c.run(0.2)
        e.activate("look-warm-worship", c.t)
        low = 1.0
        for _ in range(60):
            c.run(0.05)
            low = min(low, lit(e, "c1")[0])
        self.assertGreater(low, 0.75)

    def test_relative_intensity_effect_multiplies_what_is_under(self):
        e = make("individual")
        e.activate("look-cool-white", 1.0, fade=0)
        d = {"id": "fxb", "name": "Breathe", "template": "breathe", "targets": ["c1", "c2"], "params": fxm.clean_params("breathe", {"size": 100, "fade_in": 0, "rate": {"mode": "free", "seconds": 4}})}
        e.prog_effect(d, 1.0)
        c = Clock(e, 1.0)
        seen = [lit(e, "c1")[0]]
        for _ in range(80):
            c.run(0.05)
            seen.append(lit(e, "c1")[0])
        self.assertLess(min(seen), 0.1)
        self.assertLessEqual(max(seen), 1.0)
        self.assertAlmostEqual(lit(e, "c3")[0], 1.0)

    def test_one_colour_and_one_intensity_effect_per_light(self):
        e = make()
        e.activate("look-chill", 1.0, fade=0)
        a = e.make_fx({"id": "a", "template": "colour_cycle", "targets": ["c1"], "params": {"fade_in": 0}})
        b = e.make_fx({"id": "b", "template": "colour_cycle", "targets": ["c1"], "params": {"fade_in": 0, "colours": [{"hex": "#00ff00"}, {"hex": "#00ff00"}]}})
        e.prog_effect(a, 1.0)
        e.prog_effect(b, 1.0)
        i1 = e.make_fx({"id": "i1", "template": "breathe", "targets": ["c1"], "params": {"fade_in": 0, "size": 100}})
        e.prog_effect(i1, 1.0)
        c = Clock(e, 1.0)
        c.run(0.5)
        self.assertEqual(lit(e, "c1")[1:4], [0.0, 1.0, 0.0])
        self.assertEqual(len(e.live(c.t)["fx"]), 3)

    def test_effect_fades_in_and_out(self):
        e = make()
        e.activate("look-chill", 1.0, fade=0)
        e.render(1.0)
        e.render(1.05)
        before = list(lit(e, "l1"))
        e.prog_effect(e.make_fx({"id": "r", "template": "rainbow", "targets": ["l1", "l2", "l3"], "params": {"fade_in": 2.0, "fade_out": 2.0}}), 1.0)
        c = Clock(e, 1.0)
        c.run(0.1)
        near = list(lit(e, "l1"))
        c.run(3.0)
        full = list(lit(e, "l1"))
        self.assertLess(sum(abs(a - b) for a, b in zip(near, before)), sum(abs(a - b) for a, b in zip(full, before)))
        e.prog_effect_stop(c.t)
        c.run(2.5)
        self.assertEqual(len(e.live(c.t)["fx"]), 0)
        self.assertAlmostEqual(lit(e, "l1")[2], before[2], places=2)


class FadeTests(unittest.TestCase):
    def test_programmer_fade_is_instant_by_default(self):
        e = make(transition=3.0)
        e.prog_set(["c1"], 1.0, intensity=0.7)
        e.render(1.0)
        e.render(1.05)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.7)

    def test_programmer_fade_setting_and_curve(self):
        e = make()
        e.st["programmer_fade"] = 2.0
        e.prog_set(["c1"], 1.0, intensity=1.0)
        c = Clock(e, 1.0)
        c.run(1.0)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.5, delta=0.05)
        c.run(1.5)
        self.assertAlmostEqual(lit(e, "c1")[0], 1.0)

    def test_clear_releases_with_global_transition(self):
        e = make(transition=2.0)
        e.prog_set(["c1"], 1.0, intensity=1.0)
        c = Clock(e, 1.0)
        c.run(0.2)
        e.prog_clear_all(c.t)
        c.run(1.0)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.5, delta=0.1)
        c.run(1.5)
        self.assertEqual(lit(e, "c1")[0], 0.0)

    def test_clear_first_clears_selection_second_clears_values(self):
        e = make()
        e.select(["c1"])
        e.prog_set(["c1"], 1.0, intensity=1.0)
        self.assertEqual(e.prog_clear(1.1), "selection")
        self.assertEqual(e.selection, [])
        self.assertFalse(e.prog_empty)
        self.assertEqual(e.prog_clear(1.2), "values")
        c = Clock(e, 1.2)
        c.run(0.1)
        self.assertTrue(e.prog_empty)

    def test_curve_shapes_the_fade(self):
        res = {}
        for name in ("linear", "ease_in", "snap_start"):
            e = make()
            e.show["cuelists"][0]["cues"][0]["curve"] = name
            e.show["cuelists"][0]["cues"][0]["fade_in"] = 4.0
            e.goto("sunday", 0, 1.0)
            c = Clock(e, 1.0)
            c.run(1.0)
            res[name] = lit(e, "c1")[0]
        self.assertLess(res["ease_in"], res["linear"])
        self.assertGreater(res["snap_start"], res["linear"])
        self.assertAlmostEqual(res["linear"], 0.8 * 0.25, delta=0.03)

    def test_bezier_curve_on_a_cue(self):
        e = make()
        cue = e.show["cuelists"][0]["cues"][0]
        cue["curve"], cue["fade_in"] = [0.9, 0.0, 1.0, 0.5], 2.0
        e.goto("sunday", 0, 1.0)
        c = Clock(e, 1.0)
        c.run(1.0)
        self.assertLess(lit(e, "c1")[0], 0.8 * 0.25)

    def test_fade_rate_modifier_scales_durations(self):
        e = make()
        e.set_fade_rate(2.0)
        e.show["cuelists"][0]["cues"][0]["fade_in"] = 4.0
        e.show["cuelists"][0]["cues"][0]["curve"] = "linear"
        e.goto("sunday", 0, 1.0)
        c = Clock(e, 1.0)
        c.run(2.0)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.8, delta=0.02)

    def test_cue_delay_and_fade_out_split(self):
        e = make()
        cl = e.show["cuelists"][0]
        cl["cues"][0].update(fade_in=1.0, delay=1.0, curve="linear")
        e.goto("sunday", 0, 1.0)
        c = Clock(e, 1.0)
        c.run(0.8)
        self.assertEqual(lit(e, "c1")[0], 0.0)
        c.run(1.5)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.8)
        cl["cues"][1].update(fade_in=4.0, fade_out=0.5, delay=0.0, curve="linear")
        e.goto("sunday", 1, c.t)
        c.run(1.0)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.8, delta=0.01)

    def test_blackout_out_instant_in_one_second(self):
        e = make()
        e.activate("look-cool-white", 1.0, fade=0)
        e.render(1.0)
        e.set_blackout(True, 1.1)
        e.render(1.2)
        self.assertEqual(lit(e, "c1")[0], 0.0)
        e.set_blackout(False, 1.3)
        c = Clock(e, 1.3)
        c.run(0.5)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.5, delta=0.1)
        c.run(0.7)
        self.assertAlmostEqual(lit(e, "c1")[0], 1.0)

    def test_grand_master_scales_intensity_only(self):
        e = make()
        e.activate("look-cool-white", 1.0, fade=0)
        e.set_master(0.5)
        e.render(1.0)
        e.render(1.1)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.5)
        self.assertAlmostEqual(lit(e, "c1")[1], 169 / 255, places=2)

    def test_freeze_holds_output_and_blind_hides_programmer(self):
        e = make()
        e.prog_set(["c1"], 1.0, intensity=1.0)
        e.render(1.0)
        e.render(1.1)
        f1 = e.render(1.2)
        e.freeze = True
        e.prog_set(["c1"], 1.3, intensity=0.2)
        self.assertEqual(e.render(2.0), f1)
        e.freeze = False
        e.render(2.1)
        e.render(2.2)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.2)
        e.blind = True
        e.prog_set(["c1"], 2.3, intensity=1.0)
        e.render(2.4)
        e.render(2.5)
        self.assertEqual(lit(e, "c1")[0], 0.0)
        self.assertFalse(e.prog_empty)
        e.blind = False
        e.render(2.6)
        self.assertAlmostEqual(lit(e, "c1")[0], 1.0)

    def test_pause_fade_holds_a_running_fade(self):
        e = make()
        e.show["cuelists"][0]["cues"][0].update(fade_in=4.0, curve="linear")
        e.goto("sunday", 0, 1.0)
        c = Clock(e, 1.0)
        c.run(1.0)
        e.pause_fades(True)
        v = lit(e, "c1")[0]
        c.run(2.0)
        self.assertAlmostEqual(lit(e, "c1")[0], v)
        e.pause_fades(False)
        c.run(3.5)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.8)


class CuelistTests(unittest.TestCase):
    def test_tracking_keeps_earlier_values_unless_changed(self):
        e = make()
        cl = e.show["cuelists"][0]
        cl["cues"][1]["items"] = [{"pars": ["c1"], "intensity": 0.2}]
        cl["cues"][1]["fade_in"] = 0
        cl["cues"][0]["fade_in"] = 0
        e.goto("sunday", 0, 1.0)
        e.goto("sunday", 1, 1.1)
        c = Clock(e, 1.1)
        c.run(0.5)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.2)
        self.assertAlmostEqual(lit(e, "c2")[0], 0.8)

    def test_go_follow_and_back(self):
        e = make()
        for c in e.show["cuelists"][0]["cues"]:
            c["fade_in"] = 0.5
        e.go("sunday", 1.0)
        e.go("sunday", 2.0)
        self.assertEqual(e.cuelists["sunday"].index, 1)
        clk = Clock(e, 2.0)
        clk.run(0.2)
        self.assertEqual(e.cuelists["sunday"].index, 1)
        clk.run(1.0)
        self.assertEqual(e.cuelists["sunday"].index, 2, "cue 2.5 follows by itself")
        e.go("sunday", clk.t)
        self.assertEqual(e.cuelists["sunday"].index, 3)
        e.back("sunday", clk.t)
        self.assertEqual(e.cuelists["sunday"].index, 2)

    def test_follow_trigger_waits_for_fade_plus_wait(self):
        e = make()
        cues = e.show["cuelists"][0]["cues"]
        cues[1]["fade_in"] = 1.0
        cues[2]["trigger"] = {"mode": "follow", "wait": 2.0, "at": "09:00:00"}
        e.goto("sunday", 1, 1000.0)
        c = Clock(e, 1000.0)
        c.run(2.5)
        self.assertEqual(e.cuelists["sunday"].index, 1)
        c.run(1.0)
        self.assertEqual(e.cuelists["sunday"].index, 2)

    def test_time_trigger_fires_once_when_clock_passes(self):
        now = {"t": 0}
        e = make()
        import time as _t
        base = _t.mktime((2026, 1, 1, 8, 59, 50, 0, 0, -1))
        e.wall = lambda: base + now["t"]
        e.show["cuelists"][0]["cues"][1]["trigger"] = {"mode": "time", "wait": 0, "at": "09:00:00"}
        e.show["cuelists"][0]["cues"][2]["trigger"] = {"mode": "go", "wait": 0, "at": "09:00:00"}
        e.goto("sunday", 0, 1000.0)
        c = Clock(e, 1000.0)
        for _ in range(5):
            now["t"] += 1
            c.run(1.0, 0.25)
        self.assertEqual(e.cuelists["sunday"].index, 0)
        for _ in range(8):
            now["t"] += 1
            c.run(1.0, 0.25)
        self.assertEqual(e.cuelists["sunday"].index, 1)
        e.back("sunday", c.t)
        c.run(1.0)
        self.assertEqual(e.cuelists["sunday"].index, 0)

    def test_cue_adds_then_releases_effect(self):
        e = make()
        for c in e.show["cuelists"][0]["cues"]:
            c["fade_in"] = 0.1
        e.goto("sunday", 2, 1.0)
        self.assertEqual([f["name"] for f in e.live(1.0)["fx"]], ["Sides chase"])
        e.goto("sunday", 3, 1.1)
        c = Clock(e, 1.1)
        c.run(2.5)
        self.assertEqual(e.live(c.t)["fx"], [])

    def test_cuelist_is_base_priority_and_loses_to_normal(self):
        e = make()
        e.goto("sunday", 0, 1.0)
        e.activate("off-sides", 1.0, fade=0)
        e.render(1.0)
        e.render(1.1)
        self.assertEqual(lit(e, "l1")[0], 0.0)
        self.assertEqual(e.cuelists["sunday"].pb.rank, 0)

    def test_editing_a_palette_updates_cues_and_buttons(self):
        e = make()
        e.goto("sunday", 0, 1.0)
        e.show["cuelists"][0]["cues"][0]["items"] = [{"pars": ["c1"], "colour": {"palette": "red"}}]
        e.rebuild()
        e.goto("sunday", 0, 1.1)
        e.render(1.2)
        e.render(1.3)
        self.assertEqual([round(v, 4) for v in lit(e, "c1")[1:4]], [1.0, 0.0392, 0.0392])
        next(p for p in e.show["palettes"]["colour"] if p["id"] == "red")["hex"] = "#00ff00"
        e.refresh_all()
        e.render(1.4)
        e.render(1.5)
        self.assertEqual(lit(e, "c1")[1:4], [0.0, 1.0, 0.0])


class ModeAndSafetyTests(unittest.TestCase):
    def test_grouped_mode_has_three_units_at_today_addresses(self):
        e = make("grouped")
        self.assertEqual([(u["id"], u["address"]) for u in e.units], [("centre", 1), ("sides", 17), ("floor", 33)])
        e.prog_set(["c3"], 1.0, intensity=1.0, colour=(1, 0, 0, 0))
        e.render(1.0)
        f = e.render(1.1)
        self.assertEqual(f[1], 255)
        self.assertEqual(f[2], 255)
        self.assertEqual(sorted(e.selection), [])
        self.assertEqual(len(e.expand(["c3"])), 8)

    def test_individual_mode_has_nineteen_units_at_spec_addresses(self):
        e = make("individual")
        self.assertEqual(len(e.units), 19)
        addr = {u["id"]: u["address"] for u in e.units}
        self.assertEqual([addr[f"c{i}"] for i in range(1, 9)], [1, 8, 15, 22, 29, 36, 43, 50])
        self.assertEqual([addr[x] for x in ("l1", "l2", "l3", "r1", "r2", "r3")], [57, 63, 69, 75, 81, 87])
        self.assertEqual([addr[f"u{i}"] for i in range(1, 6)], [93, 100, 107, 114, 121])
        e.prog_set(["c2"], 1.0, intensity=0.5, colour=(0, 1, 0, 0))
        e.render(1.0)
        f = e.render(1.1)
        self.assertEqual((f[8], f[9], f[10], f[11]), (128, 0, 255, 0))
        self.assertEqual(f[1], 0)

    def test_switch_modes_keeps_recordings(self):
        e = make("individual")
        e.activate("look-warm-worship", 1.0, fade=0)
        e.set_mode("grouped")
        e.render(1.0)
        f = e.render(1.1)
        self.assertEqual(f[1], 204)
        e.set_mode("individual")
        e.render(1.2)
        f = e.render(1.3)
        self.assertEqual(f[50], 204)

    def test_individual_effects_run_per_light_grouped_per_unit(self):
        for mode, count in (("grouped", 1), ("individual", 6)):
            e = make(mode)
            d = e.make_fx({"id": "c", "template": "colour_chase", "targets": ["l1", "l2", "l3", "r1", "r2", "r3"], "params": {"spread": 360, "fade_in": 0}})
            e.prog_effect(d, 1.0)
            c = Clock(e, 1.0)
            c.run(1.0)
            seen = {tuple(round(v, 2) for v in lit(e, p)[1:4]) for p in ("l1", "l2", "l3", "r1", "r2", "r3")}
            self.assertEqual(len(seen) > 1, count > 1, mode)

    def test_address_overlap_is_refused(self):
        e = make("individual")
        with self.assertRaises(EngineError):
            e.set_address("c2", 3)
        e.set_address("u5", 200)
        self.assertEqual(next(u for u in e.units if u["id"] == "u5")["address"], 200)

    def test_strobe_and_program_channels_never_written_grouped(self):
        e = make("grouped")
        e.activate("look-red-alert", 1.0, fade=0)
        e.activate("strobe-all", 1.0, fade=0, confirm_strobe=True)
        c = Clock(e, 1.0)
        for f in c.run(3.0, 0.02):
            for n in STROBE_PROGRAM_GROUPED:
                self.assertEqual(f[n], 0, f"channel {n}")

    def test_strobe_and_other_channels_never_written_individual(self):
        e = make("individual")
        e.prog_set(e.rig.ids, 1.0, intensity=1.0, colour=(1, 1, 1, 1))
        e.prog_effect({"id": "s", "template": "strobe", "targets": e.rig.ids, "params": {}}, 1.0, confirm_strobe=True)
        locked = e.locked_channels()
        self.assertTrue(locked)
        c = Clock(e, 1.0)
        for f in c.run(2.0, 0.02):
            for n in locked:
                self.assertEqual(f[n], 0)

    def test_locked_channels_refuse_overrides(self):
        e = make("grouped")
        self.assertEqual(e.locked_channels(), set(STROBE_PROGRAM_GROUPED))
        with self.assertRaises(EngineError):
            e.set_override(6, 255)
        e.set_override(2, 99)
        self.assertEqual(e.render(1.0)[2], 99)

    def test_strobe_is_dimmer_flashing_capped_at_10hz(self):
        e = make("grouped")
        e.activate("look-cool-white", 1.0, fade=0)
        d = {"id": "s", "template": "strobe", "targets": e.rig.ids, "params": {"rate": {"mode": "free", "seconds": 0.1}}}
        e.prog_effect(d, 1.0, confirm_strobe=True)
        e.prog_effect(dict(d, id="fast", params={"rate": {"mode": "tempo", "beats": 0.125}}), 1.0, confirm_strobe=True)
        e.set_bpm(240)
        c = Clock(e, 1.0)
        frames = c.run(2.0, 0.005)
        # 5 ms steps: max one flash per 100 ms
        # (render clamps dt, so use a finer clock)
        levels = [f[1] for f in frames]
        on = 0
        prev = 0
        for v in levels:
            if v > 0 and prev == 0:
                on += 1
            prev = v
        self.assertLessEqual(on / 2.0, 10.5)
        self.assertGreater(on, 5)
        self.assertTrue(any(v == 0 for v in levels) and any(v > 0 for v in levels))

    def test_strobe_needs_confirmation_in_engine(self):
        e = make()
        with self.assertRaises(EngineError):
            e.activate("strobe-all", 1.0)
        with self.assertRaises(EngineError):
            e.prog_effect({"id": "s", "template": "strobe", "targets": ["c1"], "params": {}}, 1.0)

    def test_strobe_cannot_enter_a_cue(self):
        e = make()
        e.show["cuelists"][0]["cues"][0]["effects"] = [{"id": "s", "name": "s", "template": "strobe", "targets": ["c1"], "params": fxm.clean_params("strobe", {})}]
        e.goto("sunday", 0, 1.0)
        self.assertEqual(e.live(1.0)["fx"], [])


class ProgrammerAndRecordTests(unittest.TestCase):
    def test_selection_modes_and_stepping(self):
        e = make("individual")
        e.select(["c1", "c2"])
        e.select(["c3"], "add")
        self.assertEqual(e.selection, ["c1", "c2", "c3"])
        e.select(["c2"], "toggle")
        self.assertEqual(e.selection, ["c1", "c3"])
        e.select_step(1)
        self.assertEqual(e.selection, ["c4"])
        e.select_step(-1)
        self.assertEqual(e.selection, ["c3"])

    def test_fan_spreads_colour_across_selection(self):
        e = make("individual")
        e.select(["c1", "c2", "c3"])
        e.prog_fan((1, 0, 0, 0), (0, 0, 1, 0), 1.0)
        e.render(1.0)
        e.render(1.1)
        self.assertEqual(lit(e, "c1")[1:4], [1.0, 0.0, 0.0])
        self.assertEqual(lit(e, "c3")[1:4], [0.0, 0.0, 1.0])
        self.assertAlmostEqual(lit(e, "c2")[1], 0.5)

    def test_undo_restores_programmer(self):
        e = make()
        e.prog_set(["c1"], 1.0, intensity=0.4)
        e.prog_set(["c1"], 1.1, intensity=0.9)
        e.undo(1.2)
        e.render(1.3)
        e.render(1.4)
        self.assertAlmostEqual(lit(e, "c1")[0], 0.4)

    def test_programmer_items_merge_lights_with_same_values_and_keep_palette_refs(self):
        e = make("individual")
        for p in ("c1", "c2"):
            e.prog_set([p], 1.0, colour=e.colour_of({"palette": "warm"}), src={"colour": {"palette": "warm"}})
        e.prog_set(["c3"], 1.0, colour=(1, 0, 0, 0))
        blocks, _ = e.programmer_items("changed")
        warm = next(b for b in blocks if b["colour"] == {"palette": "warm"})
        self.assertEqual(sorted(warm["pars"]), ["c1", "c2"])
        self.assertEqual(len(blocks), 2)

    def test_group_pool_lets_a_light_be_in_many_groups(self):
        groups = defaults.default_groups()
        member = [g["id"] for g in groups if "c1" in g["pars"]]
        self.assertGreaterEqual(len(member), 3)
        self.assertEqual(len(next(g for g in groups if g["id"] == "all")["pars"]), 19)

    def test_follow_playback_writes_colour_and_releases(self):
        import follow
        e = make("individual")
        cfg = follow.clean_cfg({"enabled": True, "source": "x", "owns": ["sides"], "strength": 1.0, "brightness": "fixed", "fixed_level": 0.7})
        e.follow_configure(cfg, True, 1.0)
        e.follow_feed({p: {"rgb": (0.0, 0.0, 1.0), "level": 0.5} for p in e.rig.ids}, 1.1)
        c = Clock(e, 1.1)
        c.run(2.0)
        self.assertEqual(lit(e, "l1")[1:4], [0.0, 0.0, 1.0])
        self.assertAlmostEqual(lit(e, "l1")[0], 0.7)
        self.assertEqual(lit(e, "c1")[0], 0.0)
        e.follow_configure(cfg, False, c.t)
        c.run(3.0)
        self.assertEqual(lit(e, "l1")[0], 0.0)


if __name__ == "__main__":
    unittest.main()
