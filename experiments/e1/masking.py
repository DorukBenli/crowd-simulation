"""Pre-binning spatial barrier construction and censor-aware state/day extraction for E1."""
from __future__ import annotations

from array import array
from collections import Counter, defaultdict
from itertools import groupby
from typing import Any, Iterator

from .contracts import BIN_MINUTES, DAY_BINS, MASKED, UNKNOWN, WEEK_BINS, WEEK_MINUTES


def _iter_set_bits(mask: int) -> Iterator[int]:
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


def _clip_interval_around_barrier(a: int, b: int, barrier: int) -> list[tuple[int, int]]:
    """Clip half-open minute interval [a, b) removing any 5-minute bin set in barrier."""
    if a >= b:
        return []
    first_bin = a // BIN_MINUTES
    last_bin = (b - 1) // BIN_MINUTES
    span_mask = ((1 << (last_bin - first_bin + 1)) - 1) << first_bin
    if not (barrier & span_mask):
        return [(a, b)]
    out: list[tuple[int, int]] = []
    cur_start: int | None = None
    for t in range(first_bin, last_bin + 1):
        if (barrier >> t) & 1:
            if cur_start is not None:
                out.append((cur_start, t * BIN_MINUTES))
                cur_start = None
        else:
            if cur_start is None:
                cur_start = max(a, t * BIN_MINUTES)
    if cur_start is not None:
        out.append((cur_start, b))
    return out


def build_barrier_and_filter_sessions(
    raw_by_device: dict[str, Any],
    masked_aps: set[str] | frozenset[str],
) -> tuple[dict[str, list[tuple[int, int, str]]], dict[str, int], dict[str, int]]:
    """Derive per-device barrier bitsets from masked_aps, remove masked APs, and clip remaining intervals.

    Any 5-minute bin touched by even 1 minute of an in-R session is set in the barrier bitmap
    BEFORE majority selection or short-run suppression. Remaining non-R intervals are clipped
    outside barrier bins so target AP identity/multiplicity inside a fixed barrier bitmap cannot
    affect non-R state binning or conflict statistics.
    """
    filtered: dict[str, list[tuple[int, int, str]]] = {}
    barriers: dict[str, int] = {}
    stats = Counter()

    if not masked_aps:
        for dev, intervals in raw_by_device.items():
            kept = sorted({(int(a), int(b), str(ap)) for a, b, ap in intervals if int(b) > int(a)})
            if kept:
                filtered[dev] = kept
                barriers[dev] = 0
        stats["devices_input"] = len(raw_by_device)
        stats["devices_retained_pre_bin"] = len(filtered)
        stats["devices_dropped_mask_only"] = 0
        stats["masked_device_bins"] = 0
        return filtered, barriers, dict(stats)

    for dev, intervals in raw_by_device.items():
        stats["devices_input"] += 1
        bmask = 0
        non_r: list[tuple[int, int, str]] = []
        for a_raw, b_raw, ap in intervals:
            a = max(0, int(a_raw))
            b = min(WEEK_MINUTES, int(b_raw))
            if b <= a:
                continue
            if ap in masked_aps:
                first_bin = a // BIN_MINUTES
                last_bin = (b - 1) // BIN_MINUTES
                bmask |= ((1 << (last_bin - first_bin + 1)) - 1) << first_bin
                stats["masked_intervals_removed"] += 1
            else:
                non_r.append((a, b, str(ap)))

        if not non_r:
            if bmask:
                stats["devices_dropped_mask_only"] += 1
                stats["masked_device_bins_dropped_devices"] += bmask.bit_count()
            continue

        kept: set[tuple[int, int, str]] = set()
        if bmask:
            for a, b, ap in non_r:
                for ca, cb in _clip_interval_around_barrier(a, b, bmask):
                    if cb > ca:
                        kept.add((ca, cb, ap))
        else:
            kept.update(non_r)

        if not kept:
            if bmask:
                stats["devices_dropped_mask_only"] += 1
                stats["masked_device_bins_dropped_devices"] += bmask.bit_count()
            continue

        filtered[dev] = sorted(kept)
        barriers[dev] = bmask
        stats["devices_retained_pre_bin"] += 1
        stats["masked_device_bins"] += bmask.bit_count()

    return filtered, barriers, dict(stats)


