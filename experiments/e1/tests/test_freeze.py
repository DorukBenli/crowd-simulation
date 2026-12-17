"""Unit tests for M5 protocol freezing, stale lock rejection, and dry-run enumeration (T-019)."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments.e1.contracts import ContractError, load_config
from experiments.e1.freeze import freeze_protocol, verify_lock


class TestProtocolFreeze(unittest.TestCase):
    def test_freeze_validates_and_rejects_tampered_or_stale_decisions(self) -> None:
        cfg = load_config()
        with tempfile.TemporaryDirectory() as tmp, patch(
            "experiments.e1.tracking.REGISTRY_PATH", Path(tmp) / "registry.jsonl"
        ):
            tdir = Path(tmp)
            dec = tdir / "decisions.md"
            dec.write_text("# Test decision rule v1\n", encoding="utf-8")
            cdir = tdir / "configs"
            ldir = tdir / "locks"

            locked = freeze_protocol(
                "test-lock-v1",
                cfg=cfg,
                decisions_path=dec,
                configs_dir=cdir,
                locks_dir=ldir,
                build_bundles=False,
            )
            self.assertTrue(locked["locked"])
            self.assertEqual(locked["lock_manifest"]["planned_m5_cell_count"], 480)

            # Valid lock passes
            verified = verify_lock("test-lock-v1", configs_dir=cdir, decisions_path=dec, check_code=True)
            self.assertEqual(verified["lock_sha256"], locked["lock_sha256"])

            # Mutating decisions.md rejects stale lock!
            dec.write_text("# Mutated after freeze!\n", encoding="utf-8")
            with self.assertRaises(ContractError):
                verify_lock("test-lock-v1", configs_dir=cdir, decisions_path=dec, check_code=True)

            # Restore decisions.md, tamper with lock JSON -> rejected!
            dec.write_text("# Test decision rule v1\n", encoding="utf-8")
            lock_file = cdir / "test-lock-v1.json"
            data = json.loads(lock_file.read_text(encoding="utf-8"))
            data["stages"]["m5"]["seeds"].append(999)
            lock_file.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ContractError):
                verify_lock("test-lock-v1", configs_dir=cdir, decisions_path=dec, check_code=True)


if __name__ == "__main__":
    unittest.main()
