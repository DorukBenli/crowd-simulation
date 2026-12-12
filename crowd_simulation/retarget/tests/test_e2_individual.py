import gzip
import json
from pathlib import Path
import tempfile
import unittest

from crowd_simulation.retarget.e2_individual import prepare, compare, _km, _js
from crowd_simulation.retarget.pilot_metrics import restricted_dwell_w1, motif_shape_jsd


class IndividualTests(unittest.TestCase):
    def test_fixture(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for arm, shift in (("A", 0), ("B", 2)):
                rows = [
                    {"id": "one", "day": 0, "spans": [[
                        ["a", "cafe", shift, shift + 2],
                        ["b", "library", shift + 2, shift + 8],
                        ["c", "office", shift + 8, shift + 9]]]},
                    {"id": "two", "day": 1, "spans": [[
                        ["a", "cafe", shift, shift + 2],
                        ["b", "library", shift + 2, shift + 8]]]},
                ]
                for week in ("2024-01-01", "2024-01-08"):
                    with gzip.open(root / f"{arm}-{week}-days.jsonl.gz", "wt", encoding="utf-8") as f:
                        for row in rows:
                            f.write(json.dumps(row) + "\n")
            data = prepare(root, ["2024-01-01", "2024-01-08"])
            left = [("A", "2024-01-01"), ("A", "2024-01-08")]
            right = [("B", "2024-01-01"), ("B", "2024-01-08")]
            result = compare(data, left, right, draws=20, seed=7)
            self.assertEqual(result["support"]["left_devices"], 2)
            self.assertEqual(result["support"]["left_device_days"], 4)
            self.assertAlmostEqual(result["metrics"]["occupancy_w1_min"], 10)
            self.assertAlmostEqual(result["metrics"]["dwell_w1_min:library"], 0)
            self.assertAlmostEqual(result["metrics"]["motif_shape_jsd"], 0)
            self.assertEqual(result, compare(data, left, right, draws=20, seed=7))
            self.assertIsNone(compare(data, left, right, draws=0, seed=7)["intervals"]["occupancy_w1_min"])
            json.dumps(result, allow_nan=False)

    def test_js_matches_pilot(self):
        import numpy as np
        rng = np.random.default_rng(42)
        for _ in range(30):
            a = rng.integers(0, 10, 31).astype(float)
            b = rng.integers(0, 10, 31).astype(float)
            present = (a + b) > 0
            expected = motif_shape_jsd(dict(enumerate(a[present])), dict(enumerate(b[present])))
            self.assertAlmostEqual(_js(a, b), expected, places=14)
        self.assertIsNone(_js(np.zeros(3), np.ones(3)))

    def test_km_censoring_and_horizon(self):
        import numpy as np
        counts = np.zeros((7, 2))
        counts[1, 1] = 1
        counts[2, 0] = 1
        self.assertIsNone(_km(counts))
        counts[6, 0] = 1
        a = _km(counts)
        other = np.zeros((7, 2))
        other[6, 1] = 1
        b = _km(other)
        observed = float(5 * abs(a - b).sum())
        expected = restricted_dwell_w1([(5, True), (10, False), (30, False)], [(30, True)], horizon_min=30)
        self.assertAlmostEqual(observed, expected)


if __name__ == "__main__":
    unittest.main()
