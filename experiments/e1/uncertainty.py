"""Paired deltas, hierarchical aggregation, and whole-cluster bootstrap uncertainty (M3 / T-015)."""
from __future__ import annotations

from collections import defaultdict
from statistics import median
from typing import Any

import numpy as np

from .metrics import OOV_KEY, fixed_support_jsd, map_counts_to_fixed_support, timing_ablation_score


def _aggregate_device_counter(
    per_device: dict[str, dict],
    devices: list[str],
    weights: np.ndarray,
    prefix: str,
) -> dict[str, float]:
    """Sum per-device counts weighted by whole-device cluster weights for keys matching (prefix, k)."""
    out: dict[str, float] = {}
    for dev, w in zip(devices, weights):
        fw = float(w)
        if fw <= 0.0:
            continue
        fmap = per_device.get(dev)
        if not fmap:
            continue
        for key, val in fmap.items():
            if key[0] == prefix:
                k = key[1]
                out[k] = out.get(k, 0.0) + fw * float(val)
    return out


def _fast_jsd_matrix(
    sim_vecs: np.ndarray,
    real_vecs: np.ndarray,
    smoothing: float,
) -> np.ndarray:
    """Vectorized base-2 JSD across (draws, support_len) arrays. Returns (draws,) with np.nan where empty."""
    sm = sim_vecs.sum(axis=1, keepdims=True)
    rm = real_vecs.sum(axis=1, keepdims=True)
    valid = (sm[:, 0] > 0) & (rm[:, 0] > 0)
    out = np.full(sim_vecs.shape[0], np.nan, dtype=float)
    if not np.any(valid):
        return out
    k = sim_vecs.shape[1]
    scale = 1.0 + k * smoothing
    p = (sim_vecs[valid] / sm[valid] + smoothing) / scale
    q = (real_vecs[valid] / rm[valid] + smoothing) / scale
    m = 0.5 * (p + q)
    # Safe log2 avoiding 0 * log(0)
    term_p = np.where(p > 0, p * np.log2(np.where(p > 0, p / np.where(m > 0, m, 1.0), 1.0)), 0.0)
    term_q = np.where(q > 0, q * np.log2(np.where(q > 0, q / np.where(m > 0, m, 1.0), 1.0)), 0.0)
    out[valid] = np.clip(0.5 * (term_p.sum(axis=1) + term_q.sum(axis=1)), 0.0, 1.0)
    return out


def _build_device_support_matrix(
    per_device: dict[str, dict],
    device_index: dict[str, int],
    n_devices: int,
    prefix: str,
    support_vocab: list[str],
) -> np.ndarray:
    """Build dense (n_devices, len(support)+1) matrix mapping raw device features onto fixed support + __OOV__."""
    col_of = {k: i for i, k in enumerate(support_vocab)}
    oov_col = len(support_vocab)
    mat = np.zeros((n_devices, oov_col + 1), dtype=float)
    for dev, fmap in per_device.items():
        r = device_index.get(dev)
        if r is None:
            continue
        for key, val in fmap.items():
            if key[0] == prefix:
                c = col_of.get(key[1], oov_col)
                mat[r, c] += float(val)
    return mat


def _basic_bootstrap_interval(point: float, boot_draws: np.ndarray, confidence: float = 0.95) -> list[float] | None:
    """Predeclared basic paired interval: [2*d - q_{1-alpha/2}, 2*d - q_{alpha/2}]."""
    finite = boot_draws[np.isfinite(boot_draws)]
    if finite.size == 0:
        return None
    alpha = 1.0 - confidence
    lo_q = float(np.quantile(finite, alpha / 2.0))
    hi_q = float(np.quantile(finite, 1.0 - alpha / 2.0))
    return [float(2.0 * point - hi_q), float(2.0 * point - lo_q)]


