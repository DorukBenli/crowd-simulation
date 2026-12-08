"""Run the paired, motif-driven noon release on the corrected outdoor walkmesh."""

import argparse
import json
import math
from collections import Counter, defaultdict
from heapq import heappop, heappush
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

import numpy as np
import torch
from scipy.cluster.hierarchy import DisjointSet

from .campus_scene import length, outdoor_scene
from .freeze_motifs import PIPELINE, file_hash, freeze, read_json
from .identity import digest
from .motif_fixture import synthetic_extraction
from .motif_library import validate_export
from .scenario_events import from_instruction, preset, service_interval, validate_events
from .scene_flow import CHECKPOINT, load_flow, nearest, predict
from .scene_routes import OPTIONS, SceneGraph, event_features, pack_bank


def synthetic_library():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        cfg = read_json(PIPELINE / "config.json")
        data, identities = synthetic_extraction(root, cfg)
        name = "E3-full"
        out = root / "folds"
        meta = freeze(data, identities, cfg, out, only=name)[name]
        return read_json(out / name / meta["manifest_sha256"] / "aggregate" / "motifs.json")


def schedules(scene, library, events, population, seed, weekday=0):
    """Retarget joint classroom-café-return samples to a noon release and lunch pairs."""
    validate_export(library)
    if type(population) is not int or population < 1 or not 0 <= weekday <= 6:
        raise ValueError("Invalid population or weekday")
    motif = next(
        (
            m
            for m in library["motifs"]
            if m["slots"] == ["L0", "L1", "L0"] and m["place_types"] == ["classroom", "cafe", "classroom"]
        ),
        None,
    )
    samples = [s for s in motif["samples"] if s["weekday"] == weekday] if motif else []
    if not samples:
        raise ValueError("No classroom-café-return timing sample for this weekday")
    classes = [k for k, v in scene["regions"].items() if v["type"] == "classroom"]
    cafes = [k for k, v in scene["regions"].items() if v["type"] == "cafe"]
    rng = Random(seed)
    result = []
    for i in range(0, population, 2):
        group = i // 2
        origin, goal = classes[group % len(classes)], cafes[(group // len(classes)) % len(cafes)]
        release = 43500  # Ordinary 12:05 departure, advanced by an active class release.
        for e in events:
            if (
                e["type"] == "class_release"
                and e["region"] == origin
                and e["start_s"] <= release <= e["start_s"] + e["duration_s"]
            ):
                release = e["start_s"]
                break
        sample = rng.choice(samples)
        first, lunch, last = [60 * d for d in sample["durations_minutes"]]
        travel = 60 * scene["travel_minutes"][origin][goal]
        meet = release + travel
        roster = [f"agent-{j:04}" for j in range(i, min(i + 2, population))]
        visits = [
            dict(region=origin, start_s=release - first, end_s=release),
            dict(region=goal, start_s=meet, end_s=meet + lunch),
            dict(region=origin, start_s=meet + lunch + travel, end_s=meet + lunch + travel + last),
        ]
        for agent in roster:
            result.append(
                dict(
                    agent=agent,
                    group=group,
                    roster=roster,
                    event_window_s=[meet, meet + lunch],
                    sample=sample,
                    visits=visits,
                    speed_mps=rng.uniform(1.15, 1.55),
                    route_seeds=[rng.randrange(2**31) for _ in range(2)],
                )
            )
    return result


def dwell_end(controller, arrival, planned_start, planned_end, sampled_dwell):
    """Fixed schedule, delay-absorbing slack, and arrival-anchored full dwell."""
    if controller == "scheduled":
        return max(arrival, planned_end)
    if controller == "slack":
        return arrival + max(0.0, sampled_dwell - max(0.0, arrival - planned_start))
    if controller == "arrival":
        return arrival + sampled_dwell
    raise ValueError("Unknown dwell controller")


def walking_parties(plans, ready):
    """Partition simultaneous departures by shared roster, origin and destination."""
    parties = DisjointSet(range(len(ready)))
    first_member = {}
    for j, (_, _, i, leg) in enumerate(ready):
        p = plans[i]
        origin, goal = p["visits"][leg : leg + 2]
        labels = set(origin.get("walking_groups", ())) | set(goal.get("walking_groups", ()))
        if len(p["roster"]) > 1:
            labels.add(tuple(sorted(p["roster"])))
        for label in labels:
            key = (origin["region"], goal["region"], label)
            parties.merge(j, first_member.setdefault(key, j))
    result = defaultdict(list)
    for j, (_, _, i, leg) in enumerate(ready):
        result[parties[j]].append((i, leg))
    return list(result.values())


def execute(
    graph, banks, model_steps, plans, events, planner, controller, *, travel_budget=None, share_routes=True
):
    if planner not in {"graph", "flow", "ddim"} or controller not in {
        "scheduled",
        "slack",
        "arrival",
        "quantile",
    }:
        raise ValueError("Unknown planner or controller")
    if controller == "quantile" and (
        travel_budget is None or any(p.get("event_window_s") is None for p in plans)
    ):
        raise ValueError("Quantile rendezvous needs calibrated leg budgets and scheduled meeting windows")
    events = validate_events(events, graph.anchors)
    tracks, records, pending, available = {}, {}, [], defaultdict(float)
    departures, route_decisions = [], []
    per_region = defaultdict(list)
    for e in events:
        if e["type"] != "class_release":
            per_region[e["region"]].append(e)

    def emit(agent, t, xyz, state, heading, **motion):
        tracks[agent].append(
            dict(t_s=float(t), xyz=list(map(float, xyz)), activity=state, heading_rad=heading, **motion)
        )

    def choose(bank, goal, when, seed):
        a, b = bank[0][0], bank[0][-1]
        # Both planners get the same active destination event. The graph baseline minimizes
        # distance plus one metre of penalty per metre of active entrance exposure.
        active = next(
            (e for e in per_region[goal] if e["start_s"] <= when < e["start_s"] + e["duration_s"]), None
        )
        strength = (
            (1.0 if active["type"] == "entrance_closure" else 1.0 - 1.0 / active["value"])
            if active
            else 0.0
        )
        radius = 16.0
        if planner == "flow":
            result = predict(
                graph, *model_steps, a, b, center=b, radius=radius, strength=strength, seed=seed, bank=bank
            )
            index = result["route_index"]
        elif planner == "ddim":
            from .train_scene_flow import ddim_draw

            model, scale = model_steps
            shapes = torch.from_numpy(pack_bank(bank)).float()[None]
            raw = ddim_draw(model, shapes, scale, 1, seed)
            index = int(nearest(raw, shapes, torch.arange(OPTIONS)[None] < len(bank)).indices.item())
        else:
            features = event_features(bank, b, radius, strength)
            costs = np.array([length(path) for path in bank]) + features[:, 1] * 2 * radius * strength
            index = int(np.argmin(costs))
        return index

    replans = []

    def ready_to_leave(i, leg, when):
        p = plans[i]
        prev, stop = p["visits"][leg : leg + 2]
        origin, goal = prev["region"], stop["region"]
        if origin == goal:
            emit(p["agent"], when, graph.xyz(graph.anchors[goal][None])[0], "at_entrance", 0.0)
            heappush(pending, (when, p["agent"], i, leg + 1, 0, 1))
        else:
            heappush(departures, (when, p["agent"], i, leg))

    def walk(members, when):
        leader, lead_leg = members[0]  # Departures at this instant are sorted by agent ID.
        prev, stop = plans[leader]["visits"][lead_leg : lead_leg + 2]
        origin, goal = prev["region"], stop["region"]
        roster = [plans[i]["agent"] for i, _ in members]
        speed = min(plans[i]["speed_mps"] for i, _ in members)
        bank = banks[origin, goal]
        boundaries = sorted(
            {
                t
                for e in per_region[goal]
                for t in (e["start_s"], e["start_s"] + e["duration_s"])
                if t > when
            }
        )
        seed = plans[leader]["route_seeds"][lead_leg]
        t = when
        for boundary in [*boundaries, math.inf]:
            index = choose(bank, goal, t, seed)
            route_decisions.append(
                dict(
                    origin=origin,
                    goal=goal,
                    t_s=t,
                    roster=roster,
                    reason="departure" if t == when else "replan",
                    route_index=index,
                    seed=seed,
                    speed_mps=speed,
                )
            )
            xyz = graph.xyz(bank[index])
            for start, end in zip(xyz, xyz[1:]):
                dx, dy, _ = end - start
                heading = math.atan2(dy, dx)
                dt = float(np.linalg.norm(end - start)) / speed
                if t < boundary:
                    for agent in roster:
                        emit(agent, t, start, "walking", heading, speed_mps=speed)
                if t + dt > boundary:
                    current = start + (end - start) * ((boundary - t) / dt)
                    bank = graph.world_bank(current[:2], graph.anchors[goal])
                    replans.extend(
                        dict(
                            agent=plans[i]["agent"],
                            leg=leg,
                            goal=goal,
                            t_s=boundary,
                            xyz=current.tolist(),
                            previous_heading_rad=heading,
                            speed_mps=speed,
                            roster=roster,
                        )
                        for i, leg in members
                    )
                    t = boundary
                    break
                t += dt
            else:
                for i, leg in members:
                    agent = plans[i]["agent"]
                    emit(agent, t, xyz[-1], "at_entrance", heading)
                    heappush(pending, (t, agent, i, leg + 1, index, len(bank)))
                return

    for i, p in enumerate(plans):
        agent = p["agent"]
        first = p["visits"][0]
        tracks[agent] = []
        pos = graph.xyz(graph.anchors[first["region"]][None])[0]
        emit(agent, first["start_s"], pos, first.get("activity", "in_class"), 0.0)
        departure = first["end_s"]
        budget = None
        if controller == "quantile":
            dest = p["visits"][1]["region"]
            budget = travel_budget(length(banks[first["region"], dest][0]), len(plans))
            desired = p["event_window_s"][0] - budget
            # A simultaneous class release is a hard lower bound on departure.
            hard = max(
                (
                    e["start_s"]
                    for e in events
                    if e["type"] == "class_release"
                    and e["region"] == first["region"]
                    and e["start_s"] == first["end_s"]
                ),
                default=first["start_s"],
            )
            departure = max(hard, desired)
        records[agent] = [
            dict(
                index=0,
                planned=first,
                actual_region=first["region"],
                arrival_s=first["start_s"],
                departure_s=departure,
                travel_budget_s=budget,
            )
        ]
        if len(p["visits"]) > 1:
            ready_to_leave(i, 0, departure)
        else:
            emit(agent, first["end_s"], pos, "finished", 0.0)
    queue_changes = defaultdict(Counter)
    rendezvous = defaultdict(list)

    def start_stay(i, step, start, end):
        p = plans[i]
        agent, stop = p["agent"], p["visits"][step]
        last = tracks[agent][-1]
        emit(
            agent,
            start,
            last["xyz"],
            stop.get("activity", "lunch" if step == 1 else "in_class"),
            last["heading_rad"],
        )
        r = records[agent][-1]
        r.update(activity_start_s=start, anchor_wait_s=start - r["arrival_s"], departure_s=end)
        if step + 1 < len(p["visits"]):
            ready_to_leave(i, step, end)
        else:
            emit(agent, end, last["xyz"], "finished", last["heading_rad"])

    while pending or departures:
        # Process all entrances at this time first. An admission or completed
        # rendezvous can make another roster member ready at the same instant.
        if departures and (not pending or departures[0][0] < pending[0][0]):
            when = departures[0][0]
            ready = []
            while departures and departures[0][0] == when:
                ready.append(heappop(departures))
            parties = (
                walking_parties(plans, ready) if share_routes else [[(i, leg)] for _, _, i, leg in ready]
            )
            for members in parties:
                walk(members, when)
            continue
        at, agent, i, step, index, count = heappop(pending)
        p = plans[i]
        stop = p["visits"][step]
        region = stop["region"]
        base_work = 8.0 if region == "10 University Centre" else 0.0
        begin, admission = service_interval(at, available[region], base_work, per_region[region])
        available[region] = admission
        q = queue_changes[region]
        if begin > at:
            q[at] += 1
            q[begin] -= 1
        tail = tracks[agent][-1]
        xyz, heading = tail["xyz"], tail["heading_rad"]
        tail["activity"] = "queuing" if at < begin else "service"
        if begin > at:
            emit(agent, begin, xyz, "service", heading)
        records[agent].append(
            dict(
                index=step,
                planned=stop,
                actual_region=region,
                entrance_s=at,
                service_start_s=begin,
                arrival_s=admission,
                wait_s=begin - at,
                service_s=admission - begin,
                route_index=index,
                alternatives=count,
            )
        )
        if controller == "quantile" and step == 1:
            emit(agent, admission, xyz, "waiting_for_group", heading)
            members = rendezvous[p["group"]]
            members.append((i, admission))
            if len(members) == len(p["roster"]):
                start = max(stop["start_s"], max(t for _, t in members))
                for member, _ in members:
                    start_stay(member, step, start, max(start, plans[member]["visits"][step]["end_s"]))
                del rendezvous[p["group"]]
        else:
            policy = "arrival" if controller == "quantile" else controller
            end = dwell_end(
                policy, admission, stop["start_s"], stop["end_s"], stop["end_s"] - stop["start_s"]
            )
            start_stay(i, step, admission, end)
    if rendezvous:
        raise ValueError("Incomplete group roster at end of simulation")
    queues = {}
    for region, changes in queue_changes.items():
        waiting = 0
        queues[region] = []
        for t, delta in sorted(changes.items()):
            waiting += delta
            queues[region].append([t, waiting])
    outcomes = []
    for p in plans:
        if p.get("event_window_s") is None or len(p["roster"]) < 2 or p["agent"] != p["roster"][0]:
            continue
        group = [records[a][1] for a in p["roster"]]
        left, right = p["event_window_s"]
        start, end = max(row["activity_start_s"] for row in group), min(row["departure_s"] for row in group)
        overlap = max(0.0, min(end, right) - max(start, left))
        outcomes.append(
            dict(
                group=p["group"],
                roster=p["roster"],
                region=group[0]["actual_region"],
                window_s=[left, right],
                realised_roster=p["roster"] if overlap > 0 else [],
                shared_dwell_s=max(0.0, end - start),
                retained_within_window_s=overlap,
            )
        )
    lunch = [records[p["agent"]][1] for p in plans if p.get("event_window_s") is not None]
    admissions = [r for rows in records.values() for r in rows[1:]]
    metrics = dict(
        agents=len(plans),
        route_decisions=len(route_decisions),
        shared_route_decisions=sum(len(d["roster"]) > 1 for d in route_decisions),
        member_route_decisions=sum(len(d["roster"]) for d in route_decisions),
        peak_queue=max((n for series in queues.values() for _, n in series), default=0),
        mean_wait_s=float(np.mean([r["wait_s"] for r in admissions])) if admissions else None,
        mean_lunch_wait_s=float(np.mean([r["wait_s"] for r in lunch])) if lunch else None,
        mean_lunch_lateness_s=float(
            np.mean([max(0.0, r["arrival_s"] - r["planned"]["start_s"]) for r in lunch])
        )
        if lunch
        else None,
        retained_group_dwell_fraction=(
            sum(g["retained_within_window_s"] for g in outcomes)
            / sum(b - a for a, b in (g["window_s"] for g in outcomes))
        )
        if outcomes
        else None,
    )
    metrics["route_order_violations"] = sum(
        [r["actual_region"] for r in records[p["agent"]]] != [v["region"] for v in p["visits"]]
        for p in plans
    )
    metrics["missed_group_windows"] = sum(g["retained_within_window_s"] == 0 for g in outcomes)
    metrics["mean_lost_dwell_s"] = (
        float(
            np.mean(
                [
                    max(
                        0.0,
                        r["planned"]["end_s"]
                        - r["planned"]["start_s"]
                        - (r["departure_s"] - r["activity_start_s"]),
                    )
                    for r in admissions
                ]
            )
        )
        if admissions
        else None
    )
    return dict(
        planner=planner,
        controller=controller,
        visits=records,
        tracks=tracks,
        groups=outcomes,
        queue_length=queues,
        replans=replans,
        route_decisions=route_decisions,
        metrics=metrics,
        trajectory_sha256=digest(tracks),
    )


def imported_schedules(bound, scene, events, seed):
    from .observe.common import schedule_stays

    if bound["scene_sha256"] != digest(scene) or bound["schedule_sha256"] != digest(bound["stays"]):
        raise ValueError("Bound schedule or target scene hash differs")
    grouped = defaultdict(list)
    for row, stay in zip(bound["stays"], schedule_stays(bound["stays"]), strict=True):
        if stay.region_id not in scene["regions"] or not 0 <= stay.start_s < stay.end_s <= 86400:
            raise ValueError("Bound visit outside scene or simulation day")
        grouped[stay.agent_id].append(
            dict(
                region=stay.region_id,
                start_s=stay.start_s,
                end_s=stay.end_s,
                activity=scene["regions"][stay.region_id]["type"],
            )
        )
        if row.get("group_id") is not None:
            grouped[stay.agent_id][-1]["walking_groups"] = [f"stay:{row['group_id']}"]
    if not grouped:
        raise ValueError("Bound schedule is empty")
    for event in bound.get("stats", {}).get("group_events", []):
        if event.get("drop_reason"):
            continue
        indices = event["visit_indices"]
        if set(indices) != set(event["roster"]):
            raise ValueError("Bound meeting roster differs from its visit indices")
        for agent, index in indices.items():
            if agent not in grouped or not 0 <= index < len(grouped[agent]):
                raise ValueError("Missing visit for bound meeting")
            visit = grouped[agent][index]
            if visit["region"] != event["region"]:
                raise ValueError("Bound meeting region differs from its assigned visit")
            visit.setdefault("walking_groups", []).append(f"event:{event['id']}")
    result, rng = [], Random(seed)
    for i, (agent, visits) in enumerate(sorted(grouped.items())):
        if any(a["end_s"] > b["start_s"] for a, b in zip(visits, visits[1:])):
            raise ValueError("Overlapping or unordered visits")
        for visit in visits:
            for e in events:
                if (
                    e["type"] == "class_release"
                    and visit["region"] == e["region"]
                    and visit["start_s"] < e["start_s"] <= visit["end_s"] <= e["start_s"] + e["duration_s"]
                ):
                    visit["end_s"] = e["start_s"]
        result.append(
            dict(
                agent=agent,
                group=i,
                roster=[agent],
                visits=visits,
                speed_mps=rng.uniform(1.15, 1.55),
                route_seeds=[rng.randrange(2**31) for _ in visits[1:]],
            )
        )
    return result


def paired(
    library=None,
    events=None,
    *,
    population=24,
    seed=73,
    weekday=0,
    controller="scheduled",
    bound=None,
    share_routes=True,
):
    graph = SceneGraph()
    scene, banks = outdoor_scene(graph)
    events = validate_events(preset() if events is None else events, scene["regions"])
    if (library is None) == (bound is None):
        raise ValueError("Supply one motif library or one bound schedule")
    plans = (
        schedules(scene, library, events, population, seed, weekday)
        if bound is None
        else imported_schedules(bound, scene, events, seed)
    )
    model = load_flow(graph)
    conditions = {
        name: execute(graph, banks, model, plans, events, name, controller, share_routes=share_routes)
        for name in ("graph", "flow")
    }
    if bound is not None and "group_events" in bound.get("stats", {}):
        for run in conditions.values():
            audits = []
            for e in bound["stats"]["group_events"]:
                if e["drop_reason"]:
                    continue
                left, right = [t * 60 for t in e["window"]]
                visits = [run["visits"][p][i] for p, i in e["visit_indices"].items()]
                start = max([left] + [v.get("activity_start_s", v["arrival_s"]) for v in visits])
                end = min([right] + [v["departure_s"] for v in visits])
                common = all(v["actual_region"] == e["region"] for v in visits)
                audits.append(
                    dict(
                        id=e["id"],
                        planned_roster=e["roster"],
                        region=e["region"],
                        window_s=[left, right],
                        shared_seconds=max(0.0, end - start) if common else 0.0,
                        realised_roster=e["roster"] if common and end > start else [],
                    )
                )
            run["bound_group_events"] = audits
            run["metrics"]["missed_bound_group_windows"] = sum(not a["realised_roster"] for a in audits)
    return dict(
        version=1,
        units={"space": "metres", "time": "local seconds after midnight", "heading": "radians from +X"},
        scene=scene,
        execution=dict(
            share_routes=share_routes,
            mesh_sha256=graph.signature,
            flow_checkpoint_sha256=file_hash(CHECKPOINT),
            torch_version=str(torch.__version__),
            numpy_version=np.__version__,
            code_sha256={
                name: file_hash(Path(__file__).with_name(name))
                for name in (
                    "noon_simulation.py",
                    "scenario_events.py",
                    "campus_scene.py",
                    "scene_flow.py",
                    "scene_routes.py",
                    "campus_trajectories.py",
                    "motif_library.py",
                )
            },
        ),
        seed=seed,
        weekday=weekday if bound is None else bound["weekday"],
        library_sha256=digest(library) if bound is None else None,
        bound_schedule_sha256=bound["schedule_sha256"] if bound is not None else None,
        events=events,
        schedules=plans,
        schedule_sha256=digest(plans),
        conditions=conditions,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    inputs = ap.add_mutually_exclusive_group()
    inputs.add_argument(
        "--library", type=Path, help="WI-3 aggregate motifs.json (default: regenerate synthetic WI-3)"
    )
    inputs.add_argument(
        "--bound", type=Path, help="Execute bind_days output on its matching corrected scene"
    )
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--events", type=Path, help="Replay a validated JSON list of scenario events")
    mode.add_argument("--instruction", help="Compile a scenario with the configured Luna API client")
    ap.add_argument("--seed", type=int, default=73)
    ap.add_argument("--population", type=int, default=24)
    ap.add_argument("--weekday", type=int, default=0)
    ap.add_argument("--controller", choices=["scheduled", "slack", "arrival"], default="scheduled")
    ap.add_argument(
        "--individual-routes", action="store_true", help="Compare against one route draw per walker"
    )
    args = ap.parse_args()
    torch.set_num_threads(1)
    events = read_json(args.events) if args.events else None
    if args.instruction:
        from social_behaviors.llm import SemanticClient

        scene, _ = outdoor_scene(SceneGraph())
        events = from_instruction(
            args.instruction, scene["regions"], SemanticClient(args.output.parent / "api-state")
        )
        if not events:
            ap.error("Instruction yielded no supported scenario events")
    library = None if args.bound else (read_json(args.library) if args.library else synthetic_library())
    result = paired(
        library,
        events,
        seed=args.seed,
        weekday=args.weekday,
        population=args.population,
        controller=args.controller,
        bound=read_json(args.bound) if args.bound else None,
        share_routes=not args.individual_routes,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, allow_nan=False), encoding="utf8")
    print(json.dumps({k: c["metrics"] for k, c in result["conditions"].items()}, indent=2))


if __name__ == "__main__":
    main()
