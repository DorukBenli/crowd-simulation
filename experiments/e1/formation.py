"""Distinct group initiation table, structural/complete support, and timing marginals (M1 / T-005)."""
from __future__ import annotations

from collections import Counter, defaultdict
import json
from typing import Any

from .contracts import (
    BIN_MINUTES,
    DAY_BINS,
    HOUR_BANDS,
    PLACE_TYPES,
    WEEK_BINS,
    day_class,
    hour_band_of_minute,
)
from .tracking import digest_json, import_graph_modules

BAND_NAMES = tuple(f"{a:02d}-{b:02d}" for a, b in HOUR_BANDS)


def structural_key_of_segments(segs: list[dict[str, Any]]) -> tuple[str, list[str], list[list[str]], list[str]]:
    """Canonical structural key (slots, place_types, presence) matching motifs.describe(key_mode='structural')."""
    slots: list[str] = []
    slot_of: dict[str, str] = {}
    for s in segs:
        slots.append(slot_of.setdefault(s["place_id"], f"L{len(slot_of)}"))
    order: list[str] = []
    for s in segs:
        order.extend(x for x in s["present"] if x not in order)
    pattern = {x: tuple(x not in s["present"] for s in segs) for x in order}
    canon = sorted(order, key=lambda x: (pattern[x], order.index(x)))
    local = {x: f"r{k}" for k, x in enumerate(canon)}
    presence = [[local[x] for x in canon if x in s["present"]] for s in segs]
    big = any(len(p) >= 6 for p in presence)
    key_presence = [[len(p) if len(p) < 6 else "6+"] for p in presence] if big else presence
    key_obj = {
        "slots": slots,
        "place_types": [s["place_type"] for s in segs],
        "presence": key_presence,
    }
    return json.dumps(key_obj, sort_keys=True), canon, presence, slots


def _size_bucket(n: int) -> str:
    return str(n) if n < 6 else "6+"


def _build_start_example(rec: dict[str, Any], canon_full: list[str], presence_full: list[list[str]], slots_full: list[str]) -> dict[str, Any]:
    """Convert one original group track into an anonymous joint timing/role start example."""
    segs = rec["segments"]
    start_bin = int(rec["start_bin"])
    local = {orig: f"r{k}" for k, orig in enumerate(canon_full)}
    raw_active = rec.get("role_active_intervals") or {}

    # Relative active intervals in minutes from episode start_bin (exact roster bins before segmentation!)
    role_rel_intervals: dict[str, list[list[int]]] = {}
    for orig, rname in local.items():
        ivs = raw_active.get(orig)
        if ivs:
            role_rel_intervals[rname] = [
                [(a - start_bin) * BIN_MINUTES, (b - start_bin) * BIN_MINUTES]
                for a, b in ivs
            ]
        else:
            # Fallback from segment presence
            seg_ivs = [
                [(s["start_bin"] - start_bin) * BIN_MINUTES, (s["end_bin"] - start_bin) * BIN_MINUTES]
                for s in segs
                if orig in s["present"]
            ]
            role_rel_intervals[rname] = seg_ivs

    seg_records = []
    for s, slot, pres in zip(segs, slots_full, presence_full):
        seg_records.append(
            {
                "slot": slot,
                "type": s["place_type"],
                "minutes": int(s["minutes"]),
                "gap_before_min": int(s.get("gap_minutes_before", 0)),
                "rel_start_min": (int(s["start_bin"]) - start_bin) * BIN_MINUTES,
                "rel_end_min": (int(s["end_bin"]) - start_bin) * BIN_MINUTES,
                "present": list(pres),
                "size": len(pres),
                "label": s["label"],
                "censored": bool(s.get("censored", False)),
            }
        )

    mc = rec.get("member_context") or {}
    came_map = mc.get("came_from") or {}
    went_map = mc.get("went_to") or {}
    came_from = {local[orig]: came_map.get(orig, "unknown") for orig in canon_full}
    went_to = {local[orig]: went_map.get(orig, "unknown") for orig in canon_full}

    return {
        "day": int(rec["day"]),
        "day_class": day_class(int(rec["day"])),
        "start_minute_of_day": (start_bin % DAY_BINS) * BIN_MINUTES,
        "hour_band": hour_band_of_minute((start_bin % DAY_BINS) * BIN_MINUTES),
        "start_reason": rec.get("start_reason", "unobserved" if rec["censored"]["start"] else "observed"),
        "end_reason": rec.get("end_reason", "unobserved" if rec["censored"]["end"] else "observed"),
        "censored_end": bool(rec["censored"]["end"]),
        "truncated": len(segs) > 4,
        "n_segments": len(segs),
        "roles": [local[orig] for orig in canon_full],
        "segments": seg_records,
        "role_rel_intervals": role_rel_intervals,
        "came_from": came_from,
        "went_to": went_to,
        "crosses_midnight": (int(rec["end_bin"]) - 1) // DAY_BINS > start_bin // DAY_BINS,
    }


