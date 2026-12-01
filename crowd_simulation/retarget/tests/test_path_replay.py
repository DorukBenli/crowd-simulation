import math
import unittest
from itertools import pairwise

from crowd_simulation.retarget.path_replay import (
    END, ROUTES, START, branch_probability, experiment, position, synthetic_track,
)


class PathReplayTests(unittest.TestCase):
    def test_ambiguous_endpoints_and_noisy_branch_cue(self):
        for route in ROUTES:
            self.assertLess(math.dist(position(route, 0), START), 1e-9)
            self.assertLess(math.dist(position(route, 1), END), 1e-9)
        self.assertNotEqual(position("lawn", .5), position("art_studios", .5))
        self.assertEqual(branch_probability(.8, None), .8)
        self.assertAlmostEqual(branch_probability(.5, "art_studios"), .9)
        self.assertAlmostEqual(branch_probability(.8, "art_studios"), 36/37)
        self.assertAlmostEqual(branch_probability(.8, "lawn"), 4/13)

    def test_linear_playback_stays_on_digitised_edges_including_corners(self):
        for seed in (0, 1):  # one draw on each branch
            track = synthetic_track("unscheduled", seed)
            self.assertEqual(track, synthetic_track("unscheduled", seed))
            samples = track["samples"]
            self.assertEqual(sorted({row["t_s"] for row in samples}), [row["t_s"] for row in samples])
            self.assertEqual((samples[0]["t_s"], samples[-1]["t_s"]), (0, 120))
            for left, right in pairwise(row["xy_pdf_points"] for row in samples):
                self.assertTrue(any(
                    all(abs(math.dist(a, x) + math.dist(x, b) - math.dist(a, b)) < 1e-9
                        for x in (left, right))
                    for a, b in pairwise(ROUTES[track["route"]])
                ))

    def test_planted_cues_improve_probability_score_under_known_observer(self):
        results = experiment(2000, seed=73)["scenarios"]
        for run in results.values():
            self.assertLess(abs(run["art_studios_draws"] / run["draws"] - run["prior_art"]), .03)
            self.assertLess(run["brier_updated"], run["brier_prior"])
            self.assertGreater(run["missing_cues"], 0)

    def test_tick_returns_weighted_current_positions_and_only_future_playback(self):
        prior = synthetic_track("unscheduled", 0, 58)
        updated = synthetic_track("unscheduled", 0, 58, "art_studios")
        self.assertEqual((prior["route"], updated["route"]), ("lawn", "art_studios"))
        self.assertEqual(updated["samples"][0]["t_s"], 58)
        self.assertAlmostEqual(updated["current_hypotheses"]["art_studios"]["probability"], .9)
        self.assertEqual(updated["samples"][0]["xy_pdf_points"], position("art_studios", 58/120))
        with self.assertRaises(ValueError):
            synthetic_track("unscheduled", 0, 0, "art_studios")


if __name__ == "__main__":
    unittest.main()
