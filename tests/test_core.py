"""核心物理模型单元测试。"""
import unittest
import sys
sys.path.insert(0, ".")

from core.config import PRESETS, DEFAULT_PARAMS, PARAMS
from core.physics import solve, mass_breakdown, score_of, prop_clearance
from core.parts import PART_GROUPS, apply_variant, infer_parts, validate_catalog


class TestPhysics(unittest.TestCase):

    def test_presets_all_flyable(self):
        for name, preset in PRESETS.items():
            r = solve(preset["params"])
            self.assertTrue(r["ok"], f"{name} 应当可起飞: {r['warnings']}")
            self.assertGreater(r["twr"], 1.0)
            self.assertGreater(r["endurance"], 0)

    def test_param_keys_match_registry(self):
        for name, preset in PRESETS.items():
            self.assertEqual(set(preset["params"]), set(PARAMS), f"{name} 参数键不全")

    def test_mass_increases_with_battery(self):
        p = dict(DEFAULT_PARAMS)
        base = mass_breakdown(p)["total"]
        p["capacity"] = 12000
        self.assertGreater(mass_breakdown(p)["total"], base)

    def test_bigger_prop_more_thrust(self):
        p = dict(DEFAULT_PARAMS)
        t1 = solve(p)["t_max"]
        p["prop_d"] = 7.0
        self.assertGreater(solve(p)["t_max"], t1)

    def test_overload_fails_honestly(self):
        p = dict(DEFAULT_PARAMS)
        p["payload"] = 2000
        p["capacity"] = 1000
        r = solve(p)
        self.assertFalse(r["ok"])
        self.assertTrue(any("推重比" in w for w in r["warnings"]))

    def test_racer_more_agile_than_camera(self):
        racer = solve(PRESETS["racer"]["params"])
        camera = solve(PRESETS["camera"]["params"])
        self.assertGreater(racer["agility"], camera["agility"])

    def test_score_range(self):
        self.assertGreaterEqual(score_of(3, 10, 80, 70), 0)
        self.assertLessEqual(score_of(3, 10, 80, 70), 100)

    def test_prop_overlap_rejected(self):
        """11 寸桨配 220mm 轴距 -> 桨盘干涉, 必须拒绝起飞。"""
        p = dict(DEFAULT_PARAMS)
        p["prop_d"] = 11.0
        gap, dia, overlap = prop_clearance(p)
        self.assertLess(gap, dia)
        r = solve(p)
        self.assertFalse(r["ok"])
        self.assertTrue(any("桨盘干涉" in w for w in r["warnings"]))

    def test_presets_no_prop_overlap(self):
        """三个预设都必须桨盘不干涉。"""
        for name, preset in PRESETS.items():
            _, _, overlap = prop_clearance(preset["params"])
            self.assertFalse(overlap, f"{name} 预设桨盘干涉")

    def test_motor_count_only_four_or_six(self):
        """电机数参数只允许 4/6, 与三维布局一致。"""
        _, _, lo, hi, step = PARAMS["n_motors"]
        allowed = list(range(lo, hi + 1, step))
        self.assertEqual(allowed, [4, 6])

    def test_arm_len_is_half_wheelbase(self):
        """支臂长默认等于轴距一半, 保证机臂几何一致。"""
        self.assertAlmostEqual(DEFAULT_PARAMS["arm_len"], DEFAULT_PARAMS["wheelbase"] / 2)
        for name, preset in PRESETS.items():
            p = preset["params"]
            self.assertAlmostEqual(p["arm_len"], p["wheelbase"] / 2, msg=name)


class TestPartRecombination(unittest.TestCase):

    def test_catalog_valid(self):
        self.assertEqual(validate_catalog(), [])

    def test_variant_writes_params(self):
        p = apply_variant(DEFAULT_PARAMS, "prop", "quad")
        self.assertEqual((p["blades"], p["prop_d"]), (4, 10.0))
        self.assertEqual(DEFAULT_PARAMS["blades"], 3, "不应修改入参")

    def test_infer_presets(self):
        self.assertEqual(infer_parts(PRESETS["racer"]["params"])["frame"], "plate")
        self.assertEqual(infer_parts(PRESETS["camera"]["params"])["battery"], "s6")
        self.assertEqual(infer_parts(PRESETS["cargo"]["params"])["frame"], "hex")

    def test_unmatched_group_is_custom(self):
        p = dict(DEFAULT_PARAMS)
        p["prop_pitch"] = 6.6
        self.assertIsNone(infer_parts(p)["prop"])

    def test_swapped_parts_change_performance(self):
        light = apply_variant(DEFAULT_PARAMS, "prop", "tri")
        heavy = apply_variant(DEFAULT_PARAMS, "prop", "quad")
        self.assertGreater(solve(heavy)["t_max"], solve(light)["t_max"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
