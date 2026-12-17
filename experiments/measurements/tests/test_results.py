"""Check the public replay tables without access to campus records."""
import csv
import json
from statistics import mean, median
import unittest

from experiments.measurements.tracking import RESULTS


def rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class ResultTests(unittest.TestCase):
    def test_e2_calendar_reference_and_sample_totals(self):
        replay = json.loads((RESULTS / "e2-matched.json").read_text(encoding="utf-8"))
        design = {(d["test_week"], d["train_arm"]): d for d in replay["design"]}
        self.assertEqual(len(design), 6)
        original = rows(RESULTS.parents[1] / "e2/results/e2.csv")
        old = {(r["test_week"], r["train_arm"], r["metric"]): r for r in original}
        self.assertEqual(len(replay["rows"]), 156)
        for row in replay["rows"]:
            key = (row["test_week"], row["train_arm"])
            previous = old.pop((*key, row["metric"]))
            self.assertAlmostEqual(float(previous["d_real"]), row["old_reference"])
            self.assertAlmostEqual(float(previous["distance"]), row["old_distance"])
            controls = design[key]["controls"]
            self.assertEqual(len(controls), row["controls"])
            self.assertEqual(len(controls), len(row["revised_control_distances"]))
            self.assertAlmostEqual(median(row["revised_control_distances"]), row["matched_reference"])
            self.assertAlmostEqual(median(row["full_control_distances"]), row["full_reference"])
            self.assertAlmostEqual(row["matched_distance"] / row["matched_reference"], row["matched_ratio"])
            self.assertEqual(row["interval_valid_draws"], 500)
            if row["sample_count"]:
                target, *history = row["full_counts"]
                self.assertEqual(row["sample_count"], min(map(min, history)) * 9 // 10)
                self.assertLessEqual(row["sample_count"], min(target))
        self.assertFalse(old)

    def test_sealed_development_cells_floors_and_paired_deltas(self):
        old = {r["cell_id"]: r for r in rows(RESULTS.parents[1] / "e1/results/m4-cells.csv")}
        cells = rows(RESULTS / "e1-cells.csv")
        controls = rows(RESULTS / "e1-controls.csv")
        self.assertEqual(len(cells), 60)
        self.assertEqual(len(controls), 36)
        for r in cells:
            previous = old.pop(r["cell_id"])
            for col, original in (("full_jsd", "primary_shape_jsd"), ("full_reference", "primary_shape_d_real"),
                                  ("dwell_min", "dwell_w1_min"), ("occupancy_min", "occupancy_w1_min")):
                self.assertAlmostEqual(float(r[col]), float(previous[original]))
            if r["method"] in ("B2", "Ours-Individual"):
                self.assertEqual(int(r["n"]), 33987)
            self.assertLessEqual(int(r["n"]), min(int(r["sim_windows"]), int(r["real_windows"])))
            pairs = [p for p in controls if (p["train_arm"], p["n"]) == (r["train_arm"], r["n"])]
            self.assertEqual(len(pairs), 6)
            for p in pairs:
                self.assertNotEqual(p["left_arm"], p["right_arm"])
                self.assertLess(p["left_week"], p["right_week"])
                self.assertLess(p["right_week"], "2016-11-07")
                self.assertLessEqual(int(p["n"]), min(int(p["left_windows"]), int(p["right_windows"])))
            for metric, ref in (("matched_jsd", "matched_reference"), ("full_jsd", "full_reference"),
                                ("dwell_min", "dwell_reference"), ("occupancy_min", "occupancy_reference")):
                self.assertAlmostEqual(median(float(p[metric]) for p in pairs), float(r[ref]))
            self.assertAlmostEqual(float(r["matched_jsd"]) / float(r["matched_reference"]),
                                   float(r["matched_ratio"]))
        self.assertFalse(old)
        contrasts = rows(RESULTS / "e1-contrasts.csv")
        self.assertEqual(len(contrasts), 18)
        for c in contrasts:
            key = c["mode"] + "_jsd" if c["metric"] == "motif" else c["metric"] + "_min"
            values = [mean(float(r[key]) for r in cells if r["method"] == method
                           and c["train_arm"] in ("both", r["train_arm"]))
                      for method in (c["baseline"], "Ours-Individual")]
            self.assertAlmostEqual(values[0] - values[1], float(c["delta"]))
            self.assertEqual(int(c["valid_draws"]), 1000)
            self.assertLessEqual(float(c["lower"]), float(c["upper"]))
