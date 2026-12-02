import unittest

try:
    import numpy as np
    from crowd_simulation.retarget.scene_flow import load_flow, predict
    from crowd_simulation.retarget.scene_routes import SceneGraph, event_features
except ModuleNotFoundError as exc:
    if exc.name not in {"numpy", "scipy", "torch"}:
        raise
    np = None


@unittest.skipIf(np is None, "scene inference requires NumPy, SciPy and PyTorch")
class SceneFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = SceneGraph()
        cls.model, cls.steps = load_flow(cls.scene)

    def test_replan_at_float32_edge_point_keeps_both_world_endpoints(self):
        start = np.array([-246.47325134277344, -18.853572845458984])
        goal = self.scene.anchors["04 Engineering"]
        bank = self.scene.world_bank(start, goal)
        options = dict(bank=bank, seed=73, center=(-104.996544, -27.643515))
        before = predict(self.scene, self.model, self.steps, start, goal, **options)
        after = predict(self.scene, self.model, self.steps, start, goal, strength=1., **options)
        attrs = event_features(bank, options["center"])
        self.assertLess(attrs[after["route_index"], 1], attrs[before["route_index"], 1])
        for result in (before, after):
            path = np.asarray(result["trajectory_xyz"])
            np.testing.assert_array_equal(path[[0, -1], :2], [start, goal])
            np.testing.assert_array_equal(path[:, 2], np.full(len(path), self.scene.z))

    def test_same_triangle_and_outside_requests(self):
        tri = self.scene.tri[np.linalg.norm(self.scene.tri[:, 1] - self.scene.tri[:, 0], axis=1).argmax()]
        a, b = tri.mean(0), tri[0]*.4 + tri[1]*.3 + tri[2]*.3
        path, = self.scene.world_bank(a, b)
        np.testing.assert_array_equal(path, [a, b])
        with self.assertRaisesRegex(ValueError, "outside"):
            self.scene.world_bank(a, (2e5, 2e5))

    def test_event_exposure_uses_full_segments_and_scales_with_radius(self):
        paths = [np.array([[-20., 0.], [20., 0.]]), np.array([[-20., 10.], [20., 10.]])]
        attrs = event_features(paths, (0, 0), radius=5., strength=.75)
        np.testing.assert_array_equal(attrs, [[0, 1, .75], [0, 0, .75]])


if __name__ == "__main__":
    unittest.main()
