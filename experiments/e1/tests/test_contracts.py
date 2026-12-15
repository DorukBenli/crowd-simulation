"""Tests for E1 contracts, calendar, deterministic seeds, and source leakage guards (T-001)."""
from __future__ import annotations

import gzip
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from experiments.e1.contracts import (
    ContractError,
    FoldSpec,
    LeakageGuardError,
    derive_seed,
    enumerate_stage_cells,
    load_config,
    validate_calendar,
)
from experiments.e1.sources import (
    AuthorizedSourceReader,
    check_sources,
    keep_device_at_density,
    make_fit_reader,
)
from experiments.e1.tracking import digest_file


class TestContractsAndSources(unittest.TestCase):
    def test_calendar_and_stage_enumeration(self) -> None:
        cfg = load_config()
        cal = cfg["calendar"]
        ordered = validate_calendar(
            cal["train_weeks"], cal["development_weeks"], cal["evaluation_weeks"]
        )
        self.assertEqual(len(ordered), 6)
        self.assertEqual(len(enumerate_stage_cells(cfg, "smoke")), 12)
        self.assertEqual(len(enumerate_stage_cells(cfg, "m4")), 60)
        self.assertEqual(len(enumerate_stage_cells(cfg, "m5")), 480)
        with self.assertRaises(ContractError):
            validate_calendar(["2016-10-18", "2016-10-24", "2016-10-31"], ["2016-11-07"], ["2016-11-14", "2016-11-21"])

    def test_fold_spec_and_deterministic_seeds(self) -> None:
        fold = FoldSpec(
            stage="m4",
            region="FENS",
            train_arm="A",
            eval_arm="B",
            train_weeks=("2016-10-17", "2016-10-24", "2016-10-31"),
            eval_week="2016-11-07",
            density=1.0,
            seed=17,
        )
        self.assertIn("FENS", fold.fold_id)
        self.assertEqual(fold.cell_id("Ours-Group"), fold.fold_id + "__Ours-Group")
        self.assertEqual(derive_seed(17, "m4", fold.fold_id, "pop"), derive_seed(17, "m4", fold.fold_id, "pop"))
        self.assertNotEqual(derive_seed(17, "m4", fold.fold_id, "pop"), derive_seed(17, "m4", fold.fold_id, "bind"))
        with self.assertRaises(ContractError):
            FoldSpec(
                stage="m4",
                region="FENS",
                train_arm="A",
                eval_arm="A",
                train_weeks=("2016-10-17", "2016-10-24", "2016-10-31"),
                eval_week="2016-11-07",
                density=1.0,
                seed=17,
            )

    def test_density_thinning_deterministic_and_approx_quarter(self) -> None:
        kept = [keep_device_at_density(f"dev_{i:05d}", 0.25, 17) for i in range(4000)]
        frac = sum(kept) / len(kept)
        self.assertTrue(0.22 <= frac <= 0.28, f"Unexpected quarter fraction {frac}")
        self.assertEqual(
            keep_device_at_density("dev_00001", 0.25, 17),
            keep_device_at_density("dev_00001", 0.25, 17),
        )
        self.assertTrue(keep_device_at_density("dev_00001", 1.0, None))
        with self.assertRaises(ContractError):
            keep_device_at_density("dev_00001", 0.25, None)

    def test_fit_reader_blocks_future_week_and_other_arm(self) -> None:
        reader, preflight = make_fit_reader("A")
        self.assertEqual(preflight["reported_overlap"], 0)
        with self.assertRaises(LeakageGuardError):
            reader.load_week_sessions("A", "2016-11-07")
        with self.assertRaises(LeakageGuardError):
            reader.load_week_sessions("A", "2016-11-14")
        with self.assertRaises(LeakageGuardError):
            reader.load_week_sessions("B", "2016-10-17")

    def test_corrupted_digest_rejected_before_extraction(self) -> None:
        cfg = load_config()
        cal = cfg["calendar"]
        weeks = [*cal["train_weeks"], *cal["development_weeks"], *cal["evaluation_weeks"]]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            places = root / "places.csv"
            places.write_text("ap_name,place_id,place_type,label,rule,source_type,type_source,zone,building\n", encoding="utf-8")
            staged = {}
            for arm in ("A", "B"):
                for w in weeks:
                    fname = f"{arm}-{w}-sessions.jsonl.gz"
                    fpath = root / fname
                    with gzip.open(fpath, "wt", encoding="utf-8") as handle:
                        handle.write(json.dumps([f"{arm}_dev1", [[0, 15, "AP1"]]]) + "\n")
                    staged[fname] = digest_file(fpath)
            meta = {
                "weeks": weeks,
                "overlap": 0,
                "raw_devices": {"A": 1, "B": 1},
                "source_sha256": "0" * 64,
                "place_sha256": digest_file(places),
                "staged": staged,
            }
            (root / "source.json").write_text(json.dumps(meta), encoding="utf-8")
            ok = check_sources(stage="fit", cfg=cfg, e2_root=root)
            self.assertEqual(ok["verified_staged_files"], 12)

            # Corrupt one staged file
            bad_file = root / "A-2016-10-17-sessions.jsonl.gz"
            with gzip.open(bad_file, "wt", encoding="utf-8") as handle:
                handle.write(json.dumps(["A_dev1", [[0, 20, "AP1"]]]) + "\n")
            with self.assertRaises(ContractError):
                check_sources(stage="fit", cfg=cfg, e2_root=root)

            # Direct AuthorizedSourceReader also rejects tampered digest
            reader = AuthorizedSourceReader(
                e2_root=root,
                authorized_arms=["A"],
                authorized_weeks=["2016-10-17"],
                staged_digests=staged,
                purpose="test",
            )
            with self.assertRaises(ContractError):
                reader.load_week_sessions("A", "2016-10-17")


if __name__ == "__main__":
    unittest.main()
