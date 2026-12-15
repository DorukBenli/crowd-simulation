"""Protocol locking and pre-registration digest verification for M5 (T-019)."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from .contracts import (
    ContractError,
    LeakageGuardError,
    enumerate_stage_cells,
    load_config,
)
from .sabanci_scene import build_static_scene
from .sources import check_sources
from .tracking import (
    CONFIGS_DIR,
    EXP,
    LOCKS_DIR,
    code_hash,
    digest_file,
    digest_json,
    e1_code_files,
    env_snapshot,
    git_revision,
    load_json,
    log,
    save_json,
    track_run,
)
from .train import fit_fold_bundle


def scientific_code_files() -> list[Path]:
    """All E1 scientific modules covered by the M5 protocol lock (excludes mutable logs/results/tests)."""
    names = (
        "__init__.py",
        "__main__.py",
        "contracts.py",
        "tracking.py",
        "sources.py",
        "sabanci_scene.py",
        "masking.py",
        "extraction.py",
        "formation.py",
        "train.py",
        "population.py",
        "calibration.py",
        "candidates.py",
        "allocation.py",
        "baselines.py",
        "timing_control.py",
        "observation.py",
        "metrics.py",
        "references.py",
        "uncertainty.py",
        "runner.py",
        "freeze.py",
        "verify.py",
    )
    return [EXP / n for n in names if (EXP / n).exists()]


def freeze_protocol(
    name: str,
    *,
    cfg: dict[str, Any] | None = None,
    decisions_path: Path | None = None,
    configs_dir: Path = CONFIGS_DIR,
    locks_dir: Path = LOCKS_DIR,
    build_bundles: bool = True,
) -> dict[str, Any]:
    """Seal protocol configuration + SHA-256 manifest before M5 evaluation.

    Preserves configs/protocol-draft.json untouched and writes configs/<name>.json with locked=true.
    """
    cfg = deepcopy(cfg if cfg is not None else load_config())
    dec_path = Path(decisions_path) if decisions_path is not None else (EXP / "decisions.md")
    if not dec_path.exists():
        raise ContractError(f"Cannot freeze protocol before written decision rule exists: {dec_path}")

    with track_run(
        task_id="T-019",
        purpose=f"Freeze M5 protocol lock {name}",
        stage="freeze",
        config_digest=digest_json(cfg),
    ) as entry:
        # 1. Verify read-only source inputs (manifest & digest checks ONLY; does NOT open W5/W6 outcomes!)
        preflight = check_sources(stage="m5", cfg=cfg, verify_all_digests=True)
        static_scene = build_static_scene(cfg=cfg, validate_snapshot=True)

        # 2. Ensure all 8 full-density masked training fold bundles (4 regions x 2 arms) exist & collect their hashes
        m5_regions = list(cfg["stages"]["m5"]["regions"])
        bundle_manifests: dict[str, dict[str, Any]] = {}
        if build_bundles:
            for region in m5_regions:
                for train_arm in ("A", "B"):
                    log(f"Ensuring full-density masked bundle {region} arm={train_arm} for lock {name}")
                    _, bdir = fit_fold_bundle(region=region, train_arm=train_arm, density=1.0, cfg=cfg)
                    m = load_json(bdir / "manifest.json")
                    bundle_manifests[f"{region}__{train_arm}"] = {
                        "bundle_key": m["bundle_key"],
                        "scene_sha256": m["scene_sha256"],
                        "individual_support_count": m["individual_support_count"],
                        "individual_support_sha256": m["individual_support_sha256"],
                        "group_structural_support_count": m["group_structural_support_count"],
                        "group_structural_support_sha256": m["group_structural_support_sha256"],
                        "group_complete_support_count": m["group_complete_support_count"],
                        "group_complete_support_sha256": m["group_complete_support_sha256"],
                        "mean_active_devices_per_week": m["mean_active_devices_per_week"],
                    }

        # 3. Enumerate exact 480 planned M5 cells
        planned_cells = [c.cell_id for c in enumerate_stage_cells(cfg, "m5")]
        if len(planned_cells) != 480 or len(set(planned_cells)) != 480:
            raise ContractError(f"Expected 480 unique M5 cells, got {len(planned_cells)}")

        code_files = scientific_code_files()
        code_digests = {f.name: digest_file(f) for f in code_files}
        c_hash = code_hash(code_files)
        decisions_sha = digest_file(dec_path)

        locked_cfg = deepcopy(cfg)
        locked_cfg["state"] = "locked_preregistration"
        locked_cfg["locked"] = True
        locked_cfg["lock_name"] = name
        locked_cfg["locked_utc"] = datetime.now(timezone.utc).isoformat()
        locked_cfg["lock_manifest"] = {
            "git_revision": git_revision(),
            "code_sha256": c_hash,
            "code_files": code_digests,
            "decisions_md_sha256": decisions_sha,
            "environment": env_snapshot(),
            "source_sha256": preflight["source_sha256"],
            "place_sha256": preflight["place_sha256"],
            "staged_digests_sha256": preflight["staged_digests_sha256"],
            "static_scene_sha256": static_scene["scene_sha256"],
            "fold_bundles": bundle_manifests,
            "planned_m5_cell_count": len(planned_cells),
            "planned_m5_cells_sha256": digest_json(planned_cells),
            "random_stream_recipe": "SHA-256([base_seed, stage, fold_id, component]) -> 64-bit integer",
            "reference_recipe": "median over 6 cross-arm unequal training-week pairs (W1-W3), cohort_window=1, frozen outside-R support",
        }
        lock_sha = digest_json(locked_cfg)
        locked_cfg["lock_sha256"] = lock_sha

        out_cfg_path = Path(configs_dir) / f"{name}.json"
        save_json(out_cfg_path, locked_cfg)

        # Private full local manifest (including full cell list and staged file digests) in ignored output/e1/locks/
        private_manifest = {
            "lock_name": name,
            "lock_sha256": lock_sha,
            "locked_utc": locked_cfg["locked_utc"],
            "planned_m5_cells": planned_cells,
            "staged_digests": preflight["staged"],
            "fold_bundles": bundle_manifests,
            "code_files": code_digests,
        }
        lock_dir = Path(locks_dir) / lock_sha[:24]
        save_json(lock_dir / "manifest.json", private_manifest)

        entry["lock_sha256"] = lock_sha
        entry["output_digests"] = {"lock_sha256": lock_sha, "code_sha256": c_hash, "decisions_sha256": decisions_sha}
        entry["metrics"] = {"planned_m5_cells": len(planned_cells), "fold_bundles": len(bundle_manifests)}
        log(f"Sealed protocol {name}: lock_sha256={lock_sha[:16]}... ({len(planned_cells)} cells)")
        return locked_cfg


def verify_lock(
    name: str,
    *,
    configs_dir: Path = CONFIGS_DIR,
    decisions_path: Path | None = None,
    check_code: bool = True,
) -> dict[str, Any]:
    """Load and verify a locked protocol config. Rejects missing, unlocked, tampered, or stale locks."""
    path = Path(configs_dir) / f"{name}.json"
    if not path.exists():
        raise ContractError(f"Protocol lock not found: {path}")
    data = load_json(path)
    if not data.get("locked"):
        raise ContractError(f"Protocol {name!r} is not locked (locked=false)")

    saved_sha = data.get("lock_sha256")
    copy_for_hash = {k: v for k, v in data.items() if k != "lock_sha256"}
    recomputed = digest_json(copy_for_hash)
    if saved_sha != recomputed:
        raise ContractError(f"Tampered protocol lock {name!r}: expected {saved_sha}, got {recomputed}")

    manifest = data.get("lock_manifest") or {}
    dec_path = Path(decisions_path) if decisions_path is not None else (EXP / "decisions.md")
    if not dec_path.exists():
        raise ContractError(f"Decision rule missing for lock verification: {dec_path}")
    actual_dec_sha = digest_file(dec_path)
    if manifest.get("decisions_md_sha256") != actual_dec_sha:
        raise ContractError("Stale lock: decisions.md changed after protocol freeze")

    if check_code:
        actual_code_sha = code_hash(scientific_code_files())
        if manifest.get("code_sha256") != actual_code_sha:
            raise ContractError(
                f"Stale lock: scientific code changed after freeze "
                f"(locked={manifest.get('code_sha256')[:12]}, actual={actual_code_sha[:12]})"
            )
    return data


def cli_freeze(args: Any) -> int:
    cfg = load_config(args.config)
    locked = freeze_protocol(args.name, cfg=cfg, build_bundles=True)
    print(
        json.dumps(
            {
                "lock_name": locked["lock_name"],
                "locked": locked["locked"],
                "lock_sha256": locked["lock_sha256"],
                "locked_utc": locked["locked_utc"],
                "planned_m5_cell_count": locked["lock_manifest"]["planned_m5_cell_count"],
                "code_sha256": locked["lock_manifest"]["code_sha256"],
                "decisions_md_sha256": locked["lock_manifest"]["decisions_md_sha256"],
                "fold_bundles": list(locked["lock_manifest"]["fold_bundles"].keys()),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0
