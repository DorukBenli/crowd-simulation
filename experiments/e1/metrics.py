"""Fixed-support region-R feature extraction, exact scoring metrics, and volume/support ledgers (M3 / T-014)."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

import numpy as np

from crowd_simulation.retarget import motif_library, pilot_metrics, timing

from .contracts import BIN_MINUTES, DAY_BINS, PLACE_TYPES, day_class
from .formation import structural_key_of_segments
from .sabanci_scene import region_zones

OOV_KEY = "__OOV__"
OCCUPANCY_MINUTES_GRID = tuple(range(0, 1440, BIN_MINUTES))  # 0, 5, ..., 1435


def extract_region_features(
    days: list[dict[str, Any]],
    groups: list[dict[str, Any]],
    scene: dict[str, Any],
    region: str,
    *,
    group_structural_support: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Extract campus-detected, region-R-filtered features with per-device attribution for cluster bootstrap.

    Never clips trajectories before window enumeration (preserving boundary transitions).
    """
    r_zones = region_zones(scene, region)
    r_places = {pid for pid, zid in scene["place_to_zone"].items() if zid in r_zones}
    supp_set = set(group_structural_support or ())

    # Per-device feature counters (so cluster bootstrap can weight whole devices cleanly!)
    per_device_indiv: dict[str, Counter] = defaultdict(Counter)
    per_device_occ: dict[str, dict[str, np.ndarray]] = {}
    per_device_group: dict[str, Counter] = defaultdict(Counter)

    # Aggregate totals
    total_active_in_r_days = 0
    active_in_r_by_day: Counter = Counter()
    in_r_device_minutes = 0
    total_motifs_all = Counter()
    total_motifs_all_in_r = Counter()
    total_motifs_crossing = Counter()
    total_motifs_by_type: dict[str, Counter] = defaultdict(Counter)
    total_dwell_overall = Counter()
    total_dwell_by_type: dict[str, Counter] = defaultdict(Counter)
    total_occ_all = np.zeros(DAY_BINS, dtype=float)
    total_occ_weekday = np.zeros(DAY_BINS, dtype=float)
    total_occ_weekend = np.zeros(DAY_BINS, dtype=float)
    total_occ_by_type: dict[str, np.ndarray] = {t: np.zeros(DAY_BINS, dtype=float) for t in PLACE_TYPES}
    trans_kind_counts = Counter()
    od_type_flows = Counter()

    def _dev_occ(dev_id: str) -> dict[str, np.ndarray]:
        d = per_device_occ.get(dev_id)
        if d is None:
            d = {
                "all": np.zeros(DAY_BINS, dtype=float),
                "weekday": np.zeros(DAY_BINS, dtype=float),
                "weekend": np.zeros(DAY_BINS, dtype=float),
            }
            per_device_occ[dev_id] = d
        return d

    # 1. Individual day records (unclipped spans!)
    for day_rec in days:
        dev = str(day_rec["id"])
        d_idx = int(day_rec["day"])
        dcls = day_class(d_idx)
        touched_r_today = False
        dev_f = per_device_indiv[dev]

        for span in day_rec["spans"]:
            # Enumerate 2-4-stop windows on the FULL unclipped span
            stays_for_motif = [(s["place"], int(s["start_bin"]), int(s["end_bin"])) for s in span]
            types_map = {s["place"]: s["type"] for s in span}
            for mkey, start_i, stop_i in motif_library.occurrences(stays_for_motif, types_map):
                win = span[start_i:stop_i]
                in_r_flags = [s["place"] in r_places for s in win]
                if not any(in_r_flags):
                    continue
                mid = motif_library.motif_id(mkey)
                is_all_in_r = all(in_r_flags)
                first_r_stop = next(s for s, flag in zip(win, in_r_flags) if flag)
                first_r_type = first_r_stop["type"]

                total_motifs_all[mid] += 1
                dev_f[("motif", mid)] += 1
                if is_all_in_r:
                    total_motifs_all_in_r[mid] += 1
                    dev_f[("motif_all_in_r", mid)] += 1
                else:
                    total_motifs_crossing[mid] += 1
                    dev_f[("motif_crossing", mid)] += 1
                total_motifs_by_type[first_r_type][mid] += 1
                dev_f[("motif_type", first_r_type, mid)] += 1

            # Transitions touching R (in / out / internal + directed type pairs)
            for a, b in zip(span, span[1:]):
                a_in = a["place"] in r_places
                b_in = b["place"] in r_places
                if a_in or b_in:
                    kind = "internal" if (a_in and b_in) else ("in" if b_in else "out")
                    trans_kind_counts[kind] += 1
                    od_type_flows[(a["type"], b["type"])] += 1
                    dev_f[("od", (a["type"], b["type"]))] += 1

            # Stays strictly inside R -> dwell (with outside-R context!) and occupancy
            for i, stay in enumerate(span):
                if stay["place"] not in r_places:
                    continue
                touched_r_today = True
                sb, eb = int(stay["start_bin"]), int(stay["end_bin"])
                dur_bins = eb - sb
                mins = dur_bins * BIN_MINUTES
                in_r_device_minutes += mins
                dev_f[("in_r_minutes",)] += mins

                docc = _dev_occ(dev)
                docc["all"][sb:eb] += 1.0
                docc[dcls][sb:eb] += 1.0
                total_occ_all[sb:eb] += 1.0
                if dcls == "weekday":
                    total_occ_weekday[sb:eb] += 1.0
                else:
                    total_occ_weekend[sb:eb] += 1.0
                total_occ_by_type[stay["type"]][sb:eb] += 1.0

                # Observed start requires preceding observed stay in the full unclipped span!
                left_obs = stay.get("left_reason") == "observed" if "left_reason" in stay else (i > 0)
                right_obs = stay.get("right_reason") == "observed" if "right_reason" in stay else (i < len(span) - 1)
                if left_obs:
                    # Cap dwell bins at 6 (30 min horizon) preserving event indicator
                    db = min(dur_bins, 6)
                    ev_obs = bool(right_obs) and (dur_bins <= 6)
                    if dur_bins >= 6:
                        # Still at risk at t=30 min horizon -> right-censored at horizon!
                        ev_obs = False
                    total_dwell_overall[(db * BIN_MINUTES, ev_obs)] += 1
                    total_dwell_by_type[stay["type"]][(db * BIN_MINUTES, ev_obs)] += 1
                    dev_f[("dwell", "overall", db * BIN_MINUTES, ev_obs)] += 1
                    dev_f[("dwell", stay["type"], db * BIN_MINUTES, ev_obs)] += 1

        if touched_r_today:
            total_active_in_r_days += 1
            active_in_r_by_day[d_idx] += 1
            dev_f[("active_in_r_days",)] += 1

    # 2. Group tracks touching R (included ONCE per track, fractional equal attribution to represented members!)
    group_seq_all = Counter()
    group_seq_all_in_r = Counter()
    group_seq_crossing = Counter()
    group_sizes = Counter()
    group_lifetimes = Counter()  # (minutes, observed_end)
    group_stats = Counter()
    timing_vectors_by_key: dict[str, list[tuple[float, ...]]] = defaultdict(list)
    timing_vectors_with_members: dict[str, list[tuple[tuple[float, ...], tuple[str, ...]]]] = defaultdict(list)

    for g in groups:
        segs = g["segments"]
        in_r_idxs = [i for i, s in enumerate(segs) if s["place_id"] in r_zones]
        if not in_r_idxs:
            continue

        group_stats["tracks_touching_r"] += 1
        all_in_r = len(in_r_idxs) == len(segs)
        if all_in_r:
            group_stats["tracks_all_in_r"] += 1
        else:
            group_stats["tracks_crossing"] += 1

        # Earliest length-4 contiguous block containing the first in-R segment (plan.md 7.1)
        if len(segs) <= 4:
            block = segs
            truncated = False
        else:
            first_r = in_r_idxs[0]
            s0 = min(max(0, first_r - 3), len(segs) - 4)
            block = segs[s0 : s0 + 4]
            truncated = True
            group_stats["tracks_truncated"] += 1

        gkey, _, _, _ = structural_key_of_segments(block)
        group_seq_all[gkey] += 1
        if all_in_r:
            group_seq_all_in_r[gkey] += 1
        else:
            group_seq_crossing[gkey] += 1

        size_val = int(block[0]["size"])
        group_sizes[size_val] += 1
        life_min = (int(g["end_bin"]) - int(g["start_bin"])) * BIN_MINUTES
        obs_end = not bool(g["censored"]["end"])
        group_lifetimes[(life_min, obs_end)] += 1

        obs_start = not bool(g["censored"]["start"])
        if obs_start:
            group_stats["observed_starts"] += 1
        for ev in g.get("membership_events") or ():
            if ev["type"] in ("join", "leave"):
                group_stats[f"events_{ev['type']}"] += len(ev.get("roles") or ())
        if len(block) >= 2 and gkey in supp_set:
            group_stats["supported_multi_segment_tracks"] += 1

        # Fractional attribution equally across represented members of the track
        role_to_key = dict(zip(g["roles"], g["_keys"]))
        rep_members = tuple(sorted({role_to_key[r] for s in segs for r in s["present"] if r in role_to_key}))
        if not rep_members:
            rep_members = tuple(sorted(set(g["_keys"])))
        weight = 1.0 / max(1, len(rep_members))
        for m in rep_members:
            dg = per_device_group[m]
            dg[("gseq", gkey)] += weight
            dg[("gsize", size_val)] += weight
            dg[("glife", life_min, obs_end)] += weight
            dg[("gcount",)] += weight

        # Complete multi-segment duration vectors for timing ablation (2..4 segments, uncensored!)
        if 2 <= len(block) <= 4 and (not g["censored"]["start"]) and (not any(s.get("censored", False) for s in block)):
            if not supp_set or gkey in supp_set:
                vec = tuple(float(s["minutes"]) for s in block)
                timing_vectors_by_key[gkey].append(vec)
                timing_vectors_with_members[gkey].append((vec, rep_members))

    # Compact per-device representation for whole-device cluster bootstrap
    all_devs = sorted(set(per_device_indiv) | set(per_device_occ) | set(per_device_group))
    groups_per_100 = (
        100.0 * group_stats["tracks_touching_r"] / total_active_in_r_days
        if total_active_in_r_days > 0
        else None
    )

    return {
        "region": region,
        "devices": all_devs,
        "per_device_indiv": dict(per_device_indiv),
        "per_device_occ": per_device_occ,
        "per_device_group": dict(per_device_group),
        "volume": {
            "active_in_r_device_days": total_active_in_r_days,
            "active_in_r_by_day": {str(d): int(active_in_r_by_day.get(d, 0)) for d in range(7)},
            "empty_in_r_days": sum(1 for d in range(7) if active_in_r_by_day.get(d, 0) == 0),
            "in_r_device_minutes": in_r_device_minutes,
            "primary_window_count": int(sum(total_motifs_all.values())),
            "primary_window_all_in_r": int(sum(total_motifs_all_in_r.values())),
            "primary_window_crossing": int(sum(total_motifs_crossing.values())),
            "detected_group_count": int(group_stats["tracks_touching_r"]),
            "detected_groups_per_100_active_in_r_device_days": round(groups_per_100, 4) if groups_per_100 is not None else None,
        },
        "motifs_all": dict(total_motifs_all),
        "motifs_all_in_r": dict(total_motifs_all_in_r),
        "motifs_crossing": dict(total_motifs_crossing),
        "motifs_by_type": {t: dict(c) for t, c in total_motifs_by_type.items()},
        "dwell_overall": dict(total_dwell_overall),
        "dwell_by_type": {t: dict(c) for t, c in total_dwell_by_type.items()},
        "occupancy_all": total_occ_all.tolist(),
        "occupancy_weekday": total_occ_weekday.tolist(),
        "occupancy_weekend": total_occ_weekend.tolist(),
        "occupancy_by_type": {t: arr.tolist() for t, arr in total_occ_by_type.items()},
        "transitions_kind": dict(trans_kind_counts),
        "od_type_flows": {f"{a}|{b}": int(v) for (a, b), v in sorted(od_type_flows.items())},
        "group_seq_all": dict(group_seq_all),
        "group_seq_all_in_r": dict(group_seq_all_in_r),
        "group_seq_crossing": dict(group_seq_crossing),
        "group_sizes": {int(k): int(v) for k, v in sorted(group_sizes.items())},
        "group_lifetimes": dict(group_lifetimes),
        "group_stats": dict(group_stats),
        "timing_vectors": {k: list(v) for k, v in sorted(timing_vectors_by_key.items())},
        "timing_vectors_with_members": {k: list(v) for k, v in sorted(timing_vectors_with_members.items())},
    }


