"""Matched baselines B1, B2, B4 (7-type calibrated timetable) and Ours-Individual (M3 / T-011)."""
from __future__ import annotations

from collections import Counter, defaultdict
import gc
from time import perf_counter
from typing import Any

import numpy as np

from .allocation import bind_weekly_offers, verify_bound_schedule
from .calibration import _fit_simplex_weights, _visits_to_hourly_vec
from .candidates import build_seed_ranks, occupancy_qbins
from .contracts import (
    BIN_MINUTES,
    DAY_MINUTES,
    PLACE_TYPES,
    WEEK_DAYS,
    day_class,
    derive_seed,
)

_TYPE_IDX = {t: i for i, t in enumerate(PLACE_TYPES)}


def _km_dwell_curve(counts: Counter) -> list[tuple[int, float]]:
    """Restricted Kaplan-Meier survival curve from Counter[(minutes, right_censored)]."""
    if not counts:
        return [(30, 0.0)]
    by_t: dict[int, list[int]] = defaultdict(lambda: [0, 0])  # [departures, total]
    at_risk = 0
    for (mins, rc), cnt in counts.items():
        by_t[int(mins)][0] += 0 if rc else int(cnt)
        by_t[int(mins)][1] += int(cnt)
        at_risk += int(cnt)
    surv = 1.0
    curve: list[tuple[int, float]] = []
    for t in sorted(by_t):
        dep, tot = by_t[t]
        if at_risk > 0 and dep > 0:
            surv *= (at_risk - dep) / at_risk
        curve.append((t, max(0.0, surv)))
        at_risk -= tot
    return curve


def _sample_km_duration(curve: list[tuple[int, float]], u: float) -> int:
    for mins, surv in curve:
        if u < 1.0 - surv:
            return max(2 * BIN_MINUTES, int(mins))
    return max(2 * BIN_MINUTES, int(curve[-1][0]))


def fit_markov_baselines(bundle: dict[str, Any]) -> dict[str, Any]:
    """Fit masked source-only B1 (independent marginals) and B2 (2nd-order Markov with backoff).

    Transitions are fitted strictly within contiguous spans (resetting at gaps, masks, and midnight).
    Dwell distributions use known-start stays with Kaplan-Meier right censoring.
    """
    out: dict[str, Any] = {}
    global_dwell: dict[str, Counter] = defaultdict(Counter)
    global_marginal: Counter = Counter()

    for dcls in ("weekday", "weekend"):
        templates = bundle["all_day_templates"].get(dcls) or []
        span_counts: list[int] = []
        span_specs: list[tuple[int, int]] = []  # (start_min, n_stays_in_span)
        first_type: Counter = Counter()
        marginal: Counter = Counter()
        trans1: dict[str, Counter] = defaultdict(Counter)
        trans2: dict[str, Counter] = defaultdict(Counter)
        dwell: dict[str, Counter] = defaultdict(Counter)

        for tmpl in templates:
            visits = tmpl.get("visits") or []
            if not visits:
                continue
            # Split into contiguous spans using handoff_bounds is None as span break!
            spans: list[list[dict[str, Any]]] = []
            cur: list[dict[str, Any]] = []
            for v in visits:
                if v.get("handoff_bounds") is None:
                    if cur:
                        spans.append(cur)
                    cur = [v]
                else:
                    cur.append(v)
            if cur:
                spans.append(cur)

            span_counts.append(len(spans))
            for span in spans:
                span_specs.append((int(span[0]["start_min"]), len(span)))
                first_type[span[0]["type"]] += 1
                history: list[str] = []
                for v in span:
                    kind = v["type"]
                    marginal[kind] += 1
                    global_marginal[kind] += 1
                    if len(history) >= 1:
                        trans1[history[-1]][kind] += 1
                    if len(history) >= 2:
                        trans2[f"{history[-2]}|{history[-1]}"][kind] += 1
                    if not v.get("left_censored", False):
                        dur = max(2 * BIN_MINUTES, int(v["end_min"]) - int(v["start_min"]))
                        rc = bool(v.get("right_censored", False))
                        dwell[kind][(dur, rc)] += 1
                        global_dwell[kind][(dur, rc)] += 1
                    history.append(kind)

        out[dcls] = {
            "span_counts": span_counts or [1],
            "span_specs": span_specs or [(540, 2)],
            "first_type": dict(sorted(first_type.items())),
            "marginal": dict(sorted(marginal.items())),
            "trans1": {k: dict(sorted(c.items())) for k, c in sorted(trans1.items())},
            "trans2": {k: dict(sorted(c.items())) for k, c in sorted(trans2.items())},
            "dwell": {k: _km_dwell_curve(c) for k, c in sorted(dwell.items())},
            "source_days": len(templates),
        }

    out["global_marginal"] = dict(sorted(global_marginal.items()))
    out["global_dwell"] = {k: _km_dwell_curve(c) for k, c in sorted(global_dwell.items())}
    return out


