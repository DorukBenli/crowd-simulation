import importlib.util
import unittest

from crowd_simulation.retarget import diffusion_trial as trial
from crowd_simulation.retarget.path_replay import position


class MeetingExecutionTest(unittest.TestCase):
    def test_fifo_and_shared_dwell(self):
        case = ((0, 0), (1, 1), 108, True)
        result = trial.execute((1, 1), *case, (0, 0))
        self.assertAlmostEqual(result["mean_gate_wait_s"], 4)
        self.assertAlmostEqual(result["dwell_lost_s"], trial.PATH_LENGTH[1] + 8 - 108)
        self.assertEqual(result["on_time"], 0)
        separate = trial.execute((0, 1), *case, (0, 0))
        self.assertEqual(separate["mean_gate_wait_s"], 0)

    def test_forecaster_cannot_use_queue_residual(self):
        a = ((0, 4), (1, 1), 112, False, (95, 0), (0, 95))
        b = (*a[:-1], (95, 0))
        self.assertEqual(trial.choose(((0, 1), (0, 1)), a), (1, 1))
        self.assertEqual(trial.choose(((0, 1), (0, 1)), b), (1, 1))
        self.assertGreater(trial.execute((1, 1), *a[:4], a[-1])["late_s"], 25)


@unittest.skipUnless(importlib.util.find_spec("numpy"), "optional diffusion experiment uses NumPy")
class ProjectionTest(unittest.TestCase):
    def test_known_polylines_and_set_equivalence(self):
        import numpy as np
        paths = np.array([[position(name, u) for u in np.linspace(0, 1, 20)]
                          for name in trial.BRANCHES])
        routes, errors = trial.project_paths(paths)
        np.testing.assert_equal(routes, [0, 1])
        np.testing.assert_allclose(errors, 0, atol=1e-10)
        shared = np.tile([[0, 1], [1, 0]], (32, 1, 1))
        results, deltas, _ = trial.compare_candidates(shared, 19)
        self.assertEqual(results["diffusion_meeting"], results["graph_meeting"])
        self.assertEqual(deltas["diffusion_meeting_minus_graph_meeting"]["paired_episode_bootstrap_95"], [0, 0])

    def test_missing_branch_receives_no_fallback(self):
        import numpy as np
        only_shortest = np.ones((32, 2, 4), dtype=int)
        stats, _, _ = trial.compare_candidates(only_shortest, 37)
        self.assertEqual(stats["graph_shortest"], stats["diffusion_meeting"])
        self.assertEqual(stats["diffusion_destination"], stats["diffusion_meeting"])


if __name__ == "__main__":
    unittest.main()