def map_counts_to_fixed_support(counts: dict[str, float], support_vocab: list[str] | tuple[str, ...]) -> tuple[dict[str, float], float]:
    """Map raw counts strictly onto support_vocab + [__OOV__]. Returns (mapped_counts, oov_share)."""
    supp_set = set(support_vocab)
    mapped: dict[str, float] = {}
    oov = 0.0
    total = 0.0
    for k, v in counts.items():
        fv = float(v)
        if fv <= 0:
            continue
        total += fv
        if k in supp_set:
            mapped[k] = mapped.get(k, 0.0) + fv
        else:
            oov += fv
    if oov > 0:
        mapped[OOV_KEY] = oov
    oov_share = (oov / total) if total > 0 else 0.0
    return mapped, oov_share


def fixed_support_jsd(
    left_counts: dict[str, float],
    right_counts: dict[str, float],
    support_vocab: list[str] | tuple[str, ...],
    *,
    smoothing: float = 1e-6,
) -> dict[str, Any]:
    """Compute base-2 JSD on fixed training vocabulary + __OOV__ with explicit null semantics and OOV mass."""
    full_support = tuple(support_vocab) + (OOV_KEY,)
    l_map, l_oov = map_counts_to_fixed_support(left_counts, support_vocab)
    r_map, r_oov = map_counts_to_fixed_support(right_counts, support_vocab)
    l_mass = float(sum(l_map.values()))
    r_mass = float(sum(r_map.values()))
    if l_mass <= 0.0 or r_mass <= 0.0:
        reason = "both_empty" if (l_mass <= 0 and r_mass <= 0) else ("sim_empty" if l_mass <= 0 else "real_empty")
        return {
            "value": None,
            "null_reason": reason,
            "left_mass": l_mass,
            "right_mass": r_mass,
            "left_oov_share": l_oov if l_mass > 0 else None,
            "right_oov_share": r_oov if r_mass > 0 else None,
        }
    val = pilot_metrics.motif_shape_jsd(l_map, r_map, support=full_support, smoothing=smoothing)
    return {
        "value": float(val) if val is not None else None,
        "null_reason": None if val is not None else "undefined_jsd",
        "left_mass": l_mass,
        "right_mass": r_mass,
        "left_oov_share": round(l_oov, 6),
        "right_oov_share": round(r_oov, 6),
    }