def _draw_from_counts(rng: np.random.Generator, counts: dict[str, int], allowed: set[str]) -> str | None:
    keys = [k for k in sorted(counts) if k in allowed and counts[k] > 0]
    if not keys:
        return None
    w = np.array([counts[k] for k in keys], dtype=float)
    w /= w.sum()
    return keys[int(rng.choice(len(keys), p=w))]


def _pick_uniform_destination(
    kind: str,
    start_min: int,
    end_min: int,
    prev_zone: str | None,
    prev_end: int | None,
    zones_by_type: dict[str, list[str]],
    scene: dict[str, Any],
    daily_load: Counter,
    rng: np.random.Generator,
    *,
    travel_slack: float = 7.5,
) -> tuple[str | None, str | None, bool, bool]:
    """Uniformly randomized type-consistent destination policy respecting travel & capacity awareness.

    Returns (zone_id, place_id, had_capacity_fallback, had_travel_repair).
    Independent of zone display labels because every compatible zone has equal priority.
    """
    compat = zones_by_type.get(kind)
    if not compat:
        return None, None, False, False
    zones = scene["zones"]
    travel = scene["travel_minutes"]
    qbins = list(occupancy_qbins(start_min, end_min))

    reachable = compat
    travel_repair = False
    if prev_zone is not None and prev_end is not None:
        avail = float(start_min - prev_end)
        # Same observation envelope as candidates.py & allocation.py: avail + BIN_MINUTES + 3*sigma
        reach = [z for z in compat if travel[prev_zone][z] <= avail + BIN_MINUTES + travel_slack + 1e-9]
        if reach:
            reachable = reach
        else:
            travel_repair = True
            # Pick minimum-travel compatible zones uniformly
            min_t = min(travel[prev_zone][z] for z in compat)
            reachable = [z for z in compat if abs(travel[prev_zone][z] - min_t) <= 1e-9]

    # Prefer zones with available capacity, breaking ties uniformly at random
    under_cap = [
        z
        for z in reachable
        if all(daily_load[(z, t)] < int(zones[z]["capacity"][t]) for t in qbins)
    ]
    if under_cap:
        zid = under_cap[int(rng.integers(0, len(under_cap)))]
        cap_fallback = False
    else:
        zid = reachable[int(rng.integers(0, len(reachable)))]
        cap_fallback = True

    pids = zones[zid].get("place_ids") or [zid]
    pid = pids[int(rng.integers(0, len(pids)))]
    return zid, pid, cap_fallback, travel_repair


