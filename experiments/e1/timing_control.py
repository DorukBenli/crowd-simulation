"""Paired duration-dependence control (Ours-Shuffled) on immutable Ours-Group bindings (M3 / T-012)."""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from time import perf_counter
from typing import Any

import numpy as np

from .allocation import verify_bound_schedule
from .contracts import BIN_MINUTES, DAY_MINUTES, WEEK_MINUTES, day_class, derive_seed, hour_band_of_minute
from .formation import structural_key_of_segments
from .tracking import digest_json


def immutable_binding_signature(bound_group_events: list[dict[str, Any]], weekly_agent_stays: dict[str, list[dict[str, Any]]]) -> str:
    """Hash all elements that MUST remain strictly immutable between Ours-Group and Ours-Shuffled:
    event identities, role assignments, first starts, segment slot order, bound zones/places,
    role presence per segment, and solo agent schedules.
    """
    ev_sig = []
    for ev in sorted(bound_group_events, key=lambda e: e["group_event_id"]):
        segs = ev["segments"]
        ev_sig.append(
            {
                "id": ev["group_event_id"],
                "first_start": int(segs[0]["start_week_min"]) if segs else None,
                "role_assignments": sorted(ev["role_assignments"].items()),
                "segments": [
                    {
                        "slot": s["slot"],
                        "type": s["type"],
                        "zone": s["zone"],
                        "place_id": s["place_id"],
                        "present": list(s["present"]),
                    }
                    for s in segs
                ],
            }
        )
    solo_sig = []
    for aid in sorted(weekly_agent_stays):
        solo_stays = [
            (s["start_week_min"], s["end_week_min"], s["zone"], s["place_id"])
            for s in weekly_agent_stays[aid]
            if s.get("source") == "solo"
        ]
        if solo_stays:
            solo_sig.append((aid, solo_stays))
    return digest_json({"events": ev_sig, "solo": solo_sig})


