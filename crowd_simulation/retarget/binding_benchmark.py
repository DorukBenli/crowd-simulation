"""Planted room assignments and repeat-slot, capacity and travel ablations for WI-5."""

import argparse
import json
from pathlib import Path
from random import Random

from .binding import candidates, solve


def fixture(population, copies=1):
    if population % (2 * copies) or population < 2 or copies < 1:
        raise ValueError("Use equal positive demand for every planted source")
    kinds = dict(home="residence", hall="lecture_theatre", stand="cafe", lounge="office")
    regions, templates, truth, travel = {}, [], [], {}
    for block in range(copies):
        prefix = f"{block}/"
        for name, kind in kinds.items():
            region = prefix + name
            is_origin = name in {"home", "hall"}
            cap = [0] * 96
            for t in [40, 42] if is_origin else [41]:
                cap[t] = population // (2 * copies)
            regions[region] = dict(
                type=kind, building=region, floor=0, xyz=[block * 500, len(regions) * 10, 0], capacity=cap
            )
        for origin, wanted, planted in (("home", "cafe", "lounge"), ("hall", "office", "stand")):
            types = [kinds[origin], wanted, kinds[origin]]
            visits = [
                dict(slot=slot, type=t, start=600 + 15 * i, end=615 + 15 * i, gap=[0, 5] if i else None)
                for i, (slot, t) in enumerate(zip(("L0", "L1", "L0"), types))
            ]
            templates.append(visits)
            truth.append([prefix + origin, prefix + planted, prefix + origin])
    for a in regions:
        travel[a] = {}
        for b in regions:
            i, x = a.split("/")
            j, y = b.split("/")
            special = {
                frozenset(["home", "stand"]): 2.5,
                frozenset(["home", "lounge"]): 3.0,
                frozenset(["hall", "stand"]): 2.5,
            }
            travel[a][b] = 0 if a == b else special.get(frozenset([x, y]), 18.0) if i == j else 45.0
    scene = dict(
        version=1,
        time_unit="minute",
        geometry_unit="metre",
        regions=regions,
        travel_minutes=travel,
        timetable=[0, 600, 615, 630, 645, 1440],
        sources={
            k: "Planted WI-5 fixture"
            for k in ("regions", "geometry", "types", "capacity", "travel", "timetable")
        },
    )
    return scene, templates, truth


def benchmark(population=24, width=20, copies=1, seed=73):
    scene, templates, truth = fixture(population, copies)
    results = {}
    for method in (
        "full",
        "no_travel",
        "no_capacity",
        "semantic_only",
        "random_type_consistent",
        "greedy",
        "lp",
        "lagrangian",
    ):
        use_travel = method not in {"no_travel", "semantic_only", "random_type_consistent"}
        use_capacity = method not in {"no_capacity", "semantic_only", "random_type_consistent"}
        banks = [candidates(v, scene, width=width, travel_weight=float(use_travel)) for v in templates]
        if method == "random_type_consistent":
            rng = Random(seed)
            placements = []
            for i, bank in enumerate(banks):
                exact = [
                    b
                    for b in bank
                    if all(scene["regions"][s["region"]]["type"] == s["type"] for s in b["stays"])
                ]
                for _ in range(population // len(banks)):
                    placements.append(dict(count=1, template=i, stays=rng.choice(exact)["stays"]))
            from collections import Counter

            from .campus_scene import occupancy_bins

            load = Counter(
                (v["region"], t)
                for p in placements
                for v in p["stays"]
                for t in occupancy_bins(v["start"], v["end"])
            )
            result = dict(
                placements=placements,
                overflow_person_bins=sum(
                    max(0, n - scene["regions"][r]["capacity"][t]) for (r, t), n in load.items()
                ),
            )
        else:
            solver = method if method in {"greedy", "lp", "lagrangian"} else "milp"
            result = solve(
                scene,
                banks,
                [1] * len(banks),
                population,
                method=solver,
                fixed_mix=True,
                capacity_weight=100 * use_capacity,
                seed=seed,
            )
        rows = result.pop("placements")
        # Blocks are replicas in the scaling runs, so either copy of a room is exchangeable.
        matched = sum(
            p["count"]
            * sum(
                s["region"].split("/")[1] == goal.split("/")[1]
                for s, goal in zip(p["stays"], truth[p["template"]])
            )
            for p in rows
        )
        results[method] = dict(**result, planted_visit_recovery=matched / (population * 3))
    return dict(
        population=population, regions=len(scene["regions"]), width=width, seed=seed, results=results
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    results = [
        benchmark(pop, width, copies)
        for pop, copies in [(24, 1), (96, 2), (384, 4)]
        for width in (10, 20, 50)
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, allow_nan=False), encoding="utf8")
