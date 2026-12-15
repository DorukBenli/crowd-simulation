"""Method-blind AP observation adapter and common weekly detector (M3 / T-013)."""
from __future__ import annotations

from collections import Counter, defaultdict
from time import perf_counter
from typing import Any

import numpy as np

from .contracts import BIN_MINUTES, WEEK_BINS, WEEK_MINUTES, derive_seed
from .extraction import extract_week_masked
from .tracking import import_graph_modules


def schedule_to_ap_sessions(
    weekly_agent_stays: dict[str, list[dict[str, Any]]],
    scene: dict[str, Any],
    ap_weights_by_place: dict[str, dict[str, int]],
    seed: int,
) -> tuple[dict[str, list[tuple[int, int, str]]], dict[str, Any]]:
    """Convert anonymous bound schedules into week-local AP intervals blindly.

    - NEVER reads method name, group_event_id, or intended group labels!
    - Preserves sampled gaps, censoring, and 5-minute resolution (no second dropout process).
    - Persistent AP within a stay: selects an eligible AP for the stay's bound place_id using
      source-estimated conditional weights if supported, otherwise uniform static fallback
      (which automatically applies to all places in hidden region R).
    """
    rng = np.random.default_rng(derive_seed(seed, "sensor_ap_assignment"))
    place_to_aps = scene["place_to_aps"]
    zones = scene["zones"]

    sessions: dict[str, list[tuple[int, int, str]]] = {}
    sensor_diag = Counter()

    for aid in sorted(weekly_agent_stays):
        stays = weekly_agent_stays[aid]
        ivs: list[tuple[int, int, str]] = []
        # Repeat-place AP persistence within a stay (and consistent AP selection per stay)
        for stay in stays:
            a = max(0, int(stay["start_week_min"]))
            b = min(WEEK_MINUTES, int(stay["end_week_min"]))
            if b <= a:
                continue
            pid = stay.get("place_id")
            zid = stay["zone"]
            eligible_aps = place_to_aps.get(pid) if pid else None
            if not eligible_aps:
                eligible_aps = zones[zid]["ap_ids"]
            if len(eligible_aps) == 1:
                ap = eligible_aps[0]
                sensor_diag["single_ap_place_stays"] += 1
            else:
                wmap = ap_weights_by_place.get(pid or "")
                if wmap:
                    weights = np.array([float(wmap.get(ap_n, 0)) for ap_n in eligible_aps], dtype=float)
                    if weights.sum() > 0:
                        weights /= weights.sum()
                        ap = eligible_aps[int(rng.choice(len(eligible_aps), p=weights))]
                        sensor_diag["weighted_multi_ap_stays"] += 1
                    else:
                        ap = eligible_aps[int(rng.integers(0, len(eligible_aps)))]
                        sensor_diag["uniform_fallback_multi_ap_stays"] += 1
                else:
                    ap = eligible_aps[int(rng.integers(0, len(eligible_aps)))]
                    sensor_diag["uniform_fallback_multi_ap_stays"] += 1
            ivs.append((a, b, ap))
        if ivs:
            sessions[aid] = sorted(ivs)

    sensor_diag["agents_with_ap_sessions"] = len(sessions)
    sensor_diag["total_ap_intervals"] = sum(len(v) for v in sessions.values())
    return sessions, dict(sorted(sensor_diag.items()))


def observe_and_detect_week(
    ap_sessions: dict[str, list[tuple[int, int, str]]],
    scene: dict[str, Any],
    *,
    week: str,
    cohort_window: int = 1,
) -> dict[str, Any]:
    """Run the exact common campus-wide detector on one week of AP sessions (real or synthetic).

    - Uses ONE shared AP codebook per week via week_trial.encode.
    - Applies identical make_states, exact_pairs, crowd weighting, v4-direct, assemble, track,
      and zone segmentation rules on both real and synthetic histories.
    - Symmetric scoring context: cohort_window=1 resets multi-week cohort history on both sides.
    - Detects across the COMPLETE campus (all 194 zones) BEFORE any region-R filtering.
    """
    t0 = perf_counter()
    res = extract_week_masked(
        ap_sessions,
        week=week,
        scene=scene,
        masked_aps=set(),
        ranks={},
        cohort_events_hist={},
        place_info={},
        cohort_window=cohort_window,
    )

    # Sensor & detection diagnostics
    states = res["states"]
    ap_ids = res["ap_ids"]
    known_bins = 0
    total_bins = 0
    ap_switches = 0
    short_runs = int(res["stats"].get("short_run_bins_suppressed", 0))
    crowd_sizes: list[int] = []
    gm = import_graph_modules()
    occ = gm.ep.occupancy(states)
    for bins_map in occ.values():
        crowd_sizes.extend(bins_map.values())
    for st in states.values():
        prev = -1
        for ap_c in st:
            if ap_c >= 0:
                known_bins += 1
                if prev >= 0 and prev != ap_c:
                    ap_switches += 1
            prev = ap_c
        total_bins += len(st)

    res["sensor_diagnostics"] = {
        "agents_observed": len(states),
        "known_bins": known_bins,
        "known_bin_fraction": round(known_bins / max(1, total_bins), 6),
        "ap_switches": ap_switches,
        "short_run_bins_suppressed": short_runs,
        "median_ap_crowd": float(np.median(crowd_sizes)) if crowd_sizes else 0.0,
        "p95_ap_crowd": float(np.percentile(crowd_sizes, 95)) if crowd_sizes else 0.0,
        "detected_groups_campus": len(res["groups"]),
        "detection_s": round(perf_counter() - t0, 4),
    }
    return res


