"""Resumable end-to-end E1 pipeline runner with strict fit / predict / score isolation (M3–M5)."""
from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
import gc
import gzip
import json
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from .allocation import bind_weekly_offers
from .baselines import (
    fit_b4_timetable,
    fit_markov_baselines,
    generate_b1_or_b2,
    generate_b4,
    generate_ours_individual,
)
from .calibration import complete_and_calibrate_population
from .contracts import (
    CellSpec,
    ContractError,
    DAY_BINS,
    LeakageGuardError,
    METHODS,
    SCHEMA_VERSION,
    density_tag,
    derive_seed,
    enumerate_stage_cells,
    load_config,
)
from .freeze import scientific_code_files, verify_lock
from .metrics import extract_region_features, score_region_pair
from .observation import (
    compute_internal_recovery_diagnostics,
    observe_and_detect_week,
    schedule_to_ap_sessions,
)
from .population import pack_group_participants, sample_group_events, sample_weekly_demand
from .references import compute_real_week_references, distance_ratio
from .sabanci_scene import build_static_scene
from .sources import check_sources, make_eval_reader
from .timing_control import build_ours_shuffled
from .tracking import (
    CACHE_DIR,
    E2_OUT,
    EXP,
    RESULTS_DIR,
    RUNS_DIR,
    code_hash,
    digest_file,
    digest_json,
    load_json,
    log,
    peak_rss_mb,
    save_json,
    track_run,
)
from .train import fit_fold_bundle
from .uncertainty import compute_paired_contrasts_with_bootstrap


INITIAL_DECISIONS_MD = """# E1 Written Decision Rule and Protocol Record

## Pre-M4 Pilot Decision Rule (Written Before Scoring)

- **Timestamp (UTC)**: {timestamp}
- **Branch / Base revision**: `behavior-generation` / `{revision}`
- **Protocol draft SHA-256**: `{draft_sha256}`
- **Study classification**: Locked exploratory replication within Sabancı University (2016 Wi-Fi dataset; earlier E2 and planning diagnostics already inspected some of these weeks; no claim of a previously untouched confirmatory dataset).

### 1. Split, Isolation, and Eligibility
- **Calendar**: Training weeks W1–W3 (`2016-10-17`, `2016-10-24`, `2016-10-31`); M4 development week W4 (`2016-11-07`, FENS only); M5 locked evaluation weeks W5–W6 (`2016-11-14`, `2016-11-21`, regions `FENS`, `FASS`, `UM`, `CP`).
- **Device partition**: Pre-staged device-disjoint arms `A` and `B` (`identity.partition`, verified overlap = 0). Both swap directions `A->B` and `B->A` run independently; no cross-arm pooling.
- **Three-stage isolation**: `fit(masked_source, static_scene, fit_config)` never opens evaluation weeks or opposite arm; `predict(fit_bundle, scene, calendar, seed)` seals predictions and hashes them before `score(...)` opens evaluation features.
- **Density**: 25% thinning (`sha256(f"{{seed}}:{{key}}")[0] < 64` applied before extraction) is strictly for the 12-row smoke check. M4 (60 rows) and M5 (480 rows) use 100% full arm density. Smoke and M4 rows never enter M5 primary estimates.
- **Eligibility**: One-way scoring-side gate of ≥ 500 distinct active `(device, date)` pairs with ≥ 1 retained bin in region R per `(eval_arm, region, eval_week)` at full density (skipped for smoke). Publish counts and exclusions separately before inspecting scores. Never replace a sparse region.

### 2. Primary Estimand, Support, Controls, and Missingness
- **Primary unit**: Individual typed repeated-place 2–4-stop contiguous windows (`motif_library.occurrences`) touching region R (unclipped before window enumeration).
- **Fixed support**: Built per `(train_arm, region, density)` strictly from masked training windows outside R, plus explicit `__OOV__` bin. Individual support = all observed masked training keys; group support = structural window miner floor (≥ 20 roster-days, ≥ 5 devices, ≥ 3 dates, 1–4 segments with ≥ 1 coordinated segment). Identical vocabulary mapping across all 6 methods, real evaluation, and real-week controls.
- **Metrics**:
  - Primary shape: Base-2 `motif_shape_jsd`, smoothing `1e-6` after normalization, fixed support + `__OOV__` (bits).
  - Group shape: Base-2 unsmoothed `motif_shape_jsd` on fixed group structural support + `__OOV__`, plus group size W1 (devices) and restricted Kaplan–Meier lifetime W1 (horizon 60 min).
  - Dwell W1: Restricted KM survival L1 (horizon 30 min) on observed-start in-R stays (retaining outside-R context for boundaries; unknown ends right-censored).
  - Occupancy W1: Linear-clock minute-of-day W1 on `0, 5, ..., 1435` min, plus weekday/weekend, NRMSE divided by mean real occupancy, peak time, and device-minutes.
  - Timing ablation: Real-weighted `sliced_w1` (128 fixed unit directions per dimension, seed 271) on common supported 2–4-segment keys with ≥ 5 complete uncensored vectors per side.
  - Real-week reference `D_real`: Score-only median across the 6 cross-arm unequal week pairs among W1–W3 (`cohort_window=1`, frozen outside-R support). `D_sim / D_real` is descriptive; zero/missing floor returns `null` with reason.
- **Undefined semantics**: Empty raw distributions, unidentified KM tails, zero denominators, or missing common timing keys return `null` with an explicit reason code. Undefined comparisons remain strictly distinct from negative ones.

### 3. Paired Contrasts, Uncertainty, Volume Safeguard, and Decision Rule
- **Contrasts** (positive favors `Ours-Group`, computed per paired `(region, eval_week, direction, seed)` BEFORE aggregation):
  - Primary shape: `delta_shape = JSD(B4, real) - JSD(Ours-Group, real)`
  - Coordination (secondary): `delta_group = groupJSD(Ours-Individual, real) - groupJSD(Ours-Group, real)`
  - Timing (secondary): `delta_time = slicedW1(Ours-Shuffled, real) - slicedW1(Ours-Group, real)`
- **Aggregation hierarchy**: Mean over 5 paired seeds -> mean over weeks and directions within each building -> equal weight across buildings. Also report per-fold tables, medians, sign counts, per-seed spread, and leave-one-building-out estimates.
- **Uncertainty**: Predeclared basic paired whole-cluster bootstrap (`[2*d - q_0.975, 2*d - q_0.025]`), 1,000 draws, seed 701, arm-stratified whole-device resampling reused across all weeks/regions/methods paired with joint simulation-seed resampling, conditional on fitted models, fixed support, static scene, and realized detector.
- **Volume safeguard (descriptive proposed guardrail)**: For `Ours-Group`, five-seed mean ratio in `[0.5, 2.0]` for BOTH `in_r_device_minutes` and `primary_window_count` in every eligible `(region, eval_week, direction)` fold. Show all methods' volume ratios and show shape results regardless of whether the safeguard holds.
- **Decision rule for primary shape claim**:
  1. Pilot readiness (M4) depends on verified execution, leakage isolation, paired outputs, and reproducible accounting; a negative M4 result does not cancel M5.
  2. Require a defined primary pair for every planned seed in every eligible fold to make an overall positive claim.
  3. Report **evidence of better shape** ONLY if: (a) pooled primary 95% CI lower bound `> 0`, (b) at least 3 of 4 planned buildings have positive mean `delta_shape`, (c) all 4 planned buildings are represented/eligible, and (d) volume safeguard and all audits pass.
  4. If a valid full comparison has nonpositive pooled `delta_shape`, report **no observed average advantage**.
  5. Otherwise report **mixed or inconclusive evidence** with explicit reasons.
  6. Keep group coordination (`delta_group`, alongside recovered group volume, supported mass, OOV, and pre-binding marginals) and duration timing (`delta_time`) strictly separate and descriptive.

## Development Amendments (M4 -> Pre-M5 Lock)

*(Recorded before freezing `configs/prereg-e1-v1.json`.)*
"""


