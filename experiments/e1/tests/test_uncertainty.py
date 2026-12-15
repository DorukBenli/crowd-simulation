"""Unit tests for M3 paired deltas, whole-device cluster bootstrap, sign reversal, and replay (T-015)."""
from __future__ import annotations

from collections import Counter
import unittest

from experiments.e1.uncertainty import compute_paired_contrasts_with_bootstrap


def _toy_feat(dev_motifs: dict[str, dict[str, int]]):
    per_dev_i = {}
    tot = Counter()
    for d, m in dev_motifs.items():
        c = Counter()
        for k, v in m.items():
            c[("motif", k)] += v
            tot[k] += v
        per_dev_i[d] = c
    return {
        "devices": sorted(dev_motifs.keys()),
        "per_device_indiv": per_dev_i,
        "per_device_group": {},
        "motifs_all": dict(tot),
        "group_seq_all": {},
        "timing_vectors": {},
    }


class TestUncertaintyBootstrap(unittest.TestCase):
    def test_identical_zero_swap_sign_reversal_and_deterministic_replay(self) -> None:
        supp = ["m1", "m2", "m3"]
        real_f = _toy_feat({f"r{i}": {"m1": 8, "m2": 2} for i in range(40)})
        good_f = _toy_feat({"s0": {"m1": 80, "m2": 20}})
        bad_f = _toy_feat({"s0": {"m2": 20, "m3": 80}})

        # 1. Identical pair -> delta == 0 and CI == [0, 0]
        fr_ident = [
            {
                "region": "FENS", "eval_week": "2016-11-14", "train_arm": "A", "eval_arm": "B",
                "individual_support": supp, "group_support": [], "real_feat": real_f,
                "seeds": {
                    17: {"B4": good_f, "Ours-Group": good_f, "Ours-Individual": good_f, "Ours-Shuffled": good_f},
                    43: {"B4": good_f, "Ours-Group": good_f, "Ours-Individual": good_f, "Ours-Shuffled": good_f},
                },
            }
        ]
        out_id = compute_paired_contrasts_with_bootstrap(fr_ident, draws=200, seed=701)
        sh = out_id["pooled"]["shape"]
        self.assertAlmostEqual(sh["pooled_mean_delta"], 0.0, places=12)
        self.assertAlmostEqual(sh["ci_95"][0], 0.0, places=12)
        self.assertAlmostEqual(sh["ci_95"][1], 0.0, places=12)

        # 2. Known positive shift (B4=bad, Group=good) vs swapped (B4=good, Group=bad) -> exact sign reversal!
        fr_pos = [
            {
                "region": "FENS", "eval_week": "2016-11-14", "train_arm": "A", "eval_arm": "B",
                "individual_support": supp, "group_support": [], "real_feat": real_f,
                "seeds": {
                    17: {"B4": bad_f, "Ours-Group": good_f, "Ours-Individual": bad_f, "Ours-Shuffled": bad_f},
                    43: {"B4": bad_f, "Ours-Group": good_f, "Ours-Individual": bad_f, "Ours-Shuffled": bad_f},
                },
            }
        ]
        fr_neg = [
            {
                "region": "FENS", "eval_week": "2016-11-14", "train_arm": "A", "eval_arm": "B",
                "individual_support": supp, "group_support": [], "real_feat": real_f,
                "seeds": {
                    17: {"B4": good_f, "Ours-Group": bad_f, "Ours-Individual": good_f, "Ours-Shuffled": good_f},
                    43: {"B4": good_f, "Ours-Group": bad_f, "Ours-Individual": good_f, "Ours-Shuffled": good_f},
                },
            }
        ]
        out_pos = compute_paired_contrasts_with_bootstrap(fr_pos, draws=200, seed=701)
        out_neg = compute_paired_contrasts_with_bootstrap(fr_neg, draws=200, seed=701)
        self.assertGreater(out_pos["pooled"]["shape"]["pooled_mean_delta"], 0.3)
        self.assertAlmostEqual(
            out_pos["pooled"]["shape"]["pooled_mean_delta"],
            -out_neg["pooled"]["shape"]["pooled_mean_delta"],
            places=12,
        )
        self.assertAlmostEqual(out_pos["pooled"]["shape"]["ci_95"][0], -out_neg["pooled"]["shape"]["ci_95"][1], places=12)
        self.assertAlmostEqual(out_pos["pooled"]["shape"]["ci_95"][1], -out_neg["pooled"]["shape"]["ci_95"][0], places=12)

        # 3. Deterministic replay
        out_pos2 = compute_paired_contrasts_with_bootstrap(fr_pos, draws=200, seed=701)
        self.assertEqual(out_pos, out_pos2)


if __name__ == "__main__":
    unittest.main()
