import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from crowd_simulation.retarget.timing_shuffle import evaluate_request, synthetic_demo


def record(values, flags=None):
    return {"durations_minutes": values, "censored": flags or [False] * len(values)}


class TimingShuffleTest(unittest.TestCase):
    def test_shuffling_preserves_marginals_and_changes_linked_joint_law(self):
        rows = [record([10, 10]), record([40, 40])] * 4
        request = {"motif": ["room", "hall"], "reference": rows,
                   "evaluation": rows + [record([90, 10], [True, False])]}
        result = evaluate_request(request, 1, 24, 7, 7)
        self.assertEqual(result["sample_counts"]["evaluation"],
                         {"total": 9, "complete": 8, "excluded_censored": 1})
        self.assertEqual(result["scores"]["intact_to_reference_min"], 0)
        self.assertGreater(result["scores"]["median_shuffle_penalty_min"], 0)
        self.assertEqual(result["scores"]["largest_change_to_any_stop_marginal_min"], 0)
        self.assertGreater(result["scores"]["standardised"]["median_shuffle_penalty"], 0)

    def test_standardised_score_is_invariant_to_rescaling_one_stop(self):
        ref = [[1, 3], [3, 5], [2, 4], [4, 6]]
        eva = [[2, 4], [3, 5], [4, 6], [5, 8]]

        def scores(factor):
            def records(rows):
                return [record([x, y * factor]) for x, y in rows]
            return evaluate_request({"motif": ["A", "B"], "reference": records(ref),
                                     "evaluation": records(eva)}, 1, 32, 7, 5)["scores"]

        a, b = scores(1)["standardised"], scores(60)["standardised"]
        self.assertAlmostEqual(a["intact_to_reference"], b["intact_to_reference"])
        self.assertAlmostEqual(a["median_shuffle_penalty"], b["median_shuffle_penalty"])

    def test_insufficient_or_malformed_samples(self):
        base = {"motif": ["A", "B"], "reference": [record([1, 2])]}
        r = evaluate_request({**base, "evaluation": [record([1, 2], [False, True])]},
                             0, 8, 0, 3)
        self.assertEqual(r["status"], "insufficient_complete_vectors")
        for bad_row in (record([1, 2], [False, "unknown"]), record([1]), record([-1, 2])):
            with self.subTest(bad_row=bad_row), self.assertRaises(ValueError):
                evaluate_request({**base, "evaluation": [bad_row]}, 1, 8, 0, 3)

    def test_synthetic_controls_and_replay(self):
        result = synthetic_demo(73, 7, 48)
        planted = result["linked_class_and_cafe"]["median_shuffle_penalty_min"]
        null = result["independent_stops"]["median_shuffle_penalty_min"]
        self.assertGreater(planted, 1)
        self.assertGreater(planted, abs(null))
        corridor = result["corridor"]
        self.assertGreater(corridor["scheduled"]["intact"]["planned_vs_realised_min"], 0)
        self.assertGreater(corridor["arrival"]["intact"]["mean_last_departure_drift_min"], 0)
        self.assertEqual(corridor["arrival"]["intact"]["planned_vs_realised_min"], 0)

    def test_json_cli(self):
        rows = [record([5, 10]), record([5, 10])]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "motif.json"
            path.write_text(json.dumps({"motif": ["A", "B"], "reference": rows,
                                        "evaluation": rows}), encoding="utf-8")
            cmd = [sys.executable, "-m", "crowd_simulation.retarget.timing_shuffle", "--input", str(path),
                   "--projections", "8", "--repeats", "2"]
            result = json.loads(subprocess.check_output(cmd, text=True))
            self.assertEqual(result["scores"]["median_shuffle_penalty_min"], 0)
            self.assertEqual(result["scores"]["standardised"]["status"], "undefined_constant_reference_stop")


if __name__ == "__main__":
    unittest.main()