def generate_b1_or_b2(
    markov_model: dict[str, Any],
    demand: dict[str, Any],
    scene: dict[str, Any],
    fold_seed: int,
    *,
    method: str,
    stage: str,
    fold_id: str,
) -> dict[str, Any]:
    """Generate B1 (independent typed destinations) or B2 (2nd-order Markov with backoff)."""
    if method not in ("B1", "B2"):
        raise ValueError(f"Expected B1 or B2, got {method!r}")
    t0 = perf_counter()

    # Use opaque zone_order from scene so choice ordering never depends on display names
    zones_by_type: dict[str, list[str]] = defaultdict(list)
    for zid in scene.get("zone_order") or list(scene["zones"].keys()):
        zones_by_type[scene["zones"][zid]["type"]].append(zid)
    supported_types = set(zones_by_type.keys())
    travel = scene["travel_minutes"]

    weekly_agent_stays: dict[str, list[dict[str, Any]]] = defaultdict(list)
    repairs = Counter()

    for d in range(WEEK_DAYS):
        dcls = day_class(d)
        m = markov_model[dcls]
        active = list(demand["daily_active_agents"][d])
        rng = np.random.default_rng(derive_seed(fold_seed, stage, fold_id, method, d))
        daily_load: Counter = Counter()
        day_offset = d * DAY_MINUTES
        span_counts = m["span_counts"]
        span_specs = m["span_specs"]

        for aid in active:
            n_spans = int(span_counts[int(rng.integers(0, len(span_counts)))])
            picked_specs = sorted(
                (span_specs[int(rng.integers(0, len(span_specs)))] for _ in range(n_spans)),
                key=lambda x: x[0],
            )
            agent_stays_day: list[dict[str, Any]] = []
            prev_zone: str | None = None
            prev_end: int | None = None
            agent_day_cells: set[tuple[str, int]] = set()

            for sp_start, sp_len in picked_specs:
                t_cur = int(sp_start)
                if prev_end is not None and t_cur < prev_end:
                    # Preserve non-overlap between sampled spans
                    t_cur = prev_end + 10
                if t_cur >= DAY_MINUTES - 2 * BIN_MINUTES:
                    break
                # Reset Markov history at every new span (gap/mask/midnight boundary)!
                history: list[str] = []
                for step in range(sp_len):
                    if t_cur >= DAY_MINUTES - 2 * BIN_MINUTES:
                        break
                    kind: str | None = None
                    if method == "B1":
                        kind = _draw_from_counts(rng, m["marginal"], supported_types)
                    else:
                        if not history:
                            kind = _draw_from_counts(rng, m["first_type"], supported_types)
                        if kind is None and len(history) >= 2:
                            kind = _draw_from_counts(rng, m["trans2"].get(f"{history[-2]}|{history[-1]}", {}), supported_types)
                            if kind is not None:
                                repairs["b2_used_order2"] += 1
                        if kind is None and len(history) >= 1:
                            kind = _draw_from_counts(rng, m["trans1"].get(history[-1], {}), supported_types)
                            if kind is not None:
                                repairs["b2_backoff_order1"] += 1
                        if kind is None:
                            kind = _draw_from_counts(rng, m["marginal"], supported_types)
                            if kind is not None:
                                repairs["b2_backoff_marginal"] += 1
                    if kind is None:
                        kind = _draw_from_counts(rng, markov_model["global_marginal"], supported_types)
                    if kind is None:
                        repairs["unserved_no_supported_type"] += 1
                        break

                    curve = m["dwell"].get(kind) or markov_model["global_dwell"].get(kind) or [(30, 0.0)]
                    dur = _sample_km_duration(curve, float(rng.random()))
                    # Snap to 5-min grid, minimum 10 min
                    dur = max(2 * BIN_MINUTES, ((dur + BIN_MINUTES - 1) // BIN_MINUTES) * BIN_MINUTES)
                    t_end = min(DAY_MINUTES, t_cur + dur)
                    if t_end - t_cur < 2 * BIN_MINUTES:
                        break

                    zid, pid, cap_fb, tr_rep = _pick_uniform_destination(
                        kind, t_cur, t_end, prev_zone, prev_end, zones_by_type, scene, daily_load, rng
                    )
                    if zid is None:
                        repairs["unserved_no_zone"] += 1
                        break
                    if cap_fb:
                        repairs["capacity_fallback_stays"] += 1
                    if tr_rep and prev_zone is not None and prev_end is not None:
                        # Advance start to satisfy physical travel feasibility if needed
                        need = int(np.ceil(travel[prev_zone][zid] / BIN_MINUTES) * BIN_MINUTES)
                        t_cur = max(t_cur, prev_end + need)
                        t_end = min(DAY_MINUTES, t_cur + dur)
                        if t_end - t_cur < 2 * BIN_MINUTES:
                            repairs["clipped_by_travel_repair"] += 1
                            break
                        repairs["travel_shifted_stays"] += 1

                    # Avoid merging consecutive identical places accidentally within a span when distinct
                    agent_stays_day.append(
                        {
                            "synthetic_id": aid,
                            "start_week_min": day_offset + t_cur,
                            "end_week_min": day_offset + t_end,
                            "zone": zid,
                            "place_id": pid,
                            "type": kind,
                            "source": method,
                            "group_event_id": None,
                            "segment_index": None,
                            "role": None,
                        }
                    )
                    for tq in occupancy_qbins(t_cur, t_end):
                        if (zid, tq) not in agent_day_cells:
                            agent_day_cells.add((zid, tq))
                            daily_load[(zid, tq)] += 1
                    history.append(kind)
                    prev_zone = zid
                    prev_end = t_end
                    t_cur = t_end

            if agent_stays_day:
                weekly_agent_stays[aid].extend(agent_stays_day)

    ver = verify_bound_schedule(weekly_agent_stays, [], [], [], scene)
    return {
        "method": method,
        "weekly_agent_stays": dict(weekly_agent_stays),
        "bound_group_events": [],
        "unserved_group_events": [],
        "verification": ver,
        "diagnostics": {"repairs": dict(sorted(repairs.items()))},
        "timings": {"generate_and_bind_s": round(perf_counter() - t0, 4)},
    }


def build_seven_type_b4_library() -> list[dict[str, Any]]:
    """Rich authored seven-type campus agenda library covering all 7 Sabanci place types.

    Includes student, faculty/staff, dorm-only, dorm-to-academic returns, lunch, evening,
    circulation, library, short-visit, and explicit unknown-type patterns across the full 24h day.
    """
    variants: list[dict[str, Any]] = []

    def _add(name: str, role: str, segs: list[tuple[str, int, int]]) -> None:
        visits = [{"type": t, "start_min": a, "end_min": b} for t, a, b in segs if b > a]
        if visits:
            variants.append({"name": name, "role": role, "visits": visits})

    # 1. Dorm-only & overnight residence patterns (covering 00-24 residence)
    _add("dorm_full_day", "resident", [("residence", 0, 1440)])
    _add("dorm_overnight_morning", "resident", [("residence", 0, 540)])
    _add("dorm_evening_night", "resident", [("residence", 1080, 1440)])
    _add("dorm_night_and_evening", "resident", [("residence", 0, 510), ("residence", 1110, 1440)])
    _add("dorm_midday_rest", "resident", [("residence", 0, 540), ("residence", 750, 900), ("residence", 1140, 1440)])

    # 2. Dorm-to-academic return variants (student residents)
    for shift in (-45, 0, 45):
        _add(
            f"res_student_class_cafe_lib_s{shift}",
            "resident_student",
            [
                ("residence", 0, 510 + shift),
                ("circulation", 510 + shift, 525 + shift),
                ("classroom", 525 + shift, 705 + shift),
                ("cafe", 705 + shift, 765 + shift),
                ("classroom", 765 + shift, 945 + shift),
                ("library", 960 + shift, 1110 + shift),
                ("residence", 1140 + shift, 1440),
            ],
        )
        _add(
            f"res_student_morning_class_return_s{shift}",
            "resident_student",
            [
                ("residence", 0, 525 + shift),
                ("classroom", 540 + shift, 720 + shift),
                ("cafe", 720 + shift, 765 + shift),
                ("residence", 780 + shift, 1440),
            ],
        )
        _add(
            f"res_student_afternoon_class_s{shift}",
            "resident_student",
            [
                ("residence", 0, 720 + shift),
                ("cafe", 720 + shift, 765 + shift),
                ("classroom", 780 + shift, 1020 + shift),
                ("residence", 1050 + shift, 1440),
            ],
        )

    # 3. Commuter student day variants (morning, midday, afternoon classes + cafe + library + circulation)
    for shift in (-45, 0, 45):
        _add(
            f"commuter_student_full_s{shift}",
            "student",
            [
                ("circulation", 510 + shift, 530 + shift),
                ("classroom", 530 + shift, 710 + shift),
                ("cafe", 710 + shift, 760 + shift),
                ("classroom", 760 + shift, 940 + shift),
                ("library", 950 + shift, 1050 + shift),
                ("circulation", 1050 + shift, 1070 + shift),
            ],
        )
        _add(
            f"commuter_student_short_am_s{shift}",
            "student",
            [
                ("circulation", 525 + shift, 540 + shift),
                ("classroom", 540 + shift, 720 + shift),
                ("cafe", 720 + shift, 765 + shift),
            ],
        )
        _add(
            f"commuter_student_short_pm_s{shift}",
            "student",
            [
                ("cafe", 720 + shift, 765 + shift),
                ("classroom", 780 + shift, 990 + shift),
                ("circulation", 990 + shift, 1010 + shift),
            ],
        )

    # 4. Faculty and staff office variants
    for shift in (-30, 0, 30):
        _add(
            f"faculty_office_teach_s{shift}",
            "faculty",
            [
                ("office", 525 + shift, 705 + shift),
                ("cafe", 705 + shift, 750 + shift),
                ("classroom", 765 + shift, 900 + shift),
                ("office", 915 + shift, 1065 + shift),
            ],
        )
        _add(
            f"staff_office_day_s{shift}",
            "staff",
            [
                ("circulation", 500 + shift, 515 + shift),
                ("office", 515 + shift, 720 + shift),
                ("cafe", 720 + shift, 765 + shift),
                ("office", 765 + shift, 1050 + shift),
            ],
        )
    _add("office_evening", "staff", [("office", 960, 1260)])
    _add("office_overnight_shift", "staff", [("office", 0, 360), ("office", 1200, 1440)])

    # 5. Library & study variants (day, evening, late-night 7/24 library)
    _add("library_morning", "visitor", [("library", 540, 750)])
    _add("library_afternoon", "visitor", [("library", 780, 1050)])
    _add("library_evening", "visitor", [("library", 1050, 1320)])
    _add("library_late_night", "resident_student", [("library", 0, 180), ("residence", 195, 600), ("library", 1260, 1440)])

    # 6. Cafe & dining variants (breakfast, lunch, afternoon, evening)
    _add("cafe_morning_lunch", "visitor", [("cafe", 540, 630), ("cafe", 720, 810)])
    _add("cafe_afternoon_evening", "visitor", [("cafe", 870, 990), ("cafe", 1080, 1230)])

    # 7. Circulation / transit / short-visit patterns
    _add("circulation_am_peak", "commuter", [("circulation", 480, 600), ("circulation", 720, 780)])
    _add("circulation_pm_peak", "commuter", [("circulation", 900, 1080), ("circulation", 1140, 1260)])
    _add("circulation_evening", "commuter", [("circulation", 1200, 1380)])

    # 8. Explicit unknown-type patterns (for unclassified rooms in Sabanci: morning, midday, afternoon, evening, overnight)
    _add("unknown_overnight", "unknown_user", [("unknown", 0, 480)])
    _add("unknown_morning", "unknown_user", [("unknown", 510, 720)])
    _add("unknown_midday", "unknown_user", [("unknown", 690, 900)])
    _add("unknown_afternoon", "unknown_user", [("unknown", 870, 1080)])
    _add("unknown_evening", "unknown_user", [("unknown", 1080, 1320)])
    _add("unknown_late_night", "unknown_user", [("unknown", 1260, 1440)])
    _add("unknown_workday_with_cafe", "unknown_user", [("unknown", 540, 720), ("cafe", 720, 765), ("unknown", 780, 1020)])
    _add("unknown_short_mix", "unknown_user", [("circulation", 600, 630), ("unknown", 630, 750), ("circulation", 750, 780)])

    return variants


def fit_b4_timetable(bundle: dict[str, Any]) -> dict[str, Any]:
    """Fit convex mixture weights over the 7-type B4 library against masked outside-R hourly grids."""
    variants = build_seven_type_b4_library()
    represented_types = sorted({v["type"] for var in variants for v in var["visits"]})
    if set(represented_types) != set(PLACE_TYPES):
        raise ValueError(f"B4 library must represent all 7 types; missing {set(PLACE_TYPES) - set(represented_types)}")

    design = np.stack([_visits_to_hourly_vec(var["visits"]) for var in variants], axis=1)  # (168, n_var)
    n_var = len(variants)
    uniform_w = np.full(n_var, 1.0 / n_var)

    fits: dict[str, Any] = {}
    for dcls in ("weekday", "weekend"):
        target = np.asarray(bundle["target_grid_per_active_day"][dcls], dtype=float).ravel()
        w_opt, err_opt = _fit_simplex_weights(design, target)
        pred = design @ w_opt
        uni_pred = design @ uniform_w
        rmse_opt = float(np.sqrt(np.mean((pred - target) ** 2)))
        rmse_uni = float(np.sqrt(np.mean((uni_pred - target) ** 2)))

        # Per-type RMSE and unsupported target cells (target > 0 where all variants have 0)
        res_mat = (pred - target).reshape(len(PLACE_TYPES), 24)
        tgt_mat = target.reshape(len(PLACE_TYPES), 24)
        max_design = design.max(axis=1).reshape(len(PLACE_TYPES), 24)
        unsupported_cells = int(np.sum((tgt_mat > 1e-9) & (max_design <= 0.0)))
        per_type_rmse = {
            t: round(float(np.sqrt(np.mean(res_mat[i] ** 2))), 4) for i, t in enumerate(PLACE_TYPES)
        }
        fits[dcls] = {
            "weights": [float(x) for x in w_opt],
            "weights_sum": float(w_opt.sum()),
            "hourly_training_rmse": round(rmse_opt, 6),
            "uniform_mixture_rmse": round(rmse_uni, 6),
            "beats_or_matches_uniform": rmse_opt <= rmse_uni + 1e-9,
            "per_type_rmse": per_type_rmse,
            "unsupported_cells": unsupported_cells,
            "target_total_min_per_day": round(float(target.sum()), 4),
            "fitted_total_min_per_day": round(float(pred.sum()), 4),
        }

    return {
        "variants": variants,
        "represented_types": represented_types,
        "all_seven_types_representable": len(represented_types) == len(PLACE_TYPES),
        "fits": fits,
    }


def generate_b4(
    b4_model: dict[str, Any],
    demand: dict[str, Any],
    scene: dict[str, Any],
    fold_seed: int,
    *,
    stage: str,
    fold_id: str,
) -> dict[str, Any]:
    """Generate B4 schedules from fitted 7-type mixture weights using common feasibility handling."""
    t0 = perf_counter()
    variants = b4_model["variants"]
    zones_by_type: dict[str, list[str]] = defaultdict(list)
    for zid in scene.get("zone_order") or list(scene["zones"].keys()):
        zones_by_type[scene["zones"][zid]["type"]].append(zid)
    travel = scene["travel_minutes"]

    weekly_agent_stays: dict[str, list[dict[str, Any]]] = defaultdict(list)
    repairs = Counter()

    for d in range(WEEK_DAYS):
        dcls = day_class(d)
        weights = np.asarray(b4_model["fits"][dcls]["weights"], dtype=float)
        weights = np.maximum(weights, 0.0)
        weights /= weights.sum()
        active = list(demand["daily_active_agents"][d])
        rng = np.random.default_rng(derive_seed(fold_seed, stage, fold_id, "B4", d))
        daily_load: Counter = Counter()
        day_offset = d * DAY_MINUTES

        if not active:
            continue
        chosen_idxs = rng.choice(len(variants), size=len(active), replace=True, p=weights)
        for aid, v_idx in zip(active, chosen_idxs):
            var = variants[int(v_idx)]
            prev_zone: str | None = None
            prev_end: int | None = None
            agent_day_cells: set[tuple[str, int]] = set()
            # Keep same zone when a role repeats residence or office within the same day
            role_home_zone: dict[str, tuple[str, str]] = {}

            for v in var["visits"]:
                kind = v["type"]
                t_cur = int(v["start_min"])
                t_end = int(v["end_min"])
                if prev_end is not None and t_cur < prev_end:
                    t_cur = prev_end
                if t_end - t_cur < 2 * BIN_MINUTES:
                    repairs["clipped_short_visit"] += 1
                    continue

                if kind in ("residence", "office") and kind in role_home_zone:
                    zid, pid = role_home_zone[kind]
                    cap_fb = False
                    tr_rep = prev_zone is not None and prev_end is not None and travel[prev_zone][zid] > (t_cur - prev_end) + BIN_MINUTES + 7.5
                else:
                    zid, pid, cap_fb, tr_rep = _pick_uniform_destination(
                        kind, t_cur, t_end, prev_zone, prev_end, zones_by_type, scene, daily_load, rng
                    )
                    if zid is None:
                        repairs["unserved_no_zone"] += 1
                        continue
                    if kind in ("residence", "office"):
                        role_home_zone[kind] = (zid, pid)

                if cap_fb:
                    repairs["capacity_fallback_stays"] += 1
                if tr_rep and prev_zone is not None and prev_end is not None:
                    need = int(np.ceil(travel[prev_zone][zid] / BIN_MINUTES) * BIN_MINUTES)
                    t_cur = max(t_cur, prev_end + need)
                    if t_end - t_cur < 2 * BIN_MINUTES:
                        repairs["clipped_by_travel_repair"] += 1
                        continue
                    repairs["travel_shifted_stays"] += 1

                weekly_agent_stays[aid].append(
                    {
                        "synthetic_id": aid,
                        "start_week_min": day_offset + t_cur,
                        "end_week_min": day_offset + t_end,
                        "zone": zid,
                        "place_id": pid,
                        "type": kind,
                        "source": "B4",
                        "group_event_id": None,
                        "segment_index": None,
                        "role": None,
                    }
                )
                for tq in occupancy_qbins(t_cur, t_end):
                    if (zid, tq) not in agent_day_cells:
                        agent_day_cells.add((zid, tq))
                        daily_load[(zid, tq)] += 1
                prev_zone = zid
                prev_end = t_end

    ver = verify_bound_schedule(weekly_agent_stays, [], [], [], scene)
    return {
        "method": "B4",
        "weekly_agent_stays": dict(weekly_agent_stays),
        "bound_group_events": [],
        "unserved_group_events": [],
        "verification": ver,
        "diagnostics": {
            "fit_summary": {
                dcls: {k: v for k, v in f.items() if k != "weights"}
                for dcls, f in b4_model["fits"].items()
            },
            "repairs": dict(sorted(repairs.items())),
        },
        "timings": {"generate_and_bind_s": round(perf_counter() - t0, 4)},
    }


def generate_ours_individual(
    bundle: dict[str, Any],
    demand: dict[str, Any],
    scene: dict[str, Any],
    fold_seed: int,
    *,
    stage: str,
    fold_id: str,
    width: int = 50,
    daily_time_limit: float = 600.0,
    release_templates: bool = False,
) -> dict[str, Any]:
    """Generate Ours-Individual: sample uncoordinated days from ALL masked days and bind with M2 Phase B."""
    t0 = perf_counter()
    agent_day_offers: dict[int, dict[str, dict[str, Any]]] = {d: {} for d in range(WEEK_DAYS)}
    pre_type_minutes: Counter = Counter()
    pre_stay_count = 0

    for d in range(WEEK_DAYS):
        dcls = day_class(d)
        pool = bundle["all_day_templates"][dcls]
        active = list(demand["daily_active_agents"][d])
        rng = np.random.default_rng(derive_seed(fold_seed, stage, fold_id, "Ours-Individual", d))
        if not active or not pool:
            continue
        picks = rng.integers(0, len(pool), size=len(active))
        for aid, idx in zip(active, picks):
            visits = [dict(v) for v in pool[int(idx)]["visits"]]
            for v in visits:
                pre_type_minutes[v["type"]] += int(v["end_min"]) - int(v["start_min"])
                pre_stay_count += 1
            agent_day_offers[d][aid] = {
                "synthetic_id": aid,
                "day": d,
                "is_participant": False,
                "anchors": [],
                "fragments": [],
                "solo_visits": visits,
            }

    offers = {"group_events": [], "agent_day_offers": agent_day_offers}
    if release_templates:
        bundle.pop("all_day_templates", None)
        gc.collect()
    bound = bind_weekly_offers(
        offers,
        scene,
        fold_seed,
        stage=stage,
        fold_id=f"{fold_id}__Ours-Individual",
        width=width,
        daily_time_limit=daily_time_limit,
    )
    bound["method"] = "Ours-Individual"
    bound["pre_binding_marginals"] = {
        "type_minutes": dict(sorted(pre_type_minutes.items())),
        "total_stays": pre_stay_count,
        "offered_device_days": demand["offered_device_days"],
    }
    bound["timings"]["total_s"] = round(perf_counter() - t0, 4)
    return bound
