"""Explore middle-stay timing across exact three-place routes chosen on fitting data."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from random import Random
from statistics import median

from crowd_simulation import PROJECT_ROOT

from .identity import LinkedStateDataset, StateDataset, partition, week_split
from .timing import unit_directions
from .timing_shuffle import compare
from .validation_timing import has_support, resolve_places, route_slots, triplets


def _route_days(days, registry, arm, selected=None):
    """Yield one record per identity, date and route, retaining complete occurrences."""
    for person, day, spans in days:
        if partition(person) != arm:
            continue
        visits = defaultdict(list)
        for route, durations, complete in triplets(spans, registry):
            if selected is None or route in selected:
                values = visits[route]
                if complete:
                    values.append(durations)
        for route, values in visits.items():
            yield route, person, day, values


def _rank_training(days, registry):
    counts, people, dates = Counter(), defaultdict(set), defaultdict(set)
    for route, person, day, values in _route_days(days, registry, "A"):
        if values:
            counts[route] += 1
            people[route].add(person)
            dates[route].add(day)
    eligible = [r for r in counts if has_support(counts[r], len(people[r]), len(dates[r]))]
    return sorted(eligible, key=lambda r: (-counts[r], r)), len(counts)


class _Reservoir:
    def __init__(self, arm, route):
        # Stable per-route seeds keep a route's sample fixed if the rank limit changes.
        encoded = json.dumps([73, arm, route], separators=(",", ":")).encode()
        self.rng = Random(int.from_bytes(hashlib.sha256(encoded).digest(), "big"))
        self.candidates = self.complete = 0
        self.sample = []

    def add(self, person, day, values):
        self.candidates += 1
        if not values:
            return
        self.complete += 1
        row = (person, day, self.rng.choice(values))
        if len(self.sample) < 128:
            self.sample.append(row)
        else:
            index = self.rng.randrange(self.complete)
            if index < len(self.sample):
                self.sample[index] = row

    def support(self):
        return {"candidate_days": self.candidates, "complete_days": self.complete,
                "retained_identity_days": len(self.sample),
                "retained_identities": len({person for person, _, _ in self.sample}),
                "retained_dates": len({day for _, day, _ in self.sample})}


def _sample(days, registry, arm, selected):
    pools = {route: _Reservoir(arm, route) for route in selected}
    for route, person, day, values in _route_days(days, registry, arm, pools):
        pools[route].add(person, day, values)
    return pools


def sweep(dataset, registry, config, *, limit=None):
    """Rank by complete fitting-A days, then test all selected routes in validation B."""
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("limit must be a positive integer")
    fitting, validation = week_split(config)
    dataset.verify(fitting)
    eligible, candidate_count = _rank_training(dataset.days(fitting), registry)
    selected = eligible[:limit]
    directions = unit_directions(3, count=500, seed=73)
    rows = []
    statuses = {"reference_below_retained_support": 0, "validation_below_retained_support": 0,
                "scored": 0}
    if selected:
        refs = _sample(dataset.days(fitting), registry, "A", selected)
        dataset.verify([validation])
        vals = _sample(dataset.days([validation]), registry, "B", selected)
        for rank, route in enumerate(selected, 1):
            ref, val = refs[route], vals[route]
            ref_support, val_support = ref.support(), val.support()
            if not has_support(ref_support["retained_identity_days"], ref_support["retained_identities"],
                               ref_support["retained_dates"]):
                statuses["reference_below_retained_support"] += 1
                continue
            if not has_support(val_support["retained_identity_days"], val_support["retained_identities"],
                               val_support["retained_dates"]):
                statuses["validation_below_retained_support"] += 1
                continue
            scores = compare([s[2] for s in ref.sample], [s[2] for s in val.sample],
                             1, directions, range(74, 105))
            rows.append({"fit_rank": rank, "slots": route_slots(route),
                         "place_types": [registry["places"][p]["place_type"] for p in route],
                         "reference": ref_support, "validation": val_support, "scores": scores})
            statuses["scored"] += 1
    changes = [row["scores"]["median_shuffle_penalty_min"] for row in rows]
    return {"fitting_weeks": fitting, "validation_week": validation,
            "partition_unit": "pseudo_person" if isinstance(dataset, LinkedStateDataset) else "device",
            "identity_map_sha256": getattr(dataset, "map_sha256", None),
            "training_routes_with_complete_occurrence": candidate_count,
            "training_below_eligibility": candidate_count - len(eligible),
            "training_eligible": len(eligible), "selected": len(selected), "limit": limit,
            "all_training_eligible_selected": len(selected) == len(eligible),
            "settings": {"minimum_complete_days": 20, "minimum_identities": 5, "minimum_dates": 3,
                         "reservoir_cap": 128, "reservoir_seed": 73, "projection_seed": 73,
                         "directions": 500, "first_shuffle_seed": 74, "permutations": 31},
            "statuses": statuses, "scored": len(changes),
            "routes_with_positive_shuffle_penalty": sum(v > 0 for v in changes),
            "median_route_penalty_min": median(changes) if changes else None,
            "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    pipeline = PROJECT_ROOT / "pipeline" / "behavior-library"
    parser.add_argument("--config", type=Path, default=pipeline / "config.json")
    parser.add_argument("--extraction", type=Path, default=pipeline / "output" / "extraction")
    parser.add_argument("--identity-map", type=Path, help="Use an internal training-fitted WI-2 map")
    parser.add_argument("--limit", type=int, help="Score up to this many training-ranked routes")
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    fitting, _ = week_split(config)
    dataset = (LinkedStateDataset(args.extraction, args.identity_map, fitting) if args.identity_map
               else StateDataset(args.extraction))
    print(json.dumps(sweep(dataset, resolve_places(dataset), config, limit=args.limit),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
