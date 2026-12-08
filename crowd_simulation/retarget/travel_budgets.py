"""Fit and check length- and population-conditioned entrance travel budgets on independent pilot runs."""

import argparse
import json
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

from .campus_scene import length, outdoor_scene
from .identity import digest
from .noon_simulation import execute, schedules, synthetic_library
from .scenario_events import preset, validate_events
from .scene_flow import load_flow
from .scene_routes import SceneGraph

LENGTH_EDGES_M = (200, 400, 600)


def samples(run, plans, banks):
    for p in plans:
        first, lunch = run["visits"][p["agent"]][:2]
        path = banks[first["actual_region"], lunch["actual_region"]][0]
        key = (bisect_right(LENGTH_EDGES_M, length(path)), len(plans))
        yield key, lunch["arrival_s"] - first["departure_s"]


def budgets(training, q):
    if not 0 < q < 1:
        raise ValueError("Expected a quantile strictly between zero and one")
    return {k: float(np.quantile(v, q, method="higher")) for k, v in training.items()}


def audit(seed_count=5):
    train_seeds, test_seeds = list(range(300, 300 + seed_count)), list(range(800, 800 + seed_count))
    if set(train_seeds) & set(test_seeds) or seed_count < 1:
        raise ValueError("Need non-overlapping fitting and validation seeds")
    scene = SceneGraph()
    descriptor, banks = outdoor_scene(scene)
    library, flow = synthetic_library(), load_flow(scene)
    events = validate_events(preset(), descriptor["regions"])
    result = []
    for planner in ("graph", "flow"):
        for n in (12, 24, 48, 96):
            training = defaultdict(list)
            for seed in train_seeds:
                plans = schedules(descriptor, library, events, n, seed)
                run = execute(scene, banks, flow, plans, events, planner, "scheduled")
                for key, t in samples(run, plans, banks):
                    training[key].append(t)
            for q in (0.8, 0.9, 0.95):
                table = budgets(training, q)

                def lookup(metres, population):
                    return table[bisect_right(LENGTH_EDGES_M, metres), population]

                counts = defaultdict(lambda: [0, 0])
                test = []
                for seed in test_seeds:
                    plans = schedules(descriptor, library, events, n, seed)
                    run = execute(
                        scene, banks, flow, plans, events, planner, "quantile", travel_budget=lookup
                    )
                    for key, t in samples(run, plans, banks):
                        counts[key][0] += t > table[key]
                        counts[key][1] += 1
                    visits = [run["visits"][p["agent"]][1] for p in plans]
                    test.append(
                        dict(
                            seed=seed,
                            schedule_sha256=digest(plans),
                            **run["metrics"],
                            late_fraction=float(
                                np.mean([v["arrival_s"] > v["planned"]["start_s"] for v in visits])
                            ),
                            mean_anchor_wait_s=float(np.mean([v["anchor_wait_s"] for v in visits])),
                        )
                    )
                late, total = (sum(r[i] for r in counts.values()) for i in (0, 1))
                result.append(
                    dict(
                        planner=planner,
                        population=n,
                        q=q,
                        heldout_budget_exceedance=late / total,
                        within_one_percentage_point=abs(late / total - (1 - q)) <= 0.01,
                        bins=[
                            dict(
                                length_bin=k[0],
                                fit_samples=len(training[k]),
                                budget_s=v,
                                heldout_exceedances=counts[k][0],
                                heldout_samples=counts[k][1],
                            )
                            for k, v in sorted(table.items())
                        ],
                        validation=test,
                    )
                )
    return dict(
        length_edges_m=LENGTH_EDGES_M,
        density_measure="released population on unchanged scene",
        fit_seeds=train_seeds,
        validation_seeds=test_seeds,
        results=result,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    torch.set_num_threads(1)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(audit(), indent=2, allow_nan=False), encoding="utf8")
