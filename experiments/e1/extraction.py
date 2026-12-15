"""Barrier-aware extraction: cohorts, exact pairs, v4-direct groups, zone segments, and exposure."""
from __future__ import annotations

from array import array
from collections import Counter, defaultdict
from typing import Any, Iterable

from .contracts import (
    BIN_MINUTES,
    DAY_BINS,
    MASKED,
    WEEK_BINS,
    day_class,
    hour_band_of_minute,
    week_origin_minutes,
)
from .masking import (
    build_barrier_and_filter_sessions,
    extract_days_masked,
    make_states_masked,
)
from .tracking import import_graph_modules


def stays_masked(
    state: array,
    places: dict[int, tuple[str, str, str]],
    min_bins: int = 6,
    gap_bins: int = 2,
) -> list[tuple[str, int, int]]:
    """Barrier-aware cohorts.stays: flush immediately at MASKED (-2); bridge <= gap_bins of UNKNOWN (-1)."""
    out: list[tuple[str, int, int]] = []
    current: str | None = None
    start = 0
    last = 0
    silent = 0
    for t, ap in enumerate(state):
        if ap == MASKED:
            if current is not None:
                out.append((current, start, last + 1))
                current = None
            silent = 0
            continue
        if ap < 0:
            silent += 1
            if current is not None and silent > gap_bins:
                out.append((current, start, last + 1))
                current = None
            continue
        silent = 0
        place = places[ap][0]
        if place != current:
            if current is not None:
                out.append((current, start, last + 1))
            current, start = place, t
        last = t
    if current is not None:
        out.append((current, start, last + 1))
    return [s for s in out if s[2] - s[1] >= min_bins]


