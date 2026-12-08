"""Training-only B1 and backoff B2 generators with the common observer schedule format."""

from collections import Counter, defaultdict
from random import Random

from .campus_scene import validate
from .motif_library import dwell_curve


def bound_rows(placements, run_id):
    """Expand a WI-5 allocation into the existing WI-8 schedule_stays interface."""
    rows, i = [], 0
    for placement in placements:
        for _ in range(placement["count"]):
            for seq, visit in enumerate(placement["stays"]):
                rows.append(
                    dict(
                        run_id=run_id,
                        agent_id=f"agent-{i:05}",
                        seq=seq,
                        region_id=visit["region"],
                        planned_start_s=60 * visit["start"],
                        stay_s=60 * (visit["end"] - visit["start"]),
                    )
                )
            i += 1
    return rows


def fit_source(days):
    """A day is a day_template. Do not learn a transition across a censored break."""
    starts, lengths, first, marginal = [], [], Counter(), Counter()
    dwell, transitions = defaultdict(Counter), defaultdict(Counter)
    for visits in days:
        if not visits:
            continue
        starts.append(visits[0]["start"])
        lengths.append(len(visits))
        first[visits[0]["type"]] += 1
        history = []
        for visit in visits:
            if visit["gap"] is None:
                history = []
            kind = visit["type"]
            for order in (1, 2):
                if len(history) >= order:
                    transitions[tuple(history[-order:])][kind] += 1
            marginal[kind] += 1
            if not visit.get("left_censored", False):
                dwell[kind][visit["end"] - visit["start"], visit.get("right_censored", False)] += 1
            history.append(kind)
    if not starts:
        raise ValueError("Need source training days")
    return dict(
        starts=starts,
        lengths=lengths,
        first=first,
        marginal=marginal,
        dwell={kind: dwell_curve(counts) for kind, counts in dwell.items()},
        transitions=transitions,
    )


def generate(model, scene, population, *, method, seed):
    """Draw whole agents using only training distributions and feasible target region types."""
    if method not in {"B1", "B2-first", "B2-second"} or type(population) is not int or population < 1:
        raise ValueError("Unknown baseline or invalid population")
    validate(scene)
    by_type = defaultdict(list)
    for name, r in sorted(scene["regions"].items()):
        by_type[r["type"]].append(name)
    supported = set(by_type) & model["dwell"].keys()
    if not supported:
        raise ValueError("Target has no observed source place type")
    rng, placements = Random(seed), []
    for _ in range(population):
        t = rng.choice(model["starts"])
        visits, history = [], []
        for _ in range(rng.choice(model["lengths"])):
            distributions = []
            if not history and method != "B1":
                distributions.append(model["first"])
            if method == "B2-second" and len(history) >= 2:
                distributions.append(model["transitions"].get(tuple(history[-2:]), {}))
            if method != "B1" and history:
                distributions.append(model["transitions"].get(tuple(history[-1:]), {}))
            distributions.append(model["marginal"])
            for counts in distributions:
                kinds = sorted(k for k in counts if k in supported)
                if kinds:
                    break
            kind = rng.choices(kinds, weights=[counts[k] for k in kinds])[0]
            region = rng.choice(by_type[kind])
            if visits:
                t += scene["travel_minutes"][visits[-1]["region"]][region]
            if t >= 1440:
                break
            # Restricted KM inverse-CDF. Put unresolved survival at the last observed
            # follow-up and exclude types with no known start at source fitting.
            curve = model["dwell"][kind]
            u = rng.random()
            duration = next((r["minutes"] for r in curve if u < 1 - r["survival"]), curve[-1]["minutes"])
            end = min(1440.0, t + duration)
            visits.append(dict(region=region, type=kind, start=t, end=end))
            history.append(kind)
            t = end
        placements.append(dict(count=1, stays=visits))
    return bound_rows(placements, f"{method}-{seed}")
