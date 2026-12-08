"""B4 occupant-by-space timetable calibrated to source hourly person-minutes by type."""

from random import Random

import numpy as np
from scipy.optimize import minimize

from .binding import semantic_cost, warp
from .schedule_baselines import bound_rows

TIMETABLE = [0, 540, 720, 780, 1020, 1440]
ROLE_TYPES = {
    "student": ("classroom", "cafe", "lecture_theatre", "library"),
    "faculty": ("office", "cafe", "classroom", "office"),
    "staff": ("office", "cafe", "office", "office"),
    "visitor": ("library", "cafe", "office", "library"),
}


def _agenda(types, arrival_shift, lunch_shift, meeting):
    lunch = 720 + lunch_shift
    intervals = [
        (540 + arrival_shift, lunch),
        (lunch, lunch + 45),
        (lunch + 45, 925),
        (925, 1020 + arrival_shift),
    ]
    kinds = list(types)
    if meeting:
        kinds[-1] = "office"
    return [dict(type=k, start=a, end=b) for k, (a, b) in zip(kinds, intervals)]


def _hourly(visits, kinds):
    lookup = {k: i for i, k in enumerate(kinds)}
    grid = np.zeros((len(kinds), 24))
    for v in visits:
        for h in range(int(v["start"] // 60), min(24, int(np.ceil(v["end"] / 60)))):
            grid[lookup[v["type"]], h] += (
                max(0.0, min(v["end"], (h + 1) * 60) - max(v["start"], h * 60)) / 60
            )
    return grid.flatten()


def fit_timetable(days):
    """Fit a convex mixture of role, arrival, lunch and departure variants on training days only."""
    if not days or not all(days):
        raise ValueError("Expected nonempty training days")
    kinds = sorted({v["type"] for d in days for v in d} | {s for row in ROLE_TYPES.values() for s in row})
    target = np.mean([_hourly(day, kinds) for day in days], axis=0)
    variants = []
    for role, types in ROLE_TYPES.items():
        for shift in (-45, 0, 45):
            for lunch in (-15, 15):
                for meeting in (False, True):
                    visits = _agenda(types, shift, lunch, meeting)
                    variants.append(dict(role=role, meeting=meeting, visits=visits))
    design = np.stack([_hourly(v["visits"], kinds) for v in variants], axis=1)
    n = len(variants)

    def loss(w):
        residual = design @ w - target
        return residual @ residual, 2 * design.T @ residual

    fit = minimize(
        loss,
        np.ones(n) / n,
        jac=True,
        method="SLSQP",
        bounds=[(0, 1)] * n,
        constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1, "jac": lambda w: np.ones(n)}],
        options={"maxiter": 300, "ftol": 1e-9},
    )
    if not fit.success:
        raise RuntimeError(f"Timetable calibration failed: {fit.message}")
    return dict(
        variants=variants,
        weights=np.maximum(fit.x, 0).tolist(),
        source_days=len(days),
        hourly_training_rmse=float(np.sqrt(fit.fun / len(target))),
    )


def sample_timetable(model, scene, population, seed):
    rng = Random(seed)
    placements = []
    for sample in rng.choices(model["variants"], weights=model["weights"], k=population):
        visits = sample["visits"]
        # The six-boundary outdoor fixture supplies opening, noon, afternoon and closing.
        # More densely slotted campuses retain their intermediate class boundaries.
        if len(scene["timetable"]) != len(TIMETABLE):
            raise ValueError("B4 needs six day/teaching/lunch boundaries")
        planned = warp(visits, TIMETABLE, scene["timetable"])
        stays = []
        for v in planned:
            costs = {r: semantic_cost(v["type"], s["type"]) for r, s in scene["regions"].items()}
            best = min(costs.values())
            if not np.isfinite(best):
                raise ValueError("No compatible space for timetable role")
            region = rng.choice(sorted(r for r, c in costs.items() if c == best))
            start = v["start"]
            if stays:
                start = max(start, stays[-1]["end"] + scene["travel_minutes"][stays[-1]["region"]][region])
            if start < v["end"]:
                stays.append(dict(region=region, start=start, end=v["end"]))
        placements.append(dict(count=1, stays=stays))
    return bound_rows(placements, f"B4-{seed}")
