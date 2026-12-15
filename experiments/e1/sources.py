"""Read-only E2 source validator and stage-isolated session loader for E1."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from .contracts import (
    ContractError,
    LeakageGuardError,
    load_config,
    validate_calendar,
)
from .tracking import E2_OUT, digest_file, digest_json, load_json


def keep_device_at_density(device_key: str, density: float, sampling_seed: int | None = None) -> bool:
    """Deterministic per-device thinning applied once across all weeks before extraction.

    At 25% uses the documented prior diagnostic rule:
        sha256((str(seed) + ":" + key).encode()).digest()[0] < 64
    """
    d = float(density)
    if not (0.0 < d <= 1.0):
        raise ContractError(f"Density must be in (0, 1], got {density}")
    if abs(d - 1.0) < 1e-12:
        return True
    if sampling_seed is None or type(sampling_seed) is not int:
        raise ContractError("sampling_seed (int) is required when density < 1")
    threshold = int(round(d * 256))
    byte0 = hashlib.sha256(f"{sampling_seed}:{device_key}".encode("utf-8")).digest()[0]
    return byte0 < threshold


def authorized_weeks_for_stage(cfg: dict[str, Any], stage: str) -> tuple[str, ...]:
    cal = cfg["calendar"]
    if stage == "fit":
        return tuple(cal["train_weeks"])
    if stage in ("smoke", "m4", "dev"):
        return tuple(cal["train_weeks"]) + tuple(cal["development_weeks"])
    if stage in ("m5", "eval", "audit"):
        return tuple(cal["train_weeks"]) + tuple(cal["development_weeks"]) + tuple(cal["evaluation_weeks"])
    raise ContractError(f"Unknown stage for authorization: {stage!r}")


def check_sources(
    *,
    stage: str = "fit",
    cfg: dict[str, Any] | None = None,
    e2_root: Path = E2_OUT,
    verify_all_digests: bool = True,
) -> dict[str, Any]:
    """Read-only preflight on E2 staged artifacts.

    On future files, performs manifest/digest verification only and never parses
    or returns session contents.
    """
    cfg = cfg if cfg is not None else load_config()
    cal = cfg["calendar"]
    ordered_weeks = validate_calendar(
        cal["train_weeks"], cal["development_weeks"], cal["evaluation_weeks"]
    )
    e2_root = Path(e2_root)
    source_path = e2_root / "source.json"
    extraction_path = e2_root / "extraction.json"
    places_path = e2_root / "places.csv"

    for required in (source_path, places_path):
        if not required.exists():
            raise FileNotFoundError(f"Missing required E2 artifact: {required}")

    source_meta = load_json(source_path)
    if source_meta.get("weeks") != ordered_weeks:
        raise ContractError(
            f"source.json weeks {source_meta.get('weeks')} do not match E1 calendar {ordered_weeks}"
        )
    if source_meta.get("overlap") != 0:
        raise ContractError(f"source.json reports nonzero A/B overlap: {source_meta.get('overlap')}")

    actual_place_sha = digest_file(places_path)
    if source_meta.get("place_sha256") != actual_place_sha:
        raise ContractError(
            f"places.csv digest mismatch: expected {source_meta.get('place_sha256')}, got {actual_place_sha}"
        )

    staged = source_meta.get("staged") or {}
    expected_files = [f"{arm}-{w}-sessions.jsonl.gz" for arm in ("A", "B") for w in ordered_weeks]
    missing_entries = [name for name in expected_files if name not in staged]
    if missing_entries:
        raise ContractError(f"source.json missing staged entries: {missing_entries}")

    auth_weeks = set(authorized_weeks_for_stage(cfg, stage))
    checked_files: dict[str, str] = {}
    for name in expected_files:
        fpath = e2_root / name
        if not fpath.exists():
            raise FileNotFoundError(f"Missing staged session file: {fpath}")
        if verify_all_digests or any(w in name for w in auth_weeks):
            actual = digest_file(fpath)
            if actual != staged[name]:
                raise ContractError(
                    f"Corrupted staged session digest for {name}: expected {staged[name]}, got {actual}"
                )
            checked_files[name] = actual

    extraction_sha = digest_file(extraction_path) if extraction_path.exists() else None
    if extraction_path.exists():
        ext_meta = load_json(extraction_path)
        if ext_meta.get("place_sha256") != actual_place_sha or ext_meta.get("weeks") != ordered_weeks:
            raise ContractError("extraction.json metadata disagrees with source.json")

    return {
        "stage": stage,
        "weeks": ordered_weeks,
        "authorized_weeks": sorted(auth_weeks),
        "raw_devices": dict(source_meta.get("raw_devices") or {}),
        "reported_overlap": int(source_meta["overlap"]),
        "source_sha256": source_meta.get("source_sha256"),
        "place_sha256": actual_place_sha,
        "extraction_sha256": extraction_sha,
        "verified_staged_files": len(checked_files),
        "staged_digests_sha256": digest_json(staged),
        "staged": dict(staged),
    }


def audit_arm_disjointness(
    *,
    cfg: dict[str, Any] | None = None,
    e2_root: Path = E2_OUT,
    weeks: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Separate audit process that checks A/B device set disjointness without returning keys."""
    cfg = cfg if cfg is not None else load_config()
    if weeks is None:
        cal = cfg["calendar"]
        weeks = [*cal["train_weeks"], *cal["development_weeks"], *cal["evaluation_weeks"]]
    arm_sets: dict[str, set[str]] = {"A": set(), "B": set()}
    week_counts: dict[str, dict[str, int]] = {}
    for w in weeks:
        week_counts[w] = {}
        for arm in ("A", "B"):
            fpath = Path(e2_root) / f"{arm}-{w}-sessions.jsonl.gz"
            keys_in_week: set[str] = set()
            with gzip.open(fpath, "rt", encoding="utf-8") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    keys_in_week.add(row[0])
            arm_sets[arm].update(keys_in_week)
            week_counts[w][arm] = len(keys_in_week)
    overlap = len(arm_sets["A"] & arm_sets["B"])
    if overlap != 0:
        raise ContractError(f"Cross-arm device overlap detected: {overlap}")
    return {
        "overlap": overlap,
        "unique_devices_A": len(arm_sets["A"]),
        "unique_devices_B": len(arm_sets["B"]),
        "weekly_devices": week_counts,
    }


