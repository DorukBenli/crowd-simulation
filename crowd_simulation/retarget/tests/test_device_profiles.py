import unittest

from crowd_simulation.retarget.device_profiles import closed_prefix, later_handoffs, profile


class DeviceProfileTests(unittest.TestCase):
    def test_closed_prefix_deduplicates_and_respects_cutoff(self):
        def row(a, b, device="test"):
            return {"source_start_minute": a, "source_end_minute": b, "ap": "x", "device": device}
        data = [row(99, 110), row(100, 110), row(100, 110), row(149, 151),
                row(110, 150), row(105, 115, "other")]
        self.assertEqual(closed_prefix(data, 100, 150, lambda d: d == "test"),
                         {"test": {(0, 10, "x"), (10, 50, "x")}})

    def test_overlapping_exposure_and_ambiguous_start(self):
        # The first three sessions cover 30 distinct night minutes.
        sessions = {(0, 20, "a"), (10, 30, "b"), (10, 20, "c"),
                    (1440 + 360, 1440 + 370, "a"), (1440 + 370, 1440 + 380, "b")}
        self.assertEqual(profile(sessions), [10, 60 / 50, 30 / 50, 2.5])
        self.assertIsNone(profile({(0, 10, "a")}))

    def test_handoff_outcome_has_two_post_cutoff_stable_observations(self):
        runs = [(0, 8, "a"), (8, 12, "b"), (12, 14, "c"), (14, 15, None),
                (15, 18, "d"), (18, 25, None), (25, 29, "e")]
        self.assertEqual(later_handoffs(runs, 10), 1)
        self.assertEqual(later_handoffs(runs, 12), 1)
