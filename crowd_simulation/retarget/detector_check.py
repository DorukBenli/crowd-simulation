"""Paired first-fitting-week smoke check of the original groups before and after linking."""

import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from crowd_simulation import PROJECT_ROOT

from .identity import LinkedStateDataset, StateDataset, read_json, week_split
from .link_groups import merge_week

_EXTRACTOR = str(PROJECT_ROOT / "implementation" / "crowd-simulation-group-graph")
sys.path.insert(0, _EXTRACTOR)
try:
    from export_dataset import bg, rg, state_records
finally:
    sys.path.remove(_EXTRACTOR)


def _sample_order(rep):
    return sha256(("wi2-group-smoke-v1|" + rep).encode()).digest(), rep


def _summarize(edges, activity, states, masks, start):
    snapshots, _ = bg.group_snapshots(activity, masks, states, start)
    track_lengths = Counter(s["group_id"] for s in snapshots)
    return {
        "pair_edges": len(edges), "half_hour_snapshots": len(snapshots),
        "tracks": len(track_lengths),
        "track_lengths_half_hours": dict(sorted(Counter(track_lengths.values()).items())),
        "snapshot_sizes": dict(sorted(Counter(s["size"] for s in snapshots).items())),
        "categories": dict(sorted(Counter(s["category"] for s in snapshots).items())),
    }


def _detect(rows, codes, week):
    # Present compressed known runs to the unchanged detectors as bin-aligned
    # intervals. The legacy extractor then applies its own stable-run rule.
    aliases = {i: row["id"] for i, row in enumerate(rows)}
    ap_labels = {i: ap for ap, i in codes.items()}
    sessions = {
        i: {(a * bg.BIN, b * bg.BIN, codes[ap]) for a, b, ap in r["runs"] if ap is not None}
        for i, r in enumerate(rows)
    }
    stats = Counter()
    states, masks, transitions = bg.make_states(sessions, stats)
    changed = lost = 0
    for original, rebuilt in zip(rows, state_records(sessions, states, masks, aliases, ap_labels)):
        changed += original["runs"] != rebuilt["runs"]
        lost += original["known_bins"] - rebuilt["known_bins"]
    start = date.fromisoformat(week).toordinal() * 1440
    edges, activity = bg.pair_evidence(transitions, masks, 15, 0.5, stats)
    movement = _summarize(edges, activity, states, masks, start)
    pairs = rg.co_presence(masks, ap_labels, stats)
    defaults = SimpleNamespace(recurrence_days=3, recurrence_minutes=45, recurrence_threshold=0.5)
    edges, activity = rg.detect(pairs, masks, ap_labels, aliases, [], activity, defaults)
    return {"rows": len(rows), "unchanged_input_traces": len(rows) - changed,
            "short_bins_suppressed": lost, "movement": movement,
            "recurrence": _summarize(edges, activity, states, masks, start)}


def detector_check(dataset, mapping, week):
    """Use the same device sample, original detector settings and empty prior history in both arms."""
    fitted_sizes = Counter(mapping.values())
    present = defaultdict(list)
    for row in dataset.rows(week):
        if row["known_bins"]:
            device = row["id"]
            present[mapping[device]].append(device)
    linked = sorted((rep for rep, members in present.items() if len(members) > 1), key=_sample_order)
    sampled = linked[:128]
    members = {d for rep in sampled for d in present[rep]}
    controls = sorted((rep for rep in present if fitted_sizes[rep] == 1), key=_sample_order)
    selected = members | set(controls[:len(members)])
    result = {
        "week": week, "prior_history_weeks": 0, "selection": {
            "eligible_linked_groups": len(linked), "selected_linked_groups": len(sampled),
            "linked_devices": len(members), "singleton_controls": min(len(controls), len(members)),
        },
    }
    if not members or len(controls) < len(members):
        reason = "no_fitted_group_with_two_members_present" if not members else "insufficient_singleton_controls"
        return {**result, "status": "not_applicable", "reason": reason}
    rows = sorted((r for r in dataset.rows(week) if r["id"] in selected), key=lambda r: r["id"])
    places = sorted({ap for row in rows for _, _, ap in row["runs"] if ap is not None})
    codes = {ap: i for i, ap in enumerate(places)}
    before = _detect(rows, codes, week)
    if before["unchanged_input_traces"] != len(rows):
        raise ValueError("Original detector failed to reproduce input device-week traces")
    after = _detect(list(merge_week(rows, mapping)), codes, week)
    return {**result, "status": "scored", "before": before, "after": after}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    pipeline = PROJECT_ROOT / "pipeline" / "behavior-library"
    parser.add_argument("--identity-map", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=pipeline / "config.json")
    parser.add_argument("--extraction", type=Path, default=pipeline / "output" / "extraction")
    args = parser.parse_args()
    fitting, _ = week_split(read_json(args.config))
    linked = LinkedStateDataset(args.extraction, args.identity_map, fitting)
    result = detector_check(StateDataset(args.extraction), linked.mapping, fitting[0])
    result["map_sha256"] = linked.map_sha256
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
