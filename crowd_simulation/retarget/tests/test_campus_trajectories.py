import unittest

try:
    import numpy as np
    from crowd_simulation.retarget.campus_trajectories import CampusGraph, is_walkable_path, project, resample
    from crowd_simulation.retarget.walkway_graph import route
except ModuleNotFoundError as exc:
    if exc.name not in {"numpy", "scipy"}:
        raise
    np = None


@unittest.skipIf(np is None, "campus geometry uses NumPy and SciPy")
class CampusTrajectoryTest(unittest.TestCase):
    def test_legal_bank_contains_shortest_and_two_sides_of_a_barrier(self):
        mask = np.ones((21, 55), dtype=bool)
        mask[5:16, 15:38] = False
        graph = CampusGraph(mask)
        a, b = (2, 10), (52, 10)
        bank = graph.bank(a, b)
        self.assertGreaterEqual(len(bank), 2)
        self.assertTrue(any((p[p[:, 0] == 25, 1] < 5).any() for p in bank))
        self.assertTrue(any((p[p[:, 0] == 25, 1] >= 16).any() for p in bank))
        shortest = np.linalg.norm(np.diff(route(mask, a, b), axis=0), axis=1).sum()
        for i, (path, reversed_path) in enumerate(zip(bank, graph.bank(b, a))):
            self.assertTrue(is_walkable_path(mask, path))
            np.testing.assert_equal(path, reversed_path[::-1])
            np.testing.assert_equal(path[[0, -1]], [a, b])
            self.assertEqual(len(path), len(np.unique(path, axis=0)))
            length = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
            self.assertLessEqual(length, 1.5 * shortest + 1e-7)
            if i == 0:
                self.assertAlmostEqual(length, shortest)
        indices, errors = project([resample(path) for path in bank], bank)
        np.testing.assert_equal(indices, np.arange(len(bank)))
        np.testing.assert_equal(errors, 0)

    def test_rejects_invalid_endpoints_and_preserves_single_corridor(self):
        mask = np.zeros((8, 20), dtype=bool)
        mask[2, 1:16] = True
        mask[3, 16] = True  # isolated diagonal contact
        graph = CampusGraph(mask)
        self.assertEqual(len(graph.bank((1, 2), (15, 2))), 1)
        for end in [(0, 0), (16, 3), (-1, 2), (1, 2), (7.5, 2)]:
            with self.assertRaises(ValueError):
                graph.bank((1, 2), end)
        train = graph.sample_pairs(15, seed=42, min_chord=3)
        test = graph.sample_pairs(15, seed=42, min_chord=3, exclude=[(b, a) for a, b in train])
        self.assertEqual(len(set(train).union(test)), 30)
        self.assertEqual(train, graph.sample_pairs(15, seed=42, min_chord=3))

    def test_compressed_path_checks_interior_pixels_and_corners(self):
        mask = np.ones((5, 5), dtype=bool)
        mask[2, 1] = False
        self.assertFalse(is_walkable_path(mask, [(0, 0), (4, 4)]))
        self.assertFalse(is_walkable_path(mask, [(0, 2), (4, 2)]))
        self.assertFalse(is_walkable_path(mask, [(0, 0), (4, 3)]))
        self.assertTrue(is_walkable_path(mask, [(4, 0), (4, 4), (2, 2)]))
        np.testing.assert_equal(resample([(0, 0), (0, 4), (4, 4)], 3), [(0, 0), (0, 4), (4, 4)])