def _draw_marginal_duration(
    shuffle_marginals: dict[str, dict[str, list[int]]],
    full_key: str,
    seg_idx: int,
    ptype: str,
    band: str,
    dcls: str,
    rng: np.random.Generator,
    backoff_counts: Counter,
) -> int | None:
    """Draw one duration independently from training-only source marginals with logged backoff."""
    lookups = (
        ("full", shuffle_marginals.get("full", {}).get(f"{full_key}|{seg_idx}|{band}|{dcls}")),
        ("key_dcls", shuffle_marginals.get("key_dcls", {}).get(f"{full_key}|{seg_idx}|{dcls}")),
        ("type_pos_band_dcls", shuffle_marginals.get("type_pos_band_dcls", {}).get(f"{ptype}|{seg_idx}|{band}|{dcls}")),
        ("type_pos_dcls", shuffle_marginals.get("type_pos_dcls", {}).get(f"{ptype}|{seg_idx}|{dcls}")),
        ("type", shuffle_marginals.get("type", {}).get(ptype)),
    )
    for level, pool in lookups:
        if pool and (level != "full" or len(pool) >= 3):
            backoff_counts[level] += 1
            val = int(pool[int(rng.integers(0, len(pool)))])
            return max(2 * BIN_MINUTES, ((val + BIN_MINUTES - 1) // BIN_MINUTES) * BIN_MINUTES)
    backoff_counts["missing"] += 1
    return None


def build_ours_shuffled(
    group_result: dict[str, Any],
    bundle: dict[str, Any],
    scene: dict[str, Any],
    fold_seed: int,
    *,
    stage: str,
    fold_id: str,
    max_redraws: int = 12,
) -> dict[str, Any]:
    """Derive paired Ours-Shuffled strictly from the immutable Ours-Group bound schedule.

    - Keeps first starts, slot order, bound zones/places, role sets, joins/leaves relative to
      segment boundaries, and solo schedules IDENTICAL.
    - For eligible multi-segment bound events (>= 2 segments), draws durations independently per
      position from training-only source marginals, applies ONE shared duration per coordinated
      segment, and reconstructs subsequent segment times using original intervening gaps.
    - NEVER re-runs the binder and NEVER silently reverts to joint durations on infeasibility.
    """
    t0 = perf_counter()
    shuffle_marginals = bundle["group_model"]["shuffle_marginals"]
    rng = np.random.default_rng(derive_seed(fold_seed, stage, fold_id, "Ours-Shuffled"))

    orig_events = group_result["bound_group_events"]
    orig_stays = group_result["weekly_agent_stays"]
    hash_before = immutable_binding_signature(orig_events, orig_stays)

    # Maintain exact per-agent non-overlapping intervals across ALL active group events AND immutable solo stays (invariant: 0 overlaps)
    active_by_agent: dict[str, dict[tuple[str, int], tuple[int, int]]] = defaultdict(dict)
    for ev in orig_events:
        geid = ev["group_event_id"]
        role_map = ev["role_assignments"]
        for s_idx, seg in enumerate(ev["segments"]):
            sa, sb = int(seg["start_week_min"]), int(seg["end_week_min"])
            for r in seg["present"]:
                active_by_agent[role_map[r]][(geid, s_idx)] = (sa, sb)
    for aid, stays in orig_stays.items():
        s_idx_solo = 0
        for st in stays:
            if st.get("source") not in ("group_anchor", "fragment"):
                active_by_agent[aid][("__solo__", s_idx_solo)] = (
                    int(st["start_week_min"]),
                    int(st["end_week_min"]),
                )
                s_idx_solo += 1

    new_events: list[dict[str, Any]] = []
    # Map (geid, seg_idx) -> (new_start_w, new_end_w) for rebuilding group stays cleanly
    updated_seg_times: dict[tuple[str, int], tuple[int, int]] = {}
    infeasible_geids: set[str] = set()

    backoff_counts = Counter()
    eligible_multi = 0
    shuffled_ok = 0
    unchanged_vectors = 0
    infeasible_count = 0
    total_redraws = 0
    orig_durs_all: list[int] = []
    new_durs_all: list[int] = []

    for ev in orig_events:
        ev_copy = deepcopy(ev)
        segs = ev_copy["segments"]
        geid = ev_copy["group_event_id"]

        if len(segs) < 2:
            for s_idx, s in enumerate(segs):
                updated_seg_times[(geid, s_idx)] = (int(s["start_week_min"]), int(s["end_week_min"]))
            new_events.append(ev_copy)
            continue

        eligible_multi += 1
        start0 = int(segs[0]["start_week_min"])
        dcls = day_class(start0 // DAY_MINUTES)
        band = hour_band_of_minute(start0 % DAY_MINUTES)

        # Build structural key for marginal lookup (up to 4 segments)
        key_segs_in = [
            {"place_id": s["zone"], "place_type": s["type"], "present": s["present"]}
            for s in segs[:4]
        ]
        full_key, _, _, _ = structural_key_of_segments(key_segs_in)
        orig_durs = [int(s["end_week_min"]) - int(s["start_week_min"]) for s in segs]
        orig_gaps = [
            int(segs[k]["start_week_min"]) - int(segs[k - 1]["end_week_min"])
            for k in range(1, len(segs))
        ]
        role_map = ev_copy["role_assignments"]
        # Snapshot other events' intervals touching any member of this event (excluding geid itself)
        other_intervals_by_role: dict[str, list[tuple[int, int]]] = {}
        for r, aid in role_map.items():
            other_intervals_by_role[r] = [
                iv for (other_gid, _), iv in active_by_agent.get(aid, {}).items() if other_gid != geid
            ]
        # Remove geid's old intervals before placing updated (or infeasible-excluded) intervals
        for s_idx, s in enumerate(segs):
            for r in s["present"]:
                active_by_agent[role_map[r]].pop((geid, s_idx), None)

        accepted_times: list[tuple[int, int]] | None = None
        for attempt in range(max_redraws):
            if attempt > 0:
                total_redraws += 1
            drawn: list[int] = []
            ok_draw = True
            for k, s in enumerate(segs):
                d_k = _draw_marginal_duration(
                    shuffle_marginals, full_key, min(k, 3), s["type"], band, dcls, rng, backoff_counts
                )
                if d_k is None:
                    ok_draw = False
                    break
                drawn.append(d_k)
            if not ok_draw:
                break

            # Reconstruct times keeping first start & original intervening gaps
            cur = start0
            times_try: list[tuple[int, int]] = []
            for k, d_k in enumerate(drawn):
                if k > 0:
                    cur += orig_gaps[k - 1]
                times_try.append((cur, cur + d_k))
                cur += d_k
            if times_try[-1][1] > WEEK_MINUTES:
                continue
            # Check exact pairwise disjointness per segment member against all active intervals of other events
            collision = False
            for s, (a_new, b_new) in zip(segs, times_try):
                for r in s["present"]:
                    for oa, ob in other_intervals_by_role[r]:
                        if a_new < ob and oa < b_new:
                            collision = True
                            break
                    if collision:
                        break
                if collision:
                    break
            if not collision:
                accepted_times = times_try
                break

        if accepted_times is None:
            # Explicit failure: do NOT silently revert to joint durations; record infeasibility!
            # We mark this event infeasible and exclude its durations from matched-complete shuffled set,
            # keeping spatial binding metadata intact with explicit status='shuffle_infeasible'.
            infeasible_count += 1
            infeasible_geids.add(geid)
            ev_copy["shuffle_status"] = "infeasible_redraw_exhausted"
            for s_idx, s in enumerate(segs):
                updated_seg_times[(geid, s_idx)] = (int(s["start_week_min"]), int(s["end_week_min"]))
            new_events.append(ev_copy)
            continue

        for s_idx, (s, (a_new, b_new)) in enumerate(zip(segs, accepted_times)):
            for r in s["present"]:
                active_by_agent[role_map[r]][(geid, s_idx)] = (a_new, b_new)

        new_durs = [b - a for a, b in accepted_times]
        if new_durs == orig_durs:
            unchanged_vectors += 1
        shuffled_ok += 1
        orig_durs_all.extend(orig_durs)
        new_durs_all.extend(new_durs)
        ev_copy["shuffle_status"] = "shuffled"
        for s_idx, (a, b) in enumerate(accepted_times):
            segs[s_idx]["start_week_min"] = a
            segs[s_idx]["end_week_min"] = b
            segs[s_idx]["minutes"] = b - a
            updated_seg_times[(geid, s_idx)] = (a, b)
        ev_copy["end_week_min"] = accepted_times[-1][1]
        ev_copy["duration_min"] = accepted_times[-1][1] - start0
        new_events.append(ev_copy)

    # Rebuild weekly_agent_stays keeping solo stays identical, applying updated group times,
    # and clipping any participant non-group fragment that now overlaps a lengthened group event!
    new_stays: dict[str, list[dict[str, Any]]] = {}
    clipped_fragments = 0

    for aid, stays in orig_stays.items():
        group_stays: list[dict[str, Any]] = []
        frag_stays: list[dict[str, Any]] = []
        solo_stays: list[dict[str, Any]] = []
        for s in stays:
            src = s.get("source")
            if src == "group_anchor":
                geid = s["group_event_id"]
                s_idx = s["segment_index"]
                if geid in infeasible_geids:
                    # Exclude shuffle-infeasible event stays from active observation rather than reverting!
                    continue
                na, nb = updated_seg_times[(geid, s_idx)]
                s2 = dict(s)
                s2["start_week_min"] = na
                s2["end_week_min"] = nb
                group_stays.append(s2)
            elif src == "fragment":
                frag_stays.append(dict(s))
            else:
                solo_stays.append(dict(s))

        # Clip fragments around updated group_stays so zero overlaps occur
        group_stays.sort(key=lambda x: (x["start_week_min"], x["end_week_min"]))
        kept_frags: list[dict[str, Any]] = []
        for fs in frag_stays:
            fa, fb = int(fs["start_week_min"]), int(fs["end_week_min"])
            pieces = [(fa, fb)]
            for gs in group_stays:
                ga, gb = int(gs["start_week_min"]), int(gs["end_week_min"])
                next_pieces = []
                for pa, pb in pieces:
                    if pb <= ga or pa >= gb:
                        next_pieces.append((pa, pb))
                    else:
                        clipped_fragments += 1
                        if pa < ga:
                            next_pieces.append((pa, ga))
                        if gb < pb:
                            next_pieces.append((gb, pb))
                pieces = next_pieces
            for pa, pb in pieces:
                if pb - pa >= 2 * BIN_MINUTES:
                    f2 = dict(fs)
                    f2["start_week_min"] = pa
                    f2["end_week_min"] = pb
                    kept_frags.append(f2)

        merged = sorted(group_stays + kept_frags + solo_stays, key=lambda x: (x["start_week_min"], x["end_week_min"]))
        if merged:
            new_stays[aid] = merged

    hash_after = immutable_binding_signature(new_events, new_stays)
    if hash_before != hash_after:
        raise RuntimeError("Ours-Shuffled violated immutable binding hash contract!")

    # Compute empirical marginal W1 drift across shuffled multi-segment durations
    marginal_drift = None
    if orig_durs_all and new_durs_all:
        a = np.sort(np.asarray(orig_durs_all, dtype=float))
        b = np.sort(np.asarray(new_durs_all, dtype=float))
        marginal_drift = round(float(np.mean(np.abs(a - b))), 4)

    # Verify non-infeasible subset independently
    active_bound_events = [e for e in new_events if e["group_event_id"] not in infeasible_geids]
    ver = verify_bound_schedule(new_stays, active_bound_events, group_result["unserved_group_events"], active_bound_events, scene)

    return {
        "method": "Ours-Shuffled",
        "weekly_agent_stays": new_stays,
        "bound_group_events": new_events,
        "unserved_group_events": list(group_result["unserved_group_events"]),
        "verification": ver,
        "timing_control_audit": {
            "binding_hash_before": hash_before,
            "binding_hash_after": hash_after,
            "immutable_bindings_verified": hash_before == hash_after,
            "eligible_multi_segment_events": eligible_multi,
            "shuffled_events": shuffled_ok,
            "infeasible_events": infeasible_count,
            "unchanged_vectors": unchanged_vectors,
            "total_redraws": total_redraws,
            "clipped_adjacent_fragments": clipped_fragments,
            "marginal_drift_w1_min": marginal_drift,
            "backoff_counts": dict(sorted(backoff_counts.items())),
            "pair_coverage_fraction": round(shuffled_ok / eligible_multi, 6) if eligible_multi else None,
        },
        "timings": {"timing_shuffle_s": round(perf_counter() - t0, 4)},
    }
