import unittest
from math import dist

try:
    import numpy as np
    from crowd_simulation.retarget.walkway_graph import components, route, snap
except ModuleNotFoundError as exc:
    if exc.name not in ("numpy", "scipy"):
        raise
    np = None


@unittest.skipIf(np is None, "walkway routing uses NumPy and SciPy")
class WalkwayGraphTest(unittest.TestCase):
    def test_disconnected_corner_and_boundary(self):
        mask = np.eye(3, dtype=bool)
        labels, sizes = components(mask)
        self.assertEqual(sizes.tolist(), [0, 1, 1, 1])
        self.assertNotEqual(labels[0, 0], labels[1, 1])
        self.assertEqual(route(mask, (0, 0), (2, 2)), [])
        mask = np.zeros((2, 4), dtype=bool)
        mask[0, -1] = mask[1, 0] = True
        self.assertEqual(route(mask, (3, 0), (0, 1)), [])

    def test_snap_radius_and_coordinate_order(self):
        mask = np.zeros((3, 5), dtype=bool)
        mask[1, 1] = mask[1, 3] = True
        self.assertEqual(snap(mask, (2, 1), 1), (1, 1))
        self.assertIsNone(snap(mask, (2, 1), .99))
        self.assertIsNone(snap(mask, (-2, -2), 2))
        self.assertEqual(route(mask, (2, 1), (1, 1), snap_radius=1), [(1, 1)])

    def test_diagonal_distance_and_detour(self):
        mask = np.ones((4, 5), dtype=bool, order="F")
        path = route(mask, (0, 0), (4, 2))
        self.assertAlmostEqual(sum(dist(a, b) for a, b in zip(path, path[1:])), 2 + 2 * 2**.5)
        mask[:3, 2] = False
        path = route(mask, (0, 1), (4, 1))
        self.assertEqual((path[0], path[-1]), ((0, 1), (4, 1)))
        self.assertIn((2, 3), path)
        for (x, y), (u, v) in zip(path, path[1:]):
            self.assertLessEqual(max(abs(x-u), abs(y-v)), 1)
            self.assertTrue(mask[v, u] and mask[y, u] and mask[v, x])
