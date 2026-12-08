"""Validation-week rehearsal for G2, calibrated B4 and the in-region oracle in both population swaps."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import numpy as np

from .bind_days import generate_fold
from .campus_scene import validate
from .freeze_motifs import PIPELINE, freeze, read_json, resolve_places, split_days
from .identity import LinkedStateDataset, partition, week_split
from .motif_fixture import synthetic_extraction
from .motif_library import occurrences, place_spans, shared_type
from .observe.common import schedule_stays
from .observe.sabanci import sabanci_states
from .pilot_metrics import (
    motif_shape_jsd,
    occupancy_w1,
    od_distance,
    restricted_dwell_w1,
)
from .pilot_score import PRIMARY_METRICS, score_pilot_fold


def collect(rows, ap_places, types):
    shape, od = Counter(), Counter()
    dwells = defaultdict(list)
    occupancy = {kind: np.zeros(288) for kind in set(types.values())}
    days = Counter()
    for row in rows:
        for day, spans in split_days(row):
            stays = place_spans(spans, ap_places, types)
            if stays:
                days[day] += 1
            for span in stays:
                shape.update(key for key, _, _ in occurrences(span, types))
                od.update((types[a[0]], types[b[0]]) for a, b in zip(span, span[1:]))
                for j, (p, start, end) in enumerate(span):
                    occupancy[types[p]][start:end] += 1
                    if j:
                        dwells[types[p]].append((5 * (end - start), j < len(span) - 1))
    return dict(shape=shape, od=od, dwell=dwells, occupancy=occupancy, days=days)


def distances(observed, simulated, support, types, horizon=30):
    per_type = {
        k: dict(
            dwell_w1=restricted_dwell_w1(observed["dwell"][k], simulated["dwell"][k], horizon_min=horizon),
            occupancy_w1=occupancy_w1(
                range(0, 1440, 5), observed["occupancy"][k], simulated["occupancy"][k]
            ),
        )
        for k in sorted(set(types.values()))
    }

    def average(metric):
        vals = [row[metric] for row in per_type.values()]
        return mean(vals) if all(v is not None for v in vals) else None

    return dict(
        motif_shape_jsd=motif_shape_jsd(observed["shape"], simulated["shape"], support=support),
        od_distance=od_distance(observed["od"], simulated["od"]),
        dwell_w1=average("dwell_w1"),
        occupancy_w1=average("occupancy_w1"),
    ), per_type


def rehearse(seed=73):
    config = read_json(PIPELINE / "config.json")
    weeks, validation = week_split(config)
    with TemporaryDirectory() as work:
        root = Path(work)
        extraction, identity = synthetic_extraction(root, config, include_validation=True)
        dataset = LinkedStateDataset(extraction, identity, weeks)
        registry = resolve_places(dataset, ambiguous_as_unknown=True)
        types = {p: shared_type(row) for p, row in registry["places"].items() if row["building"] == "FENS"}
        # Target metadata only. Capacity and geometry were authored independently of observed counts.
        regions = {
            p: dict(type=k, building="FENS", floor=0, xyz=[i * 60, 0, 0], capacity=[12] * 96)
            for i, (p, k) in enumerate(sorted(types.items()))
        }
        scene = dict(
            version=1,
            time_unit="minute",
            geometry_unit="metre",
            regions=regions,
            timetable=[0, 540, 720, 780, 1020, 1440],
            travel_minutes={
                a: {b: abs(x["xyz"][0] - y["xyz"][0]) / 75 for b, y in regions.items()}
                for a, x in regions.items()
            },
            sources={
                k: "Synthetic FENS fixture"
                for k in ("regions", "types", "geometry", "capacity", "travel", "timetable")
            },
        )
        validate(scene)
        bundles = root / "bundles"
        hashes = freeze(extraction, identity, config, bundles, ["FENS"])
        result = {}
        for fit_arm, eval_arm in (("A", "B"), ("B", "A")):
            observed = collect(
                (r for r in dataset.rows(validation) if partition(r["id"]) == eval_arm),
                registry["ap_map"],
                types,
            )
            views, provenance = {}, {}
            for method, side in (("G2", "outside"), ("B4", "outside"), ("oracle", "inside")):
                name = f"{fit_arm}-{side}-FENS"
                checksum = hashes[name]["manifest_sha256"]
                bundle = bundles / name / checksum
                rows = []
                for day, count in sorted(observed["days"].items()):
                    generated = generate_fold(
                        bundle,
                        scene,
                        method="G2" if method == "oracle" else method,
                        population=count,
                        seed=seed + day,
                        weekday=day,
                    )
                    rows.extend(
                        dict(
                            r,
                            run_id=f"{fit_arm}-{eval_arm}-{method}-{seed}",
                            planned_start_s=r["planned_start_s"] + day * 86400,
                        )
                        for r in generated["stays"]
                    )
                # One identity AP per synthetic target region; compare observed states only after sensor projection.
                projected = sabanci_states(schedule_stays(rows), {p: p for p in types})
                views[method] = collect(projected, {p: p for p in types}, types)
                provenance[method] = dict(fold=name, manifest_sha256=checksum)
            support = sorted(set(observed["shape"]).union(*(set(v["shape"]) for v in views.values())))
            metrics, per_type = {}, {}
            for m, view in views.items():
                metrics[m], per_type[m] = distances(observed, view, support, types)
            # B4 is the sole predeclared pilot comparator. No model is selected on this week.
            bases = {k: {"B4": metrics["B4"][k]} for k in PRIMARY_METRICS}
            score = score_pilot_fold(bases, bases, metrics["G2"], metrics["oracle"])
            result[f"{fit_arm}-to-{eval_arm}"] = dict(
                identity_days=sum(observed["days"].values()),
                score=score,
                distances=metrics,
                per_type=per_type,
                training=provenance,
            )
        return dict(
            source="synthetic",
            region="FENS",
            fit_weeks=weeks,
            validation_week=validation,
            seed=seed,
            dwell_horizon_min=30,
            swaps=result,
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    result = rehearse()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")
    print(json.dumps({k: v["score"] for k, v in result["swaps"].items()}, indent=2))
