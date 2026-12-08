import json
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from crowd_simulation.retarget.binding import (
    candidates,
    day_template,
    dwell_costs,
    solve,
    warp,
)
from crowd_simulation.retarget.binding_benchmark import benchmark, fixture
from crowd_simulation.retarget.campus_scene import outdoor_scene, validate
from crowd_simulation.retarget.evaluation import (
    cluster_interval,
    group_metrics,
    occupancy_metrics,
    sequence_metrics,
    week_noise,
)
from crowd_simulation.retarget.identity import digest
from crowd_simulation.retarget.noon_simulation import (
    dwell_end,
    execute,
    imported_schedules,
    schedules,
    synthetic_library,
)
from crowd_simulation.retarget.observe.common import schedule_stays
from crowd_simulation.retarget.scenario_events import (
    from_instruction,
    preset,
    service_interval,
    validate_events,
)
from crowd_simulation.retarget.scene_flow import load_flow, predict
from crowd_simulation.retarget.scene_routes import SceneGraph
from crowd_simulation.retarget.schedule_baselines import (
    bound_rows,
    fit_source,
    generate,
)


class BindingTests(unittest.TestCase):
    def test_planted_cost_ablation_and_all_solvers(self):
        runs = benchmark()["results"]
        self.assertEqual(runs["full"]["planted_visit_recovery"], 1)
        self.assertEqual(runs["full"]["overflow_person_bins"], 0)
        for name in ("no_capacity", "no_travel", "semantic_only", "random_type_consistent"):
            self.assertLess(runs[name]["planted_visit_recovery"], 1)
        for name in ("lp", "lagrangian", "greedy"):
            self.assertGreaterEqual(runs[name]["objective"], runs["full"]["objective"] - 1e-7)
            if runs[name]["lower_bound"] is not None:
                self.assertLessEqual(runs[name]["lower_bound"], runs["full"]["objective"] + 1e-7)

    def test_day_breaks_warp_and_mix_switch(self):
        day = {"spans": [[("a", 120, 123), ("b", 123, 126)], [("a", 130, 134)]]}
        v = day_template(day, {"a": "classroom", "b": "cafe"})
        self.assertEqual([s["slot"] for s in v], ["L0", "L1", "L0"])
        self.assertIsNone(v[-1]["gap"])
        w = warp(v, [0, 600, 1440], [0, 720, 1440])
        self.assertEqual(w[0]["start"], 720)
        self.assertEqual(v[0]["start"], 600)
        scene, templates, _ = fixture(24)
        options = candidates(templates[0], scene)
        for b in options:
            first, mid, last = [s["region"] for s in b["stays"]]
            self.assertEqual(first, last)
            self.assertNotEqual(first, mid)
        costly = [dict(b, cost=b["cost"] + 100) for b in options]
        for method in ("milp", "lp", "lagrangian", "greedy"):
            for fixed, expected in ((True, 4), (False, 0)):
                s = solve(
                    scene, [options, costly], [1, 1], 8, fixed_mix=fixed, capacity_weight=0, method=method
                )
                self.assertEqual(sum(r["count"] for r in s["placements"] if r["template"] == 1), expected)
                self.assertEqual(len(list(schedule_stays(bound_rows(s["placements"], "run")))), 24)
        self.assertEqual(dwell_costs({"a": [(10, True)], "b": [(15, True)]}, 20, 10)["a", "b"], 0.5)
        scene["travel_minutes"]["0/home"]["0/stand"] = float("inf")
        with self.assertRaises(ValueError):
            validate(scene)

    def test_backoff_and_training_only_type_durations(self):
        scene, days, _ = fixture(24)
        model = fit_source(days)
        # No usable high-order context. Both backoff paths must terminate.
        model["transitions"] = {}
        for method in ("B1", "B2-first", "B2-second"):
            rows = generate(model, scene, 6, method=method, seed=11)
            self.assertEqual(rows, generate(model, scene, 6, method=method, seed=11))
            stays = list(schedule_stays(rows))
            self.assertEqual(len(stays), 18)
            for a, b in zip(stays, stays[1:]):
                if a.agent_id == b.agent_id:
                    self.assertLessEqual(a.end_s, b.start_s + 1e-8)


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = SceneGraph()
        cls.scene, cls.banks = outdoor_scene(cls.graph)
        cls.flow = load_flow(cls.graph)
        cls.library = synthetic_library()

    def test_queue_clock_and_censoring(self):
        e = dict(type="service_slowdown", start_s=10, duration_s=10, value=2)
        self.assertEqual(service_interval(5, 0, 14, [e]), (5, 24))
        closure = dict(e, type="entrance_closure", value=1)
        self.assertEqual(service_interval(12, 14, 3, [closure]), (20, 23))
        self.assertEqual(service_interval(5, 0, 10, [closure]), (5, 25))
        self.assertEqual(service_interval(20, 0, 0, [closure]), (20, 20))
        self.assertEqual(
            [dwell_end(m, 115, 100, 130, 20) for m in ("scheduled", "slack", "arrival")], [130, 120, 135]
        )
        for bad in (
            [dict(preset()[0], duration_s=0)],
            [preset()[0], preset()[0]],
            [dict(preset()[0], value=True)],
        ):
            with self.assertRaises(ValueError):
                validate_events(bad, self.scene["regions"])

    def test_paired_clocks_same_seeds_groups_and_geometry(self):
        events = validate_events(preset(), self.scene["regions"])
        plans = schedules(self.scene, self.library, events, 12, 73)
        for planner in ("graph", "flow"):
            args = (self.graph, self.banks, self.flow, plans, events, planner, "scheduled")
            run = execute(*args)
            self.assertEqual(run["trajectory_sha256"], execute(*args)["trajectory_sha256"])
            self.assertGreater(run["metrics"]["peak_queue"], 0)
            for p in plans:
                visits = run["visits"][p["agent"]]
                self.assertEqual([v["actual_region"] for v in visits], [v["region"] for v in p["visits"]])
                tr = run["tracks"][p["agent"]]
                for a, b in zip(tr, tr[1:]):
                    self.assertLessEqual(a["t_s"], b["t_s"])
                    distance = np.linalg.norm(np.asarray(a["xyz"]) - b["xyz"])
                    speed = a["speed_mps"] if a["activity"] == "walking" else 0
                    self.assertAlmostEqual(distance, (b["t_s"] - a["t_s"]) * speed, places=6)
                    self.assertTrue(
                        len(self.graph.containing_faces(np.mean([a["xyz"], b["xyz"]], axis=0)[:2]))
                    )
            for group in run["groups"]:
                self.assertLessEqual(group["retained_within_window_s"], group["shared_dwell_s"])
        no_release = schedules(self.scene, self.library, [], 12, 73)
        self.assertEqual(no_release[0]["visits"][0]["end_s"] - plans[0]["visits"][0]["end_s"], 300)

    def test_one_model_draw_for_gathered_members_including_event_replans(self):
        events = preset()[:2] + [
            dict(
                type="entrance_closure",
                region="10 University Centre",
                start_s=43230,
                duration_s=40,
                value=1,
            )
        ]
        plans = schedules(self.scene, self.library, events, 2, 73)
        args = (self.graph, self.banks, self.flow, plans, events, "flow", "scheduled")
        with patch("crowd_simulation.retarget.noon_simulation.predict", wraps=predict) as spy:
            run = execute(*args)
            self.assertEqual(spy.call_count, 4)  # Out, closure, reopening, return.
            spy.reset_mock()
            independent = execute(*args, share_routes=False)
            self.assertEqual(spy.call_count, 8)
        roster = sorted(p["agent"] for p in plans)
        self.assertEqual(
            [r["reason"] for r in run["route_decisions"]], ["departure", "replan", "replan", "departure"]
        )
        self.assertTrue(all(r["roster"] == roster for r in run["route_decisions"]))
        self.assertEqual(
            run["metrics"]["member_route_decisions"], independent["metrics"]["route_decisions"]
        )
        legs = [[r for r in run["tracks"][a] if r["activity"] == "walking"] for a in roster]
        self.assertEqual(legs[0], legs[1])
        self.assertEqual({r["speed_mps"] for r in legs[0]}, {min(p["speed_mps"] for p in plans)})
        self.assertLess(run["visits"][roster[0]][1]["arrival_s"], run["visits"][roster[1]][1]["arrival_s"])
        reordered = execute(self.graph, self.banks, self.flow, plans[::-1], events, "flow", "scheduled")
        self.assertEqual(run["route_decisions"], reordered["route_decisions"])
        self.assertEqual(run["trajectory_sha256"], reordered["trajectory_sha256"])

    def test_bound_groups_require_a_shared_leg_and_actual_simultaneous_readiness(self):
        origin, goal, other = list(self.scene["regions"])[:3]
        # A-B and B-C meet; D is unrelated, E departs later, F has a different
        # destination, G starts elsewhere. A dropped snapshot cannot attach D.
        trips = {
            "A": (origin, goal, 100),
            "B": (origin, goal, 100),
            "C": (origin, goal, 100),
            "D": (origin, goal, 100),
            "E": (origin, goal, 101),
            "F": (origin, other, 100),
            "G": (other, goal, 100),
        }
        rows = [
            dict(agent_id=a, region_id=r, planned_start_s=t, stay_s=d)
            for a, (o, g, end) in trips.items()
            for r, t, d in [(o, 0, end), (g, 1000, 100)]
        ]

        def meeting(name, members, step, region, drop=None):
            return dict(
                id=name,
                roster=list(members),
                visit_indices={a: step for a in members},
                region=region,
                drop_reason=drop,
            )

        events = [
            meeting("ab", "AB", 0, origin),
            meeting("bc", "BC", 0, origin),
            meeting("ae", "AE", 0, origin),
            meeting("af", "AF", 0, origin),
            meeting("ag", "AG", 1, goal),
            meeting("ad", "AD", 0, origin, "missing_member"),
        ]
        bound = dict(
            stays=rows,
            scene_sha256=digest(self.scene),
            schedule_sha256=digest(rows),
            stats=dict(group_events=events),
        )
        plans = imported_schedules(bound, self.scene, [], 73)
        args = (self.graph, self.banks, self.flow, plans, [], "flow", "scheduled")
        with patch("crowd_simulation.retarget.noon_simulation.predict", wraps=predict) as spy:
            result = execute(*args)
            self.assertEqual(spy.call_count, 5)
        self.assertEqual(
            sorted(r["roster"] for r in result["route_decisions"]),
            [list("ABC"), ["D"], ["E"], ["F"], ["G"]],
        )

    def test_individual_queue_admissions_can_split_a_pair_on_its_return(self):
        plans = schedules(self.scene, self.library, preset(), 2, 73)
        run = execute(self.graph, self.banks, self.flow, plans, preset(), "flow", "arrival")
        self.assertEqual([len(r["roster"]) for r in run["route_decisions"]], [2, 1, 1])

    def test_imported_single_and_repeated_region_and_corrupt_schedule(self):
        region = next(iter(self.scene["regions"]))
        rows = bound_rows(
            [
                {
                    "count": 1,
                    "stays": [
                        {"region": region, "start": 10, "end": 20},
                        {"region": region, "start": 20, "end": 30},
                    ],
                }
            ],
            "G2",
        )
        data = dict(stays=rows, scene_sha256=digest(self.scene), schedule_sha256=digest(rows))
        plans = imported_schedules(data, self.scene, [], 12)
        result = execute(self.graph, self.banks, self.flow, plans, [], "flow", "arrival")
        self.assertEqual(result["metrics"]["peak_queue"], 0)
        self.assertIsNone(result["metrics"]["retained_group_dwell_fraction"])
        self.assertEqual(result["visits"][plans[0]["agent"]][-1]["departure_s"], 1800)
        rows.pop()
        with self.assertRaises(ValueError):
            imported_schedules(data, self.scene, [], 12)

    def test_mid_walk_event_reuses_executed_prefix_and_only_replans_affected_agents(self):
        releases = preset()[:2]
        plans = schedules(self.scene, self.library, releases, 8, 73)
        changed = releases + [
            dict(
                type="entrance_closure",
                region="10 University Centre",
                start_s=43230,
                duration_s=40,
                value=1,
            )
        ]
        for planner in ("graph", "flow"):
            before = execute(self.graph, self.banks, self.flow, plans, releases, planner, "scheduled")
            after = execute(self.graph, self.banks, self.flow, plans, changed, planner, "scheduled")
            for p in plans:
                agent = p["agent"]
                a, b = (run["tracks"][agent] for run in (before, after))
                self.assertEqual([r for r in a if r["t_s"] < 43230], [r for r in b if r["t_s"] < 43230])
                if p["visits"][1]["region"] == "07 Library":
                    self.assertEqual(a, b)
                else:
                    self.assertEqual(
                        [r["t_s"] for r in after["replans"] if r["agent"] == agent], [43230, 43270]
                    )

    def test_quantile_rendezvous_waits_for_last_member(self):
        plans = schedules(self.scene, self.library, preset(), 4, 73)
        run = execute(
            self.graph,
            self.banks,
            self.flow,
            plans,
            preset(),
            "graph",
            "quantile",
            travel_budget=lambda m, n: 600,
        )
        for g in run["groups"]:
            lunches = [run["visits"][p][1] for p in g["roster"]]
            expected = max(g["window_s"][0], max(r["arrival_s"] for r in lunches))
            self.assertEqual({r["activity_start_s"] for r in lunches}, {expected})
            self.assertTrue(all(run["visits"][p][0]["departure_s"] == 43200 for p in g["roster"]))

    def test_director_schema_and_persistent_replay(self):
        from social_behaviors.llm import SemanticClient

        class Responses:
            calls = 0

            def create(self, **payload):
                self.calls += 1
                self.schema = payload["text"]["format"]
                return SimpleNamespace(
                    status="completed", usage=None, output_text=json.dumps({"events": preset()})
                )

        api = SimpleNamespace(responses=Responses())
        with TemporaryDirectory() as tmp:
            client = SemanticClient(tmp, client=api)
            result = from_instruction("Noon release and service slowdown", self.scene["regions"], client)
            self.assertEqual(result, validate_events(preset(), self.scene["regions"]))
            self.assertEqual(
                result, from_instruction("Noon release and service slowdown", self.scene["regions"], client)
            )
            self.assertEqual(api.responses.calls, 1)
            self.assertTrue(api.responses.schema["strict"])