def _weighted_km_w1(left_counts: dict[tuple[int, bool], float], right_counts: dict[tuple[int, bool], float], horizon_min: float) -> tuple[float | None, str | None]:
    """Kaplan-Meier survival L1 distance up to horizon_min supporting fractional weights cleanly."""
    def _steps(counts: dict[tuple[int, bool], float]) -> dict[float, float] | None:
        by_t: dict[float, list[float]] = defaultdict(lambda: [0.0, 0.0])  # [events, total]
        at_risk = 0.0
        for (mins, ev_obs), w in counts.items():
            fw = float(w)
            if fw <= 0:
                continue
            by_t[float(mins)][0] += fw if ev_obs else 0.0
            by_t[float(mins)][1] += fw
            at_risk += fw
        if at_risk <= 0.0:
            return None
        surv = 1.0
        steps = {0.0: surv}
        for t in sorted(by_t):
            if t >= horizon_min:
                return steps
            dep, tot = by_t[t]
            if dep > 0 and at_risk > 0:
                surv *= max(0.0, (at_risk - dep) / at_risk)
                steps[t] = surv
            at_risk -= tot
        return steps if surv <= 1e-12 else None

    if not left_counts or not right_counts:
        return None, "empty_dwell_sample"
    ls, rs = _steps(left_counts), _steps(right_counts)
    if ls is None or rs is None:
        return None, "unidentified_km_tail_before_horizon"
    knots = sorted(set(ls.keys()) | set(rs.keys()) | {float(horizon_min)})
    lv = rv = 1.0
    area = 0.0
    for a, b in zip(knots, knots[1:]):
        lv = ls.get(a, lv)
        rv = rs.get(a, rv)
        area += abs(lv - rv) * (b - a)
    return float(area), None


