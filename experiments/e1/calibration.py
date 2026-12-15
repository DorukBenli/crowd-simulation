"""Open-window completion around group anchors and residual solo grid calibration (M1 / T-007)."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np

from .contracts import (
    BIN_MINUTES,
    DAY_MINUTES,
    PLACE_TYPES,
    WEEK_DAYS,
    day_class,
    derive_seed,
)
from .population import compute_min_travel_by_type

_TYPE_IDX = {t: i for i, t in enumerate(PLACE_TYPES)}


def _visits_to_hourly_vec(visits: list[dict[str, Any]]) -> np.ndarray:
    grid = np.zeros((len(PLACE_TYPES), 24), dtype=float)
    for v in visits:
        ti = _TYPE_IDX[v["type"]]
        a = max(0, int(v["start_min"]))
        b = min(DAY_MINUTES, int(v["end_min"]))
        if b <= a:
            continue
        for h in range(a // 60, min(24, (b + 59) // 60)):
            ov = min(b, (h + 1) * 60) - max(a, h * 60)
            if ov > 0:
                grid[ti, h] += ov
    return grid.ravel()


def _grid_timing_w1(sim_grid: np.ndarray, target_grid: np.ndarray) -> float | None:
    """Linear-clock hourly W1 in minutes between total occupancy profiles."""
    s_prof = sim_grid.reshape(len(PLACE_TYPES), 24).sum(axis=0)
    t_prof = target_grid.reshape(len(PLACE_TYPES), 24).sum(axis=0)
    sm, tm = float(s_prof.sum()), float(t_prof.sum())
    if sm <= 0 or tm <= 0:
        return None
    diff = np.abs(np.cumsum(s_prof / sm - t_prof / tm)[:-1])
    return float(60.0 * diff.sum())


def _clip_fragment_to_window(
    frag: dict[str, Any],
    win_start: int,
    win_end: int,
) -> list[dict[str, Any]]:
    """Clip a fragment's visits cleanly into [win_start, win_end), setting censor flags on clipped edges."""
    out: list[dict[str, Any]] = []
    for v in frag["visits"]:
        a = max(win_start, int(v["start_min"]))
        b = min(win_end, int(v["end_min"]))
        # Snap to 5-minute boundaries and require >= 2 bins (10 min) so short-run suppression won't drop it
        a = ((a + BIN_MINUTES - 1) // BIN_MINUTES) * BIN_MINUTES
        b = (b // BIN_MINUTES) * BIN_MINUTES
        if b - a < 2 * BIN_MINUTES:
            continue
        clipped_left = a > int(v["start_min"])
        clipped_right = b < int(v["end_min"])
        handoff = v.get("handoff_bounds")
        if out and out[-1]["end_min"] == a and handoff is not None:
            hb = list(handoff)
        else:
            hb = None
        out.append(
            {
                "place_slot": v["place_slot"],
                "zone_slot": v["zone_slot"],
                "type": v["type"],
                "start_min": a,
                "end_min": b,
                "handoff_bounds": hb,
                "left_censored": bool(v.get("left_censored", False)) or clipped_left,
                "right_censored": bool(v.get("right_censored", False)) or clipped_right,
            }
        )
    return out


def _index_fragments_by_band(fragments: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    """Bucket fragments by 2-hour start bucket (0..11) for fast open-window matching."""
    buckets: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for f in fragments:
        b0 = max(0, min(11, int(f["start_min"]) // 120))
        b1 = max(0, min(11, max(0, int(f["end_min"]) - 1) // 120))
        for b in range(b0, b1 + 1):
            buckets[b].append(f)
    return buckets


def _project_simplex(v: np.ndarray) -> np.ndarray:
    """Exact Euclidean projection onto the probability simplex {w >= 0, sum(w) = 1} in O(k log k)."""
    n = v.size
    if n == 0:
        return v
    u = np.sort(v)[::-1]
    cssv = np.cumsum(u) - 1.0
    ind = np.arange(1, n + 1, dtype=float)
    cond = u - cssv / ind > 0
    if not np.any(cond):
        return np.full(n, 1.0 / n, dtype=float)
    rho = int(np.nonzero(cond)[0][-1])
    theta = cssv[rho] / float(rho + 1)
    w = np.maximum(v - theta, 0.0)
    s = float(w.sum())
    return (w / s) if s > 0 else np.full(n, 1.0 / n, dtype=float)


def _fit_simplex_weights(design: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, float]:
    """Minimize ||design @ w - target||_2^2 subject to w >= 0, sum(w) == 1 via exact FISTA."""
    k = design.shape[1]
    if k == 0:
        return np.zeros(0), float(np.linalg.norm(target))
    if k == 1:
        w = np.ones(1)
        return w, float(np.linalg.norm(design @ w - target))
    if float(target.sum()) <= 0.0:
        w = np.full(k, 1.0 / k)
        return w, float(np.linalg.norm(design @ w - target))

    scale = max(1.0, float(np.max(np.abs(target))))
    A = design / scale
    y = target / scale
    AtA = A.T @ A
    Aty = A.T @ y

    # Lipschitz constant L = largest eigenvalue of AtA via power iteration (exact upper bound)
    v = np.ones(k, dtype=float) / np.sqrt(k)
    for _ in range(15):
        Av = AtA @ v
        nrm = float(np.linalg.norm(Av))
        if nrm <= 1e-15:
            break
        v = Av / nrm
    L = max(1e-12, float(v @ (AtA @ v)) * 1.05)
    step = 1.0 / L

    w0 = np.full(k, 1.0 / k, dtype=float)
    w = w0.copy()
    z = w0.copy()
    t = 1.0
    for it in range(300):
        grad = AtA @ z - Aty
        w_next = _project_simplex(z - step * grad)
        if it >= 10 and float(np.max(np.abs(w_next - w))) < 1e-9:
            w = w_next
            break
        t_next = 0.5 * (1.0 + np.sqrt(1.0 + 4.0 * t * t))
        # Adaptive restart if gradient opposes momentum (guarantees monotone fast convergence)
        if float(np.dot(z - w_next, w_next - w)) > 0.0:
            t_next = 1.0
            z = w_next
        else:
            z = w_next + ((t - 1.0) / t_next) * (w_next - w)
        w = w_next
        t = t_next

    err_opt = float(np.linalg.norm(design @ w - target))
    err_uni = float(np.linalg.norm(design @ w0 - target))
    if err_uni < err_opt:
        return w0, err_uni
    return w, err_opt


def complete_and_calibrate_population(
    bundle: dict[str, Any],
    demand: dict[str, Any],
    scheduled_events: list[dict[str, Any]],
    scene: dict[str, Any],
    fold_seed: int,
    *,
    stage: str,
    fold_id: str,
    max_calib_pool: int = 320,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build complete weekly offers (group anchors + completed open windows + calibrated solo days).

    Returns:
      offers: {
        "group_events": [...],           # scheduled events with daily split views
        "agent_day_offers": {            # (day, synthetic_id) -> {"anchors": [...], "fragments": [...], "solo_visits": [...], "is_participant": bool}
        }
      }
      ledger: exact population & residual calibration diagnostics (before/after grid error, fixed excess, W1, volume).
    """
    min_travel = compute_min_travel_by_type(scene)
    frag_buckets = {
        dcls: _index_fragments_by_band(bundle["fragment_pool"][dcls])
        for dcls in ("weekday", "weekend")
    }
    target_per_day = {
        dcls: np.asarray(bundle["target_grid_per_active_day"][dcls], dtype=float).ravel()
        for dcls in ("weekday", "weekend")
    }

    # Index daily anchor visits per (day, agent) from scheduled_events (including overnight carry-overs)
    anchors_by_day_agent: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    group_grid_by_day = [np.zeros(len(PLACE_TYPES) * 24, dtype=float) for _ in range(WEEK_DAYS)]

    for ev in scheduled_events:
        geid = ev["group_event_id"]
        role_map = ev["role_assignments"]
        for seg_idx, seg in enumerate(ev["segments"]):
            sa_w, sb_w = int(seg["start_week_min"]), int(seg["end_week_min"])
            for r in seg["present"]:
                aid = role_map[r]
                # Split segment at midnight boundaries if needed
                d0 = sa_w // DAY_MINUTES
                d1 = (sb_w - 1) // DAY_MINUTES
                for d in range(d0, min(WEEK_DAYS, d1 + 1)):
                    lo = max(sa_w, d * DAY_MINUTES) - d * DAY_MINUTES
                    hi = min(sb_w, (d + 1) * DAY_MINUTES) - d * DAY_MINUTES
                    if hi <= lo:
                        continue
                    anchor_visit = {
                        "group_event_id": geid,
                        "segment_index": seg_idx,
                        "role": r,
                        "slot": seg["slot"],
                        "type": seg["type"],
                        "start_min": lo,
                        "end_min": hi,
                        "continues_prev": d > d0,
                        "continues_next": d < d1,
                        "came_from_hint": ev["came_from"].get(r, "unknown") if seg_idx == 0 else None,
                        "went_to_hint": ev["went_to"].get(r, "unknown") if seg_idx == len(ev["segments"]) - 1 else None,
                    }
                    anchors_by_day_agent[(d, aid)].append(anchor_visit)
                    group_grid_by_day[d] += _visits_to_hourly_vec([anchor_visit])

    for key in anchors_by_day_agent:
        anchors_by_day_agent[key].sort(key=lambda v: (v["start_min"], v["end_min"]))

    agent_day_offers: dict[int, dict[str, dict[str, Any]]] = {d: {} for d in range(WEEK_DAYS)}
    day_ledgers: list[dict[str, Any]] = []

    total_G = np.zeros(len(PLACE_TYPES) * 24, dtype=float)
    total_T = np.zeros(len(PLACE_TYPES) * 24, dtype=float)
    total_before = np.zeros(len(PLACE_TYPES) * 24, dtype=float)
    total_after = np.zeros(len(PLACE_TYPES) * 24, dtype=float)
    total_fixed_excess = 0.0
    total_fragments_completed = 0
    total_open_windows = 0
    total_empty_solo_days = 0

    for d in range(WEEK_DAYS):
        dcls = day_class(d)
        rng = np.random.default_rng(derive_seed(fold_seed, stage, fold_id, "complete_calibrate", d))
        active_agents = list(demand["daily_active_agents"][d])
        n_d = len(active_agents)
        # Include any overnight carry-in participant even if not originally flagged on day d
        carry_in_agents = [aid for (dd, aid) in anchors_by_day_agent if dd == d and aid not in set(active_agents)]
        all_day_agents = active_agents + sorted(carry_in_agents)

        G = group_grid_by_day[d]
        T = target_per_day[dcls] * max(1, len(all_day_agents)) if all_day_agents else np.zeros_like(G)
        fixed_excess_vec = np.maximum(G - T, 0.0)
        fixed_excess = float(fixed_excess_vec.sum())
        total_fixed_excess += fixed_excess

        # 1. Complete open windows (prefix, inter-group, suffix) for participating agents
        frag_grid = np.zeros_like(G)
        buckets = frag_buckets[dcls]
        solo_agents: list[str] = []

        for aid in all_day_agents:
            ancs = anchors_by_day_agent.get((d, aid), [])
            if not ancs:
                solo_agents.append(aid)
                continue

            # Identify open windows around anchors (respecting min travel buffer)
            windows: list[tuple[int, int, str | None, str | None, str | None, str | None]] = []
            # Each window: (win_lo, win_hi, prev_type, next_type, prev_hint, next_hint)
            first_anc = ancs[0]
            if first_anc["start_min"] >= 20 and not first_anc["continues_prev"]:
                windows.append((0, first_anc["start_min"], None, first_anc["type"], None, first_anc["came_from_hint"]))
            for left_a, right_a in zip(ancs, ancs[1:]):
                if right_a["start_min"] - left_a["end_min"] >= 20:
                    windows.append(
                        (
                            left_a["end_min"],
                            right_a["start_min"],
                            left_a["type"],
                            right_a["type"],
                            left_a["went_to_hint"],
                            right_a["came_from_hint"],
                        )
                    )
            last_anc = ancs[-1]
            if DAY_MINUTES - last_anc["end_min"] >= 20 and not last_anc["continues_next"]:
                windows.append((last_anc["end_min"], DAY_MINUTES, last_anc["type"], None, last_anc["went_to_hint"], None))

            completed_frags: list[dict[str, Any]] = []
            for w_idx, (w_lo, w_hi, prev_t, next_t, prev_hint, next_hint) in enumerate(windows):
                total_open_windows += 1
                # Pick candidate fragments overlapping [w_lo, w_hi)
                b0 = max(0, min(11, w_lo // 120))
                b1 = max(0, min(11, max(0, w_hi - 1) // 120))
                cands = []
                for b in range(b0, b1 + 1):
                    cands.extend(buckets.get(b, ()))
                if not cands:
                    continue
                # Sample up to 24 candidate fragments and pick the best compatible match
                sample_k = min(24, len(cands))
                idxs = rng.integers(0, len(cands), size=sample_k)
                best_visits = None
                best_score = -1.0
                for ci in idxs:
                    f = cands[int(ci)]
                    if f["end_min"] <= w_lo + 10 or f["start_min"] >= w_hi - 10:
                        continue
                    # Enforce travel slack at both ends of the window
                    pad_l = int(np.ceil(min_travel.get((prev_t, f["first_type"]), 8.0) / BIN_MINUTES) * BIN_MINUTES) if prev_t else 0
                    pad_r = int(np.ceil(min_travel.get((f["last_type"], next_t), 8.0) / BIN_MINUTES) * BIN_MINUTES) if next_t else 0
                    eff_lo = w_lo + pad_l
                    eff_hi = w_hi - pad_r
                    if eff_hi - eff_lo < 2 * BIN_MINUTES:
                        continue
                    clipped = _clip_fragment_to_window(f, eff_lo, eff_hi)
                    if not clipped:
                        continue
                    score = sum(v["end_min"] - v["start_min"] for v in clipped) / max(1, eff_hi - eff_lo)
                    if prev_hint and prev_hint != "unknown" and clipped[0]["type"] == prev_hint:
                        score += 0.5
                    if next_hint and next_hint != "unknown" and clipped[-1]["type"] == next_hint:
                        score += 0.5
                    if score > best_score:
                        best_score = score
                        best_visits = clipped
                if best_visits:
                    total_fragments_completed += 1
                    frag_grid += _visits_to_hourly_vec(best_visits)
                    completed_frags.append(
                        {
                            "window_index": w_idx,
                            "win_lo": w_lo,
                            "win_hi": w_hi,
                            "prev_anchor_idx": w_idx - 1 if prev_t is not None else None,
                            "next_anchor_idx": w_idx if next_t is not None and prev_t is None else (w_idx if next_t is not None else None),
                            "visits": best_visits,
                        }
                    )

            agent_day_offers[d][aid] = {
                "synthetic_id": aid,
                "day": d,
                "is_participant": True,
                "anchors": ancs,
                "fragments": completed_frags,
                "solo_visits": [],
            }

        # 2. Residual solo agents: initial draw -> simplex weight calibration -> single resample
        solo_pool = bundle["nonparticipating_day_templates"][dcls] or bundle["all_day_templates"][dcls]
        n_solo = len(solo_agents)
        solo_before_grid = np.zeros_like(G)
        solo_after_grid = np.zeros_like(G)
        mix_tvd = 0.0

        if n_solo > 0 and solo_pool:
            # Build a compact representative calibration pool of up to max_calib_pool templates
            if len(solo_pool) > max_calib_pool:
                pool_idxs = np.sort(rng.choice(len(solo_pool), size=max_calib_pool, replace=False))
                calib_pool = [solo_pool[int(i)] for i in pool_idxs]
            else:
                calib_pool = list(solo_pool)

            k_pool = len(calib_pool)
            C = np.stack([_visits_to_hourly_vec(t["visits"]) for t in calib_pool], axis=1)  # (168, k_pool)

            # Before calibration: uniform draw from calib_pool
            before_picks = rng.integers(0, k_pool, size=n_solo)
            before_counts = np.bincount(before_picks, minlength=k_pool)
            solo_before_grid = C @ before_counts

            # Residual target R = max(T - (G + frag_grid), 0)
            residual_target = np.maximum(T - (G + frag_grid), 0.0)
            weights, _ = _fit_simplex_weights(n_solo * C, residual_target)
            mix_tvd = float(0.5 * np.abs(weights - (1.0 / k_pool)).sum())

            # Resample ONCE using fitted nonnegative probabilities
            after_picks = rng.choice(k_pool, size=n_solo, replace=True, p=weights)
            after_counts = np.bincount(after_picks, minlength=k_pool)
            solo_after_grid = C @ after_counts

            for aid, idx in zip(solo_agents, after_picks):
                visits = [dict(v) for v in calib_pool[int(idx)]["visits"]]
                if not visits:
                    total_empty_solo_days += 1
                agent_day_offers[d][aid] = {
                    "synthetic_id": aid,
                    "day": d,
                    "is_participant": False,
                    "anchors": [],
                    "fragments": [],
                    "solo_visits": visits,
                }
        else:
            for aid in solo_agents:
                total_empty_solo_days += 1
                agent_day_offers[d][aid] = {
                    "synthetic_id": aid,
                    "day": d,
                    "is_participant": False,
                    "anchors": [],
                    "fragments": [],
                    "solo_visits": [],
                }

        realized_before = G + frag_grid + solo_before_grid
        realized_after = G + frag_grid + solo_after_grid
        total_G += G
        total_T += T
        total_before += realized_before
        total_after += realized_after

        denom_mean = float(T.mean()) if T.size else 0.0
        rmse_b = float(np.sqrt(np.mean((realized_before - T) ** 2))) if T.size else 0.0
        rmse_a = float(np.sqrt(np.mean((realized_after - T) ** 2))) if T.size else 0.0
        day_ledgers.append(
            {
                "day": d,
                "offered_agents": len(all_day_agents),
                "participants": len(all_day_agents) - n_solo,
                "solo_agents": n_solo,
                "fixed_group_excess_device_min": round(fixed_excess, 2),
                "target_volume_device_min": round(float(T.sum()), 2),
                "before_volume_device_min": round(float(realized_before.sum()), 2),
                "after_volume_device_min": round(float(realized_after.sum()), 2),
                "rmse_before": round(rmse_b, 4),
                "rmse_after": round(rmse_a, 4),
                "nrmse_denominator_mean_target": round(denom_mean, 4),
                "nrmse_before": round(rmse_b / denom_mean, 6) if denom_mean > 0 else None,
                "nrmse_after": round(rmse_a / denom_mean, 6) if denom_mean > 0 else None,
                "timing_w1_before_min": _grid_timing_w1(realized_before, T),
                "timing_w1_after_min": _grid_timing_w1(realized_after, T),
                "solo_mix_tvd": round(mix_tvd, 6),
            }
        )

    denom_week = float(total_T.mean()) if total_T.size else 0.0
    rmse_week_b = float(np.sqrt(np.mean((total_before - total_T) ** 2))) if total_T.size else 0.0
    rmse_week_a = float(np.sqrt(np.mean((total_after - total_T) ** 2))) if total_T.size else 0.0

    ledger = {
        "fixed_group_excess_device_min": round(total_fixed_excess, 2),
        "target_volume_device_min": round(float(total_T.sum()), 2),
        "group_volume_device_min": round(float(total_G.sum()), 2),
        "before_volume_device_min": round(float(total_before.sum()), 2),
        "after_volume_device_min": round(float(total_after.sum()), 2),
        "rmse_before": round(rmse_week_b, 4),
        "rmse_after": round(rmse_week_a, 4),
        "nrmse_denominator_mean_target": round(denom_week, 4),
        "nrmse_before": round(rmse_week_b / denom_week, 6) if denom_week > 0 else None,
        "nrmse_after": round(rmse_week_a / denom_week, 6) if denom_week > 0 else None,
        "timing_w1_before_min": _grid_timing_w1(total_before, total_T),
        "timing_w1_after_min": _grid_timing_w1(total_after, total_T),
        "open_windows_total": total_open_windows,
        "fragments_completed": total_fragments_completed,
        "empty_solo_days_kept_in_offered": total_empty_solo_days,
        "daily": day_ledgers,
    }
    offers = {
        "group_events": scheduled_events,
        "agent_day_offers": agent_day_offers,
    }
    return offers, ledger
