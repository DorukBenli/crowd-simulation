"""Check whether joint dwell-time scoring detects a shuffled stop within one motif."""

import argparse
import json
from math import isfinite
from pathlib import Path
from random import Random
from statistics import mean, median, pstdev

from .timing import marginal_w1, shuffle_stop, sliced_w1, unit_directions


def complete_vectors(samples, dimension):
    """Retain wholly observed vectors and count the rows excluded by censoring."""
    if not isinstance(samples, list):
        raise ValueError("Each sample set must be an array of timing records")
    retained = []
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError("Expected timing records with durations_minutes and censored")
        durations = sample.get("durations_minutes")
        censored = sample.get("censored")
        if (not isinstance(durations, list) or len(durations) != dimension or
                not isinstance(censored, list) or len(censored) != dimension):
            raise ValueError("Each duration and censor vector must match the motif length")
        if any(type(x) not in (int, float) or not isfinite(x) or x < 0 for x in durations):
            raise ValueError("Dwell times must be finite, nonnegative minutes")
        if any(type(x) is not bool for x in censored):
            raise ValueError("Censor flags must be true or false")
        if not any(censored):
            retained.append(tuple(durations))
    return retained, {"total": len(samples), "complete": len(retained),
                      "excluded_censored": len(samples) - len(retained)}


def compare(reference, evaluation, stop, directions, seeds):
    """Compare intact and shuffled evaluation samples to an untouched reference."""
    intact = sliced_w1(reference, evaluation, directions)
    shuffled_scores = []
    # A common translation cancels in W1. Divide by reference SDs to obtain
    # the same distance as z-scoring without introducing negative dwell times.
    scales = tuple(pstdev(column) for column in zip(*reference))

    def scale(rows):
        return [tuple(value / sd for value, sd in zip(row, scales)) for row in rows]

    scaled_ref = scale(reference) if all(scales) else None
    scaled_intact = sliced_w1(scaled_ref, scale(evaluation), directions) if scaled_ref else None
    scaled_shuffles = []
    largest_marginal_change = 0.0
    for seed in seeds:
        shuffled = shuffle_stop(evaluation, stop, seed=seed)
        shuffled_scores.append(sliced_w1(reference, shuffled, directions))
        if scaled_ref:
            scaled_shuffles.append(sliced_w1(scaled_ref, scale(shuffled), directions))
        largest_marginal_change = max(largest_marginal_change, *marginal_w1(evaluation, shuffled))
    typical = median(shuffled_scores)
    return {
        "intact_to_reference_min": intact,
        "shuffled_to_reference_min": {
            "min": min(shuffled_scores), "median": typical, "max": max(shuffled_scores)
        },
        "median_shuffle_penalty_min": typical - intact,
        "largest_change_to_any_stop_marginal_min": largest_marginal_change,
        "distinct_evaluation_values_at_shuffled_stop": len({row[stop] for row in evaluation}),
        "standardised": {
            "reference_sd_min": scales,
            "status": "scored" if scaled_ref else "undefined_constant_reference_stop",
            "intact_to_reference": scaled_intact,
            "shuffled_to_reference_median": median(scaled_shuffles) if scaled_ref else None,
            "median_shuffle_penalty": median(scaled_shuffles) - scaled_intact if scaled_ref else None,
        },
    }


def evaluate_request(request, stop, directions_count, seed, repeats):
    if not isinstance(request, dict):
        raise ValueError("Expected an object with motif, reference and evaluation")
    motif = request.get("motif")
    if (not isinstance(motif, list) or len(motif) < 2 or
            any(not isinstance(label, str) or not label.strip() for label in motif)):
        raise ValueError("motif must name at least two ordered stops")
    if not 0 <= stop < len(motif):
        raise ValueError("The zero-based stop index must be inside the motif")
    if repeats < 1:
        raise ValueError("Use at least one shuffle")
    reference, reference_counts = complete_vectors(request.get("reference"), len(motif))
    evaluation, evaluation_counts = complete_vectors(request.get("evaluation"), len(motif))
    directions = unit_directions(len(motif), count=directions_count, seed=seed)
    settings = {"motif": motif, "shuffled_stop_index": stop,
                "projections": directions_count, "projection_seed": seed,
                "first_shuffle_seed": seed + 1, "shuffles": repeats}
    result = {"settings": settings, "sample_counts": {
        "reference": reference_counts, "evaluation": evaluation_counts}}
    if not reference or len(evaluation) < 2:
        return {**result, "status": "insufficient_complete_vectors"}
    seeds = range(seed + 1, seed + repeats + 1)
    return {**result, "status": "scored",
            "scores": compare(reference, evaluation, stop, directions, seeds)}


