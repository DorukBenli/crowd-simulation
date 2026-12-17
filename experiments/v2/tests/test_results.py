"""Check public evidence without requiring private records."""
import csv
import json
from collections import Counter
from statistics import mean
import unittest

from experiments.e1.tracking import digest_json, load_json
from experiments.v2.protocol import LOCK, RESULTS, REGISTRY, planned
from experiments.v2.decision import INDIVIDUAL, RATIOS, PAIRS


def table(name):
    with (RESULTS / (name + ".csv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class Results(unittest.TestCase):
    def test_case_accounting(self):
        lock = load_json(LOCK)
        self.assertEqual(lock.pop("lock_sha256"), digest_json(lock))
        cases = planned(lock)
        self.assertEqual(cases, load_json(RESULTS / "dry-run.json")["ids"])
        rows = table("cells")
        self.assertEqual(Counter(cases), Counter(r["cell_id"] for r in rows))
        self.assertTrue(all(r["status"] == "completed" and r["eligible"] == "True" for r in rows))
        registry = [json.loads(line) for line in REGISTRY.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(Counter(r["prediction_sha256"] for r in rows), Counter(
            e["output_digests"]["prediction_sha256"] for e in registry
            if e["task_id"] == "predict:m5" and e["status"] == "completed"))
        self.assertTrue(load_json(RESULTS / "audit.json")["all_passed"])

    def test_pooled_values(self):
        rows = table("cells")
        for r in table("primary"):
            baseline, key = PAIRS[r["metric"]]
            def value(method):
                return mean(float(x[key]) for x in rows if x["method"] == method
                            and r["region"] in ("pooled", x["region"]))
            self.assertAlmostEqual(value(baseline) - value(INDIVIDUAL), float(r["delta"]), places=10)
        self.assertEqual(len(table("coordination")), 80)
        self.assertEqual(len(table("controls")), 192)
        self.assertEqual(len(table("primary")), 15)

    def test_missing_draws_and_failed_gates(self):
        support = table("draw-support")
        self.assertEqual(len(support), 16)
        self.assertEqual(sum(1000-int(r["sufficient"]) for r in support), 4)
        decision = load_json(RESULTS / "decision.json")
        self.assertEqual(decision["verdict"], "inconclusive")
        self.assertEqual(decision["missing_or_invalid"], ["motif:incomplete"])
        self.assertIn("occupancy:building signs", decision["failed_conditions"])
        self.assertEqual([sum(not .5 <= r[k] <= 2 for r in decision["volume"]) for k in RATIOS], [6, 12])

    def test_oracle_pairing_and_development(self):
        rows = table("oracle")
        self.assertEqual(len(rows), 20)
        for r in rows:
            partner, = [s for s in rows if s["method"] != r["method"]
                        and (r["seed"],r["train_arm"]) == (s["seed"],s["train_arm"])]
            for k in ("real_in_r_device_minutes", "real_primary_window_count", "matched_n", "matched_real_reference"):
                self.assertEqual(r[k], partner[k])
        self.assertEqual(len(table("volume")), 60)
        self.assertEqual(load_json(RESULTS / "pilot-check.json")["max_abs_diff"], 0)