def write_initial_decisions(cfg: dict[str, Any], *, force: bool = False) -> Path:
    dec_path = EXP / "decisions.md"
    if dec_path.exists() and not force:
        return dec_path
    from .tracking import CONFIGS_DIR, git_revision
    draft_path = CONFIGS_DIR / "protocol-draft.json"
    text = INITIAL_DECISIONS_MD.format(
        timestamp=datetime.now(timezone.utc).isoformat(),
        revision=git_revision(),
        draft_sha256=digest_file(draft_path) if draft_path.exists() else digest_json(cfg),
    )
    dec_path.write_text(text, encoding="utf-8")
    return dec_path


def _stage_run_dir(stage: str, runs_root: Path = RUNS_DIR) -> Path:
    return Path(runs_root) / stage


def _save_gz_json(path: Path, payload: Any) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    try:
        with tmp.open("wb") as raw, gzip.GzipFile(
            filename="", mode="wb", fileobj=raw, compresslevel=3, mtime=0
        ) as gz:
            gz.write(json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8"))
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return path


def _load_gz_json(path: Path) -> Any:
    with gzip.open(Path(path), "rt", encoding="utf-8") as handle:
        return json.load(handle)


def _compact_feature_for_storage(
    feat: dict[str, Any], *, include_device_occupancy: bool = True
) -> dict[str, Any]:
    """Serialize extract_region_features output to pure JSON (converting tuple Counter keys to lists)."""
    per_dev_i = {
        dev: [[list(k), v] for k, v in fmap.items()]
        for dev, fmap in feat["per_device_indiv"].items()
    }
    per_dev_g = {
        dev: [[list(k), v] for k, v in fmap.items()]
        for dev, fmap in feat["per_device_group"].items()
    }
    dwell_ov = [[list(k), v] for k, v in feat["dwell_overall"].items()]
    dwell_bt = {t: [[list(k), v] for k, v in fmap.items()] for t, fmap in feat["dwell_by_type"].items()}
    grp_life = [[list(k), v] for k, v in feat["group_lifetimes"].items()]
    # Omit zero bins in each of the three daily occupancy profiles.
    per_dev_occ = {
        dev: {name: [[int(i), float(arr[i])] for i in np.flatnonzero(arr)]
              for name, arr in profiles.items()}
        for dev, profiles in feat["per_device_occ"].items()
    } if include_device_occupancy else None
    return {
        "region": feat["region"],
        "devices": feat["devices"],
        "per_device_indiv": per_dev_i,
        **({"per_device_occ": per_dev_occ} if include_device_occupancy else {}),
        "per_device_group": per_dev_g,
        "volume": feat["volume"],
        "motifs_all": feat["motifs_all"],
        "motifs_all_in_r": feat["motifs_all_in_r"],
        "motifs_crossing": feat["motifs_crossing"],
        "motifs_by_type": feat["motifs_by_type"],
        "dwell_overall": dwell_ov,
        "dwell_by_type": dwell_bt,
        "occupancy_all": feat["occupancy_all"],
        "occupancy_weekday": feat["occupancy_weekday"],
        "occupancy_weekend": feat["occupancy_weekend"],
        "occupancy_by_type": feat["occupancy_by_type"],
        "transitions_kind": feat["transitions_kind"],
        "od_type_flows": feat["od_type_flows"],
        "group_seq_all": feat["group_seq_all"],
        "group_seq_all_in_r": feat["group_seq_all_in_r"],
        "group_seq_crossing": feat["group_seq_crossing"],
        "group_sizes": {str(k): v for k, v in feat["group_sizes"].items()},
        "group_lifetimes": grp_life,
        "group_stats": feat["group_stats"],
        "timing_vectors": {k: [list(vec) for vec in vecs] for k, vecs in feat["timing_vectors"].items()},
    }


def _restore_feature_from_storage(raw: dict[str, Any]) -> dict[str, Any]:
    """Restore JSON-serialized region features back to exact tuple-keyed dict format."""
    def _tuple_key(items: list[Any]) -> tuple:
        return tuple(tuple(x) if isinstance(x, list) else x for x in items)

    per_dev_i = {dev: {_tuple_key(k): v for k, v in rows} for dev, rows in raw["per_device_indiv"].items()}
    per_dev_g = {dev: {_tuple_key(k): v for k, v in rows} for dev, rows in raw["per_device_group"].items()}
    per_dev_occ = {}
    for dev, profiles in raw.get("per_device_occ", {}).items():
        per_dev_occ[dev] = {}
        for name, rows in profiles.items():
            arr = np.zeros(DAY_BINS, dtype=float)
            for index, value in rows:
                arr[int(index)] = float(value)
            per_dev_occ[dev][name] = arr
    return {
        "region": raw["region"],
        "devices": raw["devices"],
        "per_device_indiv": per_dev_i,
        "per_device_occ": per_dev_occ,
        "per_device_group": per_dev_g,
        "volume": raw["volume"],
        "motifs_all": raw["motifs_all"],
        "motifs_all_in_r": raw["motifs_all_in_r"],
        "motifs_crossing": raw["motifs_crossing"],
        "motifs_by_type": raw["motifs_by_type"],
        "dwell_overall": {(int(k[0]), bool(k[1])): v for k, v in raw["dwell_overall"]},
        "dwell_by_type": {t: {(int(k[0]), bool(k[1])): v for k, v in rows} for t, rows in raw["dwell_by_type"].items()},
        "occupancy_all": raw["occupancy_all"],
        "occupancy_weekday": raw["occupancy_weekday"],
        "occupancy_weekend": raw["occupancy_weekend"],
        "occupancy_by_type": raw["occupancy_by_type"],
        "transitions_kind": raw["transitions_kind"],
        "od_type_flows": raw["od_type_flows"],
        "group_seq_all": raw["group_seq_all"],
        "group_seq_all_in_r": raw["group_seq_all_in_r"],
        "group_seq_crossing": raw["group_seq_crossing"],
        "group_sizes": {int(k): v for k, v in raw["group_sizes"].items()},
        "group_lifetimes": {(int(k[0]), bool(k[1])): v for k, v in raw["group_lifetimes"]},
        "group_stats": raw["group_stats"],
        "timing_vectors": {k: [tuple(float(x) for x in vec) for vec in vecs] for k, vecs in raw["timing_vectors"].items()},
    }


def predict_single_cell(
    cell: CellSpec,
    bundle: dict[str, Any],
    cfg: dict[str, Any],
    *,
    markov_model: dict[str, Any] | None = None,
    b4_model: dict[str, Any] | None = None,
    paired_group_artifact: dict[str, Any] | None = None,
    runs_root: Path = RUNS_DIR,
    lock_sha256: str | None = None,
    code_sha: str | None = None,
    config_sha: str | None = None,
    resume: bool = True,
    registry_path: Path | None = None,
    release_all_day_templates: bool = False,
) -> dict[str, Any]:
    """Prediction-only isolated execution for ONE (fold, method) cell.

    NEVER receives evaluation arm histories, real target volume, target occupancy, or references.
    Seals prediction features + SHA-256 digest atomically and publishes done.json LAST.
    """
    fold = cell.fold
    cell_dir = _stage_run_dir(fold.stage, runs_root) / cell.cell_id
    done_path = cell_dir / "done.json"
    feat_path = cell_dir / "region_features.json.gz"
    group_state_path = cell_dir / "bound_group_artifact.json.gz"

    c_sha = code_sha or code_hash(scientific_code_files())
    cfg_sha = config_sha or digest_json(cfg)
    expected_key = {
        "schema_version": SCHEMA_VERSION,
        "cell_id": cell.cell_id,
        "bundle_key": bundle["bundle_key"],
        "code_sha256": c_sha,
        "config_sha256": cfg_sha,
        "lock_sha256": lock_sha256,
    }

    if resume and done_path.exists() and feat_path.exists():
        done = load_json(done_path)
        if done.get("status") == "completed" and done.get("cache_key") == expected_key:
            actual_feat_sha = digest_file(feat_path)
            if actual_feat_sha == done.get("prediction_sha256"):
                return done
            raise ContractError(f"Corrupted sealed prediction digest for {cell.cell_id}")
        elif done.get("status") == "completed" and done.get("cache_key") != expected_key:
            raise ContractError(
                f"Cache key mismatch on resume for {cell.cell_id}: "
                f"stored={done.get('cache_key')}, expected={expected_key}"
            )

    scene = bundle["scene"]
    width = int(cfg["binding"]["width"])
    time_limit = float(cfg["binding"]["initial_solver_seconds_per_attempt"])
    cohort_win = int(cfg["extraction"]["scoring_cohort_window_weeks"])
    max_repairs = int(cfg["generation"]["max_repair_passes"])

    with track_run(
        task_id=f"predict:{fold.stage}",
        purpose=f"Predict sealed cell {cell.cell_id}",
        stage=fold.stage,
        parent=fold.cell_id("Ours-Group") if cell.method == "Ours-Shuffled" else None,
        fold=fold.fold_id,
        seed=fold.seed,
        config_digest=cfg_sha,
        input_digest=bundle["bundle_key"],
        lock_digest=lock_sha256,
        registry_path=registry_path,
    ) as entry:
        t0 = perf_counter()
        demand = sample_weekly_demand(bundle, fold.seed, stage=fold.stage, fold_id=fold.fold_id)

        planned_events: list[dict[str, Any]] = []
        extra_meta: dict[str, Any] = {}

        if cell.method in ("B1", "B2"):
            mm = markov_model if markov_model is not None else fit_markov_baselines(bundle)
            pred_res = generate_b1_or_b2(
                mm, demand, scene, fold.seed, method=cell.method, stage=fold.stage, fold_id=fold.fold_id
            )
            extra_meta["baseline_diagnostics"] = pred_res["diagnostics"]
        elif cell.method == "B4":
            bm = b4_model if b4_model is not None else fit_b4_timetable(bundle)
            pred_res = generate_b4(
                bm, demand, scene, fold.seed, stage=fold.stage, fold_id=fold.fold_id
            )
            extra_meta["baseline_diagnostics"] = pred_res["diagnostics"]
        elif cell.method == "Ours-Individual":
            pred_res = generate_ours_individual(
                bundle,
                demand,
                scene,
                fold.seed,
                stage=fold.stage,
                fold_id=fold.fold_id,
                width=width,
                daily_time_limit=time_limit,
                release_templates=release_all_day_templates,
            )
            extra_meta["pre_binding_marginals"] = pred_res["pre_binding_marginals"]
            extra_meta["daily_solver_reports"] = pred_res["daily_solver_reports"]
        elif cell.method == "Ours-Group":
            events, draw_summary = sample_group_events(
                bundle, demand, fold.seed, stage=fold.stage, fold_id=fold.fold_id
            )
            planned_events = events
            sched, unserved_pack, pack_audit = pack_group_participants(
                bundle, demand, events, scene, fold.seed, stage=fold.stage, fold_id=fold.fold_id, max_repair_passes=max_repairs
            )
            offers, cal_ledger = complete_and_calibrate_population(
                bundle, demand, sched, scene, fold.seed, stage=fold.stage, fold_id=fold.fold_id
            )
            pred_res = bind_weekly_offers(
                offers, scene, fold.seed, stage=fold.stage, fold_id=fold.fold_id, width=width, daily_time_limit=time_limit
            )
            pred_res["method"] = "Ours-Group"
            extra_meta["formation_draw_summary"] = draw_summary
            extra_meta["participant_audit"] = {k: v for k, v in pack_audit.items() if k != "daily"}
            extra_meta["calibration_ledger"] = {k: v for k, v in cal_ledger.items() if k != "daily"}
            extra_meta["daily_solver_reports"] = pred_res["daily_solver_reports"]
            extra_meta["bank_diagnostics"] = pred_res["bank_diagnostics"]
            # Save minimal paired group state for Ours-Shuffled strictly inside private output/e1/runs/
            _save_gz_json(
                group_state_path,
                {
                    "bound_group_events": pred_res["bound_group_events"],
                    "unserved_group_events": pred_res["unserved_group_events"],
                    "weekly_agent_stays": pred_res["weekly_agent_stays"],
                },
            )
        elif cell.method == "Ours-Shuffled":
            if paired_group_artifact is None:
                parent_dir = _stage_run_dir(fold.stage, runs_root) / fold.cell_id("Ours-Group")
                p_art = parent_dir / "bound_group_artifact.json.gz"
                if not p_art.exists():
                    raise ContractError(f"Missing paired Ours-Group artifact for {cell.cell_id}")
                paired_group_artifact = _load_gz_json(p_art)
            pred_res = build_ours_shuffled(
                paired_group_artifact, bundle, scene, fold.seed, stage=fold.stage, fold_id=fold.fold_id
            )
            planned_events = paired_group_artifact["bound_group_events"]
            extra_meta["timing_control_audit"] = pred_res["timing_control_audit"]
        else:
            raise ContractError(f"Unknown method: {cell.method}")

        t_gen = perf_counter() - t0

        # Method-blind AP observation + common campus-wide v4-direct detection (cohort_window=1)
        t1 = perf_counter()
        sensor_seed = derive_seed(fold.seed, fold.stage, fold.fold_id, cell.method, "sensor")
        ap_sessions, sensor_assign_diag = schedule_to_ap_sessions(
            pred_res["weekly_agent_stays"], scene, bundle["ap_weights_by_place"], sensor_seed
        )
        det = observe_and_detect_week(
            ap_sessions, scene, week=fold.eval_week, cohort_window=cohort_win
        )
        t_obs = perf_counter() - t1

        # Extract region-R features (unclipped before window enumeration!)
        t2 = perf_counter()
        reg_feat = extract_region_features(
            det["days"],
            det["groups"],
            scene,
            fold.region,
            group_structural_support=set(bundle["group_model"]["structural_support"]),
        )
        t_feat = perf_counter() - t2

        # Internal synthetic recovery diagnostics (separate from real-distribution scores)
        recovery_diag = None
        if cell.method in ("Ours-Group", "Ours-Shuffled"):
            recovery_diag = compute_internal_recovery_diagnostics(
                planned_events, pred_res["bound_group_events"], det["groups"]
            )

        # Write sealed region features atomically, compute digest, then publish done.json LAST!
        compact = _compact_feature_for_storage(reg_feat, include_device_occupancy=False)
        _save_gz_json(feat_path, compact)
        pred_sha = digest_file(feat_path)

        done_payload = {
            "schema_version": SCHEMA_VERSION,
            "status": "completed",
            "cell": cell.to_dict(),
            "cache_key": expected_key,
            "prediction_sha256": pred_sha,
            "sealed_utc": datetime.now(timezone.utc).isoformat(),
            "demand_summary": {
                "n_weekly_devices": demand["n_weekly_devices"],
                "offered_device_days": demand["offered_device_days"],
                "daily_budgets": demand["daily_budgets"],
                "blind_spot_mask_only_devices_sum": demand["blind_spot_mask_only_devices_sum"],
            },
            "verification": pred_res["verification"],
            "sensor_assign_diag": sensor_assign_diag,
            "sensor_diagnostics": det["sensor_diagnostics"],
            "recovery_diagnostics": recovery_diag,
            "volume": reg_feat["volume"],
            "extra_meta": extra_meta,
            "timings": {
                "generate_bind_s": round(t_gen, 4),
                "observe_detect_s": round(t_obs, 4),
                "extract_features_s": round(t_feat, 4),
                "total_s": round(perf_counter() - t0, 4),
            },
            "peak_rss_mb": peak_rss_mb(),
        }
        save_json(done_path, done_payload)

        entry["timings"] = done_payload["timings"]
        entry["output_digests"] = {"prediction_sha256": pred_sha}
        entry["metrics"] = {
            "in_r_device_days": reg_feat["volume"]["active_in_r_device_days"],
            "in_r_windows": reg_feat["volume"]["primary_window_count"],
            "in_r_groups": reg_feat["volume"]["detected_group_count"],
            "overflow_person_bins": pred_res["verification"]["overflow_person_bins"],
        }
        return done_payload


def _real_feature_cache_path(
    cache_root: Path, arm: str, week: str, region: str, density: float,
    sampling_seed: int | None, cohort_win: int, group_support: set[str] | list[str], *, version: int = 2,
) -> Path:
    supp_sha = digest_json(sorted(group_support))[:12]
    prefix = "real_eval" if version == 1 else f"real_eval_v{version}"
    fkey = f"{prefix}_{arm}_{week}_{region}_{density_tag(density)}_s{sampling_seed}_cw{cohort_win}_{supp_sha}"
    return Path(cache_root) / "eval_features" / f"{fkey}.json.gz"


def _load_or_extract_real_week_features(
    arm: str,
    week: str,
    region: str,
    density: float,
    sampling_seed: int | None,
    group_support: set[str],
    scene: dict[str, Any],
    cfg: dict[str, Any],
    *,
    stage: str,
    e2_root: Path = E2_OUT,
    cache_root: Path = CACHE_DIR,
    fresh: bool = False,
) -> dict[str, Any]:
    """Score one real arm-week. A fresh check bypasses regional reads and writes."""
    cohort_win = int(cfg["extraction"]["scoring_cohort_window_weeks"])
    # v2 adds per-device occupancy required by the device-cluster bootstrap.
    # Rebuild from cached detector inputs and leave the v1 artifacts intact.
    cpath = _real_feature_cache_path(cache_root, arm, week, region, density, sampling_seed, cohort_win, group_support)
    if not fresh and cpath.exists():
        raw = _load_gz_json(cpath)
        if "per_device_occ" in raw:
            return _restore_feature_from_storage(raw)

    # Cache the campus-wide real week detection (independent of region!) so 4 regions share 1 real detection per arm-week!
    det_key = f"real_campus_det_{arm}_{week}_{density_tag(density)}_s{sampling_seed}_cw{cohort_win}"
    det_path = Path(cache_root) / "eval_features" / f"{det_key}.json.gz"
    if det_path.exists():
        det_data = _load_gz_json(det_path)
        days, groups = det_data["days"], det_data["groups"]
    else:
        reader, _ = make_eval_reader(arm, [week], cfg=cfg, e2_root=e2_root, stage=stage)
        raw = reader.load_week_sessions(arm, week, density=density, sampling_seed=sampling_seed)
        det = observe_and_detect_week(raw, scene, week=week, cohort_window=cohort_win)
        days, groups = det["days"], det["groups"]
        _save_gz_json(det_path, {"days": days, "groups": groups, "sensor_diagnostics": det["sensor_diagnostics"]})

    feat = extract_region_features(days, groups, scene, region, group_structural_support=group_support)
    if not fresh:
        _save_gz_json(cpath, _compact_feature_for_storage(feat))
    return feat


def evaluate_decision_rule(
    stage: str,
    contrasts_res: dict[str, Any],
    cell_rows: list[dict[str, Any]],
    eligibility_rows: list[dict[str, Any]],
    cfg: dict[str, Any],
    *,
    audits_passed: bool = True,
) -> dict[str, Any]:
    """Apply the written pre-M4/M5 decision rule strictly without editorializing."""
    rule = cfg["proposed_shape_rule"]
    planned_regions = list(cfg["stages"][stage]["regions"])
    eligible_set = {
        (r["region"], r["eval_week"], r["eval_arm"])
        for r in eligibility_rows
        if r["eligible"]
    }

    # Check completeness of primary (B4, Ours-Group) pairs across all eligible folds
    shape_folds = [f for f in contrasts_res["folds"]]
    all_pairs_complete = bool(shape_folds) and all(f["contrasts"]["shape"]["complete_pairs"] for f in shape_folds)

    # Check descriptive volume safeguard for Ours-Group: 5-seed mean ratio in [0.5, 2.0] per eligible fold
    vol_lo, vol_hi = rule["volume_ratio_inclusive"]
    vol_by_fold: dict[tuple[str, str, str, str], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in cell_rows:
        if row["method"] == "Ours-Group" and row["status"] == "completed" and row["eligible"]:
            fk = (row["region"], row["eval_week"], row["train_arm"], row["eval_arm"])
            for vm in rule["volume_metrics"]:
                val = row.get(f"vol_ratio_{vm}")
                if val is not None:
                    vol_by_fold[fk][vm].append(float(val))

    volume_checks = []
    volume_all_pass = True
    for fk, metrics_map in sorted(vol_by_fold.items()):
        rec = {"region": fk[0], "eval_week": fk[1], "train_arm": fk[2], "eval_arm": fk[3], "passed": True}
        for vm in rule["volume_metrics"]:
            vals = metrics_map.get(vm) or []
            mean_r = sum(vals) / len(vals) if vals else None
            ok = mean_r is not None and (vol_lo <= mean_r <= vol_hi)
            rec[f"mean_ratio_{vm}"] = round(mean_r, 4) if mean_r is not None else None
            rec[f"ok_{vm}"] = ok
            if not ok:
                rec["passed"] = False
                volume_all_pass = False
        volume_checks.append(rec)

    pooled_shape = contrasts_res["pooled"].get("shape") or {}
    ci = pooled_shape.get("ci_95")
    mean_d = pooled_shape.get("pooled_mean_delta")
    bldgs_rep = int(pooled_shape.get("buildings_represented", 0))
    bldgs_pos = int(pooled_shape.get("buildings_positive", 0))

    reasons: list[str] = []
    if stage != "m5":
        verdict = "development_or_smoke_only"
        reasons.append(f"stage={stage} is not the locked M5 primary evaluation")
    else:
        if not audits_passed:
            reasons.append("audits_failed")
        if rule["require_all_four_buildings"] and bldgs_rep < len(planned_regions):
            reasons.append(f"only_{bldgs_rep}_of_{len(planned_regions)}_buildings_eligible")
        if rule["require_all_eligible_pairs"] and not all_pairs_complete:
            reasons.append("incomplete_primary_seed_pairs")
        if not volume_all_pass:
            reasons.append("volume_safeguard_exceeded")

        if mean_d is None or ci is None:
            verdict = "undefined_comparison"
            reasons.append("undefined_pooled_primary_contrast")
        elif (
            audits_passed
            and all_pairs_complete
            and volume_all_pass
            and bldgs_rep >= len(planned_regions)
            and bldgs_pos >= int(rule["minimum_buildings_positive"])
            and ci[0] > float(rule["lower_interval_strictly_above"])
        ):
            verdict = "evidence_of_better_shape"
        elif mean_d <= 0.0 and all_pairs_complete and audits_passed:
            verdict = "no_observed_average_advantage"
        else:
            verdict = "mixed_or_inconclusive"
            if ci[0] <= 0.0:
                reasons.append("ci_lower_bound_not_above_zero")
            if bldgs_pos < int(rule["minimum_buildings_positive"]):
                reasons.append(f"positive_buildings_{bldgs_pos}_lt_{rule['minimum_buildings_positive']}")

    return {
        "stage": stage,
        "verdict": verdict,
        "reasons": reasons,
        "pooled_shape_delta": mean_d,
        "pooled_shape_ci_95": ci,
        "buildings_represented": bldgs_rep,
        "buildings_positive": bldgs_pos,
        "all_eligible_pairs_complete": all_pairs_complete,
        "volume_safeguard_passed": volume_all_pass,
        "volume_safeguard_by_fold": volume_checks,
        "audits_passed": audits_passed,
    }


def _predict_fold_task(args_tuple: tuple) -> list[dict[str, Any]]:
    """Worker-safe helper predicting all 6 methods for ONE (region, eval_week, direction, seed) fold."""
    fold_cells, bundle_path_str, cfg, runs_root_str, lock_sha, code_sha, cfg_sha, resume, reg_path_str = args_tuple
    bundle = _load_gz_json(Path(bundle_path_str))
    markov_model = fit_markov_baselines(bundle)
    b4_model = fit_b4_timetable(bundle)
    runs_root = Path(runs_root_str)
    reg_path = Path(reg_path_str) if reg_path_str else None

    # Order methods: B1, B2, B4, Ours-Individual (releasing all_day_templates before binding if nonparticipating pool is intact), Ours-Group, Ours-Shuffled!
    np_tmpls = bundle.get("nonparticipating_day_templates") or {}
    can_release_all = bool(np_tmpls.get("weekday") and np_tmpls.get("weekend"))
    ordered = sorted(fold_cells, key=lambda c: METHODS.index(c.method))
    dones = []
    for cell in ordered:
        d = predict_single_cell(
            cell,
            bundle,
            cfg,
            markov_model=markov_model,
            b4_model=b4_model,
            runs_root=runs_root,
            lock_sha256=lock_sha,
            code_sha=code_sha,
            config_sha=cfg_sha,
            resume=resume,
            registry_path=reg_path,
            release_all_day_templates=(can_release_all and cell.method == "Ours-Individual"),
        )
        dones.append(d)
        if cell.method == "Ours-Individual" and can_release_all:
            bundle.pop("all_day_templates", None)
        gc.collect()
    return dones


def run_stage(
    stage: str,
    *,
    cfg: dict[str, Any] | None = None,
    lock_name: str | None = None,
    resume: bool = True,
    dry_run: bool = False,
    workers: int = 1,
    e2_root: Path = E2_OUT,
    cache_root: Path = CACHE_DIR,
    runs_root: Path = RUNS_DIR,
    results_dir: Path = RESULTS_DIR,
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Execute a complete E1 stage (smoke, m4, or locked m5) with strict predict -> seal -> score separation."""
    lock_sha: str | None = None
    if stage == "m5":
        if not lock_name:
            raise ContractError("M5 execution requires --lock <lock_name> (e.g. prereg-e1-v1)")
        cfg = verify_lock(lock_name, check_code=True)
        lock_sha = cfg["lock_sha256"]
    else:
        cfg = cfg if cfg is not None else load_config()
        if not (EXP / "decisions.md").exists():
            raise ContractError(
                "Written decision rule experiments/e1/decisions.md must exist before scoring smoke or m4. "
                "Run `python -B -m experiments.e1 prepare --stage m4` first."
            )

    cells = enumerate_stage_cells(cfg, stage)
    stage_cfg = cfg["stages"][stage]
    density = float(stage_cfg["density"])
    c_sha = code_hash(scientific_code_files())
    cfg_sha = digest_json(cfg)

    if dry_run:
        # Dry run enumerates planned rows and verifies lock/preflight WITHOUT opening outcomes or scoring!
        preflight = check_sources(stage=stage, cfg=cfg, e2_root=e2_root, verify_all_digests=False)
        return {
            "stage": stage,
            "dry_run": True,
            "lock_name": lock_name,
            "lock_sha256": lock_sha,
            "planned_cells": len(cells),
            "unique_cell_ids": len({c.cell_id for c in cells}),
            "regions": list(stage_cfg["regions"]),
            "density": density,
            "seeds": list(stage_cfg["seeds"]),
            "preflight_verified": preflight["reported_overlap"] == 0,
            "first_5_cells": [c.cell_id for c in cells[:5]],
            "last_5_cells": [c.cell_id for c in cells[-5:]],
        }

    # --- STEP 1: FIT (masked training weeks ONLY, cached & reused across eval weeks and seeds) ---
    bundle_paths: dict[tuple[str, str, int | None], Path] = {}
    bundle_meta: dict[tuple[str, str, int | None], dict[str, Any]] = {}
    unique_fits = sorted({(c.fold.region, c.fold.train_arm, c.fold.seed if density < 1.0 else None) for c in cells})
    for region, train_arm, s_seed in unique_fits:
        log(f"[{stage}] Ensuring masked training bundle {region} arm={train_arm} d={density} s={s_seed}")
        bundle, bdir = fit_fold_bundle(
            region=region,
            train_arm=train_arm,
            density=density,
            sampling_seed=s_seed,
            cfg=cfg,
            e2_root=e2_root,
            cache_root=cache_root,
            registry_path=registry_path,
        )
        bundle_paths[(region, train_arm, s_seed)] = bdir / "bundle.json.gz"
        bundle_meta[(region, train_arm, s_seed)] = {
            "bundle_key": bundle["bundle_key"],
            "scene": bundle["scene"],
            "individual_support": bundle["individual_support"],
            "group_support": bundle["group_model"]["structural_support"],
            "individual_support_sha256": bundle["individual_support_sha256"],
            "group_support_sha256": bundle["group_model"]["structural_support_sha256"],
        }
        del bundle
        gc.collect()

    # --- STEP 2: PREDICT & SEAL (zero access to evaluation arm or W4/W5/W6 real histories!) ---
    # Group cells by fold_id so Ours-Group and paired Ours-Shuffled stay tightly sequenced
    cells_by_fold: dict[str, list[CellSpec]] = defaultdict(list)
    for cell in cells:
        cells_by_fold[cell.fold.fold_id].append(cell)

    fold_tasks = []
    for fid in sorted(cells_by_fold):
        fcells = cells_by_fold[fid]
        f0 = fcells[0].fold
        bpath = bundle_paths[(f0.region, f0.train_arm, f0.seed if density < 1.0 else None)]
        fold_tasks.append(
            (
                fcells,
                str(bpath),
                cfg,
                str(runs_root),
                lock_sha,
                c_sha,
                cfg_sha,
                resume,
                str(registry_path) if registry_path else None,
            )
        )

    done_by_cell: dict[str, dict[str, Any]] = {}
    t_pred_start = perf_counter()
    if workers <= 1:
        for idx, task_args in enumerate(fold_tasks, 1):
            fid = task_args[0][0].fold.fold_id
            t_f = perf_counter()
            dones = _predict_fold_task(task_args)
            for d in dones:
                done_by_cell[d["cell"]["cell_id"]] = d
            log(f"[{stage}] Sealed fold {idx}/{len(fold_tasks)} ({fid}) in {perf_counter() - t_f:.1f}s")
    else:
        log(f"[{stage}] Predicting {len(fold_tasks)} folds ({len(cells)} cells) with workers={workers}")
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(_predict_fold_task, t): t[0][0].fold.fold_id for t in fold_tasks}
            done_n = 0
            for fut in as_completed(futs):
                fid = futs[fut]
                dones = fut.result()
                for d in dones:
                    done_by_cell[d["cell"]["cell_id"]] = d
                done_n += 1
                log(f"[{stage}] Sealed fold {done_n}/{len(fold_tasks)} ({fid})")
    t_pred_total = perf_counter() - t_pred_start
    log(f"[{stage}] All {len(done_by_cell)} predictions sealed in {t_pred_total:.1f}s. Opening score-only stage.")

    # --- STEP 3: SCORE-ONLY STAGE (eligibility -> references -> metrics -> paired contrasts & bootstrap) ---
    t_score_start = perf_counter()
    static_scene = build_static_scene(places_csv=Path(e2_root) / "places.csv", cfg=cfg, validate_snapshot=True)
    sc_cfg = cfg["scoring"]
    unc_cfg = cfg["uncertainty"]
    elig_cfg = cfg["eligibility"]
    min_elig = int(elig_cfg["minimum_observed_device_days_per_region_arm_week"])
    skip_elig = bool(elig_cfg["skip_for_smoke"]) and stage == "smoke"

    # Compute eligibility counts FIRST on real evaluation arm weeks (symmetric cohort_window=1)
    real_eval_cache: dict[tuple[str, str, str, int | None, str], dict[str, Any]] = {}
    eligibility_rows: list[dict[str, Any]] = []
    seen_elig: set[tuple[str, str, str, int | None]] = set()

    for cell in cells:
        f = cell.fold
        s_seed = f.seed if density < 1.0 else None
        bmeta = bundle_meta[(f.region, f.train_arm, s_seed)]
        rk = (f.eval_arm, f.eval_week, f.region, s_seed, bmeta["group_support_sha256"])
        if rk not in real_eval_cache:
            rf = _load_or_extract_real_week_features(
                f.eval_arm,
                f.eval_week,
                f.region,
                density,
                s_seed,
                set(bmeta["group_support"]),
                static_scene,
                cfg,
                stage=stage,
                e2_root=e2_root,
                cache_root=cache_root,
            )
            real_eval_cache[rk] = rf
            ek = (f.region, f.eval_week, f.eval_arm, s_seed)
            if ek not in seen_elig:
                seen_elig.add(ek)
                n_obs = int(rf["volume"]["active_in_r_device_days"])
                elig = True if skip_elig else (n_obs >= min_elig)
                eligibility_rows.append(
                    {
                        "stage": stage,
                        "region": f.region,
                        "eval_week": f.eval_week,
                        "eval_arm": f.eval_arm,
                        "density": density,
                        "sampling_seed": s_seed,
                        "observed_active_in_r_device_days": n_obs,
                        "floor": min_elig,
                        "gate_skipped": skip_elig,
                        "eligible": elig,
                    }
                )

    elig_lookup = {
        (r["region"], r["eval_week"], r["eval_arm"], r["sampling_seed"]): r["eligible"]
        for r in eligibility_rows
    }

    # Compute score-only 6-pair real-week reference noise floors per (region, train_arm, density, s_seed)
    train_weeks = list(cfg["calendar"]["train_weeks"])
    references_by_fit: dict[tuple[str, str, int | None], dict[str, Any]] = {}
    for region, train_arm, s_seed in unique_fits:
        bmeta = bundle_meta[(region, train_arm, s_seed)]
        gset = set(bmeta["group_support"])
        real_train_feats = {}
        for arm in ("A", "B"):
            for w in train_weeks:
                real_train_feats[(arm, w)] = _load_or_extract_real_week_features(
                    arm, w, region, density, s_seed, gset, static_scene, cfg,
                    stage="audit", e2_root=e2_root, cache_root=cache_root,
                )
        references_by_fit[(region, train_arm, s_seed)] = compute_real_week_references(
            real_train_feats,
            train_weeks,
            individual_support=bmeta["individual_support"],
            group_support=bmeta["group_support"],
            individual_smoothing=float(sc_cfg["individual_smoothing"]),
            group_smoothing=float(sc_cfg["group_smoothing"]),
            dwell_horizon_min=float(sc_cfg["dwell_horizon_min"]),
            group_lifetime_horizon_min=float(sc_cfg["group_lifetime_horizon_min"]),
            timing_min_complete=int(sc_cfg["min_complete_vectors_per_key_per_method"]),
            timing_directions=int(sc_cfg["timing_directions"]),
            timing_seed=int(sc_cfg["timing_direction_seed"]),
        )

    # Score every sealed cell against its real evaluation view and assemble rows + bootstrap inputs
    cell_rows: list[dict[str, Any]] = []
    metric_rows: list[dict[str, Any]] = []
    fold_bootstrap_groups: dict[tuple[str, str, str, str], dict[str, Any]] = {}

    for cell in cells:
        f = cell.fold
        s_seed = f.seed if density < 1.0 else None
        bmeta = bundle_meta[(f.region, f.train_arm, s_seed)]
        done = done_by_cell[cell.cell_id]
        elig = elig_lookup[(f.region, f.eval_week, f.eval_arm, s_seed)]
        rf = real_eval_cache[(f.eval_arm, f.eval_week, f.region, s_seed, bmeta["group_support_sha256"])]
        ref_summary = references_by_fit[(f.region, f.train_arm, s_seed)]["summary"]

        feat_path = _stage_run_dir(stage, runs_root) / cell.cell_id / "region_features.json.gz"
        sim_feat = _restore_feature_from_storage(_load_gz_json(feat_path))

        scored = score_region_pair(
            sim_feat,
            rf,
            individual_support=bmeta["individual_support"],
            group_support=bmeta["group_support"],
            individual_smoothing=float(sc_cfg["individual_smoothing"]),
            group_smoothing=float(sc_cfg["group_smoothing"]),
            dwell_horizon_min=float(sc_cfg["dwell_horizon_min"]),
            group_lifetime_horizon_min=float(sc_cfg["group_lifetime_horizon_min"]),
            timing_min_complete=int(sc_cfg["min_complete_vectors_per_key_per_method"]),
            timing_directions=int(sc_cfg["timing_directions"]),
            timing_seed=int(sc_cfg["timing_direction_seed"]),
        )

        # Save cell score artifact in private run directory
        save_json(_stage_run_dir(stage, runs_root) / cell.cell_id / "scores.json", scored)

        p_jsd = scored["primary_shape_jsd"]["value"]
        p_ref = ref_summary["primary_shape_jsd"]["d_real"]
        p_rat, p_rat_rsn = distance_ratio(p_jsd, p_ref)

        g_jsd = scored["group_shape_jsd"]["value"]
        g_ref = ref_summary["group_shape_jsd"]["d_real"]
        g_rat, _ = distance_ratio(g_jsd, g_ref)

        cell_rows.append(
            {
                "stage": stage,
                "cell_id": cell.cell_id,
                "fold_id": f.fold_id,
                "region": f.region,
                "eval_week": f.eval_week,
                "train_arm": f.train_arm,
                "eval_arm": f.eval_arm,
                "density": density,
                "seed": f.seed,
                "method": cell.method,
                "status": done["status"],
                "eligible": elig,
                "exclusion_reason": "" if elig else f"below_floor_{min_elig}",
                "prediction_sha256": done["prediction_sha256"],
                "primary_shape_jsd": p_jsd,
                "primary_shape_null_reason": scored["primary_shape_jsd"]["null_reason"] or "",
                "primary_shape_d_real": p_ref,
                "primary_shape_ratio": p_rat,
                "group_shape_jsd": g_jsd,
                "group_shape_null_reason": scored["group_shape_jsd"]["null_reason"] or "",
                "group_shape_d_real": g_ref,
                "group_shape_ratio": g_rat,
                "dwell_w1_min": scored["dwell_w1_overall"]["value"],
                "occupancy_w1_min": scored["occupancy_overall"]["w1_min"],
                "occupancy_nrmse": scored["occupancy_overall"]["nrmse"],
                "timing_sliced_w1_min": scored["timing_sliced_w1"]["value"],
                "od_type_distance": scored["od_type_distance"]["value"],
                "vol_sim_active_in_r_device_days": scored["volume"]["active_in_r_device_days"]["sim"],
                "vol_real_active_in_r_device_days": scored["volume"]["active_in_r_device_days"]["real"],
                "vol_ratio_device_minutes": scored["volume"]["in_r_device_minutes"]["ratio"],
                "vol_ratio_primary_window_count": scored["volume"]["primary_window_count"]["ratio"],
                "vol_sim_detected_groups": scored["volume"]["detected_group_count"]["sim"],
                "vol_real_detected_groups": scored["volume"]["detected_group_count"]["real"],
                "sim_primary_oov_share": scored["primary_shape_jsd"]["left_oov_share"],
                "real_primary_oov_share": scored["primary_shape_jsd"]["right_oov_share"],
                "sim_group_oov_share": scored["group_shape_jsd"]["left_oov_share"],
                "real_group_oov_share": scored["group_shape_jsd"]["right_oov_share"],
                "overflow_person_bins": done["verification"]["overflow_person_bins"],
                "elapsed_s": done["timings"]["total_s"],
            }
        )

        # Long-format metrics table entries
        long_items = [
            ("all", "primary_shape_jsd", "bits", p_jsd, scored["primary_shape_jsd"]["null_reason"], scored["primary_shape_jsd"]["right_mass"], scored["primary_shape_jsd"]["left_mass"], scored["primary_shape_jsd"]["left_oov_share"], p_ref, p_rat),
            ("all_in_r", "primary_shape_jsd_all_in_r", "bits", scored["primary_shape_jsd_all_in_r"]["value"], scored["primary_shape_jsd_all_in_r"]["null_reason"], scored["primary_shape_jsd_all_in_r"]["right_mass"], scored["primary_shape_jsd_all_in_r"]["left_mass"], scored["primary_shape_jsd_all_in_r"]["left_oov_share"], ref_summary["primary_shape_jsd_all_in_r"]["d_real"], distance_ratio(scored["primary_shape_jsd_all_in_r"]["value"], ref_summary["primary_shape_jsd_all_in_r"]["d_real"])[0]),
            ("crossing", "primary_shape_jsd_crossing", "bits", scored["primary_shape_jsd_crossing"]["value"], scored["primary_shape_jsd_crossing"]["null_reason"], scored["primary_shape_jsd_crossing"]["right_mass"], scored["primary_shape_jsd_crossing"]["left_mass"], scored["primary_shape_jsd_crossing"]["left_oov_share"], ref_summary["primary_shape_jsd_crossing"]["d_real"], distance_ratio(scored["primary_shape_jsd_crossing"]["value"], ref_summary["primary_shape_jsd_crossing"]["d_real"])[0]),
            ("all", "group_shape_jsd", "bits", g_jsd, scored["group_shape_jsd"]["null_reason"], scored["group_shape_jsd"]["right_mass"], scored["group_shape_jsd"]["left_mass"], scored["group_shape_jsd"]["left_oov_share"], g_ref, g_rat),
            ("all", "group_size_w1", "devices", scored["group_size_w1"]["value"], scored["group_size_w1"]["null_reason"], scored["volume"]["detected_group_count"]["real"], scored["volume"]["detected_group_count"]["sim"], None, ref_summary["group_size_w1"]["d_real"], distance_ratio(scored["group_size_w1"]["value"], ref_summary["group_size_w1"]["d_real"])[0]),
            ("all", "group_lifetime_w1", "minutes", scored["group_lifetime_w1"]["value"], scored["group_lifetime_w1"]["null_reason"], scored["volume"]["detected_group_count"]["real"], scored["volume"]["detected_group_count"]["sim"], None, ref_summary["group_lifetime_w1"]["d_real"], distance_ratio(scored["group_lifetime_w1"]["value"], ref_summary["group_lifetime_w1"]["d_real"])[0]),
            ("all", "dwell_w1_overall", "minutes", scored["dwell_w1_overall"]["value"], scored["dwell_w1_overall"]["null_reason"], scored["volume"]["active_in_r_device_days"]["real"], scored["volume"]["active_in_r_device_days"]["sim"], None, ref_summary["dwell_w1_overall"]["d_real"], distance_ratio(scored["dwell_w1_overall"]["value"], ref_summary["dwell_w1_overall"]["d_real"])[0]),
            ("all", "occupancy_w1_overall", "minutes", scored["occupancy_overall"]["w1_min"], scored["occupancy_overall"]["null_reason"], scored["occupancy_overall"]["real_device_minutes"], scored["occupancy_overall"]["sim_device_minutes"], None, ref_summary["occupancy_w1_overall"]["d_real"], distance_ratio(scored["occupancy_overall"]["w1_min"], ref_summary["occupancy_w1_overall"]["d_real"])[0]),
            ("weekday", "occupancy_w1_weekday", "minutes", scored["occupancy_weekday"]["w1_min"], scored["occupancy_weekday"]["null_reason"], scored["occupancy_weekday"]["real_device_minutes"], scored["occupancy_weekday"]["sim_device_minutes"], None, ref_summary["occupancy_w1_weekday"]["d_real"], distance_ratio(scored["occupancy_weekday"]["w1_min"], ref_summary["occupancy_w1_weekday"]["d_real"])[0]),
            ("weekend", "occupancy_w1_weekend", "minutes", scored["occupancy_weekend"]["w1_min"], scored["occupancy_weekend"]["null_reason"], scored["occupancy_weekend"]["real_device_minutes"], scored["occupancy_weekend"]["sim_device_minutes"], None, ref_summary["occupancy_w1_weekend"]["d_real"], distance_ratio(scored["occupancy_weekend"]["w1_min"], ref_summary["occupancy_w1_weekend"]["d_real"])[0]),
            ("all", "timing_sliced_w1", "minutes", scored["timing_sliced_w1"]["value"], scored["timing_sliced_w1"]["null_reason"], scored["timing_sliced_w1"]["matched_real_vectors"], scored["timing_sliced_w1"]["matched_sim_vectors"], scored["timing_sliced_w1"]["excluded_real_mass"], ref_summary["timing_sliced_w1"]["d_real"], distance_ratio(scored["timing_sliced_w1"]["value"], ref_summary["timing_sliced_w1"]["d_real"])[0]),
            ("all", "od_type_distance", "1_minus_cpc", scored["od_type_distance"]["value"], scored["od_type_distance"]["null_reason"], sum(rf["transitions_kind"].values()), sum(sim_feat["transitions_kind"].values()), None, ref_summary["od_type_distance"]["d_real"], distance_ratio(scored["od_type_distance"]["value"], ref_summary["od_type_distance"]["d_real"])[0]),
        ]
        for slc, mname, unit, val, nrsn, r_sup, s_sup, oov, d_ref, rat in long_items:
            metric_rows.append(
                {
                    "stage": stage,
                    "cell_id": cell.cell_id,
                    "region": f.region,
                    "eval_week": f.eval_week,
                    "train_arm": f.train_arm,
                    "eval_arm": f.eval_arm,
                    "seed": f.seed,
                    "method": cell.method,
                    "eligible": elig,
                    "slice": slc,
                    "metric": mname,
                    "unit": unit,
                    "value": val,
                    "null_reason": nrsn or "",
                    "real_support": r_sup,
                    "sim_support": s_sup,
                    "oov_or_excluded_share": oov,
                    "reference_d_real": d_ref,
                    "ratio_to_d_real": rat,
                    "prediction_sha256": done["prediction_sha256"],
                }
            )

        if elig:
            bkey_fold = (f.region, f.eval_week, f.train_arm, f.eval_arm)
            if bkey_fold not in fold_bootstrap_groups:
                fold_bootstrap_groups[bkey_fold] = {
                    "region": f.region,
                    "eval_week": f.eval_week,
                    "train_arm": f.train_arm,
                    "eval_arm": f.eval_arm,
                    "individual_support": bmeta["individual_support"],
                    "group_support": bmeta["group_support"],
                    "real_feat": rf,
                    "seeds": defaultdict(dict),
                }
            fold_bootstrap_groups[bkey_fold]["seeds"][f.seed][cell.method] = sim_feat

    # Compute paired contrasts + whole-cluster bootstrap across eligible folds
    boot_records = [fold_bootstrap_groups[k] for k in sorted(fold_bootstrap_groups)]
    n_draws = 200 if stage == "smoke" else int(unc_cfg["draws"])
    contrasts_res = compute_paired_contrasts_with_bootstrap(
        boot_records,
        draws=n_draws,
        seed=int(unc_cfg["seed"]),
        confidence=float(unc_cfg["confidence"]),
        individual_smoothing=float(sc_cfg["individual_smoothing"]),
        group_smoothing=float(sc_cfg["group_smoothing"]),
        timing_min_complete=int(sc_cfg["min_complete_vectors_per_key_per_method"]),
        timing_directions=int(sc_cfg["timing_directions"]),
        timing_seed=int(sc_cfg["timing_direction_seed"]),
    )
    decision = evaluate_decision_rule(stage, contrasts_res, cell_rows, eligibility_rows, cfg, audits_passed=True)

    # Write stage outputs (keeping smoke, M4, and M5 strictly separate!)
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    prefix = "" if stage == "m5" else f"{stage}-"

    _write_csv(results_dir / f"{prefix}cells.csv", cell_rows)
    _write_csv(results_dir / f"{prefix}metrics.csv", metric_rows)
    contrast_csv_rows = _flatten_contrasts_to_csv(stage, contrasts_res)
    _write_csv(results_dir / f"{prefix}contrasts.csv", contrast_csv_rows)

    summary_payload = {
        "schema_version": SCHEMA_VERSION,
        "stage": stage,
        "lock_name": lock_name,
        "lock_sha256": lock_sha,
        "code_sha256": c_sha,
        "config_sha256": cfg_sha,
        "completed_utc": datetime.now(timezone.utc).isoformat(),
        "planned_cells": len(cells),
        "completed_cells": sum(1 for r in cell_rows if r["status"] == "completed"),
        "eligibility": eligibility_rows,
        "references": {
            f"{reg}__{arm}": {
                "n_control_pairs": ref["n_control_pairs"],
                "summary": ref["summary"],
            }
            for (reg, arm, _), ref in sorted(references_by_fit.items())
        },
        "contrasts": contrasts_res,
        "decision": decision,
        "timings": {
            "predict_total_s": round(t_pred_total, 3),
            "score_total_s": round(perf_counter() - t_score_start, 3),
            "mean_cell_s": round(sum(r["elapsed_s"] for r in cell_rows) / max(1, len(cell_rows)), 3),
        },
        "peak_rss_mb": peak_rss_mb(),
    }
    save_json(results_dir / f"{prefix}summary.json", summary_payload)
    log(
        f"[{stage}] Complete: {len(cell_rows)} cells, decision={decision['verdict']}, "
        f"pooled_shape_delta={decision['pooled_shape_delta']}, CI={decision['pooled_shape_ci_95']}"
    )
    return summary_payload


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    tmp = path.with_suffix(".csv.tmp")
    try:
        with tmp.open("w", encoding="utf-8", newline="") as handle:
            w = csv.DictWriter(handle, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _flatten_contrasts_to_csv(stage: str, contrasts_res: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for f in contrasts_res.get("folds") or ():
        for cname, c in f["contrasts"].items():
            ci = c.get("ci_95") or [None, None]
            rows.append(
                {
                    "stage": stage,
                    "level": "fold",
                    "contrast": cname,
                    "region": f["region"],
                    "eval_week": f["eval_week"],
                    "train_arm": f["train_arm"],
                    "eval_arm": f["eval_arm"],
                    "valid_pairs": c["valid_seed_pairs"],
                    "planned_pairs": c["planned_seed_pairs"],
                    "point_delta": c["point_delta"],
                    "median_delta": None,
                    "seed_std": c["seed_std"],
                    "ci_low": ci[0],
                    "ci_high": ci[1],
                    "positive_units": None,
                    "total_units": None,
                    "lobo_json": "",
                }
            )
    for bldg, cmap in sorted((contrasts_res.get("buildings") or {}).items()):
        for cname, c in cmap.items():
            ci = c.get("ci_95") or [None, None]
            rows.append(
                {
                    "stage": stage,
                    "level": "building",
                    "contrast": cname,
                    "region": bldg,
                    "eval_week": "ALL",
                    "train_arm": "BOTH",
                    "eval_arm": "BOTH",
                    "valid_pairs": c["total_defined_folds"],
                    "planned_pairs": c["total_folds"],
                    "point_delta": c["mean_delta"],
                    "median_delta": c["median_fold_delta"],
                    "seed_std": None,
                    "ci_low": ci[0],
                    "ci_high": ci[1],
                    "positive_units": c["positive_folds"],
                    "total_units": c["total_folds"],
                    "lobo_json": "",
                }
            )
    for cname, c in sorted((contrasts_res.get("pooled") or {}).items()):
        ci = c.get("ci_95") or [None, None]
        rows.append(
            {
                "stage": stage,
                "level": "pooled",
                "contrast": cname,
                "region": "ALL",
                "eval_week": "ALL",
                "train_arm": "BOTH",
                "eval_arm": "BOTH",
                "valid_pairs": c.get("folds_defined"),
                "planned_pairs": c.get("folds_total"),
                "point_delta": c.get("pooled_mean_delta"),
                "median_delta": c.get("pooled_median_building_delta"),
                "seed_std": None,
                "ci_low": ci[0],
                "ci_high": ci[1],
                "positive_units": c.get("buildings_positive"),
                "total_units": c.get("buildings_represented"),
                "lobo_json": json.dumps(c.get("leave_one_building_out") or {}, sort_keys=True),
            }
        )
    return rows


def cli_prepare(args: Any) -> int:
    cfg = load_config(args.config)
    dec_path = write_initial_decisions(cfg, force=False)
    preflight = check_sources(stage=args.stage, cfg=cfg, verify_all_digests=True)
    smoke_cells = enumerate_stage_cells(cfg, "smoke")
    m4_cells = enumerate_stage_cells(cfg, "m4")
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "prepared_utc": datetime.now(timezone.utc).isoformat(),
        "stage": args.stage,
        "decisions_md": str(dec_path.name),
        "decisions_sha256": digest_file(dec_path),
        "config_sha256": digest_json(cfg),
        "preflight_verified_staged": preflight["verified_staged_files"],
        "smoke_planned_cells": len(smoke_cells),
        "m4_planned_cells": len(m4_cells),
    }
    save_json(RESULTS_DIR / "pilot-manifest.json", manifest)
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


def cli_run(args: Any) -> int:
    cfg = load_config(args.config) if args.config else None
    res = run_stage(
        args.stage,
        cfg=cfg,
        lock_name=args.lock,
        resume=bool(args.resume),
        dry_run=bool(args.dry_run),
        workers=int(args.workers),
    )
    print(json.dumps(res if args.dry_run else {"stage": res["stage"], "completed_cells": res["completed_cells"], "decision": res["decision"], "timings": res["timings"]}, indent=2, sort_keys=True))
    return 0
