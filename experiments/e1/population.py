"""Weekly demand masks, distinct group sampling, and multi-group participant packing (M1 / T-006)."""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from typing import Any

import numpy as np

from .contracts import (
    BIN_MINUTES,
    DAY_MINUTES,
    PLACE_TYPES,
    WEEK_DAYS,
    WEEK_MINUTES,
    day_class,
    derive_seed,
)
from .formation import BAND_NAMES


def compute_min_travel_by_type(scene: dict[str, Any]) -> dict[tuple[str, str], float]:
    """Minimum physical travel minutes in the static scene between any zone of type t1 and type t2."""
    by_type: dict[str, list[str]] = defaultdict(list)
    for zid, z in scene["zones"].items():
        by_type[z["type"]].append(zid)
    travel = scene["travel_minutes"]
    out: dict[tuple[str, str], float] = {}
    for t1 in PLACE_TYPES:
        z1s = by_type.get(t1, [])
        for t2 in PLACE_TYPES:
            z2s = by_type.get(t2, [])
            if not z1s or not z2s:
                out[(t1, t2)] = 8.0
                continue
            best = min(travel[a][b] for a in z1s for b in z2s)
            out[(t1, t2)] = float(best)
    return out


def sample_weekly_demand(bundle: dict[str, Any], fold_seed: int, *, stage: str, fold_id: str) -> dict[str, Any]:
    """Sample intact 7-day activity masks for a shared weekly population across all six methods."""
    wa = bundle["weekly_activity"]
    masks_pool = wa["activity_masks"]
    n_week = int(wa["mean_active_devices_per_week"])
    if n_week <= 0 or not masks_pool:
        raise ValueError("Bundle has no active source devices")

    rng = np.random.default_rng(derive_seed(fold_seed, stage, fold_id, "weekly_demand_masks"))
    picks = rng.integers(0, len(masks_pool), size=n_week)
    agent_masks: dict[str, int] = {}
    daily_active: list[list[str]] = [[] for _ in range(WEEK_DAYS)]
    for i, idx in enumerate(picks):
        aid = f"syn-{i:05d}"
        m = int(masks_pool[int(idx)])
        agent_masks[aid] = m
        for d in range(WEEK_DAYS):
            if (m >> d) & 1:
                daily_active[d].append(aid)

    return {
        "n_weekly_devices": n_week,
        "agent_masks": agent_masks,
        "daily_active_agents": daily_active,
        "daily_budgets": [len(a) for a in daily_active],
        "offered_device_days": int(sum(len(a) for a in daily_active)),
        "blind_spot_mask_only_devices_sum": int(wa.get("devices_dropped_mask_only_sum_across_weeks", 0)),
    }


def _weighted_choice(rng: np.random.Generator, dist: dict[str, float]) -> str | None:
    if not dist:
        return None
    keys = list(dist.keys())
    probs = np.array([dist[k] for k in keys], dtype=float)
    total = probs.sum()
    if total <= 0:
        return None
    probs /= total
    return keys[int(rng.choice(len(keys), p=probs))]


def _sample_outcome_and_example(
    gm: dict[str, Any],
    ptype0: str,
    band: str,
    dcls: str,
    rng: np.random.Generator,
    audit_counts: Counter,
) -> tuple[str, dict[str, Any]] | None:
    ctx_key = f"{ptype0}|{band}|{dcls}"
    dist = gm["outcome_probs_ctx"].get(ctx_key)
    backoff = "exact"
    if not dist:
        dist = gm["outcome_probs_type_dcls"].get(f"{ptype0}|{dcls}")
        backoff = "type_day_class"
    if not dist:
        dist = gm["outcome_probs_type"].get(ptype0)
        backoff = "type"
    if not dist:
        audit_counts["outcome_unserved_empty_dist"] += 1
        return None
    audit_counts[f"outcome_backoff:{backoff}"] += 1
    outcome_id = _weighted_choice(rng, dist)
    if outcome_id is None:
        return None

    if outcome_id.startswith("prefix|"):
        cprobs = gm["continuation_probs"]
        p_cont = (
            cprobs["by_ctx"].get(f"{outcome_id}|{band}|{dcls}")
            or cprobs["by_key_dcls"].get(f"{outcome_id}|{dcls}")
            or cprobs["by_key"].get(outcome_id)
            or cprobs["by_type_dcls"].get(f"{ptype0}|{dcls}")
        )
        cont_pool = gm["examples_continued_by_prefix"].get(outcome_id, [])
        term_pool = gm["examples_terminated_by_prefix"].get(outcome_id, [])
        if p_cont is not None and cont_pool and term_pool:
            pool = cont_pool if rng.random() < float(p_cont) else term_pool
        elif cont_pool and not term_pool:
            pool = cont_pool
        elif term_pool and not cont_pool:
            pool = term_pool
        else:
            pool = gm["examples_by_outcome"].get(outcome_id, [])
    else:
        pool = gm["examples_by_outcome"].get(outcome_id, [])

    if not pool:
        audit_counts["outcome_unserved_no_example"] += 1
        return None
    ex = deepcopy(pool[int(rng.integers(0, len(pool)))])
    return outcome_id, ex


