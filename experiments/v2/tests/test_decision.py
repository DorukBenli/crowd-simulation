import unittest

from experiments.e1.contracts import enumerate_stage_cells, load_config
from experiments.v2.decision import PAIRS, INDIVIDUAL, RATIOS, verdict


class Decision(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.cells = [dict(cell_id=c.cell_id, method=c.method, eligible=True, status="completed",
                           matched_jsd=.1, dwell_min=1., occupancy_min=2.,
                           vol_ratio_primary_window_count=2., vol_ratio_device_minutes=.5)
                      for c in enumerate_stage_cells(self.cfg, "m5")]
        self.bootstrap = {"pooled": {k: dict(pooled_mean_delta=1., ci_95=[.1, 2.],
            buildings_positive=3, buildings_represented=4, folds_defined=16, valid_bootstrap_draws=1000)
            for k in PAIRS}}

    def check(self, **kwargs):
        return verdict(self.cfg, self.cells, self.bootstrap, audits_passed=kwargs.get("audit", True))

    def test_exact_bounds_and_secondary(self):
        next(r for r in self.cells if r["method"] == "Ours-Group")["status"] = "failed"
        self.assertEqual(self.check()["verdict"], "supported")

    def test_distance_interval_buildings_and_completeness(self):
        for metric in PAIRS:
            row = self.bootstrap["pooled"][metric]
            for key, value, expected in (("pooled_mean_delta", 0, "not_supported"),
                    ("ci_95", [0, 1], "not_supported"), ("buildings_positive", 2, "not_supported"),
                    ("buildings_represented", 3, "inconclusive"), ("folds_defined", 15, "inconclusive"),
                    ("ci_95", None, "inconclusive"), ("valid_bootstrap_draws", 999, "inconclusive")):
                with self.subTest(metric=metric, key=key):
                    old, row[key] = row[key], value
                    self.assertEqual(self.check()["verdict"], expected)
                    row[key] = old

    def test_each_volume_per_fold_after_seed_averaging(self):
        first = next(r for r in self.cells if r["method"] == INDIVIDUAL)
        for ratio, value in zip(RATIOS, (.49, 2.01)):
            old, first[ratio] = first[ratio], value
            self.assertEqual(self.check()["verdict"], "not_supported")
            first[ratio] = None
            self.assertEqual(self.check()["verdict"], "inconclusive")
            first[ratio] = old
        first[RATIOS[0]] = .4
        second = [r for r in self.cells if r["method"] == INDIVIDUAL][1]
        second[RATIOS[0]] = .6
        self.assertEqual(self.check()["verdict"], "supported")

    def test_required_pair_exclusion_audit_and_matrix(self):
        self.assertEqual(self.check(audit=False)["verdict"], "inconclusive")
        b2 = next(r for r in self.cells if r["method"] == "B2")
        for key, value in (("eligible", False), ("matched_jsd", None), ("dwell_min", float("nan"))):
            old, b2[key] = b2[key], value
            self.assertEqual(self.check()["verdict"], "inconclusive")
            b2[key] = old
        self.cells.pop()
        self.assertEqual(self.check()["verdict"], "inconclusive")