class AuthorizedSourceReader:
    """Guardrail-enforced read-only handle to staged session files.

    Fit code receives a reader restricted strictly to training weeks and one training arm.
    Any attempt to open an unauthorized week or arm raises LeakageGuardError immediately.
    """

    def __init__(
        self,
        *,
        e2_root: Path,
        authorized_arms: Iterable[str],
        authorized_weeks: Iterable[str],
        staged_digests: dict[str, str],
        purpose: str,
    ) -> None:
        self._e2_root = Path(e2_root)
        self._authorized_arms = frozenset(authorized_arms)
        self._authorized_weeks = frozenset(authorized_weeks)
        self._staged_digests = dict(staged_digests)
        self.purpose = purpose
        self._verified_cache: set[str] = set()

    @property
    def authorized_arms(self) -> frozenset[str]:
        return self._authorized_arms

    @property
    def authorized_weeks(self) -> frozenset[str]:
        return self._authorized_weeks

    def load_week_sessions(
        self,
        arm: str,
        week: str,
        *,
        density: float = 1.0,
        sampling_seed: int | None = None,
    ) -> dict[str, list[tuple[int, int, str]]]:
        if arm not in self._authorized_arms:
            raise LeakageGuardError(
                f"Reader ({self.purpose}) blocked access to arm {arm!r}; allowed={sorted(self._authorized_arms)}"
            )
        if week not in self._authorized_weeks:
            raise LeakageGuardError(
                f"Reader ({self.purpose}) blocked access to week {week!r}; allowed={sorted(self._authorized_weeks)}"
            )
        fname = f"{arm}-{week}-sessions.jsonl.gz"
        fpath = self._e2_root / fname
        if not fpath.exists():
            raise FileNotFoundError(f"Missing staged file: {fpath}")
        expected_sha = self._staged_digests.get(fname)
        if expected_sha is None:
            raise ContractError(f"No reference digest for {fname}")
        if fname not in self._verified_cache:
            actual = digest_file(fpath)
            if actual != expected_sha:
                raise ContractError(f"Corrupted digest for {fname}: expected {expected_sha}, got {actual}")
            self._verified_cache.add(fname)

        sessions: dict[str, list[tuple[int, int, str]]] = {}
        with gzip.open(fpath, "rt", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                key, ivs = json.loads(line)
                if not keep_device_at_density(key, density, sampling_seed):
                    continue
                sessions[key] = [(int(a), int(b), str(ap)) for a, b, ap in ivs]
        return sessions


def make_fit_reader(
    train_arm: str,
    cfg: dict[str, Any] | None = None,
    *,
    e2_root: Path = E2_OUT,
) -> tuple[AuthorizedSourceReader, dict[str, Any]]:
    cfg = cfg if cfg is not None else load_config()
    if train_arm not in ("A", "B"):
        raise ContractError(f"Invalid train_arm: {train_arm!r}")
    preflight = check_sources(stage="fit", cfg=cfg, e2_root=e2_root, verify_all_digests=False)
    reader = AuthorizedSourceReader(
        e2_root=e2_root,
        authorized_arms=[train_arm],
        authorized_weeks=cfg["calendar"]["train_weeks"],
        staged_digests=preflight["staged"],
        purpose=f"fit:{train_arm}",
    )
    return reader, preflight


def make_eval_reader(
    eval_arm: str,
    eval_weeks: Iterable[str],
    cfg: dict[str, Any] | None = None,
    *,
    e2_root: Path = E2_OUT,
    stage: str = "eval",
) -> tuple[AuthorizedSourceReader, dict[str, Any]]:
    cfg = cfg if cfg is not None else load_config()
    if eval_arm not in ("A", "B"):
        raise ContractError(f"Invalid eval_arm: {eval_arm!r}")
    preflight = check_sources(stage=stage, cfg=cfg, e2_root=e2_root, verify_all_digests=False)
    reader = AuthorizedSourceReader(
        e2_root=e2_root,
        authorized_arms=[eval_arm],
        authorized_weeks=list(eval_weeks),
        staged_digests=preflight["staged"],
        purpose=f"score:{stage}:{eval_arm}",
    )
    return reader, preflight
