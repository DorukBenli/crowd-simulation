"""Bind WI-3 days and motif chains to typed regions with time-indexed capacities."""

from collections import Counter
from math import inf, isfinite, log
from random import Random
from time import perf_counter

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix
from scipy.special import ndtr

from .campus_scene import occupancy_bins, validate
from .motif_library import handoff_interval
from .pilot_metrics import restricted_dwell_w1


def day_template(day, types):
    """Retain all known stays, slot identities and breaks from a WI-3 internal day."""
    visits, ids = [], {}
    for span in day["spans"]:
        for i, (place, start, end) in enumerate(span):
            slot = ids.setdefault(place, f"L{len(ids)}")
            gap = handoff_interval(span[i - 1][2], start) if i else None
            visits.append(
                dict(
                    slot=slot,
                    type=types[place],
                    start=5 * start,
                    end=5 * end,
                    gap=gap,
                    left_censored=i == 0,
                    right_censored=i == len(span) - 1,
                )
            )
    return visits


def chain_motifs(library, weekday, rng, *, count=3):
    """Sample compatible boundaries by observed identity-day frequency. Share the boundary stay."""
    if count < 1:
        raise ValueError("Expected at least one motif")
    options = [(m, [s for s in m["samples"] if s["weekday"] == weekday]) for m in library["motifs"]]
    visits = []
    for _ in range(count):
        fits = [
            (m, samples)
            for m, samples in options
            if samples and (not visits or m["place_types"][0] == visits[-1]["type"])
        ]
        if not fits:
            break
        motif, samples = rng.choices(
            fits, weights=[m["identity_days"] * len(s) / len(m["samples"]) for m, s in fits]
        )[0]
        sample = rng.choice(samples)
        boundary = bool(visits)
        t = visits[-1]["end"] if boundary else sample["start_minute"]
        slots = {motif["slots"][0]: visits[-1]["slot"]} if boundary else {}
        for j in range(int(boundary), len(motif["slots"])):
            t_end = t + sample["durations_minutes"][j]
            if t_end > 1440:
                return visits
            slot = slots.setdefault(motif["slots"][j], f"L{len(visits)}")
            visits.append(
                dict(
                    slot=slot,
                    type=motif["place_types"][j],
                    start=t,
                    end=t_end,
                    gap=sample["gap_intervals_minutes"][j - 1] if j else None,
                )
            )
            t = t_end
    return visits


def warp(visits, source, target):
    if len(source) != len(target) or any(
        len(x) < 2 or x[0] != 0 or x[-1] != 1440 or any(not a < b for a, b in zip(x, x[1:]))
        for x in (source, target)
    ):
        raise ValueError("Timetables need matching, increasing local-day boundaries")
    return [
        dict(
            v,
            start=float(np.interp(v["start"], source, target)),
            end=float(np.interp(v["end"], source, target)),
        )
        for v in visits
    ]


def semantic_cost(a, b):
    teaching = {"classroom", "lecture_theatre"}
    if "residence" in (a, b) and {a, b} & teaching:
        return inf
    siblings = (teaching, {"corridor", "stairs", "gate", "outdoor", "courtyard", "parking"})
    return 0 if a == b else 1 if any({a, b} <= s for s in siblings) else 2


def dwell_costs(training, horizon, scale):
    """Fit the optional source behavioural cost on known-start stays by type."""
    if not isfinite(scale) or scale <= 0:
        raise ValueError("Expected positive source median dwell")
    result = {}
    for a in training:
        for b in training:
            distance = restricted_dwell_w1(training[a], training[b], horizon_min=horizon)
            if distance is not None:
                result[a, b] = distance / scale
    return result


