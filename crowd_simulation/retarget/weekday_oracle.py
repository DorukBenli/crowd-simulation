"""Target-trained E3 weekday occupancy oracle on UPC or IIIT measurement timestamps."""

import argparse
import json
from collections import defaultdict
from math import isfinite, sqrt
from pathlib import Path
from statistics import mean


def evaluate(rows, teaching_weeks, *, sensor):
    """Weeks are integer offsets from local Monday midnight. Uncovered training cells stay missing."""
    if (
        sensor not in {"upc", "iiit"}
        or len(teaching_weeks) < 2
        or any(type(w) is not int or w < 0 for w in teaching_weeks)
        or teaching_weeks != sorted(set(teaching_weeks))
    ):
        raise ValueError("Supply ordered, distinct eligible teaching weeks and a supported sensor")
    cut = len(teaching_weeks) // 2
    train, test = set(teaching_weeks[:cut]), set(teaching_weeks[cut:])
    bucket = 600 if sensor == "iiit" else 900
    weekly, held, seen = defaultdict(list), [], set()
    for row in rows:
        unit, t, count = row["unit_id"], row["t_s"], row["count"]
        if (
            not isinstance(unit, str)
            or not unit
            or type(t) is not int
            or t < 0
            or type(count) not in (int, float)
            or not isfinite(count)
            or count < 0
            or (sensor == "iiit" and t % 600)
        ):
            raise ValueError("Invalid measurement row on this sensor clock")
        if (unit, t) in seen:
            raise ValueError("Repeated observation for a unit and timestamp")
        seen.add((unit, t))
        week, within = divmod(t, 604800)
        key = (unit, within // bucket)
        if week in train:
            weekly[week, key].append(count)
        elif week in test:
            held.append((key, row))
    # Each training week votes once even when an AP was polled more frequently.
    by_unit = defaultdict(list)
    for (_, key), counts in weekly.items():
        by_unit[key].append(mean(counts))
    predictions, errors = [], []
    for key, row in held:
        value = mean(by_unit[key]) if key in by_unit else None
        predictions.append(dict(**row, predicted_count=value, training_weeks=len(by_unit.get(key, []))))
        if value is not None:
            errors.append(value - row["count"])
    return dict(
        sensor=sensor,
        fit_weeks=sorted(train),
        score_weeks=sorted(test),
        bin_seconds=bucket,
        observed=len(held),
        scored=len(errors),
        rmse_devices=sqrt(mean(e * e for e in errors)) if errors else None,
        mae_devices=mean(map(abs, errors)) if errors else None,
        predictions=predictions,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "request", type=Path, help="JSON with sensor, teaching_weeks and observation-operator rows"
    )
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    request = json.loads(args.request.read_text(encoding="utf8"))
    result = evaluate(**request)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")
