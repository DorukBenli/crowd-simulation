"""Distance-based pilot score from §10.3 of the implementation specification."""

from math import isfinite
from numbers import Real
from statistics import mean


PRIMARY_METRICS = ("motif_shape_jsd", "dwell_w1", "od_distance", "occupancy_w1")


def gap_closed(method_distance, baseline_distance, oracle_distance, *, epsilon=1e-9):
    """Score one metric and fold. Smaller distances are better.

    Supply distances measured on the same evaluation observations. The caller
    selects the eligible baseline on validation data before scoring. Epsilon
    is an absolute tolerance in the distance metric's units.

    A value of zero matches the baseline and one matches the oracle. Preserve
    scores outside this range. Report undefined cases and their counts when
    pooling, excluding their null values from numerical summaries.
    """
    for name, value in (
        ("method_distance", method_distance),
        ("baseline_distance", baseline_distance),
        ("oracle_distance", oracle_distance),
        ("epsilon", epsilon),
    ):
        if (isinstance(value, bool) or not isinstance(value, Real)
                or not isfinite(value) or value < 0):
            raise ValueError(f"{name} must be a finite nonnegative number")

    # Convert numeric scalars before subtraction (e.g. unsigned array values).
    denominator = float(baseline_distance) - float(oracle_distance)
    if denominator <= epsilon:
        return {"status": "undefined", "denominator": denominator, "value": None}
    score = (float(baseline_distance) - float(method_distance)) / denominator
    if not isfinite(score):
        raise OverflowError("Gap-closed score exceeds the finite floating-point range")
    return {"status": "defined", "denominator": denominator, "value": score}


def score_pilot_fold(validation_baselines, evaluation_baselines, method, oracle):
    """Select eligible baselines using validation distances and score one matched fold.

    All four mappings are keyed by metric. The two baseline mappings contain
    per-method distances. Omit ineligible methods on validation. Distances of
    None denote unestimable inputs. Never replace a selected baseline using
    evaluation rankings. Require all four scores for this exploratory composite.
    """
    result = {}
    for metric in PRIMARY_METRICS:
        candidates = validation_baselines[metric]
        eligible = []
        for name, distance in candidates.items():
            if distance is None:
                continue
            if not isinstance(name, str) or not name:
                raise ValueError("Baseline names must be nonempty strings")
            if (isinstance(distance, bool) or not isinstance(distance, Real) or
                    not isfinite(distance) or distance < 0):
                raise ValueError("Validation distances must be finite and nonnegative")
            eligible.append((distance, name))
        if not eligible:
            result[metric] = {"baseline": None, "value": None, "reason": "no_eligible_baseline"}
            continue
        _, name = min(eligible)
        base = evaluation_baselines[metric].get(name)
        inputs = (method[metric], base, oracle[metric])
        if any(value is None for value in inputs):
            result[metric] = {"baseline": name, "value": None, "reason": "missing_evaluation_distance"}
            continue
        score = gap_closed(*inputs)
        result[metric] = {"baseline": name, **score,
                          "reason": "baseline_oracle_gap_too_small" if score["value"] is None else None}

    defined = [entry["value"] for entry in result.values() if entry["value"] is not None]
    return {"metrics": result, "defined_count": len(defined),
            "undefined_count": len(result) - len(defined),
            "composite": mean(defined) if len(defined) == len(result) else None}
