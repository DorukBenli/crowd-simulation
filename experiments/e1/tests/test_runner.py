"""Unit tests for M3 end-to-end runner, resumption, digest checks, and isolation (T-016)."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from experiments.e1.contracts import CellSpec, ContractError, FoldSpec, METHODS, PLACE_TYPES, load_config
from experiments.e1.runner import predict_single_cell


def _tiny_bundle_and_scene():
    zones = {}
    zone_order = []
    ap_to_place, ap_to_zone, ap_to_building, ap_to_type = {}, {}, {}, {}
    place_to_zone, place_to_type, place_to_aps = {}, {}, {}
    for b_idx, bldg in enumerate(("FENS", "FASS")):
        for t in PLACE_TYPES:
            zid = f"{bldg}_{t}"
            pid = f"P_{zid}"
            ap = f"AP_{zid}"
            zones[zid] = {
                "zone_id": zid, "building": bldg, "type": t,
                "ap_ids": [ap], "place_ids": [pid], "capacity": [50] * 96,
            }
            zone_order.append(zid)
            ap_to_place[ap] = pid
            ap_to_zone[ap] = zid
            ap_to_building[ap] = bldg
            ap_to_type[ap] = t
            place_to_zone[pid] = zid
            place_to_type[pid] = t
            place_to_aps[pid] = [ap]
    travel = {
        a: {b: 0.0 if a == b else (2.0 if zones[a]["building"] == zones[b]["building"] else 8.0) for b in zone_order}
        for a in zone_order
    }
    scene = {
        "schema_version": 1, "time_unit": "minute", "types": list(PLACE_TYPES),
        "timetable": [0, 540, 720, 780, 1020, 1440], "zone_order": zone_order, "zones": zones,
        "travel_minutes": travel, "excluded_aps": [],
        "ap_to_place": ap_to_place, "ap_to_zone": ap_to_zone, "ap_to_building": ap_to_building, "ap_to_type": ap_to_type,
        "place_to_zone": place_to_zone, "place_to_type": place_to_type, "place_to_aps": place_to_aps,
    }
    tmpl = {
        "day": 0, "day_class": "weekday",
        "visits": [
            {"zone_slot": "Z0", "place_slot": "P0", "type": "classroom", "start_min": 540, "end_min": 570, "handoff_bounds": None, "left_censored": True, "right_censored": False},
            {"zone_slot": "Z1", "place_slot": "P1", "type": "cafe", "start_min": 570, "end_min": 600, "handoff_bounds": [0, 5], "left_censored": False, "right_censored": True},
        ],
    }
    grid = [[2.0] * 24 for _ in PLACE_TYPES]
    ex = {
        "day": 0, "day_class": "weekday", "start_minute_of_day": 600, "hour_band": "09-12",
        "start_reason": "observed", "end_reason": "observed", "censored_end": False, "truncated": False, "n_segments": 2,
        "roles": ["r0", "r1"],
        "segments": [
            {"slot": "L0", "type": "classroom", "minutes": 20, "gap_before_min": 0, "rel_start_min": 0, "rel_end_min": 20, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
            {"slot": "L1", "type": "cafe", "minutes": 20, "gap_before_min": 0, "rel_start_min": 20, "rel_end_min": 40, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
        ],
        "role_rel_intervals": {"r0": [[0, 40]], "r1": [[0, 40]]},
        "came_from": {"r0": "circulation", "r1": "circulation"},
        "went_to": {"r0": "library", "r1": "library"},
    }
    bundle = {
        "schema_version": 1, "bundle_key": "toy_bundle_key", "region": "FENS", "train_arm": "A",
        "scene": scene,
        "weekly_activity": {"mean_active_devices_per_week": 12, "activity_masks": [0b0000011] * 12, "devices_dropped_mask_only_sum_across_weeks": 0},
        "individual_support": ["L0/classroom>L1/cafe"],
        "all_day_templates": {"weekday": [tmpl], "weekend": [tmpl]},
        "nonparticipating_day_templates": {"weekday": [tmpl], "weekend": [tmpl]},
        "fragment_pool": {"weekday": [], "weekend": []},
        "target_grid_per_active_day": {"weekday": grid, "weekend": grid},
        "source_hours_per_day_by_ctx": {"classroom|09-12|weekday": 1.0},
        "participant_stats": {
            "weekday": {"rho_represented": 0.5, "represented_groups_per_participant_pmf": {"1": 1.0}},
            "weekend": {"rho_represented": 0.5, "represented_groups_per_participant_pmf": {"1": 1.0}},
        },
        "group_model": {
            "structural_support": [],
            "lambda_by_ctx": {"classroom|09-12|weekday": 25.0},
            "unobserved_rate_per_day": {}, "unobserved_type_probs": {},
            "week_edge_rate_per_day0_device": 0.0, "week_edge_type_probs": {},
            "outcome_probs_ctx": {"classroom|09-12|weekday": {"complete|k": 1.0}},
            "outcome_probs_type_dcls": {}, "outcome_probs_type": {},
            "continuation_probs": {"by_ctx": {}, "by_key_dcls": {}, "by_key": {}, "by_type_dcls": {}},
            "examples_by_outcome": {"complete|k": [ex]},
            "examples_terminated_by_prefix": {}, "examples_continued_by_prefix": {},
            "uncensored_durations_by_outcome_pos": {}, "uncensored_durations_by_type_pos": {},
            "uncensored_durations_by_type": {"classroom": [20, 30], "cafe": [20, 30]},
            "shuffle_marginals": {"full": {}, "key_dcls": {}, "type_pos_band_dcls": {}, "type_pos_dcls": {}, "type": {"classroom": [20, 30], "cafe": [20, 30]}},
        },
        "ap_weights_by_place": {},
    }
    return bundle


class TestRunnerPipeline(unittest.TestCase):
    def test_six_methods_complete_resume_corrupt_digest_and_missing_parent(self) -> None:
        cfg = load_config()
        bundle = _tiny_bundle_and_scene()
        fold = FoldSpec(
            stage="smoke", region="FENS", train_arm="A", eval_arm="B",
            train_weeks=("2016-10-17", "2016-10-24", "2016-10-31"), eval_week="2016-11-07",
            density=0.25, seed=17,
        )
        with tempfile.TemporaryDirectory() as tmp:
            runs_root = Path(tmp) / "runs"
            reg_path = Path(tmp) / "registry.jsonl"

            # 1. Missing paired parent for Ours-Shuffled MUST fail cleanly!
            with self.assertRaises(ContractError):
                predict_single_cell(
                    CellSpec(fold=fold, method="Ours-Shuffled"),
                    bundle, cfg, runs_root=runs_root, registry_path=reg_path,
                )

            # 2. All 6 methods complete on the tiny fixture with exact deterministic hashes!
            dones = {}
            for m in METHODS:
                cell = CellSpec(fold=fold, method=m)
                dones[m] = predict_single_cell(
                    cell, bundle, cfg, runs_root=runs_root, registry_path=reg_path, resume=True,
                )
                self.assertEqual(dones[m]["status"], "completed")
                self.assertEqual(dones[m]["verification"]["overlap_violations"], 0)

            # 3. Ours-Shuffled immutable binding hash matches
            self.assertTrue(dones["Ours-Shuffled"]["extra_meta"]["timing_control_audit"]["immutable_bindings_verified"])

            # 4. Resume skips completed cell identically
            re_done = predict_single_cell(
                CellSpec(fold=fold, method="B1"), bundle, cfg, runs_root=runs_root, registry_path=reg_path, resume=True
            )
            self.assertEqual(re_done["prediction_sha256"], dones["B1"]["prediction_sha256"])

            # 5. Mismatched config digest on resume MUST raise ContractError!
            with self.assertRaises(ContractError):
                predict_single_cell(
                    CellSpec(fold=fold, method="B1"), bundle, cfg, runs_root=runs_root,
                    config_sha="deadbeef" * 8, registry_path=reg_path, resume=True,
                )

            # 6. Corrupted sealed prediction artifact on disk MUST raise ContractError!
            feat_p = runs_root / "smoke" / fold.cell_id("B1") / "region_features.json.gz"
            feat_p.write_bytes(b"corrupted")
            with self.assertRaises(ContractError):
                predict_single_cell(
                    CellSpec(fold=fold, method="B1"), bundle, cfg, runs_root=runs_root, registry_path=reg_path, resume=True
                )

            # 7. Interrupted cell (no done.json) retries cleanly!
            b2_dir = runs_root / "smoke" / fold.cell_id("B2")
            (b2_dir / "done.json").unlink()
            retried = predict_single_cell(
                CellSpec(fold=fold, method="B2"), bundle, cfg, runs_root=runs_root, registry_path=reg_path, resume=True
            )
            self.assertEqual(retried["prediction_sha256"], dones["B2"]["prediction_sha256"])


if __name__ == "__main__":
    unittest.main()
