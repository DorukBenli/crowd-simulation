"""Unit tests for M3 method-blind AP observation and common weekly detection (T-013)."""
from __future__ import annotations

import unittest

from experiments.e1.contracts import PLACE_TYPES
from experiments.e1.observation import (
    compute_internal_recovery_diagnostics,
    observe_and_detect_week,
    schedule_to_ap_sessions,
)


def _obs_scene():
    zones = {
        "Z_CLS": {"zone_id": "Z_CLS", "building": "B1", "type": "classroom", "ap_ids": ["AP_C1"], "place_ids": ["PL_C1"], "capacity": [50] * 96},
        "Z_CAF": {"zone_id": "Z_CAF", "building": "B1", "type": "cafe", "ap_ids": ["AP_F1", "AP_F2"], "place_ids": ["PL_F1", "PL_F2"], "capacity": [50] * 96},
        "Z_LIB": {"zone_id": "Z_LIB", "building": "B1", "type": "library", "ap_ids": ["AP_L1"], "place_ids": ["PL_L1"], "capacity": [50] * 96},
    }
    return {
        "schema_version": 1,
        "time_unit": "minute",
        "types": list(PLACE_TYPES),
        "zone_order": ["Z_CLS", "Z_CAF", "Z_LIB"],
        "zones": zones,
        "excluded_aps": [],
        "ap_to_place": {"AP_C1": "PL_C1", "AP_F1": "PL_F1", "AP_F2": "PL_F2", "AP_L1": "PL_L1"},
        "ap_to_zone": {"AP_C1": "Z_CLS", "AP_F1": "Z_CAF", "AP_F2": "Z_CAF", "AP_L1": "Z_LIB"},
        "ap_to_building": {"AP_C1": "B1", "AP_F1": "B1", "AP_F2": "B1", "AP_L1": "B1"},
        "ap_to_type": {"AP_C1": "classroom", "AP_F1": "cafe", "AP_F2": "cafe", "AP_L1": "library"},
        "place_to_zone": {"PL_C1": "Z_CLS", "PL_F1": "Z_CAF", "PL_F2": "Z_CAF", "PL_L1": "Z_LIB"},
        "place_to_type": {"PL_C1": "classroom", "PL_F1": "cafe", "PL_F2": "cafe", "PL_L1": "library"},
        "place_to_aps": {"PL_C1": ["AP_C1"], "PL_F1": ["AP_F1"], "PL_F2": ["AP_F2"], "PL_L1": ["AP_L1"]},
    }


class TestObservationAndDetection(unittest.TestCase):
    def test_common_ap_codebook_mixed_ap_zone_and_short_run_suppression(self) -> None:
        scene = _obs_scene()
        # Pair (a0, a1) co-move PL_C1 [50, 70) -> PL_F1 [70, 90) -> PL_L1 [90, 110): SAME APs -> detected!
        # Pair (b0, b1) are in SAME multi-AP zone Z_CAF [200, 240) at DIFFERENT subplaces PL_F1 vs PL_F2 -> MUST NOT pair (no zone-only shortcut)!
        # Agent c0 has a 1-bin (5-min) stay -> MUST be suppressed by make_states!
        stays = {
            "a0": [
                {"start_week_min": 50, "end_week_min": 70, "zone": "Z_CLS", "place_id": "PL_C1"},
                {"start_week_min": 70, "end_week_min": 90, "zone": "Z_CAF", "place_id": "PL_F1"},
                {"start_week_min": 90, "end_week_min": 110, "zone": "Z_LIB", "place_id": "PL_L1"},
            ],
            "a1": [
                {"start_week_min": 50, "end_week_min": 70, "zone": "Z_CLS", "place_id": "PL_C1"},
                {"start_week_min": 70, "end_week_min": 90, "zone": "Z_CAF", "place_id": "PL_F1"},
                {"start_week_min": 90, "end_week_min": 110, "zone": "Z_LIB", "place_id": "PL_L1"},
            ],
            "b0": [
                {"start_week_min": 200, "end_week_min": 240, "zone": "Z_CAF", "place_id": "PL_F1"},
                {"start_week_min": 240, "end_week_min": 280, "zone": "Z_LIB", "place_id": "PL_L1"},
            ],
            "b1": [
                {"start_week_min": 200, "end_week_min": 240, "zone": "Z_CAF", "place_id": "PL_F2"},
                {"start_week_min": 240, "end_week_min": 280, "zone": "Z_CLS", "place_id": "PL_C1"},
            ],
            "c0": [
                {"start_week_min": 300, "end_week_min": 305, "zone": "Z_CLS", "place_id": "PL_C1"},
            ],
        }
        ap_sessions, sdiag = schedule_to_ap_sessions(stays, scene, {}, seed=17)
        self.assertEqual(sdiag["agents_with_ap_sessions"], 5)

        det = observe_and_detect_week(ap_sessions, scene, week="2016-11-07", cohort_window=1)
        # c0's 1-bin stay was suppressed -> only 4 observed agents with known bins
        self.assertEqual(det["sensor_diagnostics"]["agents_observed"], 4)
        self.assertEqual(det["sensor_diagnostics"]["short_run_bins_suppressed"], 1)

        # (a0, a1) detected as 1 coordinated group; (b0, b1) MUST NOT form a group despite sharing Z_CAF!
        self.assertEqual(len(det["groups"]), 1)
        self.assertEqual(set(det["groups"][0]["_keys"]), {"a0", "a1"})

        # Internal recovery diagnostics
        bound_evs = [
            {
                "group_event_id": "ge-0",
                "roles": ["r0", "r1"],
                "role_assignments": {"r0": "a0", "r1": "a1"},
                "segments": [
                    {"zone": "Z_CLS", "start_week_min": 50, "end_week_min": 70, "present": ["r0", "r1"]},
                    {"zone": "Z_CAF", "start_week_min": 70, "end_week_min": 90, "present": ["r0", "r1"]},
                    {"zone": "Z_LIB", "start_week_min": 90, "end_week_min": 110, "present": ["r0", "r1"]},
                ],
            }
        ]
        rec = compute_internal_recovery_diagnostics(bound_evs, bound_evs, det["groups"])
        self.assertEqual(rec["bound_vs_redetected_pair_recall"], 1.0)
        self.assertEqual(rec["detected_pair_precision"], 1.0)


if __name__ == "__main__":
    unittest.main()