def make_states_masked(
    sessions: dict[int, Any],
    stats: Counter,
    *,
    barriers: dict[int, int] | None = None,
    contiguous_handoffs: bool = False,
) -> tuple[dict[int, array], dict[int, tuple[int, dict[int, int]]], dict[tuple[int, int], list[tuple[int, int]]]]:
    """Barrier-aware equivalent of build_graph.make_states.

    With barriers absent or all-zero, reproduces build_graph.make_states bit-for-bit
    including states, masks, transitions, and stats.
    """
    states: dict[int, array] = {}
    masks: dict[int, tuple[int, dict[int, int]]] = {}
    transitions: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
    barrier_map = barriers or {}

    for dev, intervals in sessions.items():
        bmask = barrier_map.get(dev, 0)
        changes: dict[int, Counter] = defaultdict(Counter)
        for a, b, ap in intervals:
            changes[a][ap] += 1
            changes[b][ap] -= 1
        coverage: dict[int, Counter] = defaultdict(Counter)
        conflict: set[int] = set()
        active: Counter = Counter()
        previous = 0
        for now in sorted(changes):
            if active and now > previous:
                for t in range(previous // BIN_MINUTES, (now - 1) // BIN_MINUTES + 1):
                    if bmask and ((bmask >> t) & 1):
                        continue
                    minutes = min(now, (t + 1) * BIN_MINUTES) - max(previous, t * BIN_MINUTES)
                    if len(active) > 1:
                        conflict.add(t)
                    else:
                        coverage[t][next(iter(active))] += minutes
            active.update(changes[now])
            active = +active
            previous = now

        state = array("h", [UNKNOWN]) * WEEK_BINS
        for t, counts in coverage.items():
            ap, minutes = counts.most_common(1)[0]
            if t not in conflict and minutes >= 3:
                state[t] = ap
        if bmask:
            for t in _iter_set_bits(bmask):
                state[t] = MASKED
        stats["ambiguous_device_bins"] += len(conflict)

        # Suppress brief non-masked runs (< 2 bins) to UNKNOWN (-1). MASKED (-2) stays -2
        # and breaks any adjacent same-AP runs before short-run filtering.
        runs: list[tuple[int, int, int]] = []
        a_idx = 0
        for b_idx in range(1, WEEK_BINS + 1):
            if b_idx == WEEK_BINS or state[b_idx] != state[a_idx]:
                if state[a_idx] >= 0:
                    if b_idx - a_idx >= 2:
                        runs.append((a_idx, b_idx, state[a_idx]))
                    else:
                        state[a_idx] = UNKNOWN
                        stats["short_run_bins_suppressed"] += 1
                a_idx = b_idx

        known = 0
        per_ap: dict[int, int] = defaultdict(int)
        for t, ap in enumerate(state):
            if ap >= 0:
                bit = 1 << t
                known |= bit
                per_ap[ap] |= bit
        if not known:
            continue

        states[dev] = state
        masks[dev] = (known, dict(per_ap))
        for left, right in zip(runs, runs[1:]):
            if contiguous_handoffs and (
                right[0] != left[1] or (left[1] - 1) // DAY_BINS != right[0] // DAY_BINS
            ):
                continue
            if bmask and right[0] > left[1]:
                between = ((1 << (right[0] - left[1])) - 1) << left[1]
                if bmask & between:
                    continue
            if left[2] != right[2] and right[0] - left[1] <= 2:
                transitions[left[2], right[2]].append((right[0], dev))

    stats["devices_with_known_bins"] = len(states)
    stats["known_device_bins"] = sum(m[0].bit_count() for m in masks.values())
    stats["stable_ap_transitions"] = sum(map(len, transitions.values()))
    return states, masks, transitions


def _left_boundary_reason(state: array, day: int, local_start: int) -> str:
    g_start = day * DAY_BINS + local_start
    if g_start == 0:
        return "week_boundary"
    if local_start == 0:
        return "mask" if state[g_start - 1] == MASKED else "day_boundary"
    day_lo = day * DAY_BINS
    k = g_start - 1
    while k >= day_lo and state[k] < 0:
        if state[k] == MASKED:
            return "mask"
        k -= 1
    return "gap"


def _right_boundary_reason(state: array, day: int, local_end: int) -> str:
    g_end = day * DAY_BINS + local_end
    if g_end == WEEK_BINS:
        return "week_boundary"
    if local_end == DAY_BINS:
        return "mask" if state[g_end] == MASKED else "day_boundary"
    day_hi = (day + 1) * DAY_BINS
    k = g_end
    while k < day_hi and state[k] < 0:
        if state[k] == MASKED:
            return "mask"
        k += 1
    return "gap"


def extract_days_masked(
    states: dict[int, array],
    names: dict[int, str],
    places: dict[int, tuple[str, str, str]],
    ap_ids: dict[int, str],
    ap_to_zone: dict[str, str],
    *,
    week: str,
) -> Iterator[dict[str, Any]]:
    """Emit censor-aware daily span records per active (device, day).

    Splits at ordinary UNKNOWN (-1), MASKED (-2), and midnight boundaries.
    Merges adjacent same-place AP bins only within a contiguous observed span.
    Never merges identical places across a gap, mask, or day boundary.
    """
    for dev, state in states.items():
        dev_name = names[dev]
        for d in range(7):
            day_slice = state[d * DAY_BINS : (d + 1) * DAY_BINS]
            raw_spans: list[list[dict[str, Any]]] = []
            current: list[dict[str, Any]] = []
            pos = 0
            for ap_code, run_iter in groupby(day_slice):
                run_len = sum(1 for _ in run_iter)
                end = pos + run_len
                if ap_code < 0:
                    current = []
                else:
                    place_id, ptype, _ = places[ap_code]
                    ap_name = ap_ids[ap_code]
                    zone_id = ap_to_zone.get(ap_name, place_id)
                    if not current:
                        raw_spans.append(current)
                    if current and current[-1]["place"] == place_id:
                        current[-1]["end_bin"] = end
                        if ap_name not in current[-1]["aps"]:
                            current[-1]["aps"].append(ap_name)
                    else:
                        current.append(
                            {
                                "place": place_id,
                                "zone": zone_id,
                                "type": ptype,
                                "start_bin": pos,
                                "end_bin": end,
                                "aps": [ap_name],
                            }
                        )
                pos = end

            if not raw_spans:
                continue

            spans_out: list[list[dict[str, Any]]] = []
            for span_id, span in enumerate(raw_spans):
                n_stays = len(span)
                annotated: list[dict[str, Any]] = []
                for idx, stay in enumerate(span):
                    left_reason = (
                        "observed" if idx > 0 else _left_boundary_reason(state, d, stay["start_bin"])
                    )
                    right_reason = (
                        "observed" if idx < n_stays - 1 else _right_boundary_reason(state, d, stay["end_bin"])
                    )
                    continues_prev = (
                        idx == 0
                        and stay["start_bin"] == 0
                        and d > 0
                        and state[d * DAY_BINS - 1] >= 0
                        and places[state[d * DAY_BINS - 1]][0] == stay["place"]
                    )
                    continues_next = (
                        idx == n_stays - 1
                        and stay["end_bin"] == DAY_BINS
                        and d < 6
                        and state[(d + 1) * DAY_BINS] >= 0
                        and places[state[(d + 1) * DAY_BINS]][0] == stay["place"]
                    )
                    annotated.append(
                        {
                            "span_id": span_id,
                            "place": stay["place"],
                            "zone": stay["zone"],
                            "type": stay["type"],
                            "start_bin": stay["start_bin"],
                            "end_bin": stay["end_bin"],
                            "ap": stay["aps"][0],
                            "left_reason": left_reason,
                            "right_reason": right_reason,
                            "continues_prev": continues_prev,
                            "continues_next": continues_next,
                        }
                    )
                spans_out.append(annotated)

            yield {
                "id": dev_name,
                "week": week,
                "day": d,
                "spans": spans_out,
            }


def to_e2_day_record(day_rec: dict[str, Any]) -> dict[str, Any]:
    """Project an E1 censor-aware day record to the exact E2 day record schema for parity checks."""
    return {
        "id": day_rec["id"],
        "day": day_rec["day"],
        "spans": [
            [[s["place"], s["type"], s["start_bin"], s["end_bin"]] for s in span]
            for span in day_rec["spans"]
        ],
    }
