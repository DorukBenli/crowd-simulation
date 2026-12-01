import unittest

from crowd_simulation.retarget.pilot_score import PRIMARY_METRICS, gap_closed, score_pilot_fold


class GapClosedTests(unittest.TestCase):
    def test_interpretation_and_unclipped_scores(self):
        # The lower-is-better reference distances leave four units to recover.
        for method, expected in [(10, -0.5), (8, 0), (6, 0.5), (4, 1), (2, 1.5)]:
            with self.subTest(method=method):
                self.assertEqual(
                    gap_closed(method, 8, 4),
                    {"status": "defined", "denominator": 4, "value": expected},
                )

    def test_negative_tied_and_negligible_denominators(self):
        for baseline, oracle in [(2, 3), (2, 2), (1e-10, 0), (1e-9, 0)]:
            with self.subTest(baseline=baseline, oracle=oracle):
                self.assertEqual(
                    gap_closed(1, baseline, oracle),
                    {"status": "undefined", "denominator": baseline - oracle, "value": None},
                )
        self.assertEqual(gap_closed(1e-9, 2e-9, 0)["value"], 0.5)

    def test_absolute_tolerance_in_metric_units(self):
        self.assertEqual(gap_closed(1, 3, 2, epsilon=1)["status"], "undefined")
        self.assertEqual(gap_closed(1, 3, 2, epsilon=0.5)["value"], 2)

    def test_invalid_distances_and_tolerance(self):
        defaults = dict(method_distance=6, baseline_distance=8, oracle_distance=4, epsilon=1e-9)
        for name in defaults:
            for invalid in (-1, float("nan"), float("inf"), True, "4"):
                with self.subTest(name=name, invalid=invalid), self.assertRaisesRegex(ValueError, name):
                    gap_closed(**{**defaults, name: invalid})

    def test_baseline_is_chosen_on_validation_and_composite_scales_per_metric(self):
        validation = {key: {"B4": 2, "B5": 3} for key in PRIMARY_METRICS}
        evaluation = {key: {"B4": 8, "B5": 1} for key in PRIMARY_METRICS}
        method = dict.fromkeys(PRIMARY_METRICS, 5)
        oracle = dict.fromkeys(PRIMARY_METRICS, 2)
        method["occupancy_w1"] = 2
        result = score_pilot_fold(validation, evaluation, method, oracle)
        self.assertEqual(result["composite"], 0.625)
        self.assertEqual(result["undefined_count"], 0)
        self.assertEqual(result["metrics"]["dwell_w1"]["baseline"], "B4")

        evaluation["dwell_w1"]["B4"] = None
        result = score_pilot_fold(validation, evaluation, method, oracle)
        self.assertIsNone(result["composite"])
        self.assertEqual(result["undefined_count"], 1)
        self.assertEqual(result["metrics"]["dwell_w1"]["baseline"], "B4")
