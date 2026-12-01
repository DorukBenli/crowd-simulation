"""Forecast the next recorded association from minute-stamped session starts."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, timedelta
from functools import lru_cache
import json
from math import log
from pathlib import Path
import sys
from time import perf_counter

from crowd_simulation import PROJECT_ROOT

from .identity import LinkedStateDataset, partition, read_json, week_split
from social_behaviors.campus_places import parse_ap_name

PIPELINE = PROJECT_ROOT / "pipeline" / "behavior-library"
EXTRACTOR = str(PROJECT_ROOT / "implementation" / "crowd-simulation-group-graph")
sys.path.insert(0, EXTRACTOR)
try:
    from export_dataset import pseudonym
    from profile_sessions import parse_minute, quantiles
finally:
    sys.path.remove(EXTRACTOR)


def load_starts(path, fit_weeks, validation_week, mapping):
    """Collect events in the designated folds. Only start, AP and device are used."""
    @lru_cache(maxsize=None)
    def arm(raw_device):
        key = pseudonym(raw_device, "d")
        return partition(mapping.get(key, key))

    selected = {}
    for week in [*fit_weeks, validation_week]:
        start = date.fromisoformat(week)
        for day in range(7):
            selected[(start + timedelta(days=day)).toordinal()] = "B" if week == validation_week else "A"
    streams = {arm: defaultdict(dict) for arm in ("A", "B")}
    metadata = {arm: Counter() for arm in streams}
    ap_names = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        if header != ["router_name", "connect_at", "disconnect_at", "kbps", "os", "device_id"]:
            raise ValueError("Unexpected CSV header")
        for row in reader:
            if len(row) != len(header):
                continue
            try:
                minute = parse_minute(row[1])
            except (ValueError, OverflowError):
                continue
            target = selected.get(minute // 1440)
            if target is None:
                continue
            device, ap = row[5].strip(), row[0].strip()
            if not device or not ap or arm(device) != target:
                continue
            stream = streams[target][device]
            ap = ap_names.setdefault(ap, ap)
            metadata[target]["usable_start_rows"] += 1
            # Equal timestamps carry no ordering. A conflict blocks both adjacent pairs.
            if minute not in stream:
                stream[minute] = ap
            elif stream[minute] != ap:
                stream[minute] = None
    return streams, metadata


def is_adjacent(previous_time, minute, max_gap):
    return (previous_time is not None and previous_time // 1440 == minute // 1440
            and 0 < minute - previous_time <= max_gap)


def pairs(streams, metadata, max_gap, on_pair=None):
    metadata["observed_devices"] = len(streams)
    gaps, per_minute = Counter(), Counter()
    for device, history in streams.items():
        previous_time, previous_ap = None, None
        for minute, ap in sorted(history.items()):
            per_minute[minute] += 1
            if ap is None:
                metadata["ambiguous_device_minutes"] += 1
            else:
                metadata["unambiguous_forecast_origins"] += 1
                if previous_ap is not None and is_adjacent(previous_time, minute, max_gap):
                    gaps[minute - previous_time] += 1
                    if on_pair is not None:
                        on_pair(device, previous_time, previous_ap, minute, ap)
                    yield previous_ap, ap
            previous_time, previous_ap = minute, ap
    metadata["scored_next_events"] = sum(gaps.values())
    metadata["scored_fraction_of_origins"] = (
        sum(gaps.values()) / metadata["unambiguous_forecast_origins"]
        if metadata["unambiguous_forecast_origins"] else None)
    metadata["scored_gap_minutes_quantiles"] = quantiles(gaps)
    metadata["peak_observed_device_minutes_in_one_minute"] = max(per_minute.values(), default=0)


class NextAssociation:
    """Categorical transitions with ten prior observations at global frequencies."""

    def __init__(self, edges, prior=10.0):
        if not edges:
            raise ValueError("No fitting transitions")
        counts, totals = defaultdict(Counter), Counter()
        for (source, target), frequency in edges.items():
            counts[source][target] += frequency
            totals[target] += frequency
        self.counts = counts
        self.prior = prior
        self.outgoing = {source: sum(row.values()) for source, row in counts.items()}
        # Reserve probability mass for any target absent from fitting. A shared
        # unknown bucket can earn log-loss credit but never an exact top-k hit.
        denominator = sum(totals.values()) + len(totals) + 1
        self.unknown = 1 / denominator
        self.global_p = {key: (n + 1) / denominator for key, n in totals.items()}
        self.global_top, self.global_90 = self._rank(self.global_p)
        self.top, self.set90 = {}, {}
        for source, row in counts.items():
            denominator = self.outgoing[source] + self.prior
            probs = {key: (row[key] + self.prior * p) / denominator
                     for key, p in self.global_p.items()}
            self.top[source], self.set90[source] = self._rank(probs)

    @staticmethod
    def _rank(probs):
        # Lexical tie-break: take the shortest prefix reaching nominal mass
        # 0.90 among named targets. If unavailable, exhaust the named targets.
        ranked = sorted(probs, key=lambda key: (-probs[key], key))
        total = 0.0
        for i, key in enumerate(ranked, 1):
            total += probs[key]
            if total >= 0.9:
                break
        return tuple(ranked[:3]), frozenset(ranked[:i])

    def predict(self, source):
        return self.top.get(source, self.global_top)

    def probability(self, source, target):
        base = self.global_p.get(target, self.unknown)
        outgoing = self.outgoing.get(source, 0)
        count = self.counts[source][target] if outgoing else 0
        return base, (count + self.prior * base) / (outgoing + self.prior)


def scores(model, edges):
    result = {}
    for changed_only in (False, True):
        total = matches = new_targets = 0
        top1, top3, losses = Counter(), Counter(), Counter()
        covered, sizes = Counter(), Counter()
        for (source, target), n in edges.items():
            if changed_only and source == target:
                continue
            total += n
            matches += n * (source == target)
            new_targets += n * (target not in model.global_p)
            base, conditional = model.probability(source, target)
            for name, ranking, prob in (("global", model.global_top, base),
                                        ("markov", model.predict(source), conditional)):
                top1[name] += n * (ranking[0] == target)
                top3[name] += n * (target in ranking)
                losses[name] -= n * log(prob)
                candidates = (model.global_90 if name == "global" else
                              model.set90.get(source, model.global_90))
                covered[name] += n * (target in candidates)
                sizes[name] += n * len(candidates)
        summary = {"events": total, "unseen_targets": new_targets}
        if total:
            summary["persistence_top1"] = matches / total
            for name in ("global", "markov"):
                summary[name] = {"top1": top1[name] / total, "top3": top3[name] / total,
                                 "nll_nats": losses[name] / total, "set90_coverage": covered[name] / total,
                                 "set90_mean_named_targets": sizes[name] / total}
        result["changed" if changed_only else "all"] = summary
    return result


def run(path, config, mapping, max_gap=30):
    if max_gap < 1:
        raise ValueError("Gap must be positive")
    fit, validation = week_split(config)
    started = perf_counter()
    streams, stats = load_starts(path, fit, validation, mapping)
    scan_seconds = perf_counter() - started
    cache = {}

    def building(ap):
        if ap not in cache:
            cache[ap] = parse_ap_name(ap)["building"]
        return cache[ap]

    fitting = Counter(pairs(streams.pop("A"), stats["A"], max_gap))
    building_counts = Counter()
    for (origin, destination), n in fitting.items():
        building_counts[building(origin), building(destination)] += n
    ap_model, building_model = NextAssociation(fitting), NextAssociation(building_counts)
    validation_edges = Counter()
    building_edges = Counter()
    crossing_gaps, crossing_devices, crossing_dates = Counter(), set(), set()

    def count_library_fens(device, previous_time, source, minute, target):
        buildings = building(source), building(target)
        if "FENS" in buildings and ("KUT" in buildings or "KUTUPHANE" in buildings):
            crossing_gaps[minute - previous_time] += 1
            crossing_devices.add(device)
            crossing_dates.add(minute // 1440)

    started = perf_counter()
    # Frozen forecasts can be scored by edge frequency. This loop times the
    # chronological per-device delivery, sorting, rank lookups and aggregation.
    for source, target in pairs(streams.pop("B"), stats["B"], max_gap, count_library_fens):
        source_building, target_building = building(source), building(target)
        ap_model.predict(source)
        building_model.predict(source_building)
        validation_edges[source, target] += 1
        building_edges[source_building, target_building] += 1
    replay_seconds = perf_counter() - started
    return {"fit_weeks_A": fit, "validation_week_B": validation, "max_gap_minutes": max_gap,
            "arm_counts": stats, "fit_distinct_target_aps": len(ap_model.global_p),
            "fit_distinct_target_building_prefixes": len(building_model.global_p),
            "ap": scores(ap_model, validation_edges), "building_prefix": scores(building_model, building_edges),
            "fens_library_prefix_pairs_B": {"events": sum(crossing_gaps.values()), "devices": len(crossing_devices),
                                            "dates": len(crossing_dates), "gap_minutes": quantiles(crossing_gaps)},
            "timing": {"csv_scan_and_coalesce_seconds": scan_seconds,
                       "validation_sort_lookup_and_count_seconds": replay_seconds,
                       "scored_events_per_second_in_memory": stats["B"]["scored_next_events"] / replay_seconds}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Defaults to the single CSV under data/")
    parser.add_argument("--config", type=Path, default=PIPELINE / "config.json")
    parser.add_argument("--extraction", type=Path, default=PIPELINE / "output" / "extraction")
    parser.add_argument("--identity-map", type=Path, help="Frozen grouping used for A/B partition only")
    parser.add_argument("--max-gap", type=int, default=30)
    args = parser.parse_args()
    candidates = [args.input] if args.input else list((PROJECT_ROOT / "data").glob("*.csv"))
    if len(candidates) != 1:
        parser.error("Specify one input CSV")
    config = read_json(args.config)
    fitted = (LinkedStateDataset(args.extraction, args.identity_map, week_split(config)[0])
              if args.identity_map else None)
    report = run(candidates[0], config, fitted.mapping if fitted else {}, args.max_gap)
    report["partition"] = "frozen_group" if fitted else "device"
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
