import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from crowd_simulation.retarget.identity import LinkedStateDataset, StateDataset, fit_split, partition, save_map
from crowd_simulation.retarget.tests.test_link_benchmark import weekly_row


class TrainingSplitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.training = ["2016-10-17", "2016-10-24", "2016-10-31", "2016-11-07"]
        self.config = {"train_weeks": self.training, "test_weeks": ["2016-11-14", "2016-11-21"]}
        a = "synthetic-a"
        b = next(f"synthetic-b{i}" for i in range(100) if partition(f"synthetic-b{i}") != partition(a))
        self.members = (a, b)
        # Both devices follow the same two APs during fitting; only b is seen later.
        segments = [(day * 288 + begin, day * 288 + end, ap) for day in range(7)
                    for begin, end, ap in [(10, 40, "class"), (40, 70, "cafe")]]
        weeks = []
        for week in self.training:
            ids = self.members if week in self.training[:3] else (b, "unseen")
            records = [weekly_row(device, segments) for device in ids]
            folder = self.path / "weeks" / week
            folder.mkdir(parents=True)
            file = folder / "states.jsonl.gz"
            file.write_bytes(gzip.compress("\n".join(map(json.dumps, records)).encode(), mtime=0))
            meta = {"sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                    "rows": len(ids), "bytes": file.stat().st_size}
            weeks.append({"week": week, "complete": True, "files": {"states.jsonl.gz": meta}})
        (self.path / "manifest.json").write_text(json.dumps(
            {"schema_version": 1, "complete": True, "weeks": weeks}), encoding="utf-8")

    def test_saved_split_is_repeatable_and_applies_to_new_week(self):
        source = StateDataset(self.path)
        artifact, summary = fit_split(source, self.config)
        a, b = self.members
        self.assertEqual(artifact["device_to_group"], {a: a, b: a})
        self.assertEqual(summary["groups_crossing_old_device_split"], 1)
        self.assertEqual(summary["pairs"], 1)
        self.assertEqual(summary["default_pair_gates"],
                         {"enough_joint_bins_and_dates": 1, "also_colocated": 1, "also_handoff_consistent": 1})
        self.assertNotIn(a, json.dumps(summary))
        self.assertEqual(fit_split(source, self.config), (artifact, summary))
        file = self.path / "internal" / "map.json"
        save_map(file, artifact)
        linked = LinkedStateDataset(self.path, file, self.training[:3])
        days = list(linked.days(self.training[3:]))
        self.assertEqual({person for person, _, _ in days}, {a, "unseen"})
        self.assertEqual(len(days), 14)
        self.assertEqual(linked.map_sha256, summary["map_sha256"])

    def test_fit_never_opens_validation_and_rejects_a_different_training_split(self):
        class FitOnly(StateDataset):
            def rows(this, week):
                self.assertIn(week, self.training[:3])
                return super().rows(week)

        artifact, _ = fit_split(FitOnly(self.path), self.config)
        file = self.path / "map.json"
        save_map(file, artifact)
        with self.assertRaisesRegex(ValueError, "different fitting weeks"):
            LinkedStateDataset(self.path, file, self.training[1:])
        artifact["device_to_group"][self.members[1]] = self.members[1]
        save_map(file, artifact)
        with self.assertRaisesRegex(ValueError, "damaged"):
            LinkedStateDataset(self.path, file, self.training[:3])
