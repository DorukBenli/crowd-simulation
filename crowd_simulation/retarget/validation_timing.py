"""Local validation-week timing diagnostic for one training-selected Sabancı motif."""

import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random

from crowd_simulation import PROJECT_ROOT

from .identity import LinkedStateDataset, StateDataset, partition, week_split
from social_behaviors.campus_places import resolve_places
from social_behaviors.evidence import read_json
from social_behaviors.pattern_assets import route_slots
from social_behaviors.pattern_data import BIN_MINUTES

from .timing import sliced_w1, unit_directions
from .timing_shuffle import evaluate_request


def triplets(spans, registry):
    """Yield route, duration vector (minutes) and whether every stay is uncensored."""
    places, ap_map = registry["places"], registry["ap_map"]
    for span in spans:
        stays = []
        for ap, start, end, censored in span:
            place = ap_map[ap]
            if stays and stays[-1][0] == place:
                _, first, _, previous_flag = stays[-1]
                stays[-1] = (place, first, end, previous_flag or censored)
            else:
                stays.append((place, start, end, censored))
        for i in range(len(stays) - 2):
            window = stays[i:i + 3]
            route = tuple(row[0] for row in window)
            entries = [places[p] for p in route]
            if (not entries[0]["building"]
                    or any(p["building"] != entries[0]["building"]
                           or p["place_type"] == "unknown" for p in entries)):
                continue
            durations = tuple((end - start) * BIN_MINUTES for _, start, end, _ in window)
            yield route, durations, not any(s[3] for s in window)


def select_route(days, registry):
    counts = Counter()
    for device, _, spans in days:
        if partition(device) == "A":
            counts.update({route for route, _, complete in triplets(spans, registry) if complete})
    if not counts:
        return None, 0
    return min(counts, key=lambda route: (-counts[route], route)), len(counts)


def collect_arm(days, registry, route, arm, seed, unit="device"):
    """One uniform complete occurrence per device-day, then a uniform reservoir of days."""
    rng = Random(seed)
    eligible_devices, eligible_dates = set(), set()
    reservoir = []
    candidate_days = complete_days = 0
    for device, day, spans in days:
        if partition(device) != arm:
            continue
        found = False
        eligible = []
        for observed, durations, complete in triplets(spans, registry):
            if observed == route:
                found = True
                if complete:
                    eligible.append(durations)
        candidate_days += found
        if not eligible:
            continue
        complete_days += 1
        eligible_devices.add(device)
        eligible_dates.add(day)
        sample = (device, day, rng.choice(eligible))
        if len(reservoir) < 128:
            reservoir.append(sample)
        else:
            index = rng.randrange(complete_days)
            if index < len(reservoir):
                reservoir[index] = sample
    stats = {
        f"candidate_{unit}_days": candidate_days, f"complete_{unit}_days": complete_days,
        "fraction_candidate_days_without_complete_occurrence":
            1 - complete_days / candidate_days if candidate_days else None,
        f"eligible_{unit}s": len(eligible_devices), "eligible_dates": len(eligible_dates),
        f"retained_{unit}_days": len(reservoir),
        f"retained_{unit}s": len({row[0] for row in reservoir}),
        "retained_dates": len({row[1] for row in reservoir}),
    }
    samples = [{"durations_minutes": list(row[2]), "censored": [False] * 3} for row in reservoir]
    return stats, samples


def has_support(days, identities, dates):
    return days >= 20 and identities >= 5 and dates >= 3


def enough_support(counts, unit="device"):
    return has_support(counts[f"retained_{unit}_days"], counts[f"retained_{unit}s"], counts["retained_dates"])


def adjacent_training_weeks(dataset, registry, route, weeks, unit="device"):
    """Same A devices may recur. The route was selected using all three A fitting weeks."""
    directions = unit_directions(3, count=500, seed=73)
    supports, vectors, seeds = {}, {}, {}
    for index, week in enumerate(weeks):
        seeds[week] = 173 + index
        counts, samples = collect_arm(dataset.days([week]), registry, route, "A", seeds[week], unit)
        supports[week] = counts
        vectors[week] = [row["durations_minutes"] for row in samples]
    pairs = []
    for first, second in zip(weeks, weeks[1:]):
        pair = {"weeks": [first, second]}
        if enough_support(supports[first], unit) and enough_support(supports[second], unit):
            pair.update(status="scored", sliced_w1_min=sliced_w1(vectors[first], vectors[second], directions))
        else:
            pair.update(status="insufficient_support", sliced_w1_min=None)
        pairs.append(pair)
    return {"partition": "A", f"allow_recurring_{unit}s_across_weeks": True,
            "scope": "descriptive_training_weeks_for_training_selected_motif",
            "projections": 500, "projection_seed": 73, "sampling_seeds": seeds,
            "support": supports, "adjacent_pairs": pairs}


def diagnostic(dataset, registry, config):
    fitting, validation = week_split(config)
    unit = "pseudo_person" if isinstance(dataset, LinkedStateDataset) else "device"
    dataset.verify(fitting)
    route, candidate_count = select_route(dataset.days(fitting), registry)
    result = {"fitting_weeks": fitting, "validation_week": validation,
              "candidate_fit_motifs": candidate_count, "partition_unit": unit,
              "sampling_seeds": {"reference": 73, "validation": 74}}
    if unit == "pseudo_person":
        result["map_sha256"] = dataset.map_sha256
    if route is None:
        return {**result, "status": "no_complete_training_motif"}
    ref_counts, reference = collect_arm(dataset.days(fitting), registry, route, "A", 73, unit)
    dataset.verify([validation])
    val_counts, evaluation = collect_arm(dataset.days([validation]), registry, route, "B", 74, unit)
    result["support"] = {"reference": ref_counts, "validation": val_counts}
    result["training_week_reference"] = adjacent_training_weeks(dataset, registry, route, fitting, unit)
    if not (enough_support(ref_counts, unit) and enough_support(val_counts, unit)):
        return {**result, "status": "insufficient_support"}
    slots = route_slots(route)
    types = [registry["places"][p]["place_type"] for p in route]
    result["slots"] = slots
    result["place_types"] = types
    result["comparison"] = evaluate_request(
        {"motif": slots, "reference": reference, "evaluation": evaluation}, 1, 500, 73, 31)
    return {**result, "status": "scored"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    pipeline = PROJECT_ROOT / "pipeline" / "behavior-library"
    parser.add_argument("--config", type=Path, default=pipeline / "config.json")
    parser.add_argument("--extraction", type=Path, default=pipeline / "output" / "extraction")
    parser.add_argument("--identity-map", type=Path, help="Use groups fitted on the first three weeks")
    args = parser.parse_args()
    config = read_json(args.config)
    fitting, _ = week_split(config)
    dataset = (LinkedStateDataset(args.extraction, args.identity_map, fitting) if args.identity_map
               else StateDataset(args.extraction))
    result = diagnostic(dataset, resolve_places(dataset), config)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
