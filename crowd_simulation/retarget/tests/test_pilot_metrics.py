import math
import unittest

from crowd_simulation.retarget.pilot_metrics import (
    motif_shape_jsd, occupancy_w1, od_distance, restricted_dwell_w1,
)
from crowd_simulation.retarget.timing import marginal_w1


class MotifShapeTests(unittest.TestCase):
    def test_divergence_in_bits_with_and_without_smoothing(self):
        left, right = {"ABA": 50}, {"ABC": 1}
        self.assertEqual(motif_shape_jsd(left, right, smoothing=0), 1)
        epsilon = 1e-6
        q = epsilon / (1 + 2 * epsilon)
        expected = 1 + q * math.log2(q) + (1 - q) * math.log2(1 - q)
        self.assertAlmostEqual(motif_shape_jsd(left, right), expected)
        self.assertEqual(motif_shape_jsd(left, right), motif_shape_jsd(right, left))

    def test_fixed_support_and_proportional_counts(self):
        support = ["ABA", "AB", "ABC"]
        self.assertEqual(motif_shape_jsd({"AB": 1, "ABA": 3}, {"AB": 2, "ABA": 6},
                                         support=support), 0)
        self.assertIsNone(motif_shape_jsd({}, {"AB": 5}, support=support))
        self.assertIsNone(motif_shape_jsd({"AB": 0}, {"AB": 0}))
        with self.assertRaisesRegex(ValueError, "Support"):
            motif_shape_jsd({"ABA": 1}, {"ABC": 1}, support=["ABA", "AB"])
        with self.assertRaisesRegex(ValueError, "duplicates"):
            motif_shape_jsd({"ABA": 1}, {"ABC": 1}, support=["ABA", "ABA", "ABC"])


class FlowTests(unittest.TestCase):
    def test_overlap_disjoint_scale_and_empty(self):
        ab, ba = ("A", "B"), ("B", "A")
        self.assertEqual(od_distance({ab: 2}, {ab: 2}), 0)
        self.assertAlmostEqual(od_distance({ab: 2}, {ab: 4}), 1 / 3)
        self.assertEqual(od_distance({ab: 2}, {ba: 2}), 1)
        self.assertEqual(od_distance({ab: 4, ba: 2}, {ab: 2}), 0.5)
        self.assertEqual(od_distance({}, {ba: 3}), 1)
        self.assertIsNone(od_distance({ab: 0}, {}))


class OccupancyTests(unittest.TestCase):
    def test_moves_clock_mass_in_minutes(self):
        minutes = [60, 65, 70, 75]
        self.assertEqual(occupancy_w1(minutes, [1, 0, 0, 0], [0, 0, 0, 10]), 15)
        self.assertEqual(occupancy_w1(minutes, [2, 2, 0, 0], [0, 1, 0, 1]), 7.5)
        self.assertEqual(occupancy_w1(minutes, [0, 2, 1, 0], [0, 4, 2, 0]), 0)
        self.assertIsNone(occupancy_w1(minutes, [0] * 4, [0, 0, 1, 0]))
        self.assertIsNone(occupancy_w1([], [], []))
        self.assertEqual(occupancy_w1([0], [1], [2]), 0)

    def test_invalid_or_incomplete_clock(self):
        for minutes in [[0, 0], [2, 1], [0, 1, 3], [-1], [1440]]:
            with self.subTest(minutes=minutes), self.assertRaises(ValueError):
                occupancy_w1(minutes, [1] * len(minutes), [1] * len(minutes))
        with self.assertRaisesRegex(ValueError, "common grid"):
            occupancy_w1([60, 65], [1], [2, 3])


class CensoredDwellTests(unittest.TestCase):
    def test_uncensored_matches_plain_w1_with_different_sizes(self):
        x, y = [0, 3, 4, 10], [1, 1, 4, 6, 9, 20]
        expected = marginal_w1(zip(x), zip(y))[0]
        left = [(t, True) for t in x]
        right = [(t, True) for t in y]
        for horizon in (20, 60):
            self.assertAlmostEqual(restricted_dwell_w1(left, right, horizon_min=horizon), expected)
            self.assertAlmostEqual(restricted_dwell_w1(right, left, horizon_min=horizon), expected)
        self.assertEqual(restricted_dwell_w1(left, left, horizon_min=60), 0)

    def test_censoring_does_not_create_a_departure(self):
        # Left survival drops to 1/2 at 2 despite the tied censor, then to 0 at 8.
        left = [(2, True), (2, True), (2, False), (8, True)]
        right = [(4, True), (8, False)]
        # From [2,4) the difference is 1/2; on [4,8) both are 1/2.
        self.assertEqual(restricted_dwell_w1(left, right, horizon_min=8), 1)
        self.assertEqual(restricted_dwell_w1(left, right, horizon_min=3), 0.5)
        # Horizon falls beyond the right-hand follow-up and positive tail.
        self.assertIsNone(restricted_dwell_w1(left, right, horizon_min=9))

    def test_no_events_but_at_risk_through_common_horizon(self):
        self.assertEqual(restricted_dwell_w1([(10, False)], [(0, True)], horizon_min=8), 8)
        self.assertIsNone(restricted_dwell_w1([(10, False)], [(0, True)], horizon_min=11))
        self.assertIsNone(restricted_dwell_w1([], [(1, True)], horizon_min=2))
        self.assertIsNone(restricted_dwell_w1([(1, True)], [], horizon_min=2))


class InputTests(unittest.TestCase):
    def test_invalid_counts_and_flags(self):
        for bad in [True, float("inf"), float("nan"), -1, None]:
            with self.subTest(value=bad):
                for calculate in (
                    lambda: motif_shape_jsd({"AB": bad}, {"AB": 1}),
                    lambda: od_distance({("A", "B"): bad}, {}),
                    lambda: occupancy_w1([60], [bad], [1]),
                    lambda: restricted_dwell_w1([(bad, True)], [], horizon_min=10),
                ):
                    with self.assertRaises(ValueError):
                        calculate()
        with self.assertRaisesRegex(ValueError, "pairs"):
            od_distance({"AB": 1}, {})
        with self.assertRaisesRegex(ValueError, "event_observed"):
            restricted_dwell_w1([(4, 0)], [(2, True)], horizon_min=5)
        with self.assertRaisesRegex(ValueError, "positive"):
            restricted_dwell_w1([], [], horizon_min=0)


if __name__ == "__main__":
    unittest.main()
