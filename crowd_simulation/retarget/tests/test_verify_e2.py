import gzip
import json
from pathlib import Path
import tempfile
import unittest

from crowd_simulation.retarget.verify_e2 import audit, load_days, smoothed_jsd


WEEKS = [f"2016-10-{d:02d}" for d in (3, 10, 17, 24, 31)] + ["2016-11-07"]


def write_gzip(path, rows):
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row) + "\n")


def dayrow(ident, offset=0):
    return {"id": ident, "day": 0, "spans": [[
        ["p0", "classroom", 10 + offset, 12 + offset],
        ["p1", "library", 12 + offset, 17 + offset],
        ["p2", "classroom", 17 + offset, 22 + offset],
        ["p3", "library", 22 + offset, 60 + offset],
    ]]}


class VerifyE2Tests(unittest.TestCase):
    def fixture(self, root):
        out = root / "output/e2"
        out.mkdir(parents=True)
        for wi, week in enumerate(WEEKS):
            for arm in ("A", "B"):
                ident = "device-" + arm
                write_gzip(out / f"{arm}-{week}-days.jsonl.gz", [dayrow(ident)])
                write_gzip(out / f"{arm}-{week}-groups.jsonl.gz", [{"week": week, "_keys": [ident]}])

    def test_full_six_fold_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            metrics = {"occupancy_w1_min": 0, "dwell_w1_min": 0,
                       "distinct_places_jsd": 0, "motif_shape_jsd": 0}
            folds = []
            for k in (3, 4, 5):
                for train, test in (("A", "B"), ("B", "A")):
                    folds.append({"k": k, "train_arm": train, "test_arm": test,
                                  "train_weeks": WEEKS[:k], "test_week": WEEKS[k],
                                  "individual": {"metrics": dict(metrics)}})
            results = root / "research/e2-rolling-stability/experiments/results"
            results.mkdir(parents=True)
            (results / "e2.json").write_text(json.dumps({"weeks": WEEKS, "folds": folds}), encoding="utf-8")
            self.assertEqual(audit(root)["folds"], 6)

    def test_detects_cross_arm_device_overlap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            out = root / "output/e2"
            write_gzip(out / f"B-{WEEKS[0]}-days.jsonl.gz", [dayrow("device-A")])
            results = root / "research/e2-rolling-stability/experiments/results"
            results.mkdir(parents=True)
            (results / "e2.json").write_text(json.dumps({"weeks": WEEKS, "folds": []}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "cross-arm"):
                audit(root)

    def test_smoothed_distinct_places_jsd(self):
        self.assertEqual(smoothed_jsd({3: 1}, {3: 1}), 0)
        value = smoothed_jsd({2: 1}, {3: 1})
        self.assertGreater(value, 0.99)
        self.assertLess(value, 1)

    def test_typed_motif_windows_and_reused_place_slots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = dayrow("a")
            row["spans"] = [[
                ["p0", "classroom", 10, 12], ["p1", "library", 12, 17],
                ["p0", "classroom", 17, 22], ["p1", "library", 22, 60],
            ]]
            write_gzip(root / "A-2016-10-03-days.jsonl.gz", [row])
            motifs = load_days(root, "A", "2016-10-03")["motifs"]
            four_stop = (("L0", "classroom"), ("L1", "library"),
                         ("L0", "classroom"), ("L1", "library"))
            self.assertEqual(motifs[four_stop], 1)
            self.assertEqual(sum(motifs.values()), 6)


if __name__ == "__main__":
    unittest.main()