def _complete_censored_end(
    ex: dict[str, Any],
    outcome_id: str,
    gm: dict[str, Any],
    rng: np.random.Generator,
    audit_counts: Counter,
) -> None:
    """Replace a right-censored final segment duration with a compatible uncensored donor >= observed."""
    if not ex.get("censored_end") or not ex["segments"]:
        return
    last_idx = len(ex["segments"]) - 1
    last_seg = ex["segments"][last_idx]
    obs_min = int(last_seg["minutes"])
    donors = (
        gm["uncensored_durations_by_outcome_pos"].get(f"{outcome_id}|{last_idx}")
        or gm["uncensored_durations_by_type_pos"].get(f"{last_seg['type']}|{last_idx}")
        or gm["uncensored_durations_by_type"].get(last_seg["type"])
        or []
    )
    eligible = [d for d in donors if d >= obs_min]
    if not eligible:
        audit_counts["censored_no_longer_donor"] += 1
        return
    new_min = int(eligible[int(rng.integers(0, len(eligible)))])
    delta = new_min - obs_min
    if delta <= 0:
        audit_counts["censored_donor_kept_observed"] += 1
        return
    audit_counts["censored_donor_completions"] += 1
    old_end = int(last_seg["rel_end_min"])
    last_seg["minutes"] = new_min
    last_seg["rel_end_min"] = old_end + delta
    last_seg["censored"] = False
    ex["censored_end"] = False
    # Extend active intervals of roles present at the end of the last segment
    for r in last_seg["present"]:
        ivs = ex["role_rel_intervals"].get(r)
        if ivs and ivs[-1][1] == old_end:
            ivs[-1][1] = old_end + delta