def candidates(visits, scene, *, width=20, per_slot=10, travel_weight=1.0, behavioural=None):
    """Beam over injective slot assignments, scoring each transition when both ends bind."""
    if not visits or width < 1 or per_slot < 1 or not isfinite(travel_weight) or travel_weight < 0:
        raise ValueError("Invalid beam or empty template")
    slots = {}
    previous_end = 0
    for v in visits:
        if (
            slots.setdefault(v["slot"], v["type"]) != v["type"]
            or not previous_end <= v["start"] < v["end"] <= 1440
        ):
            raise ValueError("Invalid slot type or visit order")
        previous_end = v["end"]
    beam = [(0.0, {})]
    for slot, kind in slots.items():
        options = sorted(
            (semantic_cost(kind, r["type"]) + (behavioural or {}).get((kind, r["type"]), 0.0), k)
            for k, r in scene["regions"].items()
        )[:per_slot]
        expanded = []
        for score, assigned in beam:
            for cost, region in options:
                if not isfinite(cost) or region in assigned.values():
                    continue
                binding = dict(assigned, **{slot: region})
                total = score + cost * sum(v["slot"] == slot for v in visits)
                for a, b in zip(visits, visits[1:]):
                    pair = a["slot"], b["slot"]
                    if (
                        not travel_weight
                        or slot not in pair
                        or not all(s in binding for s in pair)
                        or b["gap"] is None
                    ):
                        continue
                    tau = scene["travel_minutes"][binding[pair[0]]][binding[pair[1]]]
                    lo, hi = b["gap"]
                    # Five-minute observation uncertainty, with a 2.5-minute Gaussian error scale.
                    probability = ndtr((hi - tau) / 2.5) - ndtr((lo - tau) / 2.5)
                    total -= travel_weight * log(max(1e-12, probability))
                expanded.append((total, binding))
        beam = sorted(expanded, key=lambda entry: (entry[0], tuple(entry[1].values())))[:width]
    result = []
    for cost, mapping in beam:
        stays = [dict(v, region=mapping[v["slot"]]) for v in visits]
        # An individual counts at most once for a given region in a capacity bin.
        cells = {(v["region"], t) for v in stays for t in occupancy_bins(v["start"], v["end"])}
        result.append(dict(cost=cost, stays=stays, cells=cells))
    return result


