"""Unit tests for M3 score-only 6-pair real-week references and null-on-zero ratio (T-015)."""
from __future__ import annotations

import unittest

from experiments.e1.metrics import extract_region_features
from experiments.e1.references import compute_real_week_references, distance_ratio


class TestReferences(unittest.TestCase):
    def test_six_control_pairs_and_zero_floor_null_ratio(self) -> None:
        scene = {
            "zones": {
                "Z_R1": {"zone_id": "Z_R1", "building": "R", "type": "classroom"},
                "Z_R2": {"zone_id": "Z_R2", "building": "R", "type": "cafe"},
            },
            "place_to_zone": {"P_R1": "Z_R1", "P_R2": "Z_R2"},
        }
        weeks = ["2016-10-17", "2016-10-24", "2016-10-31"]
        feats = {}
        for arm in ("A", "B"):
            for w_idx, w in enumerate(weeks):
                days = [
                    {
                        "id": f"{arm}_d{i}",
                        "week": w,
                        "day": 0,
                        "spans": [
                            [
                                {"place": "P_R1", "zone": "Z_R1", "type": "classroom", "start_bin": 10 + w_idx, "end_bin": 12 + w_idx, "left_reason": "gap", "right_reason": "observed"},
                                {"place": "P_R2", "zone": "Z_R2", "type": "cafe", "start_bin": 12 + w_idx, "end_bin": 14 + w_idx, "left_reason": "observed", "right_reason": "observed"},
                                {"place": "P_R1", "zone": "Z_R1", "type": "classroom", "start_bin": 14 + w_idx, "end_bin": 16 + w_idx, "left_reason": "observed", "right_reason": "gap"},
                            ]
                        ],
                    }
                    for i in range(5)
                ]
                feats[(arm, w)] = extract_region_features(days, [], scene, "R")

        vocab = sorted(feats[("A", weeks[0])]["motifs_all"])
        ref = compute_real_week_references(feats, weeks, individual_support=vocab, group_support=[])
        self.assertEqual(ref["n_control_pairs"], 6)
        self.assertFalse(ref["summary"]["primary_shape_jsd"]["incomplete_controls"])
        self.assertEqual(ref["summary"]["primary_shape_jsd"]["valid_pairs"], 6)
        # All 6 identical motif histories give d_real == 0.0 -> ratio MUST return None with zero_real_reference_floor!
        self.assertAlmostEqual(ref["summary"]["primary_shape_jsd"]["d_real"], 0.0, places=9)
        rat, rsn = distance_ratio(0.25, ref["summary"]["primary_shape_jsd"]["d_real"])
        self.assertIsNone(rat)
        self.assertEqual(rsn, "zero_real_reference_floor")
        # Positive noise floor gives valid ratio
        rat2, rsn2 = distance_ratio(0.25, 0.50)
        self.assertIsNone(rsn2)
        self.assertAlmostEqual(rat2, 0.5, places=9)


if __name__ == "__main__":
    unittest.main()