def discrete_w1(left_counts: dict[int, float], right_counts: dict[int, float]) -> tuple[float | None, str | None]:
    """Exact 1D Wasserstein distance between discrete count distributions (e.g., group size in devices)."""
    lm = float(sum(left_counts.values()))
    rm = float(sum(right_counts.values()))
    if lm <= 0 or rm <= 0:
        return None, "empty_distribution"
    vals = sorted(set(left_counts.keys()) | set(right_counts.keys()))
    if len(vals) == 1:
        return 0.0, None
    lc = rc = 0.0
    area = 0.0
    for a, b in zip(vals, vals[1:]):
        lc += float(left_counts.get(a, 0.0)) / lm
        rc += float(right_counts.get(a, 0.0)) / rm
        area += abs(lc - rc) * float(b - a)
    return float(area), None


def occupancy_metrics(sim_prof: list[float], real_prof: list[float]) -> dict[str, Any]:
    s = np.asarray(sim_prof, dtype=float)
    r = np.asarray(real_prof, dtype=float)
    sm, rm = float(s.sum()), float(r.sum())
    if sm <= 0 or rm <= 0:
        return {
            "w1_min": None,
            "null_reason": "empty_occupancy_profile",
            "nrmse": None,
            "peak_sim_min": None,
            "peak_real_min": None,
            "peak_diff_min": None,
            "sim_device_minutes": sm * BIN_MINUTES,
            "real_device_minutes": rm * BIN_MINUTES,
        }
    w1 = pilot_metrics.occupancy_w1(OCCUPANCY_MINUTES_GRID, s.tolist(), r.tolist())
    rmse = float(np.sqrt(np.mean((s - r) ** 2)))
    mean_r = float(r.mean())
    nrmse = (rmse / mean_r) if mean_r > 0 else None
    peak_s = int(np.argmax(s)) * BIN_MINUTES
    peak_r = int(np.argmax(r)) * BIN_MINUTES
    return {
        "w1_min": float(w1) if w1 is not None else None,
        "null_reason": None if w1 is not None else "undefined_occupancy_w1",
        "nrmse": float(nrmse) if nrmse is not None else None,
        "peak_sim_min": peak_s,
        "peak_real_min": peak_r,
        "peak_diff_min": abs(peak_s - peak_r),
        "sim_device_minutes": sm * BIN_MINUTES,
        "real_device_minutes": rm * BIN_MINUTES,
    }


