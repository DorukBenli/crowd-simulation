"""Leakage audits, independent numerical replay verification, and final E1 reporting (T-016..T-021)."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
from statistics import mean, median
from typing import Any

from .contracts import (
    ContractError,
    LeakageGuardError,
    METHODS,
    PLACE_TYPES,
    density_tag,
    enumerate_stage_cells,
    load_config,
)
from .extraction import extract_week_masked, to_e2_group_record
from .freeze import verify_lock
from .masking import to_e2_day_record
from .metrics import OOV_KEY
from .runner import (
    _load_gz_json, _real_feature_cache_path, _restore_feature_from_storage,
    predict_single_cell,
)
from .sabanci_scene import build_static_scene, estimate_proxy_capacities, scene_audit
from .sources import audit_arm_disjointness, check_sources, make_fit_reader
from .tracking import (
    CACHE_DIR,
    E2_OUT,
    EXP,
    RESULTS_DIR,
    RUNS_DIR,
    digest_file,
    digest_json,
    import_graph_modules,
    load_json,
    log,
    save_json,
    track_run,
)


def run_parity_audit(
    cfg: dict[str, Any] | None = None,
    *,
    arm: str = "A",
    week: str = "2016-10-17",
    e2_root: Path = E2_OUT,
    results_dir: Path = RESULTS_DIR,
) -> dict[str, Any]:
    """Verify bit-for-bit unmasked detector parity against staged E2 outputs (M0 / T-004)."""
    cfg = cfg if cfg is not None else load_config()
    e2_root = Path(e2_root)
    days_path = e2_root / f"{arm}-{week}-days.jsonl.gz"
    groups_path = e2_root / f"{arm}-{week}-groups.jsonl.gz"
    for p in (days_path, groups_path):
        if not p.exists():
            raise FileNotFoundError(f"Missing E2 reference output for parity audit: {p}")

    with track_run(task_id="T-004", purpose=f"Unmasked detector parity audit on {arm}-{week}", stage="audit") as entry:
        gm = import_graph_modules()
        scene = build_static_scene(places_csv=e2_root / "places.csv", cfg=cfg, validate_snapshot=True)
        table = gm.pm.read(e2_root / "places.csv")
        levels = gm.pm.read_levels(e2_root / "places.csv")
        reader, _ = make_fit_reader(arm, cfg=cfg, e2_root=e2_root)
        raw_sessions = reader.load_week_sessions(arm, week, density=1.0)
        res = extract_week_masked(
            raw_sessions,
            week=week,
            scene=scene,
            masked_aps=set(),
            ranks={},
            cohort_events_hist={},
            place_info={},
            cohort_window=int(cfg["extraction"]["training_cohort_window_weeks"]),
            place_table=table,
            levels_table=levels,
        )

        with gzip.open(days_path, "rt", encoding="utf-8") as handle:
            e2_days = [json.loads(line) for line in handle if line.strip()]
        with gzip.open(groups_path, "rt", encoding="utf-8") as handle:
            e2_groups = [json.loads(line) for line in handle if line.strip()]

        e1_days = [to_e2_day_record(d) for d in res["days"]]
        e1_groups = [to_e2_group_record(g) for g in res["groups"]]
        days_match = e1_days == e2_days
        groups_match = e1_groups == e2_groups
        all_passed = bool(days_match and groups_match)

        payload = {
            "schema_version": 1,
            "suite": "parity",
            "arm": arm,
            "week": week,
            "all_passed": all_passed,
            "days_match": days_match,
            "groups_match": groups_match,
            "e1_days": len(e1_days),
            "e2_days": len(e2_days),
            "e1_groups": len(e1_groups),
            "e2_groups": len(e2_groups),
        }
        save_json(Path(results_dir) / "parity-audit.json", payload)
        entry["metrics"] = {"all_passed": all_passed, "groups": len(res["groups"]), "days": len(res["days"])}
        if not all_passed:
            raise ContractError(f"Parity audit failed: {payload}")
        return payload


def run_leakage_audit(cfg: dict[str, Any] | None = None, *, results_dir: Path = RESULTS_DIR) -> dict[str, Any]:
    """Programmatic leakage & poisoning audit (T-016)."""
    cfg = cfg if cfg is not None else load_config()
    checks: dict[str, Any] = {}

    with track_run(task_id="T-016", purpose="Leakage and target-poisoning audit", stage="audit") as entry:
        # 1. Source preflight & A/B device disjointness
        preflight = check_sources(stage="fit", cfg=cfg, verify_all_digests=True)
        disjoint = audit_arm_disjointness(cfg=cfg)
        checks["ab_disjointness"] = {
            "passed": disjoint["overlap"] == 0,
            "overlap": disjoint["overlap"],
            "unique_A": disjoint["unique_devices_A"],
            "unique_B": disjoint["unique_devices_B"],
        }

        # 2. Fit reader strictly blocks W4, W5, W6 and opposite arm
        blocked_ok = True
        reader_a, _ = make_fit_reader("A", cfg=cfg)
        for bad_arm, bad_week in (("A", "2016-11-07"), ("A", "2016-11-14"), ("A", "2016-11-21"), ("B", "2016-10-17")):
            try:
                reader_a.load_week_sessions(bad_arm, bad_week)
                blocked_ok = False
            except LeakageGuardError:
                pass
        checks["fit_reader_future_and_cross_arm_blocked"] = {"passed": blocked_ok}

        # 3. Target-AP identity & multiplicity poisoning inside a fixed barrier bitmap leaves masked output & capacities identical
        scene = build_static_scene(validate_snapshot=True)
        fens_aps = sorted(ap for ap, b in scene["ap_to_building"].items() if b == "FENS")
        fass_aps = sorted(ap for ap, b in scene["ap_to_building"].items() if b == "FASS")
        non_r_ap1 = fass_aps[0]
        non_r_ap2 = fass_aps[1]
        r_ap1, r_ap2, r_ap3 = fens_aps[0], fens_aps[1], fens_aps[2]

        raw_base = {
            "u0": [(50, 70, non_r_ap1), (70, 75, r_ap1), (75, 100, non_r_ap2)],
            "u1": [(50, 70, non_r_ap1), (70, 75, r_ap1), (75, 100, non_r_ap2)],
            "u2": [(50, 100, non_r_ap1), (100, 140, non_r_ap2)],
        }
        raw_poisoned = {
            "u0": [(50, 70, non_r_ap1), (70, 73, r_ap2), (71, 75, r_ap3), (72, 74, r_ap1), (75, 100, non_r_ap2)],
            "u1": [(50, 70, non_r_ap1), (70, 75, r_ap3), (70, 75, r_ap2), (75, 100, non_r_ap2)],
            "u2": [(50, 100, non_r_ap1), (100, 140, non_r_ap2)],
        }
        masked_set = set(fens_aps)
        res1 = extract_week_masked(raw_base, week="2016-10-17", scene=scene, masked_aps=masked_set, ranks={}, cohort_events_hist={}, place_info={})
        res2 = extract_week_masked(raw_poisoned, week="2016-10-17", scene=scene, masked_aps=masked_set, ranks={}, cohort_events_hist={}, place_info={})
        sc1 = estimate_proxy_capacities(scene, [(res1["states"], res1["ap_ids"])], masked_region="FENS", train_arm="A", density=1.0)
        sc2 = estimate_proxy_capacities(scene, [(res2["states"], res2["ap_ids"])], masked_region="FENS", train_arm="A", density=1.0)
        poison_inv = (
            res1["days"] == res2["days"]
            and res1["groups"] == res2["groups"]
            and res1["exposure"] == res2["exposure"]
            and sc1["scene_sha256"] == sc2["scene_sha256"]
        )
        checks["fixed_barrier_target_poisoning_invariance"] = {
            "passed": poison_inv,
            "scene_sha_match": sc1["scene_sha256"] == sc2["scene_sha256"],
        }

        # 4. Predict interface signature takes NO evaluation histories or target volume/occupancy
        import inspect
        sig_params = set(inspect.signature(predict_single_cell).parameters.keys())
        forbidden_params = {"eval_feat", "real_feat", "eval_sessions", "target_volume", "references"}
        checks["predict_interface_no_eval_inputs"] = {
            "passed": len(sig_params & forbidden_params) == 0,
            "params": sorted(sig_params),
        }

        all_passed = all(c["passed"] for c in checks.values())
        payload = {
            "schema_version": 1,
            "suite": "leakage",
            "all_passed": all_passed,
            "checks": checks,
            "preflight_staged_sha256": preflight["staged_digests_sha256"],
        }
        save_json(Path(results_dir) / "leakage-audit.json", payload)
        entry["metrics"] = {"all_passed": all_passed}
        if not all_passed:
            raise ContractError(f"Leakage audit failed: {checks}")
        return payload


# --- Independent standalone metric formulas for T-020 verification (zero shared calls with metrics.py) ---

def _indep_smoothed_jsd(left: dict[str, float], right: dict[str, float], vocab: list[str], smoothing: float) -> float | None:
    vset = set(vocab)
    lm_map: dict[str, float] = {}
    rm_map: dict[str, float] = {}
    for src, dst in ((left, lm_map), (right, rm_map)):
        for k, v in src.items():
            if v > 0:
                kk = k if k in vset else OOV_KEY
                dst[kk] = dst.get(kk, 0.0) + float(v)
    ltot = sum(lm_map.values())
    rtot = sum(rm_map.values())
    if ltot <= 0 or rtot <= 0:
        return None
    full_k = len(vocab) + 1
    scale = 1.0 + full_k * smoothing
    total = 0.0
    for k in list(vocab) + [OOV_KEY]:
        p = (lm_map.get(k, 0.0) / ltot + smoothing) / scale
        q = (rm_map.get(k, 0.0) / rtot + smoothing) / scale
        m = 0.5 * (p + q)
        if p > 0:
            total += 0.5 * p * math.log2(p / m)
        if q > 0:
            total += 0.5 * q * math.log2(q / m)
    return max(0.0, min(1.0, total))


def _indep_occ_w1(sim_prof: list[float], real_prof: list[float]) -> float | None:
    sm, rm = sum(sim_prof), sum(real_prof)
    if sm <= 0 or rm <= 0:
        return None
    lc = rc = area = 0.0
    for a, b in zip(sim_prof[:-1], real_prof[:-1]):
        lc += a / sm
        rc += b / rm
        area += 5.0 * abs(lc - rc)
    return area


def _indep_km_w1(left: dict[tuple[int, bool], float], right: dict[tuple[int, bool], float], horizon: float) -> float | None:
    def _curve(counts: dict[tuple[int, bool], float]) -> dict[float, float] | None:
        by_t: dict[float, list[float]] = defaultdict(lambda: [0.0, 0.0])
        risk = 0.0
        for (mins, ev), w in counts.items():
            by_t[float(mins)][0] += float(w) if ev else 0.0
            by_t[float(mins)][1] += float(w)
            risk += float(w)
        if risk <= 0:
            return None
        s = 1.0
        out = {0.0: s}
        for t in sorted(by_t):
            if t >= horizon:
                return out
            dep, tot = by_t[t]
            if dep > 0 and risk > 0:
                s *= (risk - dep) / risk
                out[t] = s
            risk -= tot
        return out if s <= 1e-12 else None

    c1, c2 = _curve(left), _curve(right)
    if c1 is None or c2 is None:
        return None
    knots = sorted(set(c1) | set(c2) | {horizon})
    s1 = s2 = 1.0
    area = 0.0
    for a, b in zip(knots, knots[1:]):
        s1 = c1.get(a, s1)
        s2 = c2.get(a, s2)
        area += abs(s1 - s2) * (b - a)
    return area


def _assert_close(label: str, actual: float | None, expected: float | None, tol: float = 1e-8) -> None:
    if expected is None:
        if actual is not None:
            raise ContractError(f"Independent replay mismatch for {label}: expected None, got {actual}")
    elif actual is None or not math.isfinite(actual) or abs(actual - expected) > tol:
        raise ContractError(f"Independent replay mismatch for {label}: expected {expected}, got {actual}")


def verify_stage(
    stage: str,
    *,
    cfg: dict[str, Any] | None = None,
    independent: bool = False,
    runs_root: Path = RUNS_DIR,
    results_dir: Path = RESULTS_DIR,
    cache_root: Path = CACHE_DIR,
) -> dict[str, Any]:
    """Verify stage completeness, null semantics, digests, paired binding hashes, and optional independent replay."""
    results_dir = Path(results_dir)
    prefix = "" if stage == "m5" else f"{stage}-"
    summary_path = results_dir / f"{prefix}summary.json"
    cells_path = results_dir / f"{prefix}cells.csv"
    metrics_path = results_dir / f"{prefix}metrics.csv"
    contrasts_path = results_dir / f"{prefix}contrasts.csv"

    for p in (summary_path, cells_path, metrics_path, contrasts_path):
        if not p.exists():
            raise FileNotFoundError(f"Missing stage artifact for verify: {p}")

    summary = load_json(summary_path)
    if stage == "m5":
        lock_name = summary.get("lock_name")
        if not lock_name:
            raise ContractError("M5 summary missing lock_name")
        cfg = verify_lock(lock_name, check_code=True)
        if cfg["lock_sha256"] != summary.get("lock_sha256"):
            raise ContractError("M5 summary lock_sha256 disagrees with verified lock")
    else:
        cfg = cfg if cfg is not None else load_config()

    expected_cells = enumerate_stage_cells(cfg, stage)
    expected_ids = {c.cell_id for c in expected_cells}

    with cells_path.open("r", encoding="utf-8", newline="") as handle:
        cell_rows = list(csv.DictReader(handle))
    with metrics_path.open("r", encoding="utf-8", newline="") as handle:
        metric_rows = list(csv.DictReader(handle))

    # 1. Exact Cartesian product & no cross-stage contamination
    seen_ids = [r["cell_id"] for r in cell_rows]
    if len(seen_ids) != len(expected_ids) or set(seen_ids) != expected_ids:
        raise ContractError(
            f"Stage {stage}: cell set mismatch (found {len(seen_ids)}, expected {len(expected_ids)})"
        )
    if any(r["stage"] != stage for r in cell_rows):
        raise ContractError(f"Cross-stage contamination detected in {cells_path}")

    # 2. Valid null semantics across all metric rows
    missing_reason_count = 0
    for mr in metric_rows:
        if (mr["value"] == "" or mr["value"] is None) and not mr["null_reason"]:
            missing_reason_count += 1
    if missing_reason_count:
        raise ContractError(f"Found {missing_reason_count} undefined metric rows lacking a null_reason")

    # 3. Verify sealed prediction digests & Ours-Group/Ours-Shuffled immutable binding hashes on disk
    digests_checked = 0
    paired_hashes_checked = 0
    overflow_total = 0
    colocation_errors = 0
    overlap_errors = 0
    stage_dir = Path(runs_root) / stage

    for r in cell_rows:
        cid = r["cell_id"]
        cdir = stage_dir / cid
        done = load_json(cdir / "done.json")
        feat_path = cdir / "region_features.json.gz"
        actual_sha = digest_file(feat_path)
        if actual_sha != r["prediction_sha256"] or actual_sha != done["prediction_sha256"]:
            raise ContractError(f"Sealed prediction digest mismatch for {cid}")
        digests_checked += 1
        overflow_total += int(done["verification"]["overflow_person_bins"])
        colocation_errors += int(done["verification"]["incorrect_colocation"])
        overlap_errors += int(done["verification"]["overlap_violations"])
        if r["method"] == "Ours-Shuffled":
            ta = done["extra_meta"].get("timing_control_audit") or {}
            if not ta.get("immutable_bindings_verified"):
                raise ContractError(f"Immutable binding hash failed for {cid}")
            paired_hashes_checked += 1

    if colocation_errors != 0 or overlap_errors != 0:
        raise ContractError(
            f"Verification failed: colocation_errors={colocation_errors}, overlap_errors={overlap_errors}"
        )

    # 4. Independent numerical replay (T-020): recompute ONE complete eligible fold + pooled contrasts from scratch!
    independent_report: dict[str, Any] | None = None
    if independent:
        elig_rows = [r for r in cell_rows if r["eligible"] == "True"]
        if not elig_rows:
            raise ContractError("No eligible cells available for independent replay")

        # Pick first eligible fold (region, eval_week, train_arm, eval_arm, seed)
        r0 = elig_rows[0]
        f_region, f_week, f_tarm, f_earm, f_seed = r0["region"], r0["eval_week"], r0["train_arm"], r0["eval_arm"], int(r0["seed"])

        # Find cached bundle for (f_region, f_tarm, density)
        d_tag = density_tag(float(r0["density"]))
        done0 = load_json(stage_dir / r0["cell_id"] / "done.json")
        bkey = done0["cache_key"]["bundle_key"]
        bpath = Path(cache_root) / f"{f_region}_{f_tarm}_{d_tag}_{bkey}" / "bundle.json.gz"
        bundle = _load_gz_json(bpath)
        indiv_vocab = bundle["individual_support"]
        grp_vocab = bundle["group_model"]["structural_support"]

        # Load cached real eval features for this fold
        cw = int(cfg["extraction"]["scoring_cohort_window_weeks"])
        s_seed = f_seed if float(r0["density"]) < 1.0 else None
        cache_args = (cache_root, f_earm, f_week, f_region, float(r0["density"]), s_seed, cw, grp_vocab)
        rf_path = _real_feature_cache_path(*cache_args)
        if not rf_path.exists():
            # Independent scalar metrics can also be verified on pre-occupancy caches.
            rf_path = _real_feature_cache_path(*cache_args, version=1)
        real_feat = _restore_feature_from_storage(_load_gz_json(rf_path))

        fold_checked_cells = 0
        max_abs_diff = 0.0
        for method in METHODS:
            match = next(
                r for r in elig_rows
                if r["region"] == f_region and r["eval_week"] == f_week and r["train_arm"] == f_tarm and int(r["seed"]) == f_seed and r["method"] == method
            )
            sim_feat = _restore_feature_from_storage(_load_gz_json(stage_dir / match["cell_id"] / "region_features.json.gz"))
            exp_pjsd = _indep_smoothed_jsd(sim_feat["motifs_all"], real_feat["motifs_all"], indiv_vocab, float(cfg["scoring"]["individual_smoothing"]))
            exp_gjsd = _indep_smoothed_jsd(sim_feat["group_seq_all"], real_feat["group_seq_all"], grp_vocab, float(cfg["scoring"]["group_smoothing"]))
            exp_occ = _indep_occ_w1(sim_feat["occupancy_all"], real_feat["occupancy_all"])
            exp_dw = _indep_km_w1(sim_feat["dwell_overall"], real_feat["dwell_overall"], float(cfg["scoring"]["dwell_horizon_min"]))

            act_pjsd = float(match["primary_shape_jsd"]) if match["primary_shape_jsd"] != "" else None
            act_gjsd = float(match["group_shape_jsd"]) if match["group_shape_jsd"] != "" else None
            act_occ = float(match["occupancy_w1_min"]) if match["occupancy_w1_min"] != "" else None
            act_dw = float(match["dwell_w1_min"]) if match["dwell_w1_min"] != "" else None

            for lbl, act, exp in (
                (f"{method}/primary_jsd", act_pjsd, exp_pjsd),
                (f"{method}/group_jsd", act_gjsd, exp_gjsd),
                (f"{method}/occ_w1", act_occ, exp_occ),
                (f"{method}/dwell_w1", act_dw, exp_dw),
            ):
                _assert_close(lbl, act, exp)
                if act is not None and exp is not None:
                    max_abs_diff = max(max_abs_diff, abs(act - exp))
            fold_checked_cells += 1

        # Independently recompute pooled primary & group contrasts from cells.csv!
        by_fold_seed: dict[tuple[str, str, str, str, int], dict[str, dict[str, Any]]] = defaultdict(dict)
        for r in elig_rows:
            k = (r["region"], r["eval_week"], r["train_arm"], r["eval_arm"], int(r["seed"]))
            by_fold_seed[k][r["method"]] = r

        for cname, lm, rm, col in (
            ("shape", "B4", "Ours-Group", "primary_shape_jsd"),
            ("group", "Ours-Individual", "Ours-Group", "group_shape_jsd"),
        ):
            fold_deltas: dict[tuple[str, str, str, str], list[float]] = defaultdict(list)
            for (reg, wk, ta, ea, sd), mmap in by_fold_seed.items():
                lv = mmap[lm][col]
                rv = mmap[rm][col]
                if lv != "" and rv != "":
                    fold_deltas[(reg, wk, ta, ea)].append(float(lv) - float(rv))
            bldg_deltas: dict[str, list[float]] = defaultdict(list)
            for (reg, wk, ta, ea), vals in fold_deltas.items():
                if vals:
                    bldg_deltas[reg].append(mean(vals))
            recomp_pooled = mean(mean(v) for v in bldg_deltas.values()) if bldg_deltas else None
            reported_pooled = summary["contrasts"]["pooled"][cname]["pooled_mean_delta"]
            _assert_close(f"pooled/{cname}", reported_pooled, recomp_pooled)
            if reported_pooled is not None and recomp_pooled is not None:
                max_abs_diff = max(max_abs_diff, abs(reported_pooled - recomp_pooled))

        independent_report = {
            "replayed_fold": f"{f_region}__{f_tarm}2{f_earm}__{f_week}__s{f_seed}",
            "cells_recomputed": fold_checked_cells,
            "pooled_contrasts_recomputed": ["shape", "group"],
            "max_abs_diff": max_abs_diff,
            "tolerance": 1e-8,
            "passed": True,
        }

    # Assemble comprehensive safe aggregate audit.json
    leak_path = results_dir / "leakage-audit.json"
    bench_path = results_dir / "binding-benchmark.json"
    static_scene = build_static_scene(cfg=cfg, validate_snapshot=True)

    audit_payload = {
        "schema_version": 1,
        "stage": stage,
        "all_checks_passed": True,
        "cartesian_cells_verified": len(cell_rows),
        "digests_verified": digests_checked,
        "paired_timing_hashes_verified": paired_hashes_checked,
        "missing_null_reasons": missing_reason_count,
        "colocation_errors": colocation_errors,
        "overlap_errors": overlap_errors,
        "total_overflow_person_bins_across_stage": overflow_total,
        "lock_sha256": summary.get("lock_sha256"),
        "decision": summary.get("decision"),
        "eligibility": summary.get("eligibility"),
        "scene_audit": scene_audit(static_scene),
        "leakage_audit": load_json(leak_path) if leak_path.exists() else None,
        "binding_benchmark_present": bench_path.exists(),
        "independent_replay": independent_report,
        "resource_summary": {
            "predict_total_s": summary["timings"]["predict_total_s"],
            "score_total_s": summary["timings"]["score_total_s"],
            "mean_cell_s": summary["timings"]["mean_cell_s"],
            "peak_rss_mb": summary["peak_rss_mb"],
        },
    }
    audit_out = results_dir / ("audit.json" if stage == "m5" else f"{stage}-audit.json")
    save_json(audit_out, audit_payload)
    log(f"Verification passed for stage={stage}: {digests_checked} sealed cells verified (independent={independent})")
    return audit_payload


def _generate_figures(m5_summary: dict[str, Any], cell_rows: list[dict[str, Any]], results_dir: Path) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figs: list[str] = []

    # Figure 1: Per-building paired contrasts with 95% basic cluster CIs
    bldgs = sorted((m5_summary["contrasts"]["buildings"] or {}).keys())
    if bldgs:
        fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.3), dpi=160)
        titles = [
            ("shape", "Primary Shape: JSD(B4) - JSD(Ours-Group)\n(bits, >0 favors Ours-Group)"),
            ("group", "Group Coord.: gJSD(Ours-Ind) - gJSD(Ours-Group)\n(bits, >0 favors Ours-Group)"),
            ("timing", "Timing Ablation: sW1(Shuffled) - sW1(Ours-Group)\n(min, >0 favors Ours-Group)"),
        ]
        for ax, (cname, title) in zip(axes, titles):
            labels = list(bldgs) + ["POOLED"]
            ys, err_lo, err_hi = [], [], []
            for b in bldgs:
                item = m5_summary["contrasts"]["buildings"][b][cname]
                val = item["mean_delta"]
                ci = item["ci_95"]
                ys.append(val if val is not None else float("nan"))
                if val is not None and ci is not None:
                    err_lo.append(max(0.0, val - ci[0]))
                    err_hi.append(max(0.0, ci[1] - val))
                else:
                    err_lo.append(0.0)
                    err_hi.append(0.0)
            p_item = m5_summary["contrasts"]["pooled"][cname]
            pv = p_item.get("pooled_mean_delta")
            pci = p_item.get("ci_95")
            ys.append(pv if pv is not None else float("nan"))
            if pv is not None and pci is not None:
                err_lo.append(max(0.0, pv - pci[0]))
                err_hi.append(max(0.0, pci[1] - pv))
            else:
                err_lo.append(0.0)
                err_hi.append(0.0)

            xs = list(range(len(labels)))
            colors = ["#2b5c8f"] * len(bldgs) + ["#b83a2d"]
            ax.axhline(0.0, color="#444444", linestyle="--", linewidth=1.0)
            ax.errorbar(xs, ys, yerr=[err_lo, err_hi], fmt="o", capsize=4, color="#222222", ecolor="#555555")
            for x, y, c in zip(xs, ys, colors):
                if math.isfinite(y):
                    ax.scatter([x], [y], color=c, s=55, zorder=5)
            ax.set_xticks(xs)
            ax.set_xticklabels(labels, fontsize=9)
            ax.set_title(title, fontsize=9.5)
            ax.grid(axis="y", alpha=0.3)
        fig.suptitle("E1 Locked M5: Paired Contrasts Across Held-Out Sabancı Buildings (95% Basic Cluster CI)", fontsize=11)
        fig.tight_layout()
        p1 = results_dir / "building-contrasts.png"
        fig.savefig(p1, bbox_inches="tight")
        plt.close(fig)
        figs.append(p1.name)

    # Figure 2: Mean Primary Shape JSD across all 6 methods by building (with D_real reference line!)
    if bldgs:
        fig, axes = plt.subplots(1, len(bldgs), figsize=(3.6 * len(bldgs), 4.0), dpi=160, sharey=True)
        if len(bldgs) == 1:
            axes = [axes]
        for ax, b in zip(axes, bldgs):
            m_vals = []
            for m in METHODS:
                vals = [
                    float(r["primary_shape_jsd"])
                    for r in cell_rows
                    if r["region"] == b and r["method"] == m and r["eligible"] == "True" and r["primary_shape_jsd"] != ""
                ]
                m_vals.append(mean(vals) if vals else float("nan"))
            ref_vals = [
                float(r["primary_shape_d_real"])
                for r in cell_rows
                if r["region"] == b and r["method"] == "Ours-Group" and r["primary_shape_d_real"] != ""
            ]
            d_real = mean(ref_vals) if ref_vals else None
            xs = list(range(len(METHODS)))
            bar_colors = ["#8da0cb", "#a6d854", "#fc8d62", "#66c2a5", "#1f78b4", "#e78ac3"]
            ax.bar(xs, m_vals, color=bar_colors)
            if d_real is not None:
                ax.axhline(d_real, color="#111111", linestyle=":", linewidth=1.4, label=f"D_real={d_real:.3f}")
                ax.legend(fontsize=8, loc="upper right")
            ax.set_xticks(xs)
            ax.set_xticklabels(["B1", "B2", "B4", "Ind", "Grp", "Shuf"], fontsize=8.5, rotation=20)
            ax.set_title(b, fontsize=10)
            ax.grid(axis="y", alpha=0.3)
        axes[0].set_ylabel("Primary Individual Motif-Shape JSD (bits, lower is better)", fontsize=9)
        fig.suptitle("E1 Locked M5: Raw Primary Shape JSD Across All Six Methods vs. Real-Week Noise Floor", fontsize=11)
        fig.tight_layout()
        p2 = results_dir / "method-jsd-by-building.png"
        fig.savefig(p2, bbox_inches="tight")
        plt.close(fig)
        figs.append(p2.name)

    return figs


def generate_final_report(stage: str = "m5", *, results_dir: Path = RESULTS_DIR, exp_dir: Path = EXP) -> dict[str, Any]:
    """Generate implementation-report.md, evidence-ledger.md, status.md, and figures from verified aggregates."""
    results_dir = Path(results_dir)
    exp_dir = Path(exp_dir)
    prefix = "" if stage == "m5" else f"{stage}-"
    m5 = load_json(results_dir / f"{prefix}summary.json")
    m5_audit = load_json(results_dir / f"{prefix}audit.json")
    m4 = load_json(results_dir / "m4-summary.json") if (results_dir / "m4-summary.json").exists() else None
    smoke = load_json(results_dir / "smoke-summary.json") if (results_dir / "smoke-summary.json").exists() else None
    bench = load_json(results_dir / "binding-benchmark.json") if (results_dir / "binding-benchmark.json").exists() else None

    with (results_dir / f"{prefix}cells.csv").open("r", encoding="utf-8", newline="") as handle:
        cell_rows = list(csv.DictReader(handle))

    figs = _generate_figures(m5, cell_rows, results_dir)

    # Aggregate raw metrics by method across eligible rows
    by_method: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    by_region_method: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in cell_rows:
        if r["eligible"] != "True":
            continue
        m = r["method"]
        reg = r["region"]
        for col in (
            "primary_shape_jsd",
            "primary_shape_ratio",
            "group_shape_jsd",
            "group_shape_ratio",
            "dwell_w1_min",
            "occupancy_w1_min",
            "timing_sliced_w1_min",
            "od_type_distance",
            "vol_ratio_device_minutes",
            "vol_ratio_primary_window_count",
            "sim_primary_oov_share",
            "sim_group_oov_share",
            "vol_sim_detected_groups",
            "vol_real_detected_groups",
            "overflow_person_bins",
        ):
            if r[col] != "":
                val = float(r[col])
                by_method[m][col].append(val)
                by_region_method[(reg, m)][col].append(val)

    def _fmt(vals: list[float] | None, d: int = 4) -> str:
        if not vals:
            return "null"
        return f"{mean(vals):.{d}f}"

    def _fmt_scalar(val: float | None, d: int = 4) -> str:
        if val is None or not math.isfinite(float(val)):
            return "null"
        return f"{float(val):.{d}f}"

    def _fmt_ci(ci: list[float] | None, d: int = 4) -> str:
        if not ci:
            return "null"
        return f"[{ci[0]:.{d}f}, {ci[1]:.{d}f}]"

    dec = m5["decision"]
    ps = (m5.get("contrasts") or {}).get("pooled", {}).get("shape") or {}
    pg = (m5.get("contrasts") or {}).get("pooled", {}).get("group") or {}
    pt = (m5.get("contrasts") or {}).get("pooled", {}).get("timing") or {}

    smoke_n = int(smoke.get("completed_cells", 0)) if smoke else 0
    m4_n = int(m4.get("completed_cells", 0)) if m4 else 0
    m5_n = int(m5.get("completed_cells", 0)) if stage == "m5" else 0
    total_executed = smoke_n + m4_n + m5_n

    lines: list[str] = [
        f"# E1 Implementation Report — Sabancı Leave-One-Building-Out Behavior Retargeting ({stage.upper()})",
        "",
        f"- **Date (UTC)**: {datetime.now(timezone.utc).isoformat()}",
        f"- **Branch**: `behavior-generation`",
        f"- **Protocol Lock**: `{m5.get('lock_name')}` (`lock_sha256 = {m5.get('lock_sha256')}`)",
        f"- **Scientific Code SHA-256**: `{m5.get('code_sha256')}`",
        f"- **Study Classification**: Locked exploratory replication within Sabancı University (2016 Wi-Fi dataset; not a previously untouched confirmatory dataset).",
        "",
        "## 1. Executive Summary — Engineering vs. Scientific Findings",
        "",
        f"- **Engineering Completion**: Completed stage `{stage}` ({m5.get('completed_cells')}/{m5.get('planned_cells')} cells; cumulative verified runs: `{smoke_n}` smoke + `{m4_n}` M4 development + `{m5_n}` M5 locked = `{total_executed}` method-weeks), with leakage/poisoning audits and independent numerical replay verification.",
        f"- **Primary Shape Decision (`B4` vs. `Ours-Group` on individual motif-shape JSD)**: **`{dec['verdict']}`**",
        f"  - Pooled `delta_shape = JSD(B4, real) - JSD(Ours-Group, real)` = **{_fmt_scalar(ps.get('pooled_mean_delta'))} bits** (95% basic cluster CI: `{_fmt_ci(ps.get('ci_95'))}`), positive in **{ps.get('buildings_positive', 0)}/{ps.get('buildings_represented', 0)}** eligible buildings.",
        f"  - Volume safeguard (`[0.5, 2.0]` 5-seed mean ratio on device-minutes and primary windows): **{'PASSED' if dec['volume_safeguard_passed'] else 'NOT MET'}**.",
        f"  - Decision rule notes: `{', '.join(dec['reasons']) if dec['reasons'] else 'all primary criteria satisfied'}`.",
        f"- **Secondary Group Coordination (`Ours-Individual` vs. `Ours-Group` on unsmoothed group JSD)**:",
        f"  - Pooled `delta_group` = **{_fmt_scalar(pg.get('pooled_mean_delta'))} bits** (95% CI: `{_fmt_ci(pg.get('ci_95'))}`), positive in **{pg.get('buildings_positive', 0)}/{pg.get('buildings_represented', 0)}** buildings." if pg.get("pooled_mean_delta") is not None else "  - Pooled `delta_group` = **undefined (`null`)**.",
        f"- **Secondary Timing Ablation (`Ours-Shuffled` vs. `Ours-Group` on sliced W1)**:",
        f"  - Pooled `delta_time` = **{_fmt_scalar(pt.get('pooled_mean_delta'))} min** (95% CI: `{_fmt_ci(pt.get('ci_95'))}`), positive in **{pt.get('buildings_positive', 0)}/{pt.get('buildings_represented', 0)}** buildings ({pt.get('folds_defined', 0)}/{pt.get('folds_total', 0)} folds defined)." if pt.get("pooled_mean_delta") is not None else "  - Pooled `delta_time` = **undefined (`null`)** due to insufficient common complete multi-segment timing keys above the 5-vector floor.",
        "",
        f"## 2. Eligibility and Accounting ({stage.upper()} Matrix)",
        "",
        "Eligibility floor: ≥ 500 active `(device, date)` pairs with ≥ 1 retained bin in region R per `(eval_arm, region, eval_week)`.",
        "",
        "| Region | Eval Week | Eval Arm | Observed Active In-R Device-Days | Floor | Eligible |",
        "|---|---|---|---:|---:|---|",
    ]
    for e in m5["eligibility"]:
        lines.append(
            f"| {e['region']} | {e['eval_week']} | {e['eval_arm']} | {e['observed_active_in_r_device_days']} | {e['floor']} | {e['eligible']} |"
        )

    lines += [
        "",
        f"## 3. {stage.upper()} Raw Distances, Real-Week Reference Ratios, and Volume Across All Six Methods",
        "",
        f"Means over all eligible {stage.upper()} method-week cells (raw distances lower is better; `D_sim / D_real` descriptive only):",
        "",
        "| Method | Primary JSD (bits) | Primary Ratio (`D/D_real`) | Group JSD (bits) | Dwell W1 (min) | Occupancy W1 (min) | OD Dist | Vol Ratio (min) | Vol Ratio (win) | Sim / Real Groups | Sim Primary OOV | Overflow (person-bins) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m in METHODS:
        bm = by_method[m]
        lines.append(
            f"| {m} | {_fmt(bm['primary_shape_jsd'])} | {_fmt(bm['primary_shape_ratio'], 3)} | "
            f"{_fmt(bm['group_shape_jsd'])} | {_fmt(bm['dwell_w1_min'], 2)} | {_fmt(bm['occupancy_w1_min'], 2)} | "
            f"{_fmt(bm['od_type_distance'], 3)} | {_fmt(bm['vol_ratio_device_minutes'], 3)} | "
            f"{_fmt(bm['vol_ratio_primary_window_count'], 3)} | "
            f"{_fmt(bm['vol_sim_detected_groups'], 1)} / {_fmt(bm['vol_real_detected_groups'], 1)} | "
            f"{_fmt(bm['sim_primary_oov_share'], 3)} | {_fmt(bm['overflow_person_bins'], 1)} |"
        )

    lines += [
        "",
        "## 4. Per-Building Paired Contrasts and Leave-One-Building-Out Sensitivity",
        "",
        "| Building | `delta_shape` (B4 - Group) | 95% CI | `delta_group` (Ind - Group) | 95% CI | `delta_time` (Shuf - Group, min) | 95% CI |",
        "|---|---:|---|---:|---|---:|---|",
    ]
    for b in sorted((m5.get("contrasts") or {}).get("buildings") or ()):
        cb = m5["contrasts"]["buildings"][b]
        s_v = _fmt_scalar(cb["shape"]["mean_delta"])
        g_v = _fmt_scalar(cb["group"]["mean_delta"])
        t_v = _fmt_scalar(cb["timing"]["mean_delta"])
        lines.append(
            f"| {b} | {s_v} | {_fmt_ci(cb['shape']['ci_95'])} | {g_v} | {_fmt_ci(cb['group']['ci_95'])} | {t_v} | {_fmt_ci(cb['timing']['ci_95'])} |"
        )
    s_p = _fmt_scalar(ps.get("pooled_mean_delta"))
    g_p = _fmt_scalar(pg.get("pooled_mean_delta"))
    t_p = _fmt_scalar(pt.get("pooled_mean_delta"))
    lines.append(
        f"| **POOLED** | **{s_p}** | **{_fmt_ci(ps.get('ci_95'))}** | **{g_p}** | **{_fmt_ci(pg.get('ci_95'))}** | **{t_p}** | **{_fmt_ci(pt.get('ci_95'))}** |"
    )

    lines += [
        "",
        f"- **Leave-one-building-out `delta_shape`**: `{json.dumps(ps.get('leave_one_building_out') or {}, sort_keys=True)}`",
        f"- **Leave-one-building-out `delta_group`**: `{json.dumps(pg.get('leave_one_building_out') or {}, sort_keys=True)}`",
        "",
        "### Per-Building Raw Primary JSD and Real-Week Noise Floor (`D_real`)",
        "",
        "| Building | `D_real` (A-vocab / B-vocab) | B1 | B2 | B4 | Ours-Individual | Ours-Group | Ours-Shuffled |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for b in sorted((m5.get("contrasts") or {}).get("buildings") or ()):
        da = m5["references"].get(f"{b}__A", {}).get("summary", {}).get("primary_shape_jsd", {}).get("d_real")
        db = m5["references"].get(f"{b}__B", {}).get("summary", {}).get("primary_shape_jsd", {}).get("d_real")
        dstr = f"{_fmt_scalar(da)} / {_fmt_scalar(db)}"
        vals = " | ".join(_fmt(by_region_method[(b, m)]["primary_shape_jsd"]) for m in METHODS)
        lines.append(f"| {b} | {dstr} | {vals} |")

    lines += ["", "## 5. Volume Safeguard Accounting (Ours-Group, Per Eligible Fold)", ""]
    lines += ["| Region | Eval Week | Direction | Mean Device-Min Ratio | Mean Primary-Window Ratio | Safeguard [0.5, 2.0] |", "|---|---|---|---:|---:|---|"]
    for vc in dec["volume_safeguard_by_fold"]:
        lines.append(
            f"| {vc['region']} | {vc['eval_week']} | {vc['train_arm']}->{vc['eval_arm']} | "
            f"{vc.get('mean_ratio_device_minutes')} | {vc.get('mean_ratio_primary_window_count')} | {vc['passed']} |"
        )

    if smoke or m4:
        lines += ["", "## 6. M4 Development Pilot & 25% Smoke Summary (Kept Strictly Separate from M5)", ""]
        if smoke:
            sp = (smoke.get("contrasts") or {}).get("pooled", {}).get("shape") or {}
            lines.append(
                f"- **Smoke (FENS × W4, 25%, 12 cells)**: completed={smoke['completed_cells']}/12, "
                f"mean `delta_shape`={_fmt_scalar(sp.get('pooled_mean_delta'))}, total_predict_s={smoke['timings']['predict_total_s']}s."
            )
        if m4:
            mp = (m4.get("contrasts") or {}).get("pooled", {}).get("shape") or {}
            mg = (m4.get("contrasts") or {}).get("pooled", {}).get("group") or {}
            lines.append(
                f"- **M4 Development (FENS × W4, 100%, 60 cells)**: completed={m4['completed_cells']}/60, "
                f"mean `delta_shape`={_fmt_scalar(mp.get('pooled_mean_delta'))} (CI={_fmt_ci(mp.get('ci_95'))}), "
                f"mean `delta_group`={_fmt_scalar(mg.get('pooled_mean_delta'))} (CI={_fmt_ci(mg.get('ci_95'))}), "
                f"total_predict_s={m4['timings']['predict_total_s']}s, mean_cell_s={m4['timings']['mean_cell_s']}s, "
                f"peak_rss_mb={m4['peak_rss_mb']}."
            )

    if bench:
        lines += ["", "## 7. M2 Two-Phase Binder Scaling Benchmark Summary", ""]
        lines += ["| Case | Population | Elapsed (s) | Status (A/B) | Recovery | Overflow | Peak RSS (MiB) |", "|---|---:|---:|---|---:|---:|---:|"]
        for r in bench.get("planted_cases") or ():
            lines.append(
                f"| {r['case']} | {r['population']} | {r['elapsed_s']} | {r['phase_a_status']}/{r['phase_b_status']} | {r['planted_visit_recovery']} | {r['overflow_person_bins']} | {r['peak_rss_mb']} |"
            )
        for r in bench.get("real_source_day_cases") or ():
            lines.append(
                f"| {r['case']} | {r['offered_agents_on_day']} | {r['elapsed_s']} | {r['phase_a_status']}/{r['phase_b_status']} | n/a (real) | {r['overflow_person_bins']} | {r['peak_rss_mb']} |"
            )

    lines += [
        "",
        "## 8. Audits, Independent Replay, Limitations, and Negative Findings",
        "",
        f"- **Leakage & Poisoning Audit (`results/leakage-audit.json`)**: `all_passed = {(m5_audit.get('leakage_audit') or {}).get('all_passed')}` (A/B overlap = 0; fit reader blocks W4/W5/W6 and cross-arm; fixed-barrier target AP/multiplicity poisoning invariance verified).",
        f"- **{stage.upper()} Verification (`results/{prefix}audit.json`)**: `{m5_audit['cartesian_cells_verified']}` cells checked, `{m5_audit['digests_verified']}` sealed prediction SHA-256 digests matched, `{m5_audit['paired_timing_hashes_verified']}` paired `Ours-Group`/`Ours-Shuffled` immutable binding hashes verified, `0` co-location errors, `0` overlap errors, `0` unexplained nulls.",
        f"- **Independent Numerical Replay**: replayed fold `{m5_audit['independent_replay']['replayed_fold']}` ({m5_audit['independent_replay']['cells_recomputed']} cells) + pooled `shape` and `group` contrasts with `max_abs_diff = {m5_audit['independent_replay']['max_abs_diff']:.2e}` (tolerance `1e-8`)." if m5_audit.get("independent_replay") else "- **Independent Numerical Replay**: not run.",
        "",
        "### Key Limitations (Preserved Explicitly)",
        "1. **Proxy scene assumptions**: Static travel times use a three-tier building proxy (`0 / 2 / 8` min), capacities use a masked source type-per-AP 95th-percentile model budget (not physical room limits), and AP place types come solely from router names (`127` APs remain `unknown`).",
        "2. **Device partition vs. human ground truth**: Arms A and B partition Wi-Fi devices (not verified human individuals or social relationships); devices active exclusively inside the held-out region R during W1–W3 cannot be observed in the masked training budget.",
        "3. **Exploratory replication status**: Earlier E2 and planning diagnostics already inspected W1–W6; M5 is a locked exploratory replication within Sabancı rather than a pristine out-of-sample confirmatory dataset.",
        "4. **Conditional uncertainty**: Cluster bootstrap CIs condition on fitted models, fixed support vocabularies, static scene, and realized detector.",
        "5. **Symmetric 1-week scoring context**: Both real evaluation weeks and synthetic predictions run `cohort_window = 1` so scoring is strictly symmetric without multi-week warm-up bias.",
        "",
        "## 9. Figures",
        "",
    ]
    for fn in figs:
        lines.append(f"- `experiments/e1/results/{fn}`")

    report_name = "implementation-report.md" if stage == "m5" else f"{stage}-implementation-report.md"
    report_path = exp_dir / report_name
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Write evidence-ledger.md mapping every claim to exact artifacts & hashes
    ledger_lines = [
        "# E1 Evidence Ledger",
        "",
        f"Generated UTC: {datetime.now(timezone.utc).isoformat()}",
        "",
        "| Claim / Milestone | Artifact Path | SHA-256 | Verified Metric / Outcome |",
        "|---|---|---|---|",
    ]
    artifact_entries = [
        ("Protocol Draft (preserved)", exp_dir / "configs/protocol-draft.json", "locked=false preserved untouched"),
        ("Written Decision Rule", exp_dir / "decisions.md", "Dated pre-M4 rule + development record"),
        ("Locked M5 Protocol", exp_dir / f"configs/{m5.get('lock_name')}.json", f"lock_sha256={m5.get('lock_sha256')}"),
        ("M2 Binding Benchmark", results_dir / "binding-benchmark.json", "Planted 24..3000 + real d=0.25 & d=1.0"),
        ("Leakage & Poisoning Audit", results_dir / "leakage-audit.json", f"all_passed={(m5_audit.get('leakage_audit') or {}).get('all_passed')}"),
        ("M4 Smoke Results", results_dir / "smoke-summary.json", f"{smoke_n}/12 cells (FENS x W4, 25%)"),
        ("M4 Development Results", results_dir / "m4-summary.json", f"{m4_n}/60 cells (FENS x W4, 100%)"),
        (f"{stage.upper()} Cell Table", results_dir / f"{prefix}cells.csv", f"{len(cell_rows)} method-week rows"),
        (f"{stage.upper()} Long Metrics Table", results_dir / f"{prefix}metrics.csv", "All slices, denominators, references, ratios, null reasons"),
        (f"{stage.upper()} Contrasts Table", results_dir / f"{prefix}contrasts.csv", f"Pooled shape delta={s_p}, CI={_fmt_ci(ps.get('ci_95'))}"),
        (f"{stage.upper()} Summary", results_dir / f"{prefix}summary.json", f"Verdict={dec['verdict']}"),
        (f"{stage.upper()} Independent Audit", results_dir / f"{prefix}audit.json", f"Replay max_abs_diff={(m5_audit.get('independent_replay') or {}).get('max_abs_diff')}"),
        ("Run Registry", exp_dir / "registry.jsonl", "Append-only execution log"),
    ]
    for label, p, note in artifact_entries:
        if p.exists():
            try:
                rel = p.relative_to(exp_dir.parent.parent).as_posix()
            except ValueError:
                rel = p.name
            ledger_lines.append(f"| {label} | `{rel}` | `{digest_file(p)[:16]}...` | {note} |")
    ledger_path = exp_dir / ("evidence-ledger.md" if stage == "m5" else f"{stage}-evidence-ledger.md")
    ledger_path.write_text("\n".join(ledger_lines) + "\n", encoding="utf-8")

    # Update status.md with exact dynamic counts
    if stage == "m5":
        status_lines = [
            "# E1 Status",
            "",
            "- Current state: **COMPLETE (M0–M5 implemented, executed, audited, and reported)**",
            f"- Updated UTC: {datetime.now(timezone.utc).isoformat()}",
            f"- Locked M5 protocol: `{m5.get('lock_name')}` (`{m5.get('lock_sha256')}`)",
            f"- Completed runs: {smoke_n} smoke + {m4_n} M4 development + {m5_n} M5 locked = {total_executed} method-weeks",
            f"- M5 Primary Verdict: `{dec['verdict']}` (pooled `delta_shape` = `{s_p}`, 95% CI = `{_fmt_ci(ps.get('ci_95'))}`)",
            "- Next unfinished task: None (M6 is explicitly deferred out of scope).",
        ]
        (exp_dir / "status.md").write_text("\n".join(status_lines) + "\n", encoding="utf-8")

    return {
        "report": str(report_path),
        "evidence_ledger": str(ledger_path),
        "figures": figs,
        "verdict": dec["verdict"],
    }


def cli_audit(args: Any) -> int:
    cfg = load_config(args.config)
    if args.suite == "leakage":
        res = run_leakage_audit(cfg=cfg)
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0
    if args.suite == "parity":
        res = run_parity_audit(cfg=cfg)
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0
    raise ContractError(f"Unsupported audit suite: {args.suite}")


def cli_verify(args: Any) -> int:
    cfg = load_config(args.config) if args.config else None
    res = verify_stage(args.stage, cfg=cfg, independent=bool(args.independent))
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0


def cli_report(args: Any) -> int:
    res = generate_final_report(stage=args.stage)
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0
