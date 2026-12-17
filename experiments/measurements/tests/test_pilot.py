from pathlib import Path
import tempfile
import unittest

from experiments.e1.contracts import load_config
from experiments.e1.runner import _save_gz_json
from experiments.measurements.pilot import _checked_real_features, _contrast_rows, window_counts


class CacheCheckTests(unittest.TestCase):
    def test_warm_cache_is_compared_to_fresh_detector_features(self):
        scene = {"zones": {"z": {"building": "FENS"}}, "place_to_zone": {"a": "z"}}
        args = ("B", "2016-11-07", "FENS", set(), scene, load_config())
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            detector = cache / "eval_features/real_campus_det_B_2016-11-07_d100_sNone_cw1.json.gz"
            stay = dict(place="a", type="office", start_bin=1, end_bin=3)
            source = dict(days=[dict(id="device", day=0, spans=[[stay]])], groups=[])
            _save_gz_json(detector, source)
            _checked_real_features(*args, cache_root=cache)
            path, = detector.parent.glob("real_eval_v2_*.json.gz")
            original = path.read_bytes()
            stay["end_bin"] += 1
            _save_gz_json(detector, source)
            with self.assertRaisesRegex(ValueError, "Cache mismatch"):
                _checked_real_features(*args, cache_root=cache)
            self.assertEqual(path.read_bytes(), original)


class ContrastTableTests(unittest.TestCase):
    def test_missing_intervals_and_undefined_pairs(self):
        for value in (3.0, None):
            with self.subTest(delta=value):
                cells = [dict(train_arm="A", seed=17, method="B2", dwell_min=4.0 if value else None),
                         dict(train_arm="A", seed=17, method="Ours-Individual", dwell_min=1.0)]
                contrast = dict(left_method="B2", right_method="Ours-Individual", point_delta=value,
                                seed_deltas=[value], ci_95=None, valid_bootstrap_draws=0)
                results = dict(folds=[dict(train_arm="A", contrasts={"dwell": contrast})],
                               pooled={"dwell": dict(pooled_mean_delta=value, ci_95=None,
                                                     valid_bootstrap_draws=0)})
                rows = _contrast_rows(results, cells, "matched")
                self.assertEqual([r["train_arm"] for r in rows], ["A", "both"])
                for row in rows:
                    self.assertEqual(row["delta"], value)
                    self.assertEqual((row["lower"], row["upper"], row["valid_draws"]), (None, None, 0))


class WindowCountsTests(unittest.TestCase):
    def test_shared_minima_and_secondary_shortfalls(self):
        def sample(n):
            return {"motifs_all": {"a": n}}

        def fold(individual, real):
            methods = {"Ours-Individual": sample(individual), "B2": sample(16), "B1": sample(20),
                       "Ours-Group": sample(8), "Ours-Shuffled": sample(7), "B4": sample(3)}
            return {"real_feat": sample(real), "seeds": {17: methods, 43: {**methods, "B2": sample(15)}}}

        folds = [fold(17, 20), fold(14, 17)]
        counts = window_counts(folds, {"control": sample(19)})
        self.assertEqual(counts, {"Ours-Individual": 14, "B2": 14, "B1": 14,
                                  "Ours-Group": 7, "Ours-Shuffled": 7, "B4": 3})
        self.assertEqual(window_counts(folds, {"control": sample(10)})["B2"], 10)
        self.assertEqual(window_counts([fold(17, 20)], {"control": sample(18)})["B2"], 15)
        self.assertEqual(window_counts([fold(17, 9)], {"control": sample(18)})["B2"], 9)