def synthetic_rows(seed, *, linked):
    rng = Random(seed)
    rows = []
    for _ in range(96):
        class_bin = rng.randrange(4)
        unrelated_bin = rng.randrange(4)
        cafe_bin = class_bin if linked else unrelated_bin
        rows.append((30 + 15 * class_bin, 10 + 10 * cafe_bin, rng.choice((20, 35, 50))))
    return rows


def synthetic_demo(seed, repeats, directions_count):
    """Use independent reference and evaluation draws under linked and independent laws."""
    from .corridor_fixture import execute_corridor

    if repeats < 1:
        raise ValueError("Use at least one shuffle")
    directions = unit_directions(3, count=directions_count, seed=seed)
    seeds = range(seed + 1, seed + repeats + 1)
    result = {"settings": {"synthetic": True, "reference_seed": 410, "evaluation_seed": 902,
                           "sample_size_per_arm": 96, "motif": ["classroom", "cafe", "library"],
                           "shuffled_stop_index": 1, "projection_seed": seed,
                           "projections": directions_count, "first_shuffle_seed": seed + 1,
                           "shuffles": repeats}}
    for label, linked in (("independent_stops", False), ("linked_class_and_cafe", True)):
        reference = synthetic_rows(410, linked=linked)
        evaluation = synthetic_rows(902, linked=linked)
        result[label] = compare(reference, evaluation, 1, directions, seeds)

    # Shuffle before execution so both schedules experience the same doorway and clock.
    intact = synthetic_rows(902, linked=True)
    shuffled = shuffle_stop(intact, 1, seed=seed + 1)
    starts = [i * 0.75 for i in range(len(intact))]
    door_interval = 1.25
    result["corridor"] = {"door_interval_min": door_interval, "start_spacing_min": 0.75,
                          "travel_min": [2.0, 3.0], "shuffle_seed": seed + 1,
                          "scheduled_intact_vs_shuffled_min": sliced_w1(intact, shuffled, directions)}
    for controller in ("scheduled", "arrival"):
        arms = {}
        realised = []
        for label, rows in (("intact", intact), ("shuffled", shuffled)):
            run = execute_corridor(rows, starts, controller=controller,
                                   door_interval_minutes=door_interval, travel_minutes=(2.0, 3.0))
            realised.append(run.realised_rows)
            arms[label] = {"planned_vs_realised_min": sliced_w1(rows, run.realised_rows, directions),
                           "mean_door_wait_min": mean(run.door_wait_minutes),
                           "mean_last_departure_drift_min": mean(run.departure_drift_minutes)}
        arms["realised_intact_vs_shuffled_min"] = sliced_w1(*realised, directions)
        result["corridor"][controller] = arms
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="One pre-split motif in JSON; omit for the synthetic demo")
    parser.add_argument("--stop", type=int, help="Zero-based stop to shuffle for --input (default 1)")
    parser.add_argument("--seed", type=int, default=73)
    parser.add_argument("--repeats", type=int, default=31)
    parser.add_argument("--projections", type=int, default=500)
    args = parser.parse_args()
    if args.input is None and args.stop is not None:
        parser.error("--stop applies to --input; the synthetic demo shuffles the cafe stop")
    try:
        if args.input is None:
            result = synthetic_demo(args.seed, args.repeats, args.projections)
        else:
            request = json.loads(args.input.read_text(encoding="utf-8-sig"))
            stop = 1 if args.stop is None else args.stop
            result = evaluate_request(request, stop, args.projections, args.seed, args.repeats)
    except (ValueError, OSError) as error:
        parser.exit(2, f"Timing control failed: {error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
