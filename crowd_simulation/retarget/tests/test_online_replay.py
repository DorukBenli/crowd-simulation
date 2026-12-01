import csv
from collections import Counter
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from crowd_simulation.retarget.identity import partition
from crowd_simulation.retarget.online_replay import NextAssociation, load_starts, pairs, pseudonym, run, scores


class OnlineReplayTests(unittest.TestCase):
    def test_frozen_rankings_smoothing_and_changed_slice(self):
        model = NextAssociation({("A", "A"): 50, ("A", "B"): 10, ("B", "C"): 30}, prior=3)
        self.assertEqual(model.predict("B")[0], "C")
        self.assertEqual(model.predict("never-seen"), model.global_top)
        for source in ("A", "never-seen"):
            values = [model.probability(source, y)[1] for y in ("A", "B", "C", "unknown bucket")]
            self.assertAlmostEqual(sum(values), 1)
        summary = scores(model, {("A", "A"): 5, ("B", "C"): 4, ("z", "z"): 1})
        self.assertEqual(summary["all"]["unseen_targets"], 1)
        self.assertEqual(summary["all"]["persistence_top1"], .6)
        self.assertEqual(summary["changed"]["markov"]["top1"], 1)
        self.assertTrue(math.isfinite(summary["all"]["markov"]["nll_nats"]))
        self.assertLessEqual(summary["all"]["markov"]["set90_coverage"], .9)

    def test_nominal_mass_set_ties_have_fixed_order(self):
        top, candidates = NextAssociation._rank({"z": .05, "b": .05, "a": .85, "y": .05})
        self.assertEqual(top, ("a", "b", "y"))
        self.assertEqual(candidates, {"a", "b"})

    def test_block_conflicts_long_gaps_and_midnight(self):
        stats = Counter()
        streams = {"k": {100: "a", 110: None, 111: "b", 141: "c", 172: "d",
                         1439: "a", 1440: "b"}}
        self.assertEqual(list(pairs(streams, stats, 30)), [("b", "c")])
        self.assertEqual(stats["scored_fraction_of_origins"], 1/6)
        self.assertEqual(stats["ambiguous_device_minutes"], 1)

    def test_unordered_starts_ignore_future_fields_and_exclude_other_arms(self):
        raw = "one-device"
        # Use an explicit representative in A to exercise grouping for the split.
        keys = [f"d{i}" for i in range(50)]
        rep = next(key for key in keys if partition(key) == "A")
        other = next(str(i) for i in range(100) if partition(pseudonym(str(i), "d")) == "B")
        mapping = {pseudonym(raw, "d"): rep}
        config = {"train_weeks": ["2016-10-17", "2016-10-24", "2016-10-31", "2016-11-07"],
                  "test_weeks": ["2016-11-14"]}
        header = ["router_name", "connect_at", "disconnect_at", "kbps", "os", "device_id"]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(header)
                for date, device in (("10/17/2016", raw), ("11/07/2016", other),
                                     ("10/17/2016", other), ("11/14/2016", raw)):
                    for minute, ap in ((5, "FENS_A"), (1, "FENS_A"), (5, "KUT_B"),
                                       (4, "KUT_B"), (1, "FENS_A")):
                        writer.writerow([ap, f"{date} 9:{minute:02} AM", "absent", "", "", device])
            streams, stats = load_starts(path, config["train_weeks"][:3], "2016-11-07", mapping)
            self.assertEqual(set(streams["A"]), {raw})
            self.assertEqual(set(streams["B"]), {other})
            for arm in ("A", "B"):
                self.assertEqual(list(pairs(streams[arm], stats[arm], 30)), [("FENS_A", "KUT_B")])
                self.assertEqual(stats[arm]["usable_start_rows"], 5)
            report = run(path, config, mapping)
            self.assertEqual(report["ap"]["all"]["markov"]["top1"], 1)
            self.assertEqual(report["building_prefix"]["changed"]["events"], 1)
            self.assertEqual(report["fens_library_prefix_pairs_B"]["devices"], 1)
            self.assertEqual(report["fens_library_prefix_pairs_B"]["gap_minutes"]["0.5"], 3)