def timing_ablation_score(
    sim_vectors_by_key: dict[str, list[tuple[float, ...]]],
    real_vectors_by_key: dict[str, list[tuple[float, ...]]],
    *,
    min_complete: int = 5,
    n_directions: int = 128,
    direction_seed: int = 271,
    common_keys_override: set[str] | None = None,
) -> dict[str, Any]:
    """Real-weighted sliced W1 across supported 2-4-segment keys with >= min_complete vectors on each side."""
    # Pre-generate fixed unit directions per dimension (2, 3, 4)
    dirs_by_dim = {
        dim: timing.unit_directions(dim, count=n_directions, seed=direction_seed + dim)
        for dim in (2, 3, 4)
    }

    real_eligible = {k: v for k, v in real_vectors_by_key.items() if len(v) >= min_complete}
    sim_eligible = {k: v for k, v in sim_vectors_by_key.items() if len(v) >= min_complete}
    if common_keys_override is not None:
        common = sorted(k for k in common_keys_override if k in real_eligible and k in sim_eligible)
    else:
        common = sorted(set(real_eligible) & set(sim_eligible))

    total_real_complete = sum(len(v) for v in real_vectors_by_key.values())
    total_sim_complete = sum(len(v) for v in sim_vectors_by_key.values())
    matched_real = 0
    matched_sim = 0
    weighted_sum = 0.0
    per_key: dict[str, float] = {}

    for k in common:
        rv = real_eligible[k]
        sv = sim_eligible[k]
        dim = len(rv[0])
        if dim not in dirs_by_dim or len(sv[0]) != dim:
            continue
        d_val = timing.sliced_w1(rv, sv, dirs_by_dim[dim])
        per_key[k] = float(d_val)
        weighted_sum += len(rv) * float(d_val)
        matched_real += len(rv)
        matched_sim += len(sv)

    if matched_real <= 0:
        return {
            "value": None,
            "null_reason": "no_common_supported_timing_keys_above_floor",
            "common_keys": 0,
            "real_complete_total": total_real_complete,
            "sim_complete_total": total_sim_complete,
            "matched_real_vectors": 0,
            "matched_sim_vectors": 0,
            "excluded_real_mass": 1.0 if total_real_complete > 0 else None,
            "unmatched_real_keys": len(real_eligible),
            "per_key": {},
        }

    return {
        "value": float(weighted_sum / matched_real),
        "null_reason": None,
        "common_keys": len(per_key),
        "real_complete_total": total_real_complete,
        "sim_complete_total": total_sim_complete,
        "matched_real_vectors": matched_real,
        "matched_sim_vectors": matched_sim,
        "excluded_real_mass": round(1.0 - matched_real / max(1, total_real_complete), 6),
        "unmatched_real_keys": len(set(real_eligible) - set(per_key)),
        "per_key": per_key,
    }


