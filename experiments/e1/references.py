"""Score-only real-week reference noise floor (6 cross-arm unequal week pairs) (M3 / T-015)."""
from __future__ import annotations

from itertools import combinations
from statistics import median
from typing import Any

from .metrics import score_region_pair


def _extract_scalar_metrics(scored: dict[str, Any]) -> dict[str, float | None]:
    """Flatten the key scalar distance metrics for reference pairing."""
    out: dict[str, float | None] = {
        "primary_shape_jsd": scored["primary_shape_jsd"]["value"],
        "primary_shape_jsd_all_in_r": scored["primary_shape_jsd_all_in_r"]["value"],
        "primary_shape_jsd_crossing": scored["primary_shape_jsd_crossing"]["value"],
        "group_shape_jsd": scored["group_shape_jsd"]["value"],
        "group_shape_jsd_all_in_r": scored["group_shape_jsd_all_in_r"]["value"],
        "group_shape_jsd_crossing": scored["group_shape_jsd_crossing"]["value"],
        "group_size_w1": scored["group_size_w1"]["value"],
        "group_lifetime_w1": scored["group_lifetime_w1"]["value"],
        "dwell_w1_overall": scored["dwell_w1_overall"]["value"],
        "occupancy_w1_overall": scored["occupancy_overall"]["w1_min"],
        "occupancy_w1_weekday": scored["occupancy_weekday"]["w1_min"],
        "occupancy_w1_weekend": scored["occupancy_weekend"]["w1_min"],
        "timing_sliced_w1": scored["timing_sliced_w1"]["value"],
        "od_type_distance": scored["od_type_distance"]["value"],
    }
    for t, item in scored["primary_shape_jsd_by_type"].items():
        out[f"primary_shape_jsd:{t}"] = item["value"]
    for t, item in scored["dwell_w1_by_type"].items():
        out[f"dwell_w1:{t}"] = item["value"]
    return out


def compute_real_week_references(
    real_features_by_arm_week: dict[tuple[str, str], dict[str, Any]],
    train_weeks: list[str],
    *,
    individual_support: list[str],
    group_support: list[str],
    individual_smoothing: float = 1e-6,
    group_smoothing: float = 0.0,
    dwell_horizon_min: float = 30.0,
    group_lifetime_horizon_min: float = 60.0,
    timing_min_complete: int = 5,
    timing_directions: int = 128,
    timing_seed: int = 271,
) -> dict[str, Any]:
    """Compute score-only D_real noise floor from the 3 unequal training week pairs x 2 cross-arm directions = 6 pairs.

    NEVER called during fitting or prediction. Used only after predictions are sealed.
    """
    if len(train_weeks) != 3:
        raise ValueError(f"Expected exactly 3 training weeks, got {train_weeks}")
    pairs_spec = [
        (w1, w2, a1, a2)
        for w1, w2 in combinations(train_weeks, 2)
        for a1, a2 in (("A", "B"), ("B", "A"))
    ]
    assert len(pairs_spec) == 6

    pair_records: list[dict[str, Any]] = []
    values_by_metric: dict[str, list[float]] = {}

    for w1, w2, a1, a2 in pairs_spec:
        f_left = real_features_by_arm_week[(a1, w1)]
        f_right = real_features_by_arm_week[(a2, w2)]
        scored = score_region_pair(
            f_left,
            f_right,
            individual_support=individual_support,
            group_support=group_support,
            individual_smoothing=individual_smoothing,
            group_smoothing=group_smoothing,
            dwell_horizon_min=dwell_horizon_min,
            group_lifetime_horizon_min=group_lifetime_horizon_min,
            timing_min_complete=timing_min_complete,
            timing_directions=timing_directions,
            timing_seed=timing_seed,
        )
        scalars = _extract_scalar_metrics(scored)
        pair_records.append(
            {
                "left_arm": a1,
                "left_week": w1,
                "right_arm": a2,
                "right_week": w2,
                "metrics": scalars,
            }
        )
        for mname, val in scalars.items():
            values_by_metric.setdefault(mname, [])
            if val is not None:
                values_by_metric[mname].append(float(val))

    summary: dict[str, dict[str, Any]] = {}
    for mname, vals in sorted(values_by_metric.items()):
        n_valid = len(vals)
        d_real = float(median(vals)) if n_valid > 0 else None
        summary[mname] = {
            "d_real": d_real,
            "valid_pairs": n_valid,
            "expected_pairs": 6,
            "incomplete_controls": n_valid < 6,
            "pair_values": [p["metrics"][mname] for p in pair_records],
        }

    return {
        "train_weeks": list(train_weeks),
        "n_control_pairs": len(pair_records),
        "pairs": pair_records,
        "summary": summary,
    }


def distance_ratio(d_sim: float | None, d_real: float | None) -> tuple[float | None, str | None]:
    """Compute D_sim / D_real; zero or missing reference or missing sim distance returns None with reason."""
    if d_sim is None:
        return None, "undefined_sim_distance"
    if d_real is None:
        return None, "missing_real_reference"
    if d_real <= 0.0:
        return None, "zero_real_reference_floor"
    return float(d_sim / d_real), None