class SecondaryMetricTests(unittest.TestCase):
    def test_support_peak_ties_and_volumes(self):
        self.assertEqual(
            occupancy_metrics([0, 5, 10], [1, 1, 1], [2, 2, 2]),
            dict(occupancy_w1_min=0, nrmse=1, peak_error_min=0),
        )
        self.assertEqual(occupancy_metrics([0, 15, 30], [1, 0, 0], [0, 0, 1])["peak_error_min"], 30)
        self.assertIsNone(occupancy_metrics([0], [0], [1])["nrmse"])
        seq = sequence_metrics([["a", "a"]], [["b", "a"]], place_support=["a", "b"])
        self.assertEqual(seq["distinct_places_w1"], 1)
        self.assertIsNone(seq["kendall_tau_b"])
        self.assertEqual(group_metrics([(2, 5)], [(4, 15)]), dict(size_w1_people=2, lifetime_w1_min=10))
        with self.assertRaises(ValueError):
            sequence_metrics([["c"]], [], place_support=["a", "b"])

    def test_block_bootstrap_and_week_pairs(self):
        histories = {"a": [1, 1], "b": [3, 3]}
        result = cluster_interval(histories, lambda xs: np.mean([sum(x) for x in xs]), seed=2)
        self.assertEqual(result["point"], 4)
        self.assertEqual(result["interval95"], [2, 6])
        self.assertEqual(week_noise({1: 10, 2: 12, 3: 15}, lambda a, b: abs(a - b))["median"], 3)
