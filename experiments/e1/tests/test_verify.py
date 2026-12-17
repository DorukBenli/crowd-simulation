"""Unit tests for M3–M5 verification, reporting, and edge cases (T-016..T-021)."""
from __future__ import annotations

import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments.e1.contracts import METHODS, enumerate_stage_cells, load_config
from experiments.e1.runner import (
    _compact_feature_for_storage, _load_or_extract_real_week_features, _real_feature_cache_path,
    _save_gz_json, _write_csv,
)
from experiments.e1.tracking import digest_file, save_json
from experiments.e1.uncertainty import compute_paired_contrasts_with_bootstrap
from experiments.e1.verify import generate_final_report, verify_stage


class TestVerifyAndReport(unittest.TestCase):
    def test_independent_stage_replay_prefers_current_cache_and_accepts_legacy(self):
        cfg = load_config()
        cfg["directions"] = [["A", "B"]]
        cfg["stages"]["m4"].update(seeds=[17], expected_rows=len(METHODS))
        scene = {"zones": {"z": {"building": "FENS"}}, "place_to_zone": {"a": "z", "b": "z"}}
        span = [dict(place="a", type="office", start_bin=0, end_bin=3),
                dict(place="b", type="cafe", start_bin=3, end_bin=9)]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "current"
            detector = cache / "eval_features/real_campus_det_B_2016-11-07_d100_sNone_cw1.json.gz"
            _save_gz_json(detector, dict(days=[dict(id="d", day=0, spans=[span])], groups=[]))
            real = _load_or_extract_real_week_features(
                "B", "2016-11-07", "FENS", 1.0, None, set(), scene, cfg, stage="m4", cache_root=cache)
            legacy = _compact_feature_for_storage(real, include_device_occupancy=False)
            bundle = dict(individual_support=list(real["motifs_all"]), group_model=dict(structural_support=[]))
            for folder in (cache, root / "legacy"):
                _save_gz_json(folder / "FENS_A_d100_test/bundle.json.gz", bundle)
            rows = []
            for cell in enumerate_stage_cells(cfg, "m4"):
                folder = root / "m4" / cell.cell_id
                digest = digest_file(_save_gz_json(folder / "region_features.json.gz", legacy))
                save_json(folder / "done.json", dict(
                    prediction_sha256=digest, cache_key=dict(bundle_key="test"),
                    verification=dict(overflow_person_bins=0, incorrect_colocation=0, overlap_violations=0),
                    extra_meta=dict(timing_control_audit=dict(immutable_bindings_verified=True))))
                rows.append(dict(**cell.to_dict(), eligible=True, prediction_sha256=digest,
                                 primary_shape_jsd=0, group_shape_jsd=None, occupancy_w1_min=0, dwell_w1_min=0))
            _write_csv(root / "m4-cells.csv", rows)
            _write_csv(root / "m4-metrics.csv", [dict(value=0, null_reason="")])
            _write_csv(root / "m4-contrasts.csv", [])
            save_json(root / "m4-summary.json", dict(
                contrasts=dict(pooled=dict(shape=dict(pooled_mean_delta=0), group=dict(pooled_mean_delta=None))),
                timings=dict(predict_total_s=0, score_total_s=0, mean_cell_s=0), peak_rss_mb=0))

            def check(folder):
                with patch("experiments.e1.verify.build_static_scene", return_value=scene), \
                        patch("experiments.e1.verify.scene_audit", return_value={}):
                    result = verify_stage("m4", cfg=cfg, independent=True, runs_root=root,
                                          results_dir=root, cache_root=folder)
                self.assertEqual(result["independent_replay"]["cells_recomputed"], len(METHODS))
                self.assertTrue(result["independent_replay"]["passed"])

            check(cache)  # only the cache produced by the current scorer
            old_name = "eval_features/real_eval_B_2016-11-07_FENS_d100_sNone_cw1_4f53cda18c2b.json.gz"
            _save_gz_json(cache / old_name, {"stale": True})
            check(cache)  # a stale legacy file must not shadow v2
            _save_gz_json(root / "legacy" / old_name, legacy)
            check(root / "legacy")

    def test_real_feature_cache_paths_cover_v2_and_original_v1_name(self) -> None:
        support = {"key"}
        old_path = _real_feature_cache_path(Path("cache"), "A", "2016-11-07", "FENS", 1.0, None, 1, support, version=1)
        new_path = _real_feature_cache_path(Path("cache"), "A", "2016-11-07", "FENS", 1.0, None, 1, support, version=2)
        self.assertIn("real_eval_A_2016-11-07_FENS_d100_sNone_cw1_", str(old_path))
        self.assertIn("real_eval_v2_A_2016-11-07_FENS_d100_sNone_cw1_", str(new_path))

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