def solve(
    scene,
    banks,
    frequencies,
    population,
    *,
    capacity_weight=10.0,
    mix_weight=5.0,
    fixed_mix=False,
    method="milp",
    seed=0,
    time_limit=600.0,
):
    """Allocate integer demand across candidate days, with bounded HiGHS solve time."""
    validate(scene)
    if (
        type(population) is not int
        or population < 1
        or len(banks) != len(frequencies)
        or any(not isfinite(w) or w < 0 for w in [*frequencies, capacity_weight, mix_weight])
        or method not in {"milp", "greedy", "lp", "lagrangian"}
    ):
        raise ValueError("Invalid demand, costs or solver")
    start = perf_counter()
    weights = np.asarray([w if b else 0 for b, w in zip(banks, frequencies)], dtype=float)
    if weights.sum() == 0:
        raise ValueError("No supported feasible template")
    target = population * weights / weights.sum()
    quota = np.floor(target).astype(int)
    for i in np.argsort(quota - target, kind="stable")[: population - int(quota.sum())]:
        quota[i] += 1
    options = [(i, b) for i, bank in enumerate(banks) for b in bank if weights[i] > 0]
    costs = [b["cost"] for _, b in options]
    cells = sorted({cell for _, b in options for cell in b["cells"]})
    caps = {c: scene["regions"][c[0]]["capacity"][c[1]] for c in cells}
    n, m = len(options), len(cells)
    gap = lower = None
    counts = np.zeros(n, dtype=int)
    if method in {"lp", "milp"}:
        # Sparse constraints for total population, overflow, and absolute mixture deviations.
        cell_rows = {c: j + 1 for j, c in enumerate(cells)}
        entries = []
        for j, (i, b) in enumerate(options):
            entries.extend([(0, j, 1), (1 + m + i, j, 1)])
            entries.extend((cell_rows[c], j, 1) for c in b["cells"])
        for j in range(m):
            entries.append((1 + j, n + j, -1))
        k = len(banks)
        for i in range(k):
            if not fixed_mix:
                entries.extend([(1 + m + i, n + m + i, 1), (1 + m + i, n + m + k + i, -1)])
        rows, cols, values = zip(*entries)
        objective = np.r_[
            costs, np.full(m, capacity_weight), np.full(0 if fixed_mix else 2 * k, mix_weight)
        ]
        matrix = coo_matrix((values, (rows, cols)), shape=(1 + m + k, len(objective))).tocsc()
        goal = quota if fixed_mix else target
        constraint = LinearConstraint(
            matrix,
            np.r_[population, np.full(m, -np.inf), goal],
            np.r_[population, list(caps.values()), goal],
        )
        integers = np.zeros(len(objective))
        if method == "milp":
            integers[:n] = 1
        fit = milp(
            objective,
            integrality=integers,
            bounds=Bounds(0, np.inf),
            constraints=constraint,
            options={"time_limit": time_limit},
        )
        if fit.x is None:
            raise RuntimeError(f"HiGHS found no solution: {fit.message}")
        if method == "milp":
            counts = np.rint(fit.x[:n]).astype(int)
            gap, lower = fit.mip_gap, fit.mip_dual_bound
        else:
            counts = np.floor(fit.x[:n] + 1e-8).astype(int)
            lower = float(fit.fun) if fit.success else None
    elif method == "lagrangian":
        # Relax load <= capacity + overflow. The overflow penalty bounds each dual price.
        prices = Counter()
        best, lower = inf, -inf
        for iteration in range(1, 81):
            adjusted = [cost + sum(prices[c] for c in b["cells"]) for cost, (_, b) in zip(costs, options)]
            cheapest = {}
            for j, (i, _) in enumerate(options):
                if i not in cheapest or adjusted[j] < adjusted[cheapest[i]]:
                    cheapest[i] = j
            allocation = np.zeros(n, dtype=int)
            if fixed_mix:
                for i, j in cheapest.items():
                    allocation[j] = quota[i]
            else:
                # L1 mixture cost has increasing marginal increments, so heap allocation
                # solves the remaining separable integer demand problem exactly.
                from heapq import heapify, heappop, heappush

                def marginal(j, q):
                    t = target[options[j][0]]
                    return adjusted[j] + mix_weight * (abs(q + 1 - t) - abs(q - t))

                heap = [(marginal(j, 0), j) for j in cheapest.values()]
                heapify(heap)
                for _ in range(population):
                    _, j = heappop(heap)
                    allocation[j] += 1
                    heappush(heap, (marginal(j, allocation[j]), j))
            usage, mixture = Counter(), Counter()
            for q, (i, b) in zip(allocation, options):
                if q:
                    mixture[i] += int(q)
                    for c in b["cells"]:
                        usage[c] += int(q)
            mix_cost = (
                0 if fixed_mix else mix_weight * sum(abs(mixture[i] - t) for i, t in enumerate(target))
            )
            residual = {c: usage[c] - caps[c] for c in cells}
            base_cost = float(allocation @ costs) + mix_cost
            primal = base_cost + capacity_weight * sum(max(0, d) for d in residual.values())
            lower = max(lower, base_cost + sum(prices[c] * d for c, d in residual.items()))
            if primal < best:
                best, counts = primal, allocation.copy()
            if best - lower < 1e-8:
                break
            norm = sum(d * d for d in residual.values())
            step = (best - lower) / max(norm, 1) / iteration**0.5
            for c, d in residual.items():
                prices[c] = min(capacity_weight, max(0.0, prices[c] + step * d))
    loads, mix = Counter(), Counter()
    for amount, (i, b) in zip(counts, options):
        mix[i] += int(amount)
        for c in b["cells"]:
            loads[c] += int(amount)
    rng = Random(seed)
    order = list(range(n))
    rng.shuffle(order)
    for _ in range(population - int(counts.sum())):
        eligible = [j for j in order if not fixed_mix or mix[options[j][0]] < quota[options[j][0]]]

        def increment(j):
            i, b = options[j]
            overflow = sum(loads[c] >= caps[c] for c in b["cells"])
            deviation = abs(mix[i] + 1 - target[i]) - abs(mix[i] - target[i])
            return b["cost"] + capacity_weight * overflow + mix_weight * deviation

        j = min(eligible, key=increment)
        i, b = options[j]
        counts[j] += 1
        mix[i] += 1
        loads.update(b["cells"])
    if method in {"lp", "lagrangian"} and capacity_weight > 0:
        # Swap a single assignment within its template when it reduces both overflow
        # and the full objective. Recompute loads after each accepted move.
        while any(loads[c] > caps[c] for c in cells):
            move = None
            for j, (i, a) in enumerate(options):
                if not counts[j] or not any(loads[c] > caps[c] for c in a["cells"]):
                    continue
                for k, (other, b) in enumerate(options):
                    if other != i:
                        continue
                    lost, added = a["cells"] - b["cells"], b["cells"] - a["cells"]
                    change = sum(loads[c] >= caps[c] for c in added) - sum(loads[c] > caps[c] for c in lost)
                    delta = b["cost"] - a["cost"] + capacity_weight * change
                    if change < 0 and delta < 0 and (move is None or delta < move[0]):
                        move = delta, j, k, lost, added
            if move is None:
                break
            _, j, k, lost, added = move
            counts[j] -= 1
            counts[k] += 1
            loads.subtract(lost)
            loads.update(added)
    overflow = sum(max(0, loads[c] - caps[c]) for c in cells)
    placements = [
        dict(template=i, count=int(q), stays=b["stays"]) for q, (i, b) in zip(counts, options) if q
    ]
    return dict(
        placements=placements,
        overflow_person_bins=overflow,
        runtime_s=perf_counter() - start,
        objective=float(
            counts @ costs
            + capacity_weight * overflow
            + (0 if fixed_mix else mix_weight * sum(abs(mix[i] - t) for i, t in enumerate(target)))
        ),
        lower_bound=lower,
        mip_gap=gap,
        method=method,
        seed=seed,
    )