def compute_paired_contrasts_with_bootstrap(
    fold_records: list[dict[str, Any]],
    *,
    draws: int = 1000,
    seed: int = 701,
    confidence: float = 0.95,
    individual_smoothing: float = 1e-6,
    group_smoothing: float = 0.0,
    timing_min_complete: int = 5,
    timing_directions: int = 128,
    timing_seed: int = 271,
) -> dict[str, Any]:
    """Compute paired contrasts (shape: B4 - Group, group: Individual - Group, timing: Shuffled - Group)
    with whole-device + paired-seed cluster bootstrap.

    Each element of fold_records corresponds to ONE eligible (region, eval_week, train_arm, eval_arm) fold:
      {
        "region": str,
        "eval_week": str,
        "train_arm": str,
        "eval_arm": str,
        "individual_support": list[str],
        "group_support": list[str],
        "real_feat": dict,  # from extract_region_features
        "seeds": {
           seed_int: {
              "B4": sim_feat_or_None,
              "Ours-Individual": sim_feat_or_None,
              "Ours-Group": sim_feat_or_None,
              "Ours-Shuffled": sim_feat_or_None,
              "scores": {method: score_dict_or_None},
           }
        }
      }
    """
    if not fold_records:
        return {
            "method": "paired_basic_cluster",
            "confidence": confidence,
            "draws": draws,
            "seed": seed,
            "conditional_on": "fitted models, fixed support, static scene, and realized detector",
            "folds": [],
            "buildings": {},
            "pooled": {},
        }

    rng = np.random.default_rng(seed)

    # 1. Assign ONE global whole-device resample weight vector per real (eval_arm, device_id)
    #    reused identically across ALL weeks, regions, and methods!
    real_devices_by_arm: dict[str, set[str]] = {"A": set(), "B": set()}
    for fr in fold_records:
        arm = fr["eval_arm"]
        rf = fr["real_feat"]
        real_devices_by_arm[arm].update(rf.get("devices") or ())

    arm_dev_list = {arm: sorted(devs) for arm, devs in real_devices_by_arm.items()}
    arm_dev_idx = {arm: {d: i for i, d in enumerate(devs)} for arm, devs in arm_dev_list.items()}
    arm_weights: dict[str, np.ndarray] = {}
    for arm in ("A", "B"):
        n_d = len(arm_dev_list[arm])
        if n_d > 0 and draws > 0:
            arm_weights[arm] = rng.multinomial(n_d, np.full(n_d, 1.0 / n_d), size=draws).astype(float)
        else:
            arm_weights[arm] = np.zeros((draws, n_d), dtype=float)

    # 2. For each fold, draw paired simulation-seed cluster weights shared across ALL methods!
    fold_results: list[dict[str, Any]] = []
    contrast_specs = [
        ("shape", "B4", "Ours-Group", "motif", "individual_support", individual_smoothing),
        ("group", "Ours-Individual", "Ours-Group", "gseq", "group_support", group_smoothing),
    ]

    # Store per-fold point estimates and bootstrap vectors for hierarchical aggregation
    fold_boot: dict[str, list[tuple[str, float | None, np.ndarray]]] = {
        "shape": [],
        "group": [],
        "timing": [],
    }

    for fr in fold_records:
        region = fr["region"]
        eval_week = fr["eval_week"]
        train_arm = fr["train_arm"]
        eval_arm = fr["eval_arm"]
        rf = fr["real_feat"]
        seed_keys = sorted(fr["seeds"].keys())
        n_seeds = len(seed_keys)
        seed_weights = (
            rng.multinomial(n_seeds, np.full(n_seeds, 1.0 / n_seeds), size=draws).astype(float) / n_seeds
            if (n_seeds > 0 and draws > 0)
            else np.zeros((draws, n_seeds), dtype=float)
        )

        # Real device matrix indexing for this fold's eval_arm
        dev_idx = arm_dev_idx[eval_arm]
        n_arm_devs = len(arm_dev_list[eval_arm])
        w_real = arm_weights[eval_arm]  # (draws, n_arm_devs)

        fold_entry: dict[str, Any] = {
            "region": region,
            "eval_week": eval_week,
            "train_arm": train_arm,
            "eval_arm": eval_arm,
            "n_seeds": n_seeds,
            "contrasts": {},
        }

        # Shape and Group contrasts via fast sparse/matrix bootstrap
        for cname, left_m, right_m, feat_prefix, supp_field, smooth in contrast_specs:
            supp = fr[supp_field]
            # Build real weighted distribution across all draws: (draws, K+1)
            real_dev_dict = rf["per_device_indiv"] if feat_prefix == "motif" else rf["per_device_group"]
            if n_arm_devs > 0 and draws > 0:
                M_real = _build_device_support_matrix(real_dev_dict, dev_idx, n_arm_devs, feat_prefix, supp)
                # Keep only columns touched by real or any sim method or use full fixed support (fast matmul!)
                real_boot_vecs = w_real @ M_real  # (draws, K+1)
            else:
                real_boot_vecs = np.zeros((draws, len(supp) + 1), dtype=float)

            seed_deltas: list[float | None] = []
            seed_boot_deltas = np.full((draws, n_seeds), np.nan, dtype=float)
            valid_pairs = 0

            for s_pos, s_val in enumerate(seed_keys):
                sdata = fr["seeds"][s_val]
                f_left = sdata.get(left_m)
                f_right = sdata.get(right_m)
                if f_left is None or f_right is None:
                    seed_deltas.append(None)
                    continue

                raw_field = "motifs_all" if feat_prefix == "motif" else "group_seq_all"
                d_left = fixed_support_jsd(f_left[raw_field], rf[raw_field], supp, smoothing=smooth)["value"]
                d_right = fixed_support_jsd(f_right[raw_field], rf[raw_field], supp, smoothing=smooth)["value"]
                if d_left is None or d_right is None:
                    seed_deltas.append(None)
                    continue
                delta = float(d_left - d_right)
                seed_deltas.append(delta)
                valid_pairs += 1

                if draws > 0:
                    # Each simulation seed's weekly population stays intact (paired seed resampling!)
                    col_of = {k: i for i, k in enumerate(supp)}
                    oov_c = len(supp)
                    v_l = np.zeros(oov_c + 1, dtype=float)
                    for k, cnt in f_left[raw_field].items():
                        v_l[col_of.get(k, oov_c)] += float(cnt)
                    v_r = np.zeros(oov_c + 1, dtype=float)
                    for k, cnt in f_right[raw_field].items():
                        v_r[col_of.get(k, oov_c)] += float(cnt)
                    bl = _fast_jsd_matrix(np.broadcast_to(v_l, real_boot_vecs.shape), real_boot_vecs, smooth)
                    br = _fast_jsd_matrix(np.broadcast_to(v_r, real_boot_vecs.shape), real_boot_vecs, smooth)
                    seed_boot_deltas[:, s_pos] = bl - br

            defined_deltas = [x for x in seed_deltas if x is not None]
            fold_mean = float(np.mean(defined_deltas)) if len(defined_deltas) == n_seeds and n_seeds > 0 else (
                float(np.mean(defined_deltas)) if defined_deltas else None
            )
            # Paired seed bootstrap average per draw
            if draws > 0 and defined_deltas:
                # Re-normalize seed_weights over defined seeds per draw
                valid_mask = np.isfinite(seed_boot_deltas)
                w_eff = np.where(valid_mask, seed_weights, 0.0)
                w_sum = w_eff.sum(axis=1)
                fold_bvec = np.where(
                    w_sum > 0,
                    np.nansum(w_eff * np.where(valid_mask, seed_boot_deltas, 0.0), axis=1) / np.where(w_sum > 0, w_sum, 1.0),
                    np.nan,
                )
            else:
                fold_bvec = np.full(draws, np.nan, dtype=float)

            fold_entry["contrasts"][cname] = {
                "left_method": left_m,
                "right_method": right_m,
                "valid_seed_pairs": valid_pairs,
                "planned_seed_pairs": n_seeds,
                "complete_pairs": valid_pairs == n_seeds and n_seeds > 0,
                "point_delta": fold_mean,
                "seed_deltas": seed_deltas,
                "seed_std": float(np.std(defined_deltas, ddof=1)) if len(defined_deltas) >= 2 else None,
                "ci_95": _basic_bootstrap_interval(fold_mean, fold_bvec, confidence) if fold_mean is not None else None,
            }
            fold_boot[cname].append((region, fold_mean, fold_bvec))

        # Timing contrast: slicedW1(Ours-Shuffled, real) - slicedW1(Ours-Group, real) on common eligible keys!
        t_seed_deltas: list[float | None] = []
        t_valid = 0
        for s_pos, s_val in enumerate(seed_keys):
            sdata = fr["seeds"][s_val]
            f_shuf = sdata.get("Ours-Shuffled")
            f_grp = sdata.get("Ours-Group")
            if f_shuf is None or f_grp is None:
                t_seed_deltas.append(None)
                continue
            # Use common keys with >= timing_min_complete complete vectors across real, Group, AND Shuffled for fair paired contrast
            r_vecs = rf["timing_vectors"]
            g_vecs = f_grp["timing_vectors"]
            s_vecs = f_shuf["timing_vectors"]
            common_k = {
                k for k in (set(r_vecs) & set(g_vecs) & set(s_vecs))
                if len(r_vecs[k]) >= timing_min_complete and len(g_vecs[k]) >= timing_min_complete and len(s_vecs[k]) >= timing_min_complete
            }
            if not common_k:
                t_seed_deltas.append(None)
                continue
            sc_shuf = timing_ablation_score(
                s_vecs,
                r_vecs,
                min_complete=timing_min_complete,
                n_directions=timing_directions,
                direction_seed=timing_seed,
                common_keys_override=common_k,
            )["value"]
            sc_grp = timing_ablation_score(
                g_vecs,
                r_vecs,
                min_complete=timing_min_complete,
                n_directions=timing_directions,
                direction_seed=timing_seed,
                common_keys_override=common_k,
            )["value"]
            if sc_shuf is None or sc_grp is None:
                t_seed_deltas.append(None)
                continue
            t_seed_deltas.append(float(sc_shuf - sc_grp))
            t_valid += 1

        t_def = [x for x in t_seed_deltas if x is not None]
        t_mean = float(np.mean(t_def)) if t_def else None
        # Paired seed bootstrap for timing delta (keeping seed population intact)
        if draws > 0 and t_def:
            t_arr = np.array([x if x is not None else np.nan for x in t_seed_deltas], dtype=float)
            vm = np.isfinite(t_arr)[None, :]
            we = np.where(vm, seed_weights, 0.0)
            ws = we.sum(axis=1)
            t_bvec = np.where(
                ws > 0,
                np.sum(we * np.where(vm, t_arr[None, :], 0.0), axis=1) / np.where(ws > 0, ws, 1.0),
                np.nan,
            )
        else:
            t_bvec = np.full(draws, np.nan, dtype=float)

        fold_entry["contrasts"]["timing"] = {
            "left_method": "Ours-Shuffled",
            "right_method": "Ours-Group",
            "valid_seed_pairs": t_valid,
            "planned_seed_pairs": n_seeds,
            "complete_pairs": t_valid == n_seeds and n_seeds > 0,
            "point_delta": t_mean,
            "seed_deltas": t_seed_deltas,
            "seed_std": float(np.std(t_def, ddof=1)) if len(t_def) >= 2 else None,
            "ci_95": _basic_bootstrap_interval(t_mean, t_bvec, confidence) if t_mean is not None else None,
        }
        fold_boot["timing"].append((region, t_mean, t_bvec))
        fold_results.append(fold_entry)

    # 3. Hierarchical aggregation: mean over weeks & directions within a building -> equal weight across buildings!
    buildings_out: dict[str, dict[str, Any]] = defaultdict(dict)
    pooled_out: dict[str, Any] = {}

    for cname in ("shape", "group", "timing"):
        by_bldg: dict[str, list[tuple[float | None, np.ndarray]]] = defaultdict(list)
        for region, fmean, fbvec in fold_boot[cname]:
            by_bldg[region].append((fmean, fbvec))

        bldg_means: dict[str, float] = {}
        bldg_bvecs: dict[str, np.ndarray] = {}
        for bldg in sorted(by_bldg):
            items = by_bldg[bldg]
            vals = [m for m, _ in items if m is not None]
            if vals:
                bm = float(np.mean(vals))
                bstack = np.vstack([bv for m, bv in items if m is not None])
                with np.errstate(invalid="ignore"):
                    bbv = np.nanmean(bstack, axis=0)
                bldg_means[bldg] = bm
                bldg_bvecs[bldg] = bbv
                buildings_out[bldg][cname] = {
                    "mean_delta": bm,
                    "median_fold_delta": float(median(vals)),
                    "positive_folds": sum(1 for x in vals if x > 0),
                    "total_defined_folds": len(vals),
                    "total_folds": len(items),
                    "ci_95": _basic_bootstrap_interval(bm, bbv, confidence),
                }
            else:
                buildings_out[bldg][cname] = {
                    "mean_delta": None,
                    "median_fold_delta": None,
                    "positive_folds": 0,
                    "total_defined_folds": 0,
                    "total_folds": len(items),
                    "ci_95": None,
                }

        if bldg_means:
            pooled_mean = float(np.mean(list(bldg_means.values())))
            if draws > 0:
                with np.errstate(invalid="ignore"):
                    pooled_bvec = np.nanmean(np.vstack([bldg_bvecs[b] for b in sorted(bldg_means)]), axis=0)
            else:
                pooled_bvec = np.zeros(0, dtype=float)
            all_fold_vals = [m for _, m, _ in fold_boot[cname] if m is not None]
            # Leave-one-building-out pooled estimates
            lobo: dict[str, float | None] = {}
            for drop_b in sorted(bldg_means):
                rem = [v for b, v in bldg_means.items() if b != drop_b]
                lobo[f"without_{drop_b}"] = float(np.mean(rem)) if rem else None
            pooled_out[cname] = {
                "pooled_mean_delta": pooled_mean,
                "pooled_median_building_delta": float(median(list(bldg_means.values()))),
                "pooled_median_fold_delta": float(median(all_fold_vals)) if all_fold_vals else None,
                "ci_95": _basic_bootstrap_interval(pooled_mean, pooled_bvec, confidence),
                "buildings_represented": len(bldg_means),
                "buildings_positive": sum(1 for v in bldg_means.values() if v > 0),
                "folds_positive": sum(1 for v in all_fold_vals if v > 0),
                "folds_defined": len(all_fold_vals),
                "folds_total": len(fold_boot[cname]),
                "leave_one_building_out": lobo,
                "valid_bootstrap_draws": int(np.sum(np.isfinite(pooled_bvec))),
            }
        else:
            pooled_out[cname] = {
                "pooled_mean_delta": None,
                "ci_95": None,
                "buildings_represented": 0,
                "buildings_positive": 0,
                "folds_defined": 0,
                "folds_total": len(fold_boot[cname]),
            }

    return {
        "method": "paired_basic_cluster",
        "confidence": confidence,
        "draws": draws,
        "seed": seed,
        "conditional_on": "fitted models, fixed support, static scene, and realized detector",
        "folds": fold_results,
        "buildings": dict(buildings_out),
        "pooled": pooled_out,
    }