def _normalize_counter(counts: Counter) -> dict[str, float]:
    total = sum(counts.values())
    if total <= 0:
        return {}
    return {k: v / total for k, v in sorted(counts.items())}


def fit_group_formation_model(
    records: list[dict[str, Any]],
    exposure_by_context: dict[str, float],
    active_device_days_by_dcls: dict[str, int],
    day0_active_devices: int,
    *,
    min_roster_days: int = 20,
    min_devices: int = 5,
    min_dates: int = 3,
    max_segments_for_key: int = 4,
    gap_bins: int = 2,
    max_examples_per_outcome: int = 512,
    seed: int = 7,
) -> dict[str, Any]:
    """Fit separate structural support library and distinct-track initiation model.

    Guarantees:
      1. Structural support matches motifs.mine(key_mode='structural', ...).
      2. Each original track contributes AT MOST ONE initiation (zero prefix overcount).
      3. Mask-adjacent tracks (start_reason == 'masked') NEVER initiate groups.
      4. Complete-key support is computed separately from sliding-window support.
      5. Continuation vs termination in prefix-tail outcomes is estimated ONLY on observable outcomes.
      6. Censored endpoints are never used to fit completed duration laws.
      7. Every conditional probability table sums to 1 within 1e-12.
    """
    gm = import_graph_modules()

    # 1. Exact structural window support via original miner (kept distinct from initiation counts!)
    exported_motifs, mine_summary = gm.mo.mine(
        records,
        min_roster_days=min_roster_days,
        min_devices=min_devices,
        min_dates=min_dates,
        seed=seed,
        key_mode="structural",
    )
    structural_support = sorted({json.dumps(m["key"], sort_keys=True) for m in exported_motifs})
    structural_set = set(structural_support)

    # 2. Separate complete-key support on full eligible tracks (start_reason != 'masked', len <= max_segments)
    complete_support_acc: dict[str, tuple[set, set, set]] = {}
    reconciliation = {
        "total_tracks": len(records),
        "by_start_reason": Counter(),
        "by_end_reason": Counter(),
        "by_class": Counter(),
        "by_length": Counter(),
        "cross_midnight_tracks": 0,
        "early_week_edge_observed_excluded": 0,
        "eligible_observed_starts": 0,
        "eligible_unobserved_starts": 0,
        "eligible_week_edge_starts": 0,
        "masked_excluded_starts": 0,
        "outcome_kind_counts": Counter(),
        "truncated_tracks": 0,
    }

    parsed_tracks: list[tuple[dict[str, Any], str, str, list[str], list[list[str]], list[str]]] = []
    for rec in records:
        segs = rec["segments"]
        sr = rec.get("start_reason")
        if sr is None:
            sr = "week_edge" if rec["start_bin"] == 0 else ("unobserved" if rec["censored"]["start"] else "observed")
        er = rec.get("end_reason")
        if er is None:
            er = "week_edge" if rec["end_bin"] == WEEK_BINS else ("unobserved" if rec["censored"]["end"] else "observed")

        reconciliation["by_start_reason"][sr] += 1
        reconciliation["by_end_reason"][er] += 1
        reconciliation["by_class"][rec["class"]] += 1
        reconciliation["by_length"][str(min(len(segs), 5)) + ("+" if len(segs) >= 5 else "")] += 1
        if (int(rec["end_bin"]) - 1) // DAY_BINS > int(rec["start_bin"]) // DAY_BINS:
            reconciliation["cross_midnight_tracks"] += 1
        if len(segs) > max_segments_for_key:
            reconciliation["truncated_tracks"] += 1

        if sr == "masked":
            reconciliation["masked_excluded_starts"] += 1
            continue

        # Effective initiation process category matching groups.exposure (bins 0..2 excluded from observed lambda)
        if sr == "observed" and int(rec["start_bin"]) <= gap_bins:
            reconciliation["early_week_edge_observed_excluded"] += 1
            process = "week_edge"
            reconciliation["eligible_week_edge_starts"] += 1
        elif sr == "observed":
            process = "observed"
            reconciliation["eligible_observed_starts"] += 1
        elif sr == "week_edge":
            process = "week_edge"
            reconciliation["eligible_week_edge_starts"] += 1
        else:
            process = "unobserved"
            reconciliation["eligible_unobserved_starts"] += 1

        full_key_segs = segs[:max_segments_for_key]
        full_key, canon_key, _, _ = structural_key_of_segments(full_key_segs)
        _, canon_all, pres_all, slots_all = structural_key_of_segments(segs)
        parsed_tracks.append((rec, process, full_key, canon_all, pres_all, slots_all))

        # Complete-key support counts full eligible episodes (len <= max_segments, >=1 coordinated segment)
        if len(segs) <= max_segments_for_key and any(s["label"] == "coordinated" for s in segs):
            role_to_key = dict(zip(rec["roles"], rec["_keys"]))
            members = frozenset(role_to_key[r] for r in canon_key if r in role_to_key)
            dt = (rec["week"], int(rec["day"]))
            acc = complete_support_acc.get(full_key)
            if acc is None:
                acc = (set(), set(), set())
                complete_support_acc[full_key] = acc
            acc[0].add((members, dt))
            acc[1].update(members)
            acc[2].add(dt)

    complete_supported = sorted(
        k
        for k, (rdays, devs, dates) in complete_support_acc.items()
        if len(rdays) >= min_roster_days and len(devs) >= min_devices and len(dates) >= min_dates
    )
    complete_set = set(complete_supported)

    # 3. Assign AT MOST ONE outcome to each eligible original track
    observed_counts: Counter = Counter()  # (ptype, band, dcls) -> int
    unobserved_counts: Counter = Counter()  # (band, dcls) -> int
    unobserved_type_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    week_edge_type_counts: Counter = Counter()

    # Conditional outcome distributions with 3-level backoff:
    # (ptype, band, dcls) -> Counter(outcome_id)
    # (ptype, dcls) -> Counter(outcome_id)
    # (ptype,) -> Counter(outcome_id)
    outcome_by_ctx: dict[str, Counter] = defaultdict(Counter)
    outcome_by_type_dcls: dict[str, Counter] = defaultdict(Counter)
    outcome_by_type: dict[str, Counter] = defaultdict(Counter)

    # Prefix-tail continuation vs termination (ONLY observable outcomes!)
    # Keyed by prefix_key|band|dcls, prefix_key|dcls, prefix_key, ptype|dcls
    cont_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # [continued, terminated, censored_excluded]
    cont_by_key_dcls: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    cont_by_key: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    cont_by_type_dcls: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])

    # Examples per outcome_id (start examples only!)
    examples_by_outcome: dict[str, list[dict[str, Any]]] = defaultdict(list)
    examples_terminated_by_prefix: dict[str, list[dict[str, Any]]] = defaultdict(list)
    examples_continued_by_prefix: dict[str, list[dict[str, Any]]] = defaultdict(list)

    # Uncensored duration donors for completing censored last segments & for Ours-Shuffled marginals
    uncensored_durations_by_outcome_pos: dict[str, list[int]] = defaultdict(list)
    uncensored_durations_by_type_pos: dict[str, list[int]] = defaultdict(list)
    uncensored_durations_by_type: dict[str, list[int]] = defaultdict(list)

    # Multi-segment timing marginals for Ours-Shuffled (uncensored segments ONLY!)
    shuffle_marginals_full: dict[str, list[int]] = defaultdict(list)
    shuffle_marginals_key_dcls: dict[str, list[int]] = defaultdict(list)
    shuffle_marginals_type_pos_band_dcls: dict[str, list[int]] = defaultdict(list)
    shuffle_marginals_type_pos_dcls: dict[str, list[int]] = defaultdict(list)

    for rec, process, full_key, canon_all, pres_all, slots_all in parsed_tracks:
        segs = rec["segments"]
        ex = _build_start_example(rec, canon_all, pres_all, slots_all)
        ptype0 = segs[0]["place_type"]
        band = ex["hour_band"]
        dcls = ex["day_class"]
        ctx_key = f"{ptype0}|{band}|{dcls}"

        if process == "observed":
            observed_counts[(ptype0, band, dcls)] += 1
        elif process == "unobserved":
            unobserved_counts[(band, dcls)] += 1
            unobserved_type_counts[(band, dcls)][ptype0] += 1
        else:
            week_edge_type_counts[ptype0] += 1

        # Determine single mutually exclusive outcome_id
        if len(segs) <= max_segments_for_key and full_key in complete_set:
            outcome_id = f"complete|{full_key}"
            reconciliation["outcome_kind_counts"]["complete"] += 1
            examples_by_outcome[outcome_id].append(ex)
        else:
            # Longest supported structural prefix starting at segment 0
            best_prefix_key = None
            best_L = 0
            for L in range(min(max_segments_for_key, len(segs)), 0, -1):
                pk, _, _, _ = structural_key_of_segments(segs[:L])
                if pk in structural_set:
                    best_prefix_key = pk
                    best_L = L
                    break
            if best_prefix_key is not None:
                outcome_id = f"prefix|{best_L}|{best_prefix_key}"
                reconciliation["outcome_kind_counts"]["prefix_tail"] += 1
                examples_by_outcome[outcome_id].append(ex)
                continued = len(segs) > best_L
                observable_term = (len(segs) == best_L) and (not ex["censored_end"])
                c_idx = 0 if continued else (1 if observable_term else 2)
                cont_counts[f"{outcome_id}|{band}|{dcls}"][c_idx] += 1
                cont_by_key_dcls[f"{outcome_id}|{dcls}"][c_idx] += 1
                cont_by_key[outcome_id][c_idx] += 1
                cont_by_type_dcls[f"{ptype0}|{dcls}"][c_idx] += 1
                if continued:
                    examples_continued_by_prefix[outcome_id].append(ex)
                else:
                    examples_terminated_by_prefix[outcome_id].append(ex)
            else:
                sb = _size_bucket(len(segs[0]["present"]))
                outcome_id = f"fallback|{ptype0}|{sb}"
                reconciliation["outcome_kind_counts"]["pooled_fallback"] += 1
                examples_by_outcome[outcome_id].append(ex)

        outcome_by_ctx[ctx_key][outcome_id] += 1
        outcome_by_type_dcls[f"{ptype0}|{dcls}"][outcome_id] += 1
        outcome_by_type[ptype0][outcome_id] += 1

        # Uncensored segment duration laws (never treat censored endpoint as completed stay!)
        for pos, s in enumerate(ex["segments"]):
            if not s["censored"]:
                mins = int(s["minutes"])
                uncensored_durations_by_outcome_pos[f"{outcome_id}|{pos}"].append(mins)
                uncensored_durations_by_type_pos[f"{s['type']}|{pos}"].append(mins)
                uncensored_durations_by_type[s["type"]].append(mins)
                if len(segs) >= 2 and pos < max_segments_for_key:
                    shuffle_marginals_full[f"{full_key}|{pos}|{band}|{dcls}"].append(mins)
                    shuffle_marginals_key_dcls[f"{full_key}|{pos}|{dcls}"].append(mins)
                    shuffle_marginals_type_pos_band_dcls[f"{s['type']}|{pos}|{band}|{dcls}"].append(mins)
                    shuffle_marginals_type_pos_dcls[f"{s['type']}|{pos}|{dcls}"].append(mins)

    # 4. Fit lambda(c) = 100 * observed_starts(c) / H(c) with safe zero-denominator handling & backoff
    lambda_by_ctx: dict[str, float] = {}
    lambda_backoff_log: dict[str, str] = {}
    type_dcls_starts: Counter = Counter()
    type_dcls_hours: Counter = Counter()
    type_starts: Counter = Counter()
    type_hours: Counter = Counter()

    for ptype in PLACE_TYPES:
        for dcls in ("weekday", "weekend"):
            for band in BAND_NAMES:
                ck = f"{ptype}|{band}|{dcls}"
                h = float(exposure_by_context.get(ck, 0.0))
                n = int(observed_counts.get((ptype, band, dcls), 0))
                type_dcls_starts[(ptype, dcls)] += n
                type_dcls_hours[(ptype, dcls)] += h
                type_starts[ptype] += n
                type_hours[ptype] += h

    for ptype in PLACE_TYPES:
        for dcls in ("weekday", "weekend"):
            for band in BAND_NAMES:
                ck = f"{ptype}|{band}|{dcls}"
                h = float(exposure_by_context.get(ck, 0.0))
                n = int(observed_counts.get((ptype, band, dcls), 0))
                if h > 0.0:
                    lambda_by_ctx[ck] = 100.0 * n / h
                    lambda_backoff_log[ck] = "exact"
                elif type_dcls_hours[(ptype, dcls)] > 0.0:
                    lambda_by_ctx[ck] = 100.0 * type_dcls_starts[(ptype, dcls)] / type_dcls_hours[(ptype, dcls)]
                    lambda_backoff_log[ck] = "type_day_class"
                elif type_hours[ptype] > 0.0:
                    lambda_by_ctx[ck] = 100.0 * type_starts[ptype] / type_hours[ptype]
                    lambda_backoff_log[ck] = "type"
                else:
                    lambda_by_ctx[ck] = 0.0
                    lambda_backoff_log[ck] = "zero_exposure"

    # Unobserved onset rate per active device-day by (band, dcls)
    unobserved_rate_per_day: dict[str, float] = {}
    unobserved_type_probs: dict[str, dict[str, float]] = {}
    for dcls in ("weekday", "weekend"):
        denom = max(0, int(active_device_days_by_dcls.get(dcls, 0)))
        for band in BAND_NAMES:
            key = f"{band}|{dcls}"
            n = int(unobserved_counts.get((band, dcls), 0))
            unobserved_rate_per_day[key] = (n / denom) if denom > 0 else 0.0
            unobserved_type_probs[key] = _normalize_counter(unobserved_type_counts[(band, dcls)])

    week_edge_total = sum(week_edge_type_counts.values())
    week_edge_rate_per_day0_device = (week_edge_total / day0_active_devices) if day0_active_devices > 0 else 0.0
    week_edge_type_probs = _normalize_counter(week_edge_type_counts)

    # Normalize all conditional probability tables and assert sum == 1.0
    outcome_probs_ctx = {k: _normalize_counter(c) for k, c in sorted(outcome_by_ctx.items())}
    outcome_probs_type_dcls = {k: _normalize_counter(c) for k, c in sorted(outcome_by_type_dcls.items())}
    outcome_probs_type = {k: _normalize_counter(c) for k, c in sorted(outcome_by_type.items())}

    def _cont_prob(triple: list[int]) -> float | None:
        obs = triple[0] + triple[1]
        return (triple[0] / obs) if obs > 0 else None

    continuation_probs = {
        "by_ctx": {k: _cont_prob(v) for k, v in sorted(cont_counts.items()) if v[0] + v[1] > 0},
        "by_key_dcls": {k: _cont_prob(v) for k, v in sorted(cont_by_key_dcls.items()) if v[0] + v[1] > 0},
        "by_key": {k: _cont_prob(v) for k, v in sorted(cont_by_key.items()) if v[0] + v[1] > 0},
        "by_type_dcls": {k: _cont_prob(v) for k, v in sorted(cont_by_type_dcls.items()) if v[0] + v[1] > 0},
        "observable_counts": {k: list(v) for k, v in sorted(cont_by_key.items())},
    }

    # Deterministically cap example reservoirs if very large (preserving sorted order)
    def _cap_examples(mapping: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
        import random
        rng = random.Random(seed)
        capped: dict[str, list[dict[str, Any]]] = {}
        for k in sorted(mapping):
            items = mapping[k]
            if len(items) > max_examples_per_outcome:
                idx = sorted(rng.sample(range(len(items)), max_examples_per_outcome))
                capped[k] = [items[i] for i in idx]
            else:
                capped[k] = items
        return capped

    # Verify every nonempty conditional probability table sums to 1 within 1e-12
    for table_name, table in (
        ("outcome_probs_ctx", outcome_probs_ctx),
        ("outcome_probs_type_dcls", outcome_probs_type_dcls),
        ("outcome_probs_type", outcome_probs_type),
        ("unobserved_type_probs", unobserved_type_probs),
    ):
        for k, dist in table.items():
            if dist:
                s = sum(dist.values())
                if abs(s - 1.0) > 1e-12:
                    raise ValueError(f"Conditional distribution {table_name}[{k}] sums to {s}")
    if week_edge_type_probs and abs(sum(week_edge_type_probs.values()) - 1.0) > 1e-12:
        raise ValueError("week_edge_type_probs does not sum to 1")

    reconciliation_out = {
        k: (dict(sorted(v.items())) if isinstance(v, Counter) else v)
        for k, v in reconciliation.items()
    }

    return {
        "structural_support": structural_support,
        "structural_support_sha256": digest_json(structural_support),
        "complete_support": complete_supported,
        "complete_support_sha256": digest_json(complete_supported),
        "mine_summary": mine_summary,
        "reconciliation": reconciliation_out,
        "exposure_by_context": dict(sorted(exposure_by_context.items())),
        "lambda_by_ctx": lambda_by_ctx,
        "lambda_backoff": lambda_backoff_log,
        "unobserved_rate_per_day": unobserved_rate_per_day,
        "unobserved_type_probs": unobserved_type_probs,
        "week_edge_rate_per_day0_device": week_edge_rate_per_day0_device,
        "week_edge_type_probs": week_edge_type_probs,
        "outcome_probs_ctx": outcome_probs_ctx,
        "outcome_probs_type_dcls": outcome_probs_type_dcls,
        "outcome_probs_type": outcome_probs_type,
        "continuation_probs": continuation_probs,
        "examples_by_outcome": _cap_examples(examples_by_outcome),
        "examples_terminated_by_prefix": _cap_examples(examples_terminated_by_prefix),
        "examples_continued_by_prefix": _cap_examples(examples_continued_by_prefix),
        "uncensored_durations_by_outcome_pos": dict(sorted(uncensored_durations_by_outcome_pos.items())),
        "uncensored_durations_by_type_pos": dict(sorted(uncensored_durations_by_type_pos.items())),
        "uncensored_durations_by_type": dict(sorted(uncensored_durations_by_type.items())),
        "shuffle_marginals": {
            "full": dict(sorted(shuffle_marginals_full.items())),
            "key_dcls": dict(sorted(shuffle_marginals_key_dcls.items())),
            "type_pos_band_dcls": dict(sorted(shuffle_marginals_type_pos_band_dcls.items())),
            "type_pos_dcls": dict(sorted(shuffle_marginals_type_pos_dcls.items())),
            "type": dict(sorted(uncensored_durations_by_type.items())),
        },
    }