def compute_internal_recovery_diagnostics(
    planned_group_events: list[dict[str, Any]],
    bound_group_events: list[dict[str, Any]],
    detected_groups: list[dict[str, Any]],
) -> dict[str, Any]:
    """Internal synthetic recovery diagnostics (strictly separate from real-distribution metrics).

    Compares unordered co-present pairs by (zone, 5-min bin), deduplicated within bin.
    """
    def _event_pairs(events: list[dict[str, Any]], use_zone: bool) -> set[tuple[str, int, str, str]]:
        pairs: set[tuple[str, int, str, str]] = set()
        for ev in events:
            role_map = ev.get("role_assignments") or {}
            for seg in ev.get("segments") or []:
                loc = seg.get("zone") if use_zone else seg.get("slot")
                if not loc:
                    continue
                b0 = int(seg["start_week_min"]) // BIN_MINUTES
                b1 = int(seg["end_week_min"]) // BIN_MINUTES
                members = sorted({role_map[r] for r in seg.get("present") or [] if r in role_map})
                if len(members) < 2:
                    continue
                for i in range(len(members)):
                    u = members[i]
                    for j in range(i + 1, len(members)):
                        v = members[j]
                        for t in range(b0, b1):
                            pairs.add((loc, t, u, v))
        return pairs

    def _detected_pairs(groups: list[dict[str, Any]]) -> set[tuple[str, int, str, str]]:
        pairs: set[tuple[str, int, str, str]] = set()
        for g in groups:
            role_to_key = dict(zip(g["roles"], g["_keys"]))
            raw_ivs = g.get("role_active_intervals") or {}
            # Build per-bin active member set from actual roster intervals when available
            for seg in g["segments"]:
                zid = seg["place_id"]
                b0, b1 = int(seg["start_bin"]), int(seg["end_bin"])
                if raw_ivs:
                    active_by_bin: dict[int, list[str]] = defaultdict(list)
                    for r, ivs in raw_ivs.items():
                        k_id = role_to_key.get(r)
                        if not k_id:
                            continue
                        for a, b in ivs:
                            lo, hi = max(b0, int(a)), min(b1, int(b))
                            for t in range(lo, hi):
                                active_by_bin[t].append(k_id)
                    for t, mlist in active_by_bin.items():
                        ms = sorted(set(mlist))
                        for i in range(len(ms)):
                            for j in range(i + 1, len(ms)):
                                pairs.add((zid, t, ms[i], ms[j]))
                else:
                    ms = sorted({role_to_key[r] for r in seg["present"] if r in role_to_key})
                    for i in range(len(ms)):
                        for j in range(i + 1, len(ms)):
                            for t in range(b0, b1):
                                pairs.add((zid, t, ms[i], ms[j]))
        return pairs

    # Note: planned events before binding don't have zones yet; compare planned count vs bound count
    # and bound zone-bin pairs vs redetected zone-bin pairs!
    bound_pairs = _event_pairs(bound_group_events, use_zone=True)
    det_pairs = _detected_pairs(detected_groups)
    inter = bound_pairs & det_pairs

    n_planned = len(planned_group_events)
    n_bound = len(bound_group_events)
    n_det = len(detected_groups)
    planned_roles = sum(len(e.get("roles") or ()) for e in planned_group_events)
    bound_roles = sum(len(e.get("roles") or ()) for e in bound_group_events)

    return {
        "planned_events": n_planned,
        "bound_events": n_bound,
        "detected_groups": n_det,
        "planned_vs_bound_event_recall": round(n_bound / n_planned, 6) if n_planned else None,
        "planned_vs_bound_role_recall": round(bound_roles / planned_roles, 6) if planned_roles else None,
        "bound_zone_bin_pairs": len(bound_pairs),
        "detected_zone_bin_pairs": len(det_pairs),
        "recovered_zone_bin_pairs": len(inter),
        "extra_detected_zone_bin_pairs": len(det_pairs - bound_pairs),
        "bound_vs_redetected_pair_recall": round(len(inter) / len(bound_pairs), 6) if bound_pairs else None,
        "detected_pair_precision": round(len(inter) / len(det_pairs), 6) if det_pairs else None,
    }
