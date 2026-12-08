"""Bind individual day candidates jointly when WI-3 supplies an anchored roster and time window."""

import json
from collections import Counter
from datetime import date
from math import ceil
from random import Random

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from .binding import candidates, day_template
from .freeze_motifs import read_json
from .schedule_baselines import bound_rows


def assign(banks, meetings, scene, *, drop_cost=1000.0, capacity_weight=10.0):
    """One binary candidate per person and one common room per retained meeting.

    A meeting supplies a visit index per roster member at a common source instant. The
    same candidate variable participates in every event for that person.
    """
    if any(not bank for bank in banks.values()) or not banks:
        raise ValueError("Every selected member needs a feasible day")
    costs, low, high, entries = [], [], [], []

    def constraint(coefficients, lower, upper):
        entries.extend((len(low), j, value) for j, value in coefficients)
        low.append(lower)
        high.append(upper)

    choices, cells = {}, {}
    for person, bank in banks.items():
        choices[person] = []
        for b in bank:
            j = len(costs)
            choices[person].append(j)
            costs.append(b["cost"])
            for cell in b["cells"]:
                cells.setdefault(cell, []).append(j)
        constraint([(j, 1) for j in choices[person]], 1, 1)
    event_vars = []
    for event in meetings:
        if event.get("unavailable"):
            event_vars.append({})
            continue
        indices = event["visits"]
        if len(indices) < 2 or not indices.keys() <= banks.keys():
            event_vars.append({})
            continue
        possible = {
            person: {b["stays"][i]["region"] for b in banks[person]} for person, i in indices.items()
        }
        by_room = {}
        for room in sorted(set.intersection(*possible.values())):
            j = len(costs)
            costs.append(0.0)
            by_room[room] = j
            for person, i in indices.items():
                supporting = [
                    (k, -1)
                    for k, b in zip(choices[person], banks[person])
                    if b["stays"][i]["region"] == room
                ]
                constraint([(j, 1), *supporting], -np.inf, 0)
        drop = len(costs)
        costs.append(drop_cost)
        constraint([(j, 1) for j in [*by_room.values(), drop]], 1, 1)
        event_vars.append(by_room)
    integer_count = len(costs)
    for (r, t), js in cells.items():
        overflow = len(costs)
        costs.append(capacity_weight)
        constraint([*((j, 1) for j in js), (overflow, -1)], -np.inf, scene["regions"][r]["capacity"][t])
    rows, cols, vals = zip(*entries)
    matrix = coo_matrix((vals, (rows, cols)), shape=(len(low), len(costs))).tocsc()
    fit = milp(
        costs,
        integrality=np.r_[np.ones(integer_count), np.zeros(len(costs) - integer_count)],
        bounds=Bounds(0, np.r_[np.ones(integer_count), np.full(len(costs) - integer_count, np.inf)]),
        constraints=LinearConstraint(matrix, low, high),
        options={"time_limit": 600},
    )
    if fit.x is None:
        raise RuntimeError(f"Group binding failed: {fit.message}")
    selections = {p: banks[p][int(np.argmax(fit.x[indices]))] for p, indices in choices.items()}
    outcomes = []
    for event, variables in zip(meetings, event_vars):
        room = next((r for r, j in variables.items() if fit.x[j] > 0.5), None)
        reason = event.get("unavailable")
        if not room and reason is None:
            reason = (
                "missing_member"
                if not event["visits"].keys() <= banks.keys()
                else "incompatible_assignment"
            )
        outcomes.append(
            dict(
                id=event["id"],
                roster=event["roster"],
                window=event["window"],
                visit_indices=event["visits"],
                meeting_minute=event.get("minute"),
                region=room,
                drop_reason=reason,
            )
        )
    return selections, outcomes


def generate_groups(bundle, scene, population, weekday, seed, width, travel_weight, capacity_weight):
    """Copy complete source-day cohorts, assigning fresh simulation IDs before the solve."""
    manifest = read_json(bundle / "manifest.json")
    types = {p: r["place_type"] for p, r in read_json(bundle / "internal" / "place-types.json").items()}
    dates = {}
    for week in manifest["config"]["fit_weeks"]:
        with (bundle / "internal" / f"days-{week}.jsonl").open(encoding="utf8") as source:
            for line in source:
                day = json.loads(line)
                if date.fromisoformat(day["date"]).weekday() == weekday:
                    dates.setdefault(day["date"], ({}, []))[0][day["identity"]] = day
        with (bundle / "internal" / f"events-{week}.jsonl").open(encoding="utf8") as source:
            for line in source:
                e = json.loads(line)
                if e["date"] in dates:
                    dates[e["date"]][1].append(e)
    if not dates or population < 1:
        raise ValueError("No source cohort or invalid population")
    rng = Random(seed)
    banks, events = {}, []
    while len(banks) < population:
        days, source_events = rng.choice(list(dates.values()))
        chosen = rng.sample(sorted(days), min(len(days), population - len(banks)))
        ids = {p: f"agent-{len(banks) + j:05}" for j, p in enumerate(chosen)}
        places = {}
        for p, name in ids.items():
            visits = day_template(days[p], types)
            places[p] = [
                (place, 5 * start, 5 * end) for span in days[p]["spans"] for place, start, end in span
            ]
            banks[name] = candidates(visits, scene, width=width, travel_weight=travel_weight)
        for e in source_events:
            roster = e["roster"]
            if not set(roster) & ids.keys():
                continue
            lo, hi = e["start_minute"], e["end_minute"]
            event = dict(
                id=f"event-{len(events):05}",
                roster=[ids[p] for p in roster if p in ids],
                window=[lo, hi],
                visits={},
            )
            if not set(roster) <= ids.keys():
                event["unavailable"] = "missing_member"
            else:
                for t in range(5 * ceil(lo / 5), hi, 5):
                    indices = {
                        ids[p]: i
                        for p in roster
                        for i, (place, a, b) in enumerate(places[p])
                        if place == e["anchor_place"] and a <= t < b
                    }
                    if len(indices) == len(roster):
                        event.update(visits=indices, minute=t)
                        break
                if not event["visits"]:
                    event["unavailable"] = "no_common_observed_anchor"
            events.append(event)
    assigned, outcomes = assign(banks, events, scene, capacity_weight=capacity_weight)
    placements = [dict(count=1, stays=assigned[p]["stays"]) for p in sorted(assigned)]
    rows = bound_rows(placements, f"G2-groups-{seed}")
    stats = dict(
        group_events=outcomes,
        drop_counts=dict(Counter(x["drop_reason"] for x in outcomes if x["drop_reason"])),
    )
    return rows, stats
