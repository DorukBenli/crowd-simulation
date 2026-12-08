"""Generate observer-ready WI-5/6 schedules from one frozen WI-3 training fold."""

import argparse
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from random import Random
from statistics import median

from .binding import candidates, chain_motifs, day_template, dwell_costs, solve, warp
from .campus_scene import outdoor_scene, validate
from .freeze_motifs import file_hash, read_json
from .identity import digest
from .motif_library import validate_export
from .pilot_metrics import motif_shape_jsd
from .scene_routes import SceneGraph
from .schedule_baselines import bound_rows, fit_source, generate
from .timetable_baseline import fit_timetable, sample_timetable


def substitution(days, mode):
    if mode == "hierarchy":
        return {}
    if mode not in {"dwell", "transition"}:
        raise ValueError("Unknown substitution cost")
    durations, transitions, uncensored = defaultdict(list), defaultdict(Counter), []
    for visits in days:
        for i, v in enumerate(visits):
            if not v.get("left_censored", False):
                value = v["end"] - v["start"]
                observed = not v.get("right_censored", False)
                durations[v["type"]].append((value, observed))
                if observed:
                    uncensored.append(value)
            if i and v["gap"] is not None:
                transitions[visits[i - 1]["type"]][v["type"]] += 1
    if mode == "dwell":
        return dwell_costs(durations, 30, median(uncensored)) if uncensored else {}
    keys = sorted({t for counts in transitions.values() for t in counts})
    return {
        (a, b): motif_shape_jsd(x, y, support=keys)
        for a, x in transitions.items()
        for b, y in transitions.items()
    }


