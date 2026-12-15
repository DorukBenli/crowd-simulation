"""Unit tests for M1 open-window completion and residual solo calibration (T-007)."""
from __future__ import annotations

import unittest

from experiments.e1.calibration import complete_and_calibrate_population
from experiments.e1.contracts import PLACE_TYPES
from experiments.e1.population import sample_weekly_demand


def _scene():
    zones = {
        "Z_CAFE": {"zone_id": "Z_CAFE", "building": "B1", "type": "cafe", "ap_ids": ["A1"], "place_ids": ["P1"], "capacity": [50] * 96},
        "Z_LIB": {"zone_id": "Z_LIB", "building": "B1", "type": "library", "ap_ids": ["A2"], "place_ids": ["P2"], "capacity": [50] * 96},
        "Z_OFF": {"zone_id": "Z_OFF", "building": "B2", "type": "office", "ap_ids": ["A3"], "place_ids": ["P3"], "capacity": [50] * 96},
    }
    travel = {a: {b: 0.0 if a == b else (2.0 if zones[a]["building"] == zones[b]["building"] else 8.0) for b in zones} for a in zones}
    return {"zones": zones, "travel_minutes": travel}


class TestCalibration(unittest.TestCase):
    def test_completion_respects_anchors_and_fixed_group_excess_logged(self) -> None:
        scene = _scene()
        # Construct a target grid where hour 10 cafe target is SMALL (5 min/day * 20 = 100 min),
        # while fixed groups put 300 device-minutes in hour 10 cafe -> known fixed excess >= 200!
        # And hour 14 library target is 60 min/day * 20 = 1200 min, matchable by solo template B!
        t_idx = {t: i for i, t in enumerate(PLACE_TYPES)}
        target_grid = [[0.0] * 24 for _ in PLACE_TYPES]
        target_grid[t_idx["cafe"]][10] = 5.0
        target_grid[t_idx["library"]][14] = 45.0

        tmpl_cafe = {
            "day": 0,
            "day_class": "weekday",
            "visits": [{"place_slot": "P0", "zone_slot": "Z0", "type": "cafe", "start_min": 600, "end_min": 660, "handoff_bounds": None, "left_censored": True, "right_censored": True}],
        }
        tmpl_lib = {
            "day": 0,
            "day_class": "weekday",
            "visits": [{"place_slot": "P0", "zone_slot": "Z0", "type": "library", "start_min": 840, "end_min": 900, "handoff_bounds": None, "left_censored": True, "right_censored": True}],
        }
        frag_prefix = {
            "day_class": "weekday",
            "start_min": 480,
            "end_min": 540,
            "first_type": "office",
            "last_type": "office",
            "visits": [{"place_slot": "P0", "zone_slot": "Z0", "type": "office", "start_min": 480, "end_min": 540, "handoff_bounds": None, "left_censored": True, "right_censored": True}],
        }

        bundle = {
            "weekly_activity": {
                "mean_active_devices_per_week": 20,
                "activity_masks": [0b0000001] * 20,  # active on day 0 only
                "devices_dropped_mask_only_sum_across_weeks": 0,
            },
            "target_grid_per_active_day": {"weekday": target_grid, "weekend": target_grid},
            "nonparticipating_day_templates": {"weekday": [tmpl_cafe, tmpl_lib], "weekend": [tmpl_lib]},
            "all_day_templates": {"weekday": [tmpl_cafe, tmpl_lib], "weekend": [tmpl_lib]},
            "fragment_pool": {"weekday": [frag_prefix], "weekend": [frag_prefix]},
        }
        demand = sample_weekly_demand(bundle, 17, stage="test", fold_id="fcal")
        # 5 agents in fixed group at hour 10 cafe for 60 min = 300 device-minutes > 100 target!
        sched_events = [
            {
                "group_event_id": "ge-000000",
                "start_day": 0,
                "end_day": 0,
                "crosses_midnight": False,
                "start_week_min": 600,
                "end_week_min": 660,
                "duration_min": 60,
                "roles": [f"r{i}" for i in range(5)],
                "role_assignments": {f"r{i}": f"syn-{i:05d}" for i in range(5)},
                "segments": [
                    {
                        "slot": "L0",
                        "type": "cafe",
                        "start_week_min": 600,
                        "end_week_min": 660,
                        "minutes": 60,
                        "gap_before_min": 0,
                        "present": [f"r{i}" for i in range(5)],
                        "size": 5,
                        "label": "coordinated",
                        "censored": False,
                    }
                ],
                "came_from": {f"r{i}": "office" for i in range(5)},
                "went_to": {f"r{i}": "library" for i in range(5)},
            }
        ]

        offers, ledger = complete_and_calibrate_population(
            bundle, demand, sched_events, scene, 17, stage="test", fold_id="fcal"
        )
        # Fixed group excess of 300 - 100 = 200 device-minutes MUST be explicitly logged!
        self.assertAlmostEqual(ledger["fixed_group_excess_device_min"], 200.0, places=2)
        # Calibration should put solo agents on library (hour 14) instead of cafe (hour 10), improving RMSE!
        self.assertLess(ledger["rmse_after"], ledger["rmse_before"])
        # Participants got prefix fragments that do NOT overlap anchor [600, 660)
        p0 = offers["agent_day_offers"][0]["syn-00000"]
        self.assertTrue(p0["is_participant"])
        self.assertTrue(len(p0["fragments"]) >= 1)
        for frag in p0["fragments"]:
            for v in frag["visits"]:
                self.assertLess(v["end_min"], 600)


if __name__ == "__main__":
    unittest.main()