def week_events_masked(states: dict[int, array], places: dict[int, tuple[str, str, str]]) -> list[dict[str, Any]]:
    gm = import_graph_modules()
    by_place_day: dict[tuple[str, int], list[tuple[int, int, int]]] = defaultdict(list)
    for dev in sorted(states):
        for place, a, b in stays_masked(states[dev], places):
            by_place_day[place, a // DAY_BINS].append((dev, a, b))
    out: list[dict[str, Any]] = []
    for (place, day), items in sorted(by_place_day.items()):
        for e in gm.co.find_events(items):
            out.append({"place": place, "day": day, **e})
    return out


def presence_edge_masked(
    state: array,
    t: int,
    ap: int,
    step: int,
    gap_bins: int = 2,
    look: int = 6,
) -> tuple[int, str, int | None]:
    """Barrier-aware episodes.presence_edge: stop immediately at MASKED (-2) in both scan loops."""
    n = len(state)
    edge, i, silent = t, t + step, 0
    while 0 <= i < n:
        here = state[i]
        if here == ap:
            edge, silent = i, 0
        elif here == MASKED:
            return edge, "masked", None
        elif here >= 0:
            return edge, "observed", here
        else:
            silent += 1
            if silent > gap_bins:
                break
        i += step
    else:
        return edge, "week_edge", None

    for k in range(1, look + 1):
        j = edge + step * k
        if not 0 <= j < n:
            break
        if state[j] == MASKED:
            return edge, "unobserved", None
        if state[j] >= 0:
            return edge, "unobserved", state[j]
    return edge, "unobserved", None


def pair_edge_masked(su: array, sv: array, t: int, step: int, gap_bins: int = 2) -> str:
    """Barrier-aware episodes.pair_edge: stop immediately on MASKED (-2) for either device."""
    n = len(su)
    for k in range(1, gap_bins + 2):
        i = t + step * k
        if not 0 <= i < n:
            return "week_edge"
        if su[i] == MASKED or sv[i] == MASKED:
            return "masked"
        if su[i] >= 0 and sv[i] >= 0:
            return "apart"
    return "unobserved"


def context_masked(e: dict[str, Any], su: array, sv: array) -> dict[str, Any]:
    first, last = e["start_bin"], e["end_bin"] - 1
    ap_in, ap_out = e["aps"][0], e["aps"][-1]
    out: dict[str, Any] = {
        "start_reason": pair_edge_masked(su, sv, first, -1),
        "end_reason": pair_edge_masked(su, sv, last, 1),
    }
    sides: dict[str, tuple[int, str, int | None, int, str, int | None]] = {}
    for name, state in (("u", su), ("v", sv)):
        arrive, arrived, before = presence_edge_masked(state, first, ap_in, -1)
        leave, left, after = presence_edge_masked(state, last, ap_out, 1)
        sides[name] = (arrive, arrived, before, leave, left, after)
        out.update(
            {
                f"{name}_arrive_bin": arrive,
                f"{name}_arrival": arrived,
                f"{name}_before_ap": before,
                f"{name}_leave_bin": leave,
                f"{name}_departure": left,
                f"{name}_after_ap": after,
            }
        )
    (au, wu, bu, lu, xu, fu), (av, wv, bv, lv, xv, fv) = sides["u"], sides["v"]
    out["arrival_lag_minutes"] = abs(au - av) * BIN_MINUTES if wu == wv == "observed" else None
    out["departure_lag_minutes"] = abs(lu - lv) * BIN_MINUTES if xu == xv == "observed" else None
    out["came_from_same_place"] = bu is not None and bu == bv
    out["left_to_same_place"] = fu is not None and fu == fv
    out["kind"] = "co_movement" if e["moves_together"] else "co_dwelling"
    return out


def pair_episodes_masked(
    u: int,
    v: int,
    states: dict[int, array],
    masks: dict[int, tuple[int, dict[int, int]]],
    crowd: dict[int, Counter],
    barriers: dict[int, int] | None = None,
    gap_bins: int = 2,
    min_bins: int = 3,
) -> list[dict[str, Any]]:
    """Barrier-aware episodes.pair_episodes: never bridge or look across any barrier bit of u or v."""
    ku, au = masks[u]
    kv, av = masks[v]
    together = 0
    for ap in au.keys() & av.keys():
        together |= au[ap] & av[ap]
    if not together:
        return []
    bu = (barriers or {}).get(u, 0)
    bv = (barriers or {}).get(v, 0)
    pair_barrier = bu | bv
    apart = ku & kv & ~together
    blocked = apart | pair_barrier
    su, sv = states[u], states[v]

    episodes: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    rem = together
    while rem:
        low = rem & -rem
        t = low.bit_length() - 1
        rem ^= low
        if current is not None:
            gap = t - current["last"] - 1
            gap_mask = ((1 << gap) - 1) << (current["last"] + 1) if gap else 0
            if gap <= gap_bins and not (blocked & gap_mask):
                current["unknown_bins"] += gap
                current["bridged"].extend(range(current["last"] + 1, t))
            else:
                episodes.append(current)
                current = None
        ap = su[t]
        n = crowd[ap][t]
        if current is None:
            current = {
                "start": t,
                "last": t,
                "together_bins": 0,
                "unknown_bins": 0,
                "aps": [],
                "weighted_minutes": 0.0,
                "crowd": [],
                "changes": [],
                "bridged": [],
            }
        if not current["aps"] or current["aps"][-1] != ap:
            if current["aps"]:
                current["changes"].append(t)
            current["aps"].append(ap)
        current["last"] = t
        current["together_bins"] += 1
        current["weighted_minutes"] += BIN_MINUTES / max(1, n - 1)
        current["crowd"].append(n)
    if current is not None:
        episodes.append(current)

    out: list[dict[str, Any]] = []
    for e in episodes:
        if e["together_bins"] < min_bins:
            continue
        crowd_values = sorted(e["crowd"])
        out.append(
            {
                "u": u,
                "v": v,
                "day": e["start"] // DAY_BINS,
                "start_bin": e["start"],
                "end_bin": e["last"] + 1,
                "together_minutes": e["together_bins"] * BIN_MINUTES,
                "unknown_minutes": e["unknown_bins"] * BIN_MINUTES,
                "weighted_minutes": round(e["weighted_minutes"], 3),
                "median_crowd": crowd_values[len(crowd_values) // 2],
                "max_crowd": crowd_values[-1],
                "aps": e["aps"],
                "moves_together": len(e["aps"]) - 1,
                "ap_change_bins": e["changes"],
                "bridged_bins": e["bridged"],
                "starts_at_week_edge": e["start"] == 0,
                "ends_at_week_edge": e["last"] == WEEK_BINS - 1,
            }
        )
    for i, e in enumerate(out):
        e.update(context_masked(e, su, sv))
        if i + 1 < len(out):
            gap_lo = e["end_bin"]
            gap_hi = out[i + 1]["start_bin"]
            if pair_barrier and gap_hi > gap_lo:
                between = ((1 << (gap_hi - gap_lo)) - 1) << gap_lo
                if pair_barrier & between:
                    e["gap_to_next_minutes"] = None
                    continue
            e["gap_to_next_minutes"] = (gap_hi - gap_lo) * BIN_MINUTES
        else:
            e["gap_to_next_minutes"] = None
    return out


def _roster_barrier_blocked(
    prev_members: frozenset[int],
    roster: frozenset[int],
    t_prev: int,
    t: int,
    barriers: dict[int, int],
) -> bool:
    """True iff any involved member crossed a masked bin between t_prev and t (inclusive of edge mask)."""
    if not barriers:
        return False
    mid_mask = ((1 << (t - t_prev - 1)) - 1) << (t_prev + 1) if t > t_prev + 1 else 0
    if mid_mask:
        for m in prev_members | roster:
            if barriers.get(m, 0) & mid_mask:
                return True
    # Departing member entered a masked bin at t
    bit_t = 1 << t
    for m in prev_members - roster:
        if barriers.get(m, 0) & bit_t:
            return True
    # Joining member came out of a masked bin at t_prev
    bit_prev = 1 << t_prev
    for m in roster - prev_members:
        if barriers.get(m, 0) & bit_prev:
            return True
    return False


def track_masked(
    groups: dict[int, list[tuple[frozenset[int], int]]],
    barriers: dict[int, int] | None = None,
    gap_bins: int = 2,
    jaccard: float = 0.5,
) -> list[dict[str, Any]]:
    """Barrier-aware groups.track: never link, split, or merge tracks across an involved member's barrier."""
    bmap = barriers or {}
    tracks: list[dict[str, Any]] = []
    live: list[int] = []
    for t in sorted(groups):
        live = [k for k in live if tracks[k]["last"] >= t - 1 - gap_bins]
        current_members = {k: tracks[k]["rosters"][-1][1] for k in live}
        used: set[int] = set()
        for roster, ap in groups[t]:
            best = None
            best_j = 0.0
            blocked_by_mask = False
            for k, members in current_members.items():
                if k in used:
                    continue
                j = len(roster & members) / len(roster | members)
                if j >= jaccard and _roster_barrier_blocked(members, roster, tracks[k]["last"], t, bmap):
                    blocked_by_mask = True
                    tracks[k]["blocked_end_by_mask"] = True
                    continue
                if j > best_j:
                    best, best_j = k, j
            if best is not None and best_j >= jaccard:
                tr = tracks[best]
                prev = tr["rosters"][-1][1]
                tr["joins"] += len(roster - prev)
                tr["leaves"] += len(prev - roster)
                if ap != tr["aps"][-1]:
                    tr["aps"].append(ap)
                tr["rosters"].append((t, roster, ap))
                tr["last"] = t
                used.add(best)
            else:
                origin = []
                for k, members in current_members.items():
                    if len(roster & members) >= 2:
                        if _roster_barrier_blocked(members, roster, tracks[k]["last"], t, bmap):
                            blocked_by_mask = True
                            tracks[k]["blocked_end_by_mask"] = True
                        else:
                            origin.append(k)
                tracks.append(
                    {
                        "first": t,
                        "last": t,
                        "rosters": [(t, roster, ap)],
                        "aps": [ap],
                        "joins": 0,
                        "leaves": 0,
                        "split_from": origin[0] if origin else None,
                        "merged_into": None,
                        "blocked_start_by_mask": blocked_by_mask,
                        "blocked_end_by_mask": False,
                    }
                )
                k_new = len(tracks) - 1
                live.append(k_new)
                used.add(k_new)

        for k in live:
            tr = tracks[k]
            if tr["last"] == t - 1 and k not in used and tr["merged_into"] is None:
                for other in used:
                    if other != k:
                        other_members = tracks[other]["rosters"][-1][1]
                        prev_members = tr["rosters"][-1][1]
                        if len(other_members & prev_members) >= 2:
                            if _roster_barrier_blocked(prev_members, other_members, tr["last"], t, bmap):
                                tr["blocked_end_by_mask"] = True
                                tracks[other]["blocked_start_by_mask"] = True
                            else:
                                tr["merged_into"] = other
                                break
    return tracks


def _member_edge_hits_mask(state: array, t: int, step: int, gap_bins: int = 2) -> bool:
    n = len(state)
    for k in range(1, gap_bins + 2):
        i = t + step * k
        if not 0 <= i < n:
            return False
        if state[i] == MASKED:
            return True
        if state[i] >= 0:
            return False
    return False


def track_edge_reasons(
    tr: dict[str, Any],
    reasons: dict[str, dict[int, dict[tuple[int, int], str]]],
    states: dict[int, array],
    has_barriers: bool,
    gap_bins: int = 2,
) -> tuple[str, str]:
    """Return (start_reason, end_reason) in {'masked', 'week_edge', 'observed', 'unobserved'} with mask precedence."""
    first_roster = tr["rosters"][0][1]
    last_roster = tr["rosters"][-1][1]
    starts = [r for (u, v), r in reasons["start"].get(tr["first"], {}).items() if u in first_roster and v in first_roster]
    ends = [r for (u, v), r in reasons["end"].get(tr["last"] + 1, {}).items() if u in last_roster and v in last_roster]

    start_masked = (
        has_barriers
        and (
            "masked" in starts
            or tr.get("blocked_start_by_mask", False)
            or any(_member_edge_hits_mask(states[m], tr["first"], -1, gap_bins) for m in first_roster)
        )
    )
    if start_masked:
        start_reason = "masked"
    elif "apart" in starts:
        start_reason = "observed"
    elif tr["first"] == 0 or "week_edge" in starts:
        start_reason = "week_edge"
    else:
        start_reason = "unobserved"

    end_masked = (
        has_barriers
        and (
            "masked" in ends
            or tr.get("blocked_end_by_mask", False)
            or any(_member_edge_hits_mask(states[m], tr["last"], 1, gap_bins) for m in last_roster)
        )
    )
    if end_masked:
        end_reason = "masked"
    elif "apart" in ends:
        end_reason = "observed"
    elif tr["last"] == WEEK_BINS - 1 or "week_edge" in ends:
        end_reason = "week_edge"
    else:
        end_reason = "unobserved"

    return start_reason, end_reason


def _role_active_intervals(tr: dict[str, Any]) -> dict[str, list[list[int]]]:
    """Capture per-role contiguous active bin intervals directly from tr['rosters'] before segmentation."""
    order: list[int] = []
    for _, roster, _ in tr["rosters"]:
        order.extend(sorted(m for m in roster if m not in order))
    role_of = {m: f"m{i}" for i, m in enumerate(order)}
    bins_by_role: dict[str, list[int]] = defaultdict(list)
    for t, roster, _ in tr["rosters"]:
        for m in roster:
            bins_by_role[role_of[m]].append(t)
    intervals: dict[str, list[list[int]]] = {}
    for rname, tlist in bins_by_role.items():
        runs: list[list[int]] = []
        for t in tlist:
            if runs and t == runs[-1][1]:
                runs[-1][1] = t + 1
            else:
                runs.append([t, t + 1])
        intervals[rname] = runs
    return intervals


def exposure_masked(
    states: dict[int, array],
    places: dict[int, tuple[str, str, str]],
    barriers: dict[int, int] | None = None,
    gap_bins: int = 2,
) -> dict[str, Any]:
    """Compute eligible observed formation exposure H(c) matching groups.exposure plus barrier lookback exclusion."""
    bmap = barriers or {}
    hourly: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0] * 24))
    by_context: dict[tuple[str, str, str], float] = defaultdict(float)
    excluded_mask_bins = 0
    eligible_bins = 0
    step_hours = BIN_MINUTES / 60.0

    for dev, state in states.items():
        has_b = bool(bmap.get(dev, 0))
        for t, ap in enumerate(state):
            if ap < 0 or t <= gap_bins:
                continue
            if has_b and _member_edge_hits_mask(state, t, -1, gap_bins):
                excluded_mask_bins += 1
                continue
            eligible_bins += 1
            ptype = places[ap][1]
            dcls = day_class(t // DAY_BINS)
            minute_of_day = (t % DAY_BINS) * BIN_MINUTES
            hour = minute_of_day // 60
            band = hour_band_of_minute(minute_of_day)
            hourly[ptype][dcls][hour] += step_hours
            by_context[(ptype, band, dcls)] += step_hours

    hourly_out = {
        p: {d: [round(h, 4) for h in hrs] for d, hrs in days.items()}
        for p, days in hourly.items()
    }
    context_out = {f"{p}|{b}|{d}": round(v, 4) for (p, b, d), v in sorted(by_context.items())}
    return {
        "hourly": hourly_out,
        "by_context": context_out,
        "eligible_bins": eligible_bins,
        "excluded_mask_lookback_bins": excluded_mask_bins,
    }


def extract_week_masked(
    raw_by_device: dict[str, Any],
    *,
    week: str,
    scene: dict[str, Any],
    masked_aps: set[str] | frozenset[str],
    ranks: dict[str, int],
    cohort_events_hist: dict[int, list[dict[str, Any]]],
    place_info: dict[str, tuple[str, str]],
    cohort_window: int = 3,
    place_table: dict[str, tuple[str, str, str]] | None = None,
    levels_table: dict[str, dict[str, str]] | None = None,
    preserve_input_order: bool = True,
) -> dict[str, Any]:
    """Run barrier-aware M0 extraction for one week (v4-direct, zone segmentation, global AP codes)."""
    gm = import_graph_modules()
    start = week_origin_minutes(week)

    if place_table is None:
        place_table = {
            ap: (scene["ap_to_place"][ap], scene["ap_to_type"][ap], scene["ap_to_place"][ap])
            for ap in scene["ap_to_place"]
        }
        for ex_ap in scene.get("excluded_aps", ()):
            place_table[ex_ap] = (ex_ap, "excluded", ex_ap)
    if levels_table is None:
        levels_table = {
            ap: {
                "place": scene["ap_to_place"][ap],
                "zone": scene["ap_to_zone"][ap],
                "building": scene["ap_to_building"][ap],
            }
            for ap in scene["ap_to_place"]
        }

    # Drop excluded APs (e.g., off-campus Karakoy) first, matching E2
    kept_dict, excluded_count = gm.pm.drop_excluded({start: raw_by_device}, place_table)
    raw_eligible = kept_dict[start]

    filtered, barriers_by_key, mask_stats = build_barrier_and_filter_sessions(raw_eligible, masked_aps)
    sessions, ap_ids = gm.wt.encode(filtered, ranks)
    barriers_by_rank = {ranks[k]: barriers_by_key[k] for k in filtered if barriers_by_key[k]}
    has_barriers = bool(barriers_by_rank)

    stats = Counter()
    states, masks, transitions = make_states_masked(sessions, stats, barriers=barriers_by_rank)
    names = {r: k for k, r in ranks.items()}
    places = gm.co.place_of(ap_ids, place_table)
    place_info.update({pid: (kind, label) for pid, kind, label in places.values()})

    # Cohort anchors (within fold, arm, chronology, max cohort_window weeks)
    cohort_events_hist[start] = week_events_masked(states, places)
    while len(cohort_events_hist) > cohort_window:
        del cohort_events_hist[min(cohort_events_hist)]
    anchors, _ = gm.co.link_anchors(cohort_events_hist, place_info)
    for anchor in anchors:
        anchor["cohort"] = [names[x] for x in anchor["cohort"]]
    cohort_index = gm.gr.cohort_events(anchors, start)
    stats["anchors"] = len(anchors)
    stats["excluded"] = excluded_count

    # Censor-aware individual days
    days_list = list(
        extract_days_masked(states, names, places, ap_ids, scene["ap_to_zone"], week=week)
    )

    # Stream exact pairs -> barrier-aware pair_episodes -> v4-direct filter
    crowd = gm.ep.occupancy(states)
    at = gm.ep.cell_index(states)
    companions: list[dict[str, Any]] = []
    reasons: dict[str, dict[int, dict[tuple[int, int], str]]] = {
        "start": defaultdict(dict),
        "end": defaultdict(dict),
    }
    for u, v in gm.ep.exact_pairs(states, at):
        stats["candidate_pairs"] += 1
        for item in pair_episodes_masked(u, v, states, masks, crowd, barriers=barriers_by_rank):
            stats["episodes"] += 1
            score = gm.gr.coordination(item, crowd)
            if score < gm.gr.COORD_MIN:
                continue
            item["direct"] = score
            item["cohort_event"] = gm.gr.in_cohort_event(
                item, (names[u], names[v]), places[item["aps"][0]][0], cohort_index
            )
            companions.append(item)
            reasons["start"][item["start_bin"]][u, v] = item["start_reason"]
            reasons["end"][item["end_bin"]][u, v] = item["end_reason"]

    stats["companion_episodes"] = len(companions)

    assembled = gm.gr.assemble(companions)
    raw_tracks = track_masked(assembled, barriers=barriers_by_rank)
    tracks = [tr for tr in raw_tracks if tr["last"] - tr["first"] + 1 >= gm.gr.MIN_GROUP_BINS]
    for tr in tracks:
        sr, er = track_edge_reasons(tr, reasons, states, has_barriers)
        tr["start_reason"] = sr
        tr["end_reason"] = er
        tr["formation_observed"] = sr == "observed"
        tr["dissolution_observed"] = er == "observed"

    eval_result = {
        "episodes": companions,
        "names": names,
        "place": places,
        "ap_ids": ap_ids,
        "variant": "v4-direct",
        "companions": companions,
        "tracks": tracks,
        "occupancy": crowd,
    }
    records = gm.sg.segment_tracks(eval_result, cohort_index, levels_table, "zone")
    for idx, (rec, tr) in enumerate(zip(records, tracks)):
        rec["week"] = week
        rec["_keys"] = rec.pop("_members")
        rec["episode_id"] = f"{week}-g{idx:06d}"
        rec["start_reason"] = tr["start_reason"]
        rec["end_reason"] = tr["end_reason"]
        rec["role_active_intervals"] = _role_active_intervals(tr)

    exp_info = exposure_masked(states, places, barriers=barriers_by_rank)
    stats["groups"] = len(records)

    return {
        "week": week,
        "states": states,
        "masks": masks,
        "barriers": barriers_by_rank,
        "ap_ids": ap_ids,
        "places": places,
        "names": names,
        "days": days_list,
        "groups": records,
        "exposure": exp_info,
        "stats": dict(stats),
        "mask_stats": mask_stats,
    }


def extract_multi_week_masked(
    weeks_sessions: list[tuple[str, dict[str, Any]]],
    *,
    scene: dict[str, Any],
    masked_aps: set[str] | frozenset[str],
    cohort_window: int = 3,
    place_table: dict[str, tuple[str, str, str]] | None = None,
    levels_table: dict[str, dict[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """Run chronological extraction across ordered weeks with rolling cohort context."""
    ranks: dict[str, int] = {}
    cohort_hist: dict[int, list[dict[str, Any]]] = {}
    place_info: dict[str, tuple[str, str]] = {}
    results: list[dict[str, Any]] = []
    for week, raw in weeks_sessions:
        res = extract_week_masked(
            raw,
            week=week,
            scene=scene,
            masked_aps=masked_aps,
            ranks=ranks,
            cohort_events_hist=cohort_hist,
            place_info=place_info,
            cohort_window=cohort_window,
            place_table=place_table,
            levels_table=levels_table,
        )
        results.append(res)
    return results


def to_e2_group_record(rec: dict[str, Any]) -> dict[str, Any]:
    """Strip E1-only metadata fields to compare against E2 group records."""
    skip = {"episode_id", "start_reason", "end_reason", "role_active_intervals"}
    return {k: v for k, v in rec.items() if k not in skip}
