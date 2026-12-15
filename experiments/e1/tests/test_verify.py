"""Unit tests for M3–M5 verification, reporting, and edge cases (T-016..T-021)."""
from __future__ import annotations

import csv
from pathlib import Path
import tempfile
import unittest

from experiments.e1.contracts import METHODS
from experiments.e1.tracking import save_json
from experiments.e1.uncertainty import compute_paired_contrasts_with_bootstrap
from experiments.e1.verify import generate_final_report


class TestVerifyAndReport(unittest.TestCase):
    def test_empty_bootstrap_returns_pooled_key(self) -> None:
        res = compute_paired_contrasts_with_bootstrap([], draws=10, seed=701)
        self.assertIn("pooled", res)
        self.assertEqual(res["pooled"], {})
        self.assertEqual(res["folds"], [])

    def test_generate_final_report_handles_defined_and_null_contrasts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            res_dir = root / "results"
            exp_dir = root / "exp"
            res_dir.mkdir(parents=True)
            exp_dir.mkdir(parents=True)

            # Build minimal valid summary, audit, and cells.csv with null timing contrast
            summary = {
                "schema_version": 1,
                "stage": "m5",
                "lock_name": "prereg-e1-v1",
                "lock_sha256": "abc123",
                "code_sha256": "def456",
                "planned_cells": 6,
                "completed_cells": 6,
                "eligibility": [
                    {
                        "region": "FENS",
                        "eval_week": "2016-11-14",
                        "eval_arm": "B",
                        "observed_active_in_r_device_days": 800,
                        "floor": 500,
                        "eligible": True,
                    }
                ],
                "references": {
                    "FENS__A": {"summary": {"primary_shape_jsd": {"d_real": 0.05}}}
                },
                "contrasts": {
                    "buildings": {
                        "FENS": {
                            "shape": {"mean_delta": 0.08, "ci_95": [0.05, 0.11]},
                            "group": {"mean_delta": 0.12, "ci_95": [0.09, 0.15]},
                            "timing": {"mean_delta": None, "ci_95": None},
                        }
                    },
                    "pooled": {
                        "shape": {
                            "pooled_mean_delta": 0.08,
                            "ci_95": [0.05, 0.11],
                            "buildings_positive": 1,
                            "buildings_represented": 1,
                            "leave_one_building_out": {"without_FENS": None},
                        },
                        "group": {
                            "pooled_mean_delta": 0.12,
                            "ci_95": [0.09, 0.15],
                            "buildings_positive": 1,
                            "buildings_represented": 1,
                            "leave_one_building_out": {"without_FENS": None},
                        },
                        "timing": {
                            "pooled_mean_delta": None,
                            "ci_95": None,
                            "buildings_positive": 0,
                            "buildings_represented": 0,
                            "folds_defined": 0,
                            "folds_total": 1,
                        },
                    },
                },
                "decision": {
                    "verdict": "mixed_or_inconclusive",
                    "reasons": ["only_1_of_4_buildings_eligible"],
                    "volume_safeguard_passed": True,
                    "volume_safeguard_by_fold": [
                        {
                            "region": "FENS",
                            "eval_week": "2016-11-14",
                            "train_arm": "A",
                            "eval_arm": "B",
                            "mean_ratio_device_minutes": 1.05,
                            "mean_ratio_primary_window_count": 0.98,
                            "passed": True,
                        }
                    ],
                },
                "timings": {"predict_total_s": 10.0, "score_total_s": 1.0, "mean_cell_s": 1.5},
                "peak_rss_mb": 250.0,
            }
            audit = {
                "cartesian_cells_verified": 6,
                "digests_verified": 6,
                "paired_timing_hashes_verified": 1,
                "leakage_audit": {"all_passed": True},
                "independent_replay": {
                    "replayed_fold": "FENS__A2B__2016-11-14__s17",
                    "cells_recomputed": 6,
                    "max_abs_diff": 0.0,
                },
            }
            save_json(res_dir / "summary.json", summary)
            save_json(res_dir / "audit.json", audit)

            rows = []
            for m in METHODS:
                rows.append(
                    {
                        "stage": "m5",
                        "cell_id": f"c_{m}",
                        "region": "FENS",
                        "method": m,
                        "eligible": "True",
                        "primary_shape_jsd": "0.10" if m != "B4" else "0.18",
                        "primary_shape_d_real": "0.05",
                        "primary_shape_ratio": "2.0",
                        "group_shape_jsd": "0.20",
                        "group_shape_ratio": "1.5",
                        "dwell_w1_min": "3.0",
                        "occupancy_w1_min": "15.0",
                        "timing_sliced_w1_min": "",
                        "od_type_distance": "0.2",
                        "vol_ratio_device_minutes": "1.05",
                        "vol_ratio_primary_window_count": "0.98",
                        "sim_primary_oov_share": "0.02",
                        "sim_group_oov_share": "0.05",
                        "vol_sim_detected_groups": "40",
                        "vol_real_detected_groups": "42",
                        "overflow_person_bins": "0",
                    }
                )
            with (res_dir / "cells.csv").open("w", encoding="utf-8", newline="") as handle:
                w = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)

            out = generate_final_report("m5", results_dir=res_dir, exp_dir=exp_dir)
            self.assertEqual(out["verdict"], "mixed_or_inconclusive")
            self.assertEqual(len(out["figures"]), 2)
            self.assertTrue((exp_dir / "implementation-report.md").exists())
            self.assertTrue((exp_dir / "evidence-ledger.md").exists())
            self.assertTrue((exp_dir / "status.md").exists())
            for fn in out["figures"]:
                self.assertTrue((res_dir / fn).exists())
            report_text = (exp_dir / "implementation-report.md").read_text(encoding="utf-8")
            self.assertIn("0.0800 bits", report_text)
            self.assertIn("undefined (`null`)", report_text)


if __name__ == "__main__":
    unittest.main()