def sample_group_events(
    bundle: dict[str, Any],
    demand: dict[str, Any],
    fold_seed: int,
    *,
    stage: str,
    fold_id: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Sample weekly group events from the distinct-initiation model with zero prefix overcount."""
    gm = bundle["group_model"]
    src_hrs = bundle["source_hours_per_day_by_ctx"]
    rng = np.random.default_rng(derive_seed(fold_seed, stage, fold_id, "group_events"))

    events: list[dict[str, Any]] = []
    audit_counts = Counter()
    expected_observed = 0.0
    expected_unobserved = 0.0
    expected_week_edge = 0.0

    for d in range(WEEK_DAYS):
        n_d = int(demand["daily_budgets"][d])
        if n_d <= 0:
            continue
        dcls = day_class(d)
        day_offset = d * DAY_MINUTES

        # 1. Week-edge initial state (d == 0 ONLY; calendar midnight inside week is NOT an observation boundary!)
        if d == 0:
            mean_init = float(gm["week_edge_rate_per_day0_device"]) * n_d
            expected_week_edge += mean_init
            k_init = int(rng.poisson(max(0.0, mean_init))) if mean_init > 0 else 0
            for _ in range(k_init):
                ptype0 = _weighted_choice(rng, gm["week_edge_type_probs"])
                if ptype0 is None:
                    continue
                picked = _sample_outcome_and_example(gm, ptype0, "00-06", dcls, rng, audit_counts)
                if picked is None:
                    continue
                outcome_id, ex = picked
                _complete_censored_end(ex, outcome_id, gm, rng, audit_counts)
                events.append(_instantiate_event(len(events), d, 0, "week_edge", outcome_id, ex))
                audit_counts["sampled_week_edge"] += 1

        # 2. Observed formations: Poisson(lambda(c) * offered_hours(c, d) / 100)
        for ptype0 in PLACE_TYPES:
            for band in BAND_NAMES:
                ck = f"{ptype0}|{band}|{dcls}"
                lam = float(gm["lambda_by_ctx"].get(ck, 0.0))
                hrs = n_d * float(src_hrs.get(ck, 0.0))
                mean_obs = lam * hrs / 100.0
                expected_observed += mean_obs
                if mean_obs <= 0.0:
                    continue
                k_obs = int(rng.poisson(mean_obs))
                for _ in range(k_obs):
                    picked = _sample_outcome_and_example(gm, ptype0, band, dcls, rng, audit_counts)
                    if picked is None:
                        continue
                    outcome_id, ex = picked
                    _complete_censored_end(ex, outcome_id, gm, rng, audit_counts)
                    start_w = day_offset + int(ex["start_minute_of_day"])
                    events.append(_instantiate_event(len(events), d, start_w, "observed", outcome_id, ex))
                    audit_counts["sampled_observed"] += 1

        # 3. Ordinary unobserved onsets (separate observation process)
        for band in BAND_NAMES:
            bkey = f"{band}|{dcls}"
            rate = float(gm["unobserved_rate_per_day"].get(bkey, 0.0))
            mean_u = rate * n_d
            expected_unobserved += mean_u
            if mean_u <= 0.0:
                continue
            k_u = int(rng.poisson(mean_u))
            for _ in range(k_u):
                ptype0 = _weighted_choice(rng, gm["unobserved_type_probs"].get(bkey, {}))
                if ptype0 is None:
                    continue
                picked = _sample_outcome_and_example(gm, ptype0, band, dcls, rng, audit_counts)
                if picked is None:
                    continue
                outcome_id, ex = picked
                _complete_censored_end(ex, outcome_id, gm, rng, audit_counts)
                start_w = day_offset + int(ex["start_minute_of_day"])
                events.append(_instantiate_event(len(events), d, start_w, "unobserved", outcome_id, ex))
                audit_counts["sampled_unobserved"] += 1

    # Re-number deterministically in chronological order
    events.sort(key=lambda e: (e["start_week_min"], -len(e["roles"]), -e["duration_min"], e["seq_draw"]))
    for i, ev in enumerate(events):
        ev["group_event_id"] = f"ge-{i:06d}"

    expected_total = expected_observed + expected_unobserved + expected_week_edge
    actual_total = len(events)
    rel_dev = (actual_total - expected_total) / expected_total if expected_total > 0 else None
    summary = {
        "expected_observed": round(expected_observed, 3),
        "expected_unobserved": round(expected_unobserved, 3),
        "expected_week_edge": round(expected_week_edge, 3),
        "expected_total": round(expected_total, 3),
        "sampled_total": actual_total,
        "relative_deviation_from_expected": round(rel_dev, 6) if rel_dev is not None else None,
        "formation_warning_gt_3pct": bool(rel_dev is not None and abs(rel_dev) > 0.03),
        "counts": dict(sorted(audit_counts.items())),
    }
    return events, summary


def _instantiate_event(
    seq_draw: int,
    start_day: int,
    start_week_min: int,
    origin_process: str,
    outcome_id: str,
    ex: dict[str, Any],
) -> dict[str, Any]:
    """Instantiate absolute week-minute segments and role active intervals, clipping cleanly at WEEK_MINUTES."""
    segs_out: list[dict[str, Any]] = []
    week_censored = False
    for s in ex["segments"]:
        a = start_week_min + int(s["rel_start_min"])
        b = start_week_min + int(s["rel_end_min"])
        if a >= WEEK_MINUTES:
            week_censored = True
            break
        if b > WEEK_MINUTES:
            b = WEEK_MINUTES
            week_censored = True
        if b <= a:
            continue
        segs_out.append(
            {
                "slot": s["slot"],
                "type": s["type"],
                "start_week_min": a,
                "end_week_min": b,
                "minutes": b - a,
                "gap_before_min": int(s["gap_before_min"]),
                "present": list(s["present"]),
                "size": len(s["present"]),
                "label": s["label"],
                "censored": bool(s["censored"]) or week_censored,
            }
        )
    if not segs_out:
        s0 = ex["segments"][0]
        a = min(start_week_min, WEEK_MINUTES - BIN_MINUTES)
        b = min(WEEK_MINUTES, a + max(BIN_MINUTES, int(s0["minutes"])))
        segs_out.append(
            {
                "slot": s0["slot"],
                "type": s0["type"],
                "start_week_min": a,
                "end_week_min": b,
                "minutes": b - a,
                "gap_before_min": 0,
                "present": list(s0["present"]),
                "size": len(s0["present"]),
                "label": s0["label"],
                "censored": True,
            }
        )

    end_week_min = segs_out[-1]["end_week_min"]
    # Build clipped role active intervals (preserving exact join/leave & re-entry!)
    represented_roles = sorted(
        {r for s in segs_out for r in s["present"]},
        key=lambda x: int(x[1:]) if x.startswith("r") and x[1:].isdigit() else 999,
    )
    role_intervals: dict[str, list[tuple[int, int, str, str]]] = {}
    # For each role, capture its active intervals plus start/end place types for travel reachability
    for r in represented_roles:
        raw_ivs = ex["role_rel_intervals"].get(r) or []
        clipped: list[tuple[int, int, str, str]] = []
        for ra, rb in raw_ivs:
            a = start_week_min + int(ra)
            b = min(end_week_min, start_week_min + int(rb))
            if b > a and a < WEEK_MINUTES:
                # Find segment types covering start and end of this active interval
                t_start = next((s["type"] for s in segs_out if s["start_week_min"] <= a < s["end_week_min"]), segs_out[0]["type"])
                t_end = next((s["type"] for s in reversed(segs_out) if s["start_week_min"] < b <= s["end_week_min"]), segs_out[-1]["type"])
                clipped.append((a, b, t_start, t_end))
        # Always include every represented segment interval so emitted stays can never overlap another event
        for s in segs_out:
            if r in s["present"]:
                clipped.append((s["start_week_min"], s["end_week_min"], s["type"], s["type"]))
        # Coalesce touching intervals of the same role
        clipped.sort()
        merged: list[tuple[int, int, str, str]] = []
        for a, b, ts, te in clipped:
            if merged and a <= merged[-1][1]:
                pa, pb, pts, pte = merged[-1]
                merged[-1] = (pa, max(pb, b), pts, te if b >= pb else pte)
            else:
                merged.append((a, b, ts, te))
        role_intervals[r] = merged

    end_day = (end_week_min - 1) // DAY_MINUTES
    return {
        "seq_draw": seq_draw,
        "group_event_id": "",
        "start_day": start_day,
        "end_day": end_day,
        "crosses_midnight": end_day > start_day,
        "start_week_min": segs_out[0]["start_week_min"],
        "end_week_min": end_week_min,
        "duration_min": end_week_min - segs_out[0]["start_week_min"],
        "origin_process": origin_process,
        "outcome_id": outcome_id,
        "truncated": bool(ex.get("truncated", False)),
        "roles": represented_roles,
        "segments": segs_out,
        "role_intervals": role_intervals,
        "came_from": dict(ex.get("came_from") or {}),
        "went_to": dict(ex.get("went_to") or {}),
        "week_censored": week_censored,
    }


def _intervals_compatible(
    existing: list[tuple[int, int, str, str]],
    proposed: list[tuple[int, int, str, str]],
    min_travel: dict[tuple[str, str], float],
) -> tuple[bool, float]:
    """Check zero overlap and reachable travel between all existing and proposed intervals of one agent.

    Returns (is_feasible, context_bonus_score).
    """
    bonus = 0.0
    for pa, pb, pts, pte in proposed:
        for ea, eb, ets, ete in existing:
            if pa < eb and ea < pb:
                return False, 0.0
            if eb <= pa:
                gap = pa - eb
                need = min_travel.get((ete, pts), 8.0)
                if gap < need:
                    return False, 0.0
                if gap <= 30 and ete == pts:
                    bonus += 1.0
            elif pb <= ea:
                gap = ea - pb
                need = min_travel.get((pte, ets), 8.0)
                if gap < need:
                    return False, 0.0
                if gap <= 30 and pte == ets:
                    bonus += 1.0
    return True, bonus


def _reconcile_quotas(
    n_slots: int,
    target_participants: int,
    n_available: int,
    pmf: dict[str, float],
    rng: np.random.Generator,
) -> list[int]:
    """Draw integer quotas >= 1 summing exactly to n_slots across <= n_available participants."""
    if n_slots <= 0 or n_available <= 0:
        return []
    p_count = max(1, min(target_participants, n_slots, n_available))
    if not pmf:
        quotas = [1] * p_count
    else:
        vals = [int(k) for k in pmf.keys()]
        probs = np.array([pmf[str(k)] for k in vals], dtype=float)
        probs /= probs.sum()
        quotas = [max(1, int(rng.choice(vals, p=probs))) for _ in range(p_count)]

    total = sum(quotas)
    # Reconcile sum(quotas) == n_slots cleanly while maintaining >= 1 per participant
    if total < n_slots:
        diff = n_slots - total
        for idx in rng.integers(0, p_count, size=diff):
            quotas[int(idx)] += 1
    elif total > n_slots:
        excess = total - n_slots
        # Decrement quotas > 1 first
        order = list(range(p_count))
        rng.shuffle(order)
        while excess > 0:
            changed = False
            for idx in order:
                if quotas[idx] > 1 and excess > 0:
                    quotas[idx] -= 1
                    excess -= 1
                    changed = True
            if not changed:
                break
        # If still > n_slots (only possible if p_count > n_slots, impossible by clamp above)
    return quotas


def pack_group_participants(
    bundle: dict[str, Any],
    demand: dict[str, Any],
    events: list[dict[str, Any]],
    scene: dict[str, Any],
    fold_seed: int,
    *,
    stage: str,
    fold_id: str,
    max_repair_passes: int = 3,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Assign distinct active synthetic agents to every role of every group event with bounded repairs.

    Guarantees:
      - Zero overlapping intervals per synthetic agent across the entire 7-day week.
      - Overnight reservations automatically carry across midnight into day d+1.
      - Whole-episode failure only (NEVER drops a member to make an event fit).
      - Never creates synthetic devices beyond demand['daily_active_agents'].
    """
    min_travel = compute_min_travel_by_type(scene)
    pstats = bundle["participant_stats"]
    agent_masks = demand["agent_masks"]

    # Group events by their initiation day d
    events_by_day: list[list[dict[str, Any]]] = [[] for _ in range(WEEK_DAYS)]
    for ev in events:
        events_by_day[int(ev["start_day"])].append(ev)

    # Persistent across days so overnight carry-overs are automatically respected
    agent_intervals: dict[str, list[tuple[int, int, str, str]]] = defaultdict(list)
    scheduled_events: list[dict[str, Any]] = []
    unserved_events: list[dict[str, Any]] = []

    daily_audits: list[dict[str, Any]] = []
    total_promotions = 0
    total_quota_transfers = 0
    total_repair_passes = 0
    total_requested_roles = sum(len(e["roles"]) for e in events)

    for d in range(WEEK_DAYS):
        day_events = events_by_day[d]
        active_agents = list(demand["daily_active_agents"][d])
        n_d = len(active_agents)
        dcls = day_class(d)
        rng = np.random.default_rng(derive_seed(fold_seed, stage, fold_id, "pack_day", d))

        if not day_events:
            daily_audits.append(
                {
                    "day": d,
                    "offered_agents": n_d,
                    "requested_events": 0,
                    "scheduled_events": 0,
                    "unserved_events": 0,
                    "requested_roles": 0,
                    "scheduled_roles": 0,
                    "target_participants": 0,
                    "actual_participants": len(
                        {a for a in active_agents if any(d * DAY_MINUTES <= iv[0] < (d + 1) * DAY_MINUTES or iv[0] < d * DAY_MINUTES < iv[1] for iv in agent_intervals.get(a, ()))}
                    ),
                }
            )
            continue

        s_roles = sum(len(ev["roles"]) for ev in day_events)
        rho = float(pstats[dcls]["rho_represented"])
        pmf = pstats[dcls]["represented_groups_per_participant_pmf"]

        # Peak simultaneous roles on day d gives a lower bound on distinct participants
        sweep: list[tuple[int, int]] = []
        for ev in day_events:
            for ivs in ev["role_intervals"].values():
                for a, b, _, _ in ivs:
                    sweep.append((a, 1))
                    sweep.append((b, -1))
        sweep.sort(key=lambda x: (x[0], x[1]))
        cur_sim = peak_sim = 0
        for _, delta in sweep:
            cur_sim += delta
            if cur_sim > peak_sim:
                peak_sim = cur_sim

        target_p = min(s_roles, n_d, max(peak_sim, int(round(rho * n_d))))
        if n_d == 0:
            for ev in day_events:
                unserved_events.append({"group_event_id": ev["group_event_id"], "day": d, "reason": "zero_active_agents", "roles": len(ev["roles"])})
            continue

        best_attempt: tuple[int, list[dict[str, Any]], list[dict[str, Any]], dict[str, list[tuple[int, int, str, str]]], int, int] | None = None

        for attempt in range(max_repair_passes + 1):
            if attempt > 0:
                total_repair_passes += 1
            rng_att = np.random.default_rng(derive_seed(fold_seed, stage, fold_id, "pack_day_attempt", d, attempt))
            # Snapshot intervals before day d (preserves prior days + overnight carry-overs)
            local_ivs: dict[str, list[tuple[int, int, str, str]]] = {
                a: list(ivs) for a, ivs in agent_intervals.items()
            }

            # Choose participant pool and solo pool
            perm = list(active_agents)
            rng_att.shuffle(perm)
            quotas_list = _reconcile_quotas(s_roles, target_p, n_d, pmf, rng_att)
            part_pool = perm[: len(quotas_list)]
            solo_pool = perm[len(quotas_list) :]
            rem_quota = {a: q for a, q in zip(part_pool, quotas_list)}
            promoted: set[str] = set()
            att_promotions = 0
            att_transfers = 0

            # Seeded chronological order breaking ties by difficulty (more roles, longer duration)
            ev_prios = {ev["group_event_id"]: float(rng_att.random()) for ev in day_events}
            ordered_events = sorted(
                day_events,
                key=lambda e: (e["start_week_min"], -len(e["roles"]), -e["duration_min"], ev_prios[e["group_event_id"]]),
            )

            att_sched: list[dict[str, Any]] = []
            att_unserved: list[dict[str, Any]] = []

            for ev in ordered_events:
                roles = ev["roles"]
                if len(roles) > n_d:
                    att_unserved.append(
                        {"group_event_id": ev["group_event_id"], "day": d, "reason": "event_larger_than_daily_budget", "roles": len(roles)}
                    )
                    continue

                chosen_map: dict[str, str] = {}
                used_in_ev: set[str] = set()
                failed_role = False

                # Order roles by hardest (longest active span) first
                sorted_roles = sorted(
                    roles,
                    key=lambda r: (-sum(b - a for a, b, _, _ in ev["role_intervals"][r]), r),
                )
                for r in sorted_roles:
                    r_ivs = ev["role_intervals"][r]
                    needs_next_day = ev["crosses_midnight"] and any(b > (d + 1) * DAY_MINUTES for _, b, _, _ in r_ivs)

                    def _pick_from(candidates: list[str], require_quota: bool) -> str | None:
                        best_a = None
                        best_score = -1e18
                        # Scan a bounded window of candidates once feasible ones are found for speed
                        found_good = 0
                        for a in candidates:
                            if a in used_in_ev:
                                continue
                            if require_quota and rem_quota.get(a, 0) <= 0:
                                continue
                            ok, ctx_bonus = _intervals_compatible(local_ivs.get(a, ()), r_ivs, min_travel)
                            if not ok:
                                continue
                            next_day_bonus = 2.0 if (needs_next_day and ((agent_masks[a] >> (d + 1)) & 1)) else 0.0
                            q_bonus = 0.5 * min(rem_quota.get(a, 0), 4)
                            score = ctx_bonus + next_day_bonus + q_bonus
                            if score > best_score:
                                best_score = score
                                best_a = a
                            found_good += 1
                            if found_good >= 24 and best_score >= next_day_bonus + 0.5:
                                break
                        return best_a

                    # Tier 1: participant with remaining quota > 0
                    cand = _pick_from(part_pool, require_quota=True)
                    if cand is not None:
                        rem_quota[cand] -= 1
                    else:
                        # Tier 2: quota transfer from another participant with unused quota
                        cand = _pick_from(part_pool, require_quota=False)
                        if cand is not None:
                            donor = next((x for x in part_pool if rem_quota.get(x, 0) > 0 and x != cand), None)
                            if donor is not None:
                                rem_quota[donor] -= 1
                                att_transfers += 1
                        else:
                            # Tier 3: promote from idle solo pool
                            cand = _pick_from(solo_pool, require_quota=False)
                            if cand is not None:
                                solo_pool.remove(cand)
                                part_pool.append(cand)
                                rem_quota[cand] = 0
                                promoted.add(cand)
                                att_promotions += 1
                                donor = next((x for x in part_pool if rem_quota.get(x, 0) > 0 and x != cand), None)
                                if donor is not None:
                                    rem_quota[donor] -= 1

                    if cand is None:
                        failed_role = True
                        break
                    chosen_map[r] = cand
                    used_in_ev.add(cand)

                if failed_role:
                    att_unserved.append(
                        {"group_event_id": ev["group_event_id"], "day": d, "reason": "no_feasible_nonoverlapping_roster", "roles": len(roles)}
                    )
                    continue

                # Commit all roles of this event atomically
                for r, aid in chosen_map.items():
                    local_ivs.setdefault(aid, []).extend(ev["role_intervals"][r])
                    local_ivs[aid].sort()
                ev_copy = dict(ev)
                ev_copy["role_assignments"] = chosen_map
                att_sched.append(ev_copy)

            if best_attempt is None or len(att_unserved) < best_attempt[0]:
                best_attempt = (len(att_unserved), att_sched, att_unserved, local_ivs, att_promotions, att_transfers)
            if len(att_unserved) == 0:
                break

        assert best_attempt is not None
        _, chosen_sched, chosen_unserved, chosen_ivs, day_prom, day_trans = best_attempt
        agent_intervals = defaultdict(list, chosen_ivs)
        scheduled_events.extend(chosen_sched)
        unserved_events.extend(chosen_unserved)
        total_promotions += day_prom
        total_quota_transfers += day_trans

        # Count actual distinct represented participants active on day d (including overnight carry-ins)
        day_lo, day_hi = d * DAY_MINUTES, (d + 1) * DAY_MINUTES
        actual_part_day = {
            aid
            for aid, ivs in agent_intervals.items()
            if any(a < day_hi and b > day_lo for a, b, _, _ in ivs)
        }
        rel_p_dev = (len(actual_part_day) - target_p) / target_p if target_p > 0 else None
        daily_audits.append(
            {
                "day": d,
                "offered_agents": n_d,
                "requested_events": len(day_events),
                "scheduled_events": len(chosen_sched),
                "unserved_events": len(chosen_unserved),
                "requested_roles": s_roles,
                "scheduled_roles": sum(len(e["roles"]) for e in chosen_sched),
                "unserved_roles": sum(u["roles"] for u in chosen_unserved),
                "target_participants": target_p,
                "actual_participants": len(actual_part_day),
                "promotions": day_prom,
                "quota_transfers": day_trans,
                "relative_deviation_participants": round(rel_p_dev, 6) if rel_p_dev is not None else None,
            }
        )

    # Independent overlap verification across the entire week
    overlap_violations = 0
    for aid, ivs in agent_intervals.items():
        s_ivs = sorted(ivs)
        for (_, eb, _, _), (na, _, _, _) in zip(s_ivs, s_ivs[1:]):
            if na < eb:
                overlap_violations += 1
    if overlap_violations != 0:
        raise RuntimeError(f"Packer produced {overlap_violations} overlapping role assignments")

    total_target_p = sum(x["target_participants"] for x in daily_audits)
    total_actual_p = sum(x["actual_participants"] for x in daily_audits)
    rel_p_week = (total_actual_p - total_target_p) / total_target_p if total_target_p > 0 else None

    audit = {
        "offered_weekly_devices": demand["n_weekly_devices"],
        "offered_device_days": demand["offered_device_days"],
        "requested_events": len(events),
        "scheduled_events": len(scheduled_events),
        "unserved_events": len(unserved_events),
        "requested_roles": total_requested_roles,
        "scheduled_roles": sum(len(e["roles"]) for e in scheduled_events),
        "unserved_roles": sum(u["roles"] for u in unserved_events),
        "target_participant_days": total_target_p,
        "actual_participant_days": total_actual_p,
        "participant_relative_deviation": round(rel_p_week, 6) if rel_p_week is not None else None,
        "participant_warning_gt_3pct": bool(rel_p_week is not None and abs(rel_p_week) > 0.03),
        "promotions": total_promotions,
        "quota_transfers": total_quota_transfers,
        "repair_passes_used": total_repair_passes,
        "overlap_violations": overlap_violations,
        "daily": daily_audits,
    }
    return scheduled_events, unserved_events, audit