def score_region_pair(
    sim_feat: dict[str, Any],
    real_feat: dict[str, Any],
    *,
    individual_support: list[str],
    group_support: list[str],
    individual_smoothing: float = 1e-6,
    group_smoothing: float = 0.0,
    dwell_horizon_min: float = 30.0,
    group_lifetime_horizon_min: float = 60.0,
    timing_min_complete: int = 5,
    timing_directions: int = 128,
    timing_seed: int = 271,
    common_timing_keys: set[str] | None = None,
) -> dict[str, Any]:
    """Compute the complete E1 metric suite comparing sim_feat (or left real) against real_feat."""
    # 1. Individual motif-shape JSD (overall, all_in_r, crossing, per first-in-R place type)
    primary = fixed_support_jsd(sim_feat["motifs_all"], real_feat["motifs_all"], individual_support, smoothing=individual_smoothing)
    prim_in_r = fixed_support_jsd(sim_feat["motifs_all_in_r"], real_feat["motifs_all_in_r"], individual_support, smoothing=individual_smoothing)
    prim_cross = fixed_support_jsd(sim_feat["motifs_crossing"], real_feat["motifs_crossing"], individual_support, smoothing=individual_smoothing)
    prim_by_type = {
        t: fixed_support_jsd(
            sim_feat["motifs_by_type"].get(t, {}),
            real_feat["motifs_by_type"].get(t, {}),
            individual_support,
            smoothing=individual_smoothing,
        )
        for t in PLACE_TYPES
    }

    # 2. Group shape JSD (unsmoothed on group structural vocabulary + __OOV__), size W1, lifetime W1
    grp_jsd = fixed_support_jsd(sim_feat["group_seq_all"], real_feat["group_seq_all"], group_support, smoothing=group_smoothing)
    grp_in_r = fixed_support_jsd(sim_feat["group_seq_all_in_r"], real_feat["group_seq_all_in_r"], group_support, smoothing=group_smoothing)
    grp_cross = fixed_support_jsd(sim_feat["group_seq_crossing"], real_feat["group_seq_crossing"], group_support, smoothing=group_smoothing)
    grp_size_w1, grp_size_reason = discrete_w1(sim_feat["group_sizes"], real_feat["group_sizes"])
    grp_life_w1, grp_life_reason = _weighted_km_w1(sim_feat["group_lifetimes"], real_feat["group_lifetimes"], group_lifetime_horizon_min)

    # 3. Dwell W1 (overall + per type, 30 min horizon)
    dwell_all, dwell_all_reason = _weighted_km_w1(sim_feat["dwell_overall"], real_feat["dwell_overall"], dwell_horizon_min)
    dwell_by_type = {}
    for t in PLACE_TYPES:
        val, rsn = _weighted_km_w1(sim_feat["dwell_by_type"].get(t, {}), real_feat["dwell_by_type"].get(t, {}), dwell_horizon_min)
        dwell_by_type[t] = {"value": val, "null_reason": rsn}

    # 4. Occupancy W1 (overall, weekday, weekend) + NRMSE + peak
    occ_all = occupancy_metrics(sim_feat["occupancy_all"], real_feat["occupancy_all"])
    occ_wd = occupancy_metrics(sim_feat["occupancy_weekday"], real_feat["occupancy_weekday"])
    occ_we = occupancy_metrics(sim_feat["occupancy_weekend"], real_feat["occupancy_weekend"])

    # 5. Volume ratios (zero real denominator -> null!)
    sv, rv = sim_feat["volume"], real_feat["volume"]
    vol_out: dict[str, Any] = {}
    for k in ("active_in_r_device_days", "in_r_device_minutes", "primary_window_count", "detected_group_count"):
        s_val, r_val = float(sv[k]), float(rv[k])
        vol_out[k] = {
            "sim": s_val,
            "real": r_val,
            "abs_diff": abs(s_val - r_val),
            "ratio": (s_val / r_val) if r_val > 0 else None,
            "null_reason": None if r_val > 0 else "zero_real_denominator",
        }
    vol_out["sim_groups_per_100_active_in_r_days"] = sv["detected_groups_per_100_active_in_r_device_days"]
    vol_out["real_groups_per_100_active_in_r_days"] = rv["detected_groups_per_100_active_in_r_device_days"]
    vol_out["sim_empty_in_r_days"] = sv["empty_in_r_days"]
    vol_out["real_empty_in_r_days"] = rv["empty_in_r_days"]

    # 6. Timing ablation (sliced W1)
    timing_res = timing_ablation_score(
        sim_feat["timing_vectors"],
        real_feat["timing_vectors"],
        min_complete=timing_min_complete,
        n_directions=timing_directions,
        direction_seed=timing_seed,
        common_keys_override=common_timing_keys,
    )

    # 7. Directed type-pair OD distance (1 - CPC on raw counts touching R)
    s_od = {tuple(k.split("|")): float(v) for k, v in sim_feat["od_type_flows"].items()}
    r_od = {tuple(k.split("|")): float(v) for k, v in real_feat["od_type_flows"].items()}
    od_val = pilot_metrics.od_distance(s_od, r_od) if (s_od or r_od) else None

    return {
        "primary_shape_jsd": primary,
        "primary_shape_jsd_all_in_r": prim_in_r,
        "primary_shape_jsd_crossing": prim_cross,
        "primary_shape_jsd_by_type": prim_by_type,
        "group_shape_jsd": grp_jsd,
        "group_shape_jsd_all_in_r": grp_in_r,
        "group_shape_jsd_crossing": grp_cross,
        "group_size_w1": {"value": grp_size_w1, "unit": "devices", "null_reason": grp_size_reason},
        "group_lifetime_w1": {"value": grp_life_w1, "unit": "minutes", "horizon_min": group_lifetime_horizon_min, "null_reason": grp_life_reason},
        "dwell_w1_overall": {"value": dwell_all, "unit": "minutes", "horizon_min": dwell_horizon_min, "null_reason": dwell_all_reason},
        "dwell_w1_by_type": dwell_by_type,
        "occupancy_overall": occ_all,
        "occupancy_weekday": occ_wd,
        "occupancy_weekend": occ_we,
        "volume": vol_out,
        "timing_sliced_w1": timing_res,
        "od_type_distance": {
            "value": float(od_val) if od_val is not None else None,
            "null_reason": None if od_val is not None else "both_od_empty",
            "sim_transitions_kind": sim_feat["transitions_kind"],
            "real_transitions_kind": real_feat["transitions_kind"],
        },
        "group_support_diagnostics": {
            "sim_supported_multi_segment_tracks": int(sim_feat["group_stats"].get("supported_multi_segment_tracks", 0)),
            "real_supported_multi_segment_tracks": int(real_feat["group_stats"].get("supported_multi_segment_tracks", 0)),
            "sim_truncated_tracks": int(sim_feat["group_stats"].get("tracks_truncated", 0)),
            "real_truncated_tracks": int(real_feat["group_stats"].get("tracks_truncated", 0)),
        },
    }
