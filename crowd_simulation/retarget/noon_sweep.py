"""Paired outdoor density sweep. Run all planners on each schedule and save seed-level outcomes."""

import argparse
import json
from pathlib import Path
from statistics import median

import torch

from .campus_diffusion import VIEWER, load_model
from .campus_scene import outdoor_scene
from .campus_walkways import load_viewer_mask
from .freeze_motifs import read_json
from .identity import digest
from .noon_simulation import execute, schedules, synthetic_library
from .scenario_events import preset, validate_events
from .scene_flow import load_flow
from .scene_routes import ASSETS, SceneGraph


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--widths", type=Path, help="compare_widths output with both site-plan checkpoints")
    ap.add_argument("--seeds", type=int, nargs="+", default=[17, 43, 73, 107, 149])
    args = ap.parse_args()
    torch.set_num_threads(1)
    graph = SceneGraph()
    scene, banks = outdoor_scene(graph)
    events = validate_events(preset(), scene["regions"])
    library = synthetic_library()
    models = {"graph": ("graph", None), "flow": ("flow", load_flow(graph))}
    if args.widths:
        mask = load_viewer_mask(VIEWER)
        transfer = read_json(ASSETS / "corrected-campus-flow-benchmark.json")
        if transfer["mesh_hash"] != graph.signature:
            raise ValueError("Baseline calibration and target scene differ")
        for width in (128, 192):
            model, _ = load_model(args.widths / f"campus-{width}.pt", mask)
            models[f"ddim-{width}"] = ("ddim", (model, transfer["baseline_pixels_per_m"]))
    rows = []
    for population in (12, 24, 48, 96):
        for seed in args.seeds:
            plans = schedules(scene, library, events, population, seed)
            for label, (planner, model) in models.items():
                for controller in ("scheduled", "slack", "arrival"):
                    run = execute(graph, banks, model, plans, events, planner, controller)
                    rows.append(
                        dict(
                            population=population,
                            seed=seed,
                            method=label,
                            controller=controller,
                            schedule_sha256=digest(plans),
                            trajectory_sha256=run["trajectory_sha256"],
                            **run["metrics"],
                        )
                    )
        print(f"Completed population {population}", flush=True)
    summaries = []
    for n in (12, 24, 48, 96):
        for m in models:
            subset = [
                r for r in rows if (r["population"], r["method"], r["controller"]) == (n, m, "scheduled")
            ]
            summaries.append(
                dict(
                    population=n,
                    method=m,
                    **{
                        k: median(r[k] for r in subset)
                        for k in ("peak_queue", "mean_lunch_lateness_s", "retained_group_dwell_fraction")
                    },
                )
            )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(
            dict(
                scene_sha256=digest(scene),
                library_sha256=digest(library),
                events=events,
                seeds=args.seeds,
                rows=rows,
                scheduled_medians=summaries,
            ),
            indent=2,
            allow_nan=False,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    main()
