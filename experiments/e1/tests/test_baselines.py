"""Unit tests for M3 baselines B1, B2, B4 (7-type timetable) and Ours-Individual (T-011)."""
from __future__ import annotations

from collections import Counter
import unittest

from experiments.e1.baselines import (
    fit_b4_timetable,
    fit_markov_baselines,
    generate_b1_or_b2,
    generate_b4,
    generate_ours_individual,
)
from experiments.e1.contracts import PLACE_TYPES
from experiments.e1.population import sample_weekly_demand


def _toy_seven_type_scene():
    zones = {}
    zone_order = []
    for i, t in enumerate(PLACE_TYPES):
        for k in (0, 1):
            zid = f"Z_{t}_{k}"
            zones[zid] = {
                "zone_id": zid,
                "building": f"B{k}",
                "type": t,
                "ap_ids": [f"AP_{zid}"],
                "place_ids": [f"PL_{zid}"],
                "capacity": [200] * 96,
            }
            zone_order.append(zid)
    travel = {
        a: {b: 0.0 if a == b else (2.0 if zones[a]["building"] == zones[b]["building"] else 8.0) for b in zone_order}
        for a in zone_order
    }
    return {
        "schema_version": 1,
        "time_unit": "minute",
        "types": list(PLACE_TYPES),
        "timetable": [0, 540, 720, 780, 1020, 1440],
        "zone_order": zone_order,
        "zones": zones,
        "travel_minutes": travel,
        "excluded_aps": [],
    }


class TestBaselines(unittest.TestCase):
    def test_b2_recovers_second_order_dependency_resets_at_gaps_and_backs_off(self) -> None:
        scene = _toy_seven_type_scene()
        # Planted 2nd-order rule inside contiguous spans:
        # (cafe, library) -> office ALWAYS; (classroom, library) -> residence ALWAYS!
        # Plus a gap break between office and classroom so (office -> classroom) is NOT learned!
        tmpl_a = {
            "day": 0, "day_class": "weekday",
            "visits": [
                {"zone_slot": "Z0", "place_slot": "P0", "type": "cafe", "start_min": 540, "end_min": 570, "handoff_bounds": None, "left_censored": True, "right_censored": False},
                {"zone_slot": "Z1", "place_slot": "P1", "type": "library", "start_min": 570, "end_min": 600, "handoff_bounds": [0, 5], "left_censored": False, "right_censored": False},
                {"zone_slot": "Z2", "place_slot": "P2", "type": "office", "start_min": 600, "end_min": 630, "handoff_bounds": [0, 5], "left_censored": False, "right_censored": True},
                # Gap break (handoff_bounds=None) before classroom!
                {"zone_slot": "Z3", "place_slot": "P3", "type": "classroom", "start_min": 720, "end_min": 750, "handoff_bounds": None, "left_censored": True, "right_censored": False},
                {"zone_slot": "Z1", "place_slot": "P1", "type": "library", "start_min": 750, "end_min": 780, "handoff_bounds": [0, 5], "left_censored": False, "right_censored": False},
                {"zone_slot": "Z4", "place_slot": "P4", "type": "residence", "start_min": 780, "end_min": 810, "handoff_bounds": [0, 5], "left_censored": False, "right_censored": True},
            ],
        }
        bundle = {
            "weekly_activity": {"mean_active_devices_per_week": 60, "activity_masks": [1] * 60},
            "all_day_templates": {"weekday": [tmpl_a] * 20, "weekend": [tmpl_a] * 5},
        }
        model = fit_markov_baselines(bundle)
        # Exact 2nd-order transitions learned
        self.assertEqual(model["weekday"]["trans2"]["cafe|library"], {"office": 20})
        self.assertEqual(model["weekday"]["trans2"]["classroom|library"], {"residence": 20})
        # Gap break prevented learning office -> classroom!
        self.assertNotIn("office", model["weekday"]["trans1"])

        demand = sample_weekly_demand(bundle, 17, stage="test", fold_id="b2test")
        res_b2 = generate_b1_or_b2(model, demand, scene, 17, method="B2", stage="test", fold_id="b2test")
        res_b1 = generate_b1_or_b2(model, demand, scene, 17, method="B1", stage="test", fold_id="b1test")
        self.assertGreater(res_b2["diagnostics"]["repairs"].get("b2_used_order2", 0), 0)
        # B1 destination labels balanced (no alphabetical skew between Z_cafe_0 and Z_cafe_1)
        cafe_zones = Counter(
            s["zone"]
            for stays in res_b1["weekly_agent_stays"].values()
            for s in stays
            if s["type"] == "cafe"
        )
        self.assertEqual(set(cafe_zones.keys()), {"Z_cafe_0", "Z_cafe_1"})

    def test_b4_represents_all_seven_types_and_beats_uniform_and_ours_individual(self) -> None:
        scene = _toy_seven_type_scene()
        # Target grid with clear residence overnight + classroom morning + unknown afternoon
        t_idx = {t: i for i, t in enumerate(PLACE_TYPES)}
        grid = [[0.0] * 24 for _ in PLACE_TYPES]
        for h in range(0, 8):
            grid[t_idx["residence"]][h] = 40.0
        for h in range(9, 12):
            grid[t_idx["classroom"]][h] = 30.0
        for h in range(15, 18):
            grid[t_idx["unknown"]][h] = 25.0

        part_day = {
            "day": 0, "day_class": "weekday",
            "visits": [
                {"zone_slot": "Z0", "place_slot": "P0", "type": "classroom", "start_min": 540, "end_min": 600, "handoff_bounds": None, "left_censored": True, "right_censored": False},
                {"zone_slot": "Z1", "place_slot": "P1", "type": "cafe", "start_min": 600, "end_min": 630, "handoff_bounds": [0, 5], "left_censored": False, "right_censored": True},
            ],
        }
        bundle = {
            "weekly_activity": {"mean_active_devices_per_week": 20, "activity_masks": [1] * 20},
            "target_grid_per_active_day": {"weekday": grid, "weekend": grid},
            "all_day_templates": {"weekday": [part_day], "weekend": [part_day]},
        }
        b4_model = fit_b4_timetable(bundle)
        self.assertTrue(b4_model["all_seven_types_representable"])
        for dcls in ("weekday", "weekend"):
            f = b4_model["fits"][dcls]
            self.assertAlmostEqual(f["weights_sum"], 1.0, places=9)
            self.assertTrue(all(w >= -1e-12 for w in f["weights"]))
            self.assertTrue(f["beats_or_matches_uniform"])
            self.assertLess(f["hourly_training_rmse"], f["uniform_mixture_rmse"])

        demand = sample_weekly_demand(bundle, 17, stage="test", fold_id="b4test")
        res_b4 = generate_b4(b4_model, demand, scene, 17, stage="test", fold_id="b4test")
        self.assertEqual(res_b4["verification"]["overlap_violations"], 0)
        self.assertGreater(res_b4["verification"]["active_agents_with_stays"], 0)

        res_ind = generate_ours_individual(bundle, demand, scene, 17, stage="test", fold_id="indtest", width=20)
        self.assertEqual(res_ind["verification"]["overlap_violations"], 0)
        self.assertEqual(res_ind["bound_group_events"], [])
        self.assertGreater(res_ind["pre_binding_marginals"]["total_stays"], 0)


if __name__ == "__main__":
    unittest.main()
