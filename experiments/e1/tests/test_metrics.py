"""Analytic unit tests for M3 fixed-support metrics, slices, KM dwell, occupancy, and volume (T-014)."""
from __future__ import annotations

import unittest

from experiments.e1.contracts import DAY_BINS
from experiments.e1.metrics import (
    _weighted_km_w1,
    discrete_w1,
    extract_region_features,
    fixed_support_jsd,
    occupancy_metrics,
    score_region_pair,
    timing_ablation_score,
)


class TestMetricsAnalytic(unittest.TestCase):
    def test_analytic_jsd_oov_null_occupancy_dwell_and_volume(self) -> None:
        # 1. Disjoint unsmoothed JSD = 1, identical = 0, empty = null
        self.assertAlmostEqual(fixed_support_jsd({"a": 5}, {"b": 5}, ["a", "b"], smoothing=0.0)["value"], 1.0, places=9)
        self.assertAlmostEqual(fixed_support_jsd({"a": 5}, {"a": 5}, ["a", "b"], smoothing=0.0)["value"], 0.0, places=9)
        self.assertIsNone(fixed_support_jsd({}, {"a": 5}, ["a", "b"], smoothing=1e-6)["value"])
        self.assertEqual(fixed_support_jsd({}, {"a": 5}, ["a", "b"], smoothing=1e-6)["null_reason"], "sim_empty")
        # OOV mapping identical across methods
        oov_res = fixed_support_jsd({"unseen1": 4, "a": 6}, {"unseen2": 4, "a": 6}, ["a"], smoothing=0.0)
        self.assertAlmostEqual(oov_res["value"], 0.0, places=9)
        self.assertAlmostEqual(oov_res["left_oov_share"], 0.4, places=6)

        # 2. Point-mass occupancy shifted by 15 minutes (3 bins) gives W1 = 15.0
        p1 = [0.0] * DAY_BINS
        p2 = [0.0] * DAY_BINS
        p1[10] = 10.0
        p2[13] = 10.0
        self.assertAlmostEqual(occupancy_metrics(p1, p2)["w1_min"], 15.0, places=9)
        # Doubled occupancy gives W1 = 0.0 and doubled device minutes
        p1_double = [2.0 * x for x in p1]
        occ_d = occupancy_metrics(p1_double, p1)
        self.assertAlmostEqual(occ_d["w1_min"], 0.0, places=9)
        self.assertAlmostEqual(occ_d["sim_device_minutes"] / occ_d["real_device_minutes"], 2.0, places=9)

        # 3. Uncensored point dwells at 10 min vs 20 min give KM W1 = 10.0
        dw, rsn = _weighted_km_w1({(10, True): 10.0}, {(20, True): 10.0}, horizon_min=30.0)
        self.assertIsNone(rsn)
        self.assertAlmostEqual(dw, 10.0, places=9)
        # Unidentified tail (censored at 10 min with positive survival) returns None
        dw_bad, rsn_bad = _weighted_km_w1({(10, False): 10.0}, {(20, True): 10.0}, horizon_min=30.0)
        self.assertIsNone(dw_bad)
        self.assertIsNotNone(rsn_bad)

        # 4. Discrete size W1
        sw1, _ = discrete_w1({2: 10}, {4: 10})
        self.assertAlmostEqual(sw1, 2.0, places=9)

    def test_boundary_and_interior_windows_sum_to_all_touching(self) -> None:
        scene = {
            "zones": {
                "Z_R1": {"zone_id": "Z_R1", "building": "R", "type": "classroom"},
                "Z_R2": {"zone_id": "Z_R2", "building": "R", "type": "circulation"},
                "Z_OUT": {"zone_id": "Z_OUT", "building": "OUT", "type": "cafe"},
            },
            "place_to_zone": {"P_R1": "Z_R1", "P_R2": "Z_R2", "P_OUT": "Z_OUT"},
        }
        # Span: OUT -> R1 -> R2 (contains crossing windows OUT->R1, OUT->R1->R2 AND all-in-R window R1->R2)
        days = [
            {
                "id": "d1",
                "week": "2016-11-07",
                "day": 0,
                "spans": [
                    [
                        {"place": "P_OUT", "zone": "Z_OUT", "type": "cafe", "start_bin": 10, "end_bin": 12, "left_reason": "gap", "right_reason": "observed"},
                        {"place": "P_R1", "zone": "Z_R1", "type": "classroom", "start_bin": 12, "end_bin": 14, "left_reason": "observed", "right_reason": "observed"},
                        {"place": "P_R2", "zone": "Z_R2", "type": "circulation", "start_bin": 14, "end_bin": 16, "left_reason": "observed", "right_reason": "gap"},
                    ]
                ],
            }
        ]
        feat = extract_region_features(days, [], scene, "R")
        v = feat["volume"]
        self.assertEqual(v["primary_window_all_in_r"] + v["primary_window_crossing"], v["primary_window_count"])
        self.assertEqual(v["primary_window_all_in_r"], 1)  # R1 -> R2
        self.assertEqual(v["primary_window_crossing"], 2)  # OUT -> R1, OUT -> R1 -> R2
        self.assertEqual(v["active_in_r_device_days"], 1)
        self.assertEqual(v["in_r_device_minutes"], 20)
        # P_R1 has observed start (came from P_OUT!) and observed end (went to P_R2!) -> 10 min uncensored dwell!
        self.assertEqual(feat["dwell_overall"].get((10, True)), 1)

        # Score against empty real -> zero real denominator returns null ratio
        empty_feat = extract_region_features([], [], scene, "R")
        scored = score_region_pair(feat, empty_feat, individual_support=list(feat["motifs_all"]), group_support=[])
        self.assertIsNone(scored["volume"]["in_r_device_minutes"]["ratio"])
        self.assertEqual(scored["volume"]["in_r_device_minutes"]["null_reason"], "zero_real_denominator")

        # Timing ablation floor check
        t_res = timing_ablation_score({"k1": [(10.0, 20.0)] * 5}, {"k1": [(20.0, 20.0)] * 5}, min_complete=5)
        self.assertGreater(t_res["value"], 0.0)
        t_low = timing_ablation_score({"k1": [(10.0, 20.0)] * 4}, {"k1": [(20.0, 20.0)] * 5}, min_complete=5)
        self.assertIsNone(t_low["value"])


if __name__ == "__main__":
    unittest.main()