def generate_fold(
    bundle,
    scene,
    *,
    method,
    population,
    seed,
    weekday,
    source_slots=None,
    fixed_mix=False,
    width=20,
    travel_weight=1.0,
    capacity_weight=10.0,
    solver="milp",
    semantic="hierarchy",
):
    validate(scene)
    manifest = read_json(bundle / "manifest.json")
    checksum = file_hash(bundle / "manifest.json")
    files = (
        ["aggregate/motifs.json"]
        if method == "G1"
        else [
            "internal/place-types.json",
            *(f"internal/days-{w}.jsonl" for w in manifest["config"]["fit_weeks"]),
        ]
    )
    if method == "G2-groups":
        files += [f"internal/events-{w}.jsonl" for w in manifest["config"]["fit_weeks"]]
    if any(file_hash(bundle / name) != manifest["files"][name] for name in files):
        raise ValueError("Training fold file differs from its manifest")
    settings = dict(
        method=method,
        population=population,
        seed=seed,
        weekday=weekday,
        source_slots=source_slots,
        fixed_mix=fixed_mix,
        width=width,
        travel_weight=travel_weight,
        capacity_weight=capacity_weight,
        solver=solver,
        semantic=semantic,
    )
    if type(population) is not int or population < 1:
        raise ValueError("Expected a positive population")
    if semantic != "hierarchy" and method != "G2":
        raise ValueError("Source semantic comparisons use known-start stays from G2 training days")
    if not 0 <= weekday <= 6:
        raise ValueError("Expected a weekday from Monday=0 to Sunday=6")
    rng = Random(seed)
    days = []
    if method == "G2-groups":
        from .group_binding import generate_groups

        if solver != "milp" or source_slots is not None or fixed_mix:
            raise ValueError("Roster binding uses a fixed cohort, native clock and MILP")
        rows, stats = generate_groups(
            bundle, scene, population, weekday, seed, width, travel_weight, capacity_weight
        )
        return dict(
            method=method,
            seed=seed,
            weekday=weekday,
            fold_sha256=checksum,
            config=settings,
            config_sha256=digest(settings),
            scene_sha256=digest(scene),
            schedule_sha256=digest(rows),
            stats=stats,
            stays=rows,
        )
    if method == "G1":
        library = read_json(bundle / "aggregate" / "motifs.json")
        validate_export(library)
        for _ in range(population):
            visits = chain_motifs(library, weekday, rng)
            if visits:
                days.append(visits)
    else:
        types = {k: r["place_type"] for k, r in read_json(bundle / "internal" / "place-types.json").items()}
        for week in manifest["config"]["fit_weeks"]:
            with (bundle / "internal" / f"days-{week}.jsonl").open(encoding="utf8") as source:
                for line in source:
                    day = json.loads(line)
                    if date.fromisoformat(day["date"]).weekday() == weekday:
                        days.append(day_template(day, types))
    if not days:
        raise ValueError("No supported source days for this weekday")
    if method in {"B1", "B2-first", "B2-second"}:
        rows = generate(fit_source(days), scene, population, method=method, seed=seed)
        stats = {}
    elif method == "B4":
        model = fit_timetable(days)
        rows = sample_timetable(model, scene, population, seed)
        stats = {k: model[k] for k in ("weights", "source_days", "hourly_training_rmse")}
    elif method in {"G1", "G2"}:
        unique, frequency = {}, Counter()
        for visits in days:
            if source_slots is not None:
                visits = warp(visits, source_slots, scene["timetable"])
            key = digest(visits)
            unique[key] = visits
            frequency[key] += 1
        learned = substitution(days, semantic)
        banks = [
            candidates(visits, scene, width=width, travel_weight=travel_weight, behavioural=learned)
            for visits in unique.values()
        ]
        stats = solve(
            scene,
            banks,
            list(frequency.values()),
            population,
            seed=seed,
            method=solver,
            fixed_mix=fixed_mix,
            capacity_weight=capacity_weight,
        )
        stats["unique_templates"] = len(unique)
        stats["infeasible_templates"] = sum(not bank for bank in banks)
        stats["source_substitution_costs"] = [
            {"source": a, "target": b, "cost": cost} for (a, b), cost in sorted(learned.items())
        ]
        rows = bound_rows(stats.pop("placements"), f"{method}-{seed}")
    else:
        raise ValueError("Unknown schedule generator")
    return dict(
        method=method,
        seed=seed,
        weekday=weekday,
        fold_sha256=checksum,
        config=settings,
        config_sha256=digest(settings),
        scene_sha256=digest(scene),
        schedule_sha256=digest(rows),
        stats=stats,
        stays=rows,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bundle", type=Path, help="Immutable fold folder containing manifest.json")
    ap.add_argument("output", type=Path)
    ap.add_argument("--scene", type=Path, help="Scene-v1 descriptor (default: corrected outdoor pilot)")
    ap.add_argument(
        "--method", choices=["G1", "G2", "G2-groups", "B1", "B2-first", "B2-second", "B4"], default="G2"
    )
    ap.add_argument("--solver", choices=["milp", "lp", "greedy", "lagrangian"], default="milp")
    ap.add_argument("--population", type=int, default=24)
    ap.add_argument("--weekday", type=int, default=0)
    ap.add_argument("--seed", type=int, default=73)
    ap.add_argument("--width", type=int, default=20)
    ap.add_argument("--fixed-mix", action="store_true")
    ap.add_argument("--source-slots", type=int, nargs="+")
    ap.add_argument("--semantic", choices=["hierarchy", "dwell", "transition"], default="hierarchy")
    ap.add_argument("--travel-weight", type=float, default=1.0)
    ap.add_argument("--capacity-weight", type=float, default=10.0)
    args = vars(ap.parse_args())
    destination = args.pop("output")
    scene_path = args.pop("scene")
    scene = read_json(scene_path) if scene_path else outdoor_scene(SceneGraph())[0]
    result = generate_fold(scene=scene, **args)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, allow_nan=False), encoding="utf8")
    print(json.dumps({k: v for k, v in result.items() if k != "stays"}, indent=2))


if __name__ == "__main__":
    main()
