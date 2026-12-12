"""Read-only independent checks for the E2 rolling-week results."""

import argparse
from collections import Counter, defaultdict
from datetime import date
import gzip
import json
import math
from pathlib import Path

from crowd_simulation import PROJECT_ROOT


HORIZON_MIN = 30.0
TOL = 1e-8


def read_jsonl(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for n, line in enumerate(stream, 1):
            try:
                yield json.loads(line)
            except Exception as exc:
                raise ValueError(f"{path}:{n}: invalid JSON") from exc


def load_days(root, arm, week):
    path = root / f"{arm}-{week}-days.jsonl.gz"
    summary = {"ids": set(), "occupancy": [0] * 288,
               "dwell": Counter(), "distinct": Counter(), "motifs": Counter()}
    seen_device_days = set()
    for row in read_jsonl(path):
        if not isinstance(row.get("id"), str) or not row["id"]:
            raise ValueError(f"{path}: missing pseudonym")
        if not isinstance(row.get("day"), int) or not 0 <= row["day"] <= 6:
            raise ValueError(f"{path}: day must be an integer in 0..6")
        if (row["id"], row["day"]) in seen_device_days:
            raise ValueError(f"{path}: duplicate device-day")
        seen_device_days.add((row["id"], row["day"]))
        summary["ids"].add(row["id"])
        if not row.get("spans"):
            raise ValueError(f"{path}: active device-day has no spans")
        day_places = set()
        prior_span_end = None
        for span in row["spans"]:
            if not span:
                raise ValueError(f"{path}: empty span")
            if prior_span_end is not None and span[0][2] <= prior_span_end:
                raise ValueError(f"{path}: spans overlap or should be joined")
            prev_end = None
            prev_place = None
            parsed = []
            for stay in span:
                if (not isinstance(stay, list) or len(stay) != 4
                        or not isinstance(stay[0], str) or not isinstance(stay[1], str)):
                    raise ValueError(f"{path}: stay must be [place_id, place_type, start_bin, end_bin]")
                place, _, start, end = stay
                if (not isinstance(start, int) or not isinstance(end, int)
                        or not 0 <= start < end <= 288):
                    raise ValueError(f"{path}: invalid stay bins")
                if prev_end is not None and (start != prev_end or (start == prev_end and place == prev_place)):
                    raise ValueError(f"{path}: span has a gap, overlap, or unmerged same-place interval")
                prev_end, prev_place = end, place
                day_places.add(place)
                parsed.append((place, stay[1], start, end))
                for b in range(start, end):
                    summary["occupancy"][b] += 1
            for i, (_, _, start, end) in enumerate(parsed):
                if i:
                    summary["dwell"][min(end - start, 6), i < len(parsed) - 1] += 1
            # Independent equivalent of motif_library.occurrences and route_slots.
            for start in range(len(parsed) - 1):
                for stop in range(start + 2, min(start + 4, len(parsed)) + 1):
                    window = parsed[start:stop]
                    slots = {}
                    key = tuple((slots.setdefault(place, "L" + str(len(slots))), kind)
                                for place, kind, _, _ in window)
                    summary["motifs"][key] += 1
            prior_span_end = prev_end
        summary["distinct"][len(day_places)] += 1
    return summary


def occupancy_w1(left, right):
    lm, rm = sum(left), sum(right)
    if not lm or not rm:
        return None
    lc = rc = total = 0.0
    for a, b in zip(left[:-1], right[:-1]):
        lc += a / lm
        rc += b / rm
        total += 5 * abs(lc - rc)
    return total


def km_steps(sample_counts):
    counts = defaultdict(lambda: [0, 0])
    for (bins, event), n in sample_counts.items():
        counts[5.0 * bins][0] += n * bool(event)
        counts[5.0 * bins][1] += n
    if not counts:
        return None
    risk = sum(n for _, n in counts.values())
    survival = 1.0
    steps = {0.0: survival}
    for t in sorted(counts):
        if t >= HORIZON_MIN:
            return steps
        events, n = counts[t]
        if events:
            survival *= (risk - events) / risk
            steps[t] = survival
        risk -= n
    return steps if survival == 0 else None


def dwell_w1(left, right):
    ls, rs = km_steps(left), km_steps(right)
    if ls is None or rs is None:
        return None
    knots = sorted(set(ls) | set(rs) | {HORIZON_MIN})
    lv = rv = area = 0.0
    for a, b in zip(knots, knots[1:]):
        lv = ls.get(a, lv)
        rv = rs.get(a, rv)
        area += (b - a) * abs(lv - rv)
    return area


def combine(summaries, key):
    if key == "occupancy":
        out = [0] * 288
        for summary in summaries:
            out = [a + b for a, b in zip(out, summary[key])]
        return out
    out = Counter()
    for summary in summaries:
        out.update(summary[key])
    return out


def smoothed_jsd(left, right, smoothing=1e-6):
    lm, rm = sum(left.values()), sum(right.values())
    if not lm or not rm:
        return None
    support = left.keys() | right.keys()
    scale = 1 + len(support) * smoothing
    total = 0.0
    for key in support:
        p = (left.get(key, 0) / lm + smoothing) / scale
        q = (right.get(key, 0) / rm + smoothing) / scale
        m = (p + q) / 2
        total += 0.5 * (p * math.log2(p / m) + q * math.log2(q / m))
    return total


def compare(name, actual, expected):
    if expected is None:
        if actual is not None:
            raise ValueError(f"{name}: expected null, found {actual}")
    elif not isinstance(actual, (int, float)) or not math.isfinite(actual) or abs(actual - expected) > TOL:
        raise ValueError(f"{name}: expected {expected}, found {actual}")


def metric_value(metrics, prefix, pooled=False):
    if pooled:
        for suffix in ("all", "overall", "pooled"):
            if f"{prefix}:{suffix}" in metrics:
                return metrics[f"{prefix}:{suffix}"]
        if prefix in metrics:
            return metrics[prefix]
        raise ValueError(f"No unambiguous pooled metric named {prefix} in {sorted(metrics)}")
    return None


def audit(project_root=PROJECT_ROOT):
    result_path = project_root / "research/e2-rolling-stability/experiments/results/e2.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    weeks = result.get("weeks")
    if not isinstance(weeks, list) or len(weeks) != 6:
        raise ValueError("result must contain six weeks")
    parsed = [date.fromisoformat(w) for w in weeks]
    if (len(set(parsed)) != 6 or any(d.weekday() != 0 for d in parsed)
            or any((b - a).days != 7 for a, b in zip(parsed, parsed[1:]))):
        raise ValueError("weeks must be six consecutive, unique Mondays")

    root = project_root / "output/e2"
    cache = {}
    ids = {"A": set(), "B": set()}
    for arm in ("A", "B"):
        for week in weeks:
            rows = load_days(root, arm, week)
            cache[arm, week] = rows
            ids[arm].update(rows["ids"])
    overlap = ids["A"] & ids["B"]
    if overlap:
        raise ValueError(f"cross-arm device pseudonym overlap: {len(overlap)}")

    for arm in ("A", "B"):
        for week in weeks:
            known = cache[arm, week]["ids"]
            path = root / f"{arm}-{week}-groups.jsonl.gz"
            for group in read_jsonl(path):
                if group.get("week") != week:
                    raise ValueError(f"{path}: group week mismatch")
                keys = group.get("_keys")
                if not isinstance(keys, list) or any(not isinstance(k, str) for k in keys):
                    raise ValueError(f"{path}: group _keys must be strings")
                if not set(keys) <= known:
                    raise ValueError(f"{path}: group has keys outside arm {arm}")

    folds = result.get("folds")
    expected = {(k, a, b) for k in (3, 4, 5) for a, b in (("A", "B"), ("B", "A"))}
    observed = set()
    if not isinstance(folds, list):
        raise ValueError("result folds must be a list")
    for fold in folds:
        k, train, test = fold.get("k"), fold.get("train_arm"), fold.get("test_arm")
        ident = (k, train, test)
        if ident in observed or ident not in expected:
            raise ValueError(f"unexpected or duplicate fold {ident}")
        observed.add(ident)
        if fold.get("train_weeks") != weeks[:k] or fold.get("test_week") != weeks[k]:
            raise ValueError(f"fold {ident}: incorrect chronology")
        training = [cache[train, w] for w in weeks[:k]]
        testing = cache[test, weeks[k]]
        metrics = fold.get("individual", {}).get("metrics")
        if not isinstance(metrics, dict):
            raise ValueError(f"fold {ident}: missing individual.metrics")
        checks = {
            "occupancy_w1_min": occupancy_w1(combine(training, "occupancy"), testing["occupancy"]),
            "dwell_w1_min": dwell_w1(combine(training, "dwell"), testing["dwell"]),
        }
        for metric, expected_value in checks.items():
            compare(f"{ident} individual {metric}", metric_value(metrics, metric, pooled=True), expected_value)
        # This distribution metric is fully reconstructible from active device-days.
        for key, feature in (("distinct_places_jsd", "distinct"), ("motif_shape_jsd", "motifs")):
            if key not in metrics:
                raise ValueError(f"fold {ident}: missing individual metric {key}")
            expected_value = smoothed_jsd(combine(training, feature), testing[feature])
            compare(f"{ident} individual {key}", metrics[key], expected_value)

    if observed != expected:
        raise ValueError(f"missing folds: {sorted(expected - observed)}")
    return {"folds": len(folds), "weeks": weeks, "cross_arm_device_overlap": 0,
            "observed_devices": {a: len(arm_ids) for a, arm_ids in ids.items()},
            "device_days": sum(sum(s["distinct"].values()) for s in cache.values()),
            "motif_windows": sum(sum(s["motifs"].values()) for s in cache.values()),
            "known_starts": sum(sum(s["dwell"].values()) for s in cache.values()),
            "observed_departures": sum(sum(n for (t, event), n in s["dwell"].items() if event)
                                       for s in cache.values()),
            "independent_metrics": ["occupancy_w1_min", "dwell_w1_min", "distinct_places_jsd", "motif_shape_jsd"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=PROJECT_ROOT)
    args = parser.parse_args()
    print(json.dumps(audit(args.project_root), indent=2))


if __name__ == "__main__":
    main()
