"""Learn device behaviour profiles from closed sessions and score later AP handoffs."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date
import gzip
from itertools import groupby
import json
from pathlib import Path
from statistics import mean, median

from crowd_simulation import PROJECT_ROOT

from .identity import LinkedStateDataset, StateDataset, partition, read_json, week_split


DAY = 1440
FEATURES = ["median_session_minutes", "handoffs_per_observed_hour",
            "night_fraction", "mean_distinct_aps_per_active_day"]


def closed_prefix(rows, start, cutoff, belongs):
    by_device = defaultdict(set)
    for row in rows:
        a, b = int(row["source_start_minute"]), int(row["source_end_minute"])
        if start <= a < b <= cutoff and belongs(row["device"]):
            by_device[row["device"]].add((a - start, b - start, row["ap"]))
    return by_device


def profile(intervals):
    """Overlapping intervals count once towards exposure. Tied AP starts break handoff chains."""
    spans = []
    daily = defaultdict(set)
    changes = 0
    previous = None
    for start, bucket in groupby(sorted(intervals), key=lambda interval: interval[0]):
        entries = list(bucket)
        points = {p for _, _, p in entries}
        point = next(iter(points)) if len(points) == 1 else None
        end = max(b for _, b, _ in entries)
        if point is not None and previous is not None:
            old_point, old_end = previous
            if old_point != point and 0 <= start - old_end <= 10:
                changes += 1
        previous = (point, end) if point is not None else None
        for _, b, p in entries:
            for day in range(start // DAY, (b - 1) // DAY + 1):
                daily[day].add(p)
        if spans and spans[-1][1] >= start:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])
    if len(intervals) < 5 or len(daily) < 2:
        return None
    minutes = sum(b - a for a, b in spans)
    night = sum(max(0, min(b, d * DAY + 360) - max(a, d * DAY))
                for a, b in spans for d in range(a // DAY, (b - 1) // DAY + 1))
    return [median(b - a for a, b, _ in intervals), 60 * changes / minutes,
            night / minutes, mean(len(aps) for aps in daily.values())]


def later_handoffs(runs, cutoff_bin):
    previous = None
    count = 0
    for start, end, ap in runs:
        if ap is None or start < cutoff_bin or end - start < 2:
            continue
        if previous:
            old_ap, old_end = previous
            count += ap != old_ap and start - old_end <= 2
        previous = ap, end
    return count


def run(extraction, config, map_path):
    import numpy as np
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits

    weeks, validation = week_split(config)
    grouping = LinkedStateDataset(extraction, map_path, weeks)
    states = StateDataset(extraction)
    states.verify([validation])
    fit, evaluate = [], {}
    members = {}
    def arm(device):
        if device not in members:
            members[device] = partition(grouping.mapping.get(device, device))
        return members[device]
    for week in [*weeks, validation]:
        start = date.fromisoformat(week).toordinal() * DAY
        side = "B" if week == validation else "A"
        path = Path(extraction) / "weeks" / week / "observations.csv.gz"
        with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
            prefix = closed_prefix(csv.DictReader(handle), start, start + 3 * DAY,
                                   lambda device: arm(device) == side)
        for device, intervals in sorted(prefix.items()):
            values = profile(intervals)
            if values is not None:
                if week == validation:
                    evaluate[device] = values
                else:
                    fit.append(values)

    def transform(rows):
        x = np.asarray(rows, dtype=float).copy()
        x[:, [0, 1, 3]] = np.log1p(x[:, [0, 1, 3]])
        return x

    scaler = StandardScaler()
    x = scaler.fit_transform(transform(fit))
    devices = list(evaluate)
    y = scaler.transform(transform(list(evaluate.values())))
    separation, models = {}, {}
    with threadpool_limits(limits=1):
        for k in (2, 3, 4):
            model = KMeans(k, random_state=73, n_init=10).fit(x)
            models[k] = model
            separation[k] = float(silhouette_score(x, model.labels_, sample_size=min(1500, len(x)),
                                                   random_state=73))
        chosen = max(separation, key=separation.get)
        model = models[chosen]
        distances = model.transform(y)
    centers = scaler.inverse_transform(model.cluster_centers_)
    centers[:, [0, 1, 3]] = np.expm1(centers[:, [0, 1, 3]])
    ordered = sorted(range(chosen), key=lambda i: centers[i, 1])
    names = {i: f"profile_{j + 1}" for j, i in enumerate(ordered)}
    # This is a relative distance margin, not a calibrated class probability.
    margins = np.sort(distances, axis=1)
    margins = 1 - margins[:, 0] / np.maximum(margins[:, 1], 1e-12)
    evidence = {row["id"]: later_handoffs(row["runs"], 3 * DAY // 5)
                for row in states.rows(validation) if arm(row["id"]) == "B"}
    def totals(margin):
        labels = {dev: names[int(i)] if m >= margin else "uncertain"
                  for dev, i, m in zip(devices, distances.argmin(axis=1), margins)}
        counts, changes = Counter(), Counter()
        for dev, n in evidence.items():
            label = labels.get(dev, "insufficient_prefix")
            counts[label] += 1
            changes[label] += n
        return {label: {"devices": counts[label], "later_handoffs": changes[label]}
                for label in sorted(counts)}
    return {"fit_device_weeks": len(fit), "validation_week": validation,
            "fit_silhouette": separation, "chosen_k": chosen, "feature_order": FEATURES,
            "centers_in_feature_units": {names[i]: centers[i].tolist() for i in ordered},
            "validation_by_margin": {str(m): totals(m) for m in (0.1, 0.2, 0.3)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    pipeline = PROJECT_ROOT / "pipeline" / "behavior-library"
    parser.add_argument("--extraction", type=Path, default=pipeline / "output/extraction")
    parser.add_argument("--config", type=Path, default=pipeline / "config.json")
    parser.add_argument("--identity-map", type=Path, default=pipeline / "output/retarget/wi2-identity.json")
    args = parser.parse_args()
    print(json.dumps(run(args.extraction, read_json(args.config), args.identity_map), indent=2))
