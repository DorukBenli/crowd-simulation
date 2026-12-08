"""Time one complete synthetic G2 population on the outdoor executor, including track construction."""

import argparse
import gc
import json
from pathlib import Path
from time import perf_counter

import torch

from .bind_days import generate_fold
from .campus_scene import outdoor_scene
from .identity import digest
from .noon_simulation import execute, imported_schedules
from .scenario_events import preset, validate_events
from .scene_flow import load_flow
from .scene_routes import SceneGraph


def benchmark(bundle, population=3000, seed=73):
    graph = SceneGraph()
    scene, banks = outdoor_scene(graph)
    events = validate_events(preset(), scene["regions"])
    flow = load_flow(graph)
    t = perf_counter()
    bound = generate_fold(bundle, scene, method="G2", population=population, seed=seed, weekday=0)
    plans = imported_schedules(bound, scene, events, seed)
    result = dict(
        population=population,
        seed=seed,
        torch_threads=torch.get_num_threads(),
        scheduled_stays=len(bound["stays"]),
        binding_s=perf_counter() - t,
        schedule_sha256=digest(plans),
        fold_sha256=bound["fold_sha256"],
        conditions={},
    )
    for planner in ("graph", "flow"):
        t = perf_counter()
        run = execute(graph, banks, flow, plans, events, planner, "scheduled")
        result["conditions"][planner] = dict(
            execute_s=perf_counter() - t,
            **run["metrics"],
            trajectory_sha256=run["trajectory_sha256"],
            track_rows=sum(map(len, run["tracks"].values())),
            first_s=min(rows[0]["t_s"] for rows in run["tracks"].values()),
            last_s=max(rows[-1]["t_s"] for rows in run["tracks"].values()),
        )
        del run
        gc.collect()
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bundle", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--population", type=int, default=3000)
    args = ap.parse_args()
    torch.set_num_threads(1)
    result = benchmark(args.bundle, args.population)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")
    print(json.dumps({k: v["execute_s"] for k, v in result["conditions"].items()}))
