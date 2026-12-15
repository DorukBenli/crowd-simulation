"""Unit tests for M1 weekly demand masks, group sampling, and participant packing (T-006)."""
from __future__ import annotations

import unittest

from experiments.e1.contracts import DAY_MINUTES, PLACE_TYPES
from experiments.e1.population import (
    _instantiate_event,
    pack_group_participants,
    sample_group_events,
    sample_weekly_demand,
)


def _toy_scene():
    zones = {
        "Z_CAFE": {"zone_id": "Z_CAFE", "building": "B1", "type": "cafe", "ap_ids": ["A1"], "place_ids": ["P1"], "capacity": [50] * 96},
        "Z_LIB": {"zone_id": "Z_LIB", "building": "B1", "type": "library", "ap_ids": ["A2"], "place_ids": ["P2"], "capacity": [50] * 96},
        "Z_CLASS": {"zone_id": "Z_CLASS", "building": "B2", "type": "classroom", "ap_ids": ["A3"], "place_ids": ["P3"], "capacity": [50] * 96},
    }
    travel = {}
    for a in zones:
        travel[a] = {}
        for b in zones:
            if a == b:
                travel[a][b] = 0.0
            elif zones[a]["building"] == zones[b]["building"]:
                travel[a][b] = 2.0
            else:
                travel[a][b] = 8.0
    return {"zones": zones, "travel_minutes": travel}


def _toy_bundle():
    return {
        "weekly_activity": {
            "mean_active_devices_per_week": 10,
            "activity_masks": [0b1111111] * 10,
            "devices_dropped_mask_only_sum_across_weeks": 0,
        },
        "participant_stats": {
            "weekday": {
                "rho_represented": 0.5,
                "represented_groups_per_participant_pmf": {"1": 0.7, "2": 0.3},
            },
            "weekend": {
                "rho_represented": 0.5,
                "represented_groups_per_participant_pmf": {"1": 1.0},
            },
        },
        "source_hours_per_day_by_ctx": {"cafe|09-12|weekday": 1.0},
        "group_model": {
            "lambda_by_ctx": {"cafe|09-12|weekday": 20.0},
            "unobserved_rate_per_day": {},
            "unobserved_type_probs": {},
            "week_edge_rate_per_day0_device": 0.0,
            "week_edge_type_probs": {},
            "outcome_probs_ctx": {"cafe|09-12|weekday": {"complete|k1": 1.0}},
            "outcome_probs_type_dcls": {},
            "outcome_probs_type": {},
            "continuation_probs": {"by_ctx": {}, "by_key_dcls": {}, "by_key": {}, "by_type_dcls": {}},
            "examples_by_outcome": {
                "complete|k1": [
                    {
                        "day": 0,
                        "day_class": "weekday",
                        "start_minute_of_day": 600,
                        "hour_band": "09-12",
                        "start_reason": "observed",
                        "end_reason": "observed",
                        "censored_end": False,
                        "truncated": False,
                        "n_segments": 1,
                        "roles": ["r0", "r1"],
                        "segments": [
                            {
                                "slot": "L0",
                                "type": "cafe",
                                "minutes": 30,
                                "gap_before_min": 0,
                                "rel_start_min": 0,
                                "rel_end_min": 30,
                                "present": ["r0", "r1"],
                                "size": 2,
                                "label": "coordinated",
                                "censored": False,
                            }
                        ],
                        "role_rel_intervals": {"r0": [[0, 30]], "r1": [[0, 30]]},
                        "came_from": {"r0": "cafe", "r1": "cafe"},
                        "went_to": {"r0": "library", "r1": "library"},
                    }
                ]
            },
            "examples_terminated_by_prefix": {},
            "examples_continued_by_prefix": {},
            "uncensored_durations_by_outcome_pos": {},
            "uncensored_durations_by_type_pos": {},
            "uncensored_durations_by_type": {},
        },
    }


class TestPopulationPacking(unittest.TestCase):
    def test_overnight_carryover_reentry_and_simultaneous_peak(self) -> None:
        scene = _toy_scene()
        bundle = _toy_bundle()
        demand = sample_weekly_demand(bundle, 17, stage="test", fold_id="f0")
        self.assertEqual(demand["n_weekly_devices"], 10)
        self.assertEqual(demand["daily_budgets"], [10] * 7)

        # Fixture with:
        # 1. Overnight event starting day 0 at 23:40 (1420..1480), carrying into day 1 [0..40)
        # 2. Role re-entry event on day 0: r0 active [600, 620) and [660, 680), free in [620, 660)
        # 3. Simultaneous peak of 5 x 2-role events at [600, 630) requiring all 10 agents, plus 1 impossible 6th event!
        events = [
            {
                "group_event_id": "ge-overnight",
                "start_day": 0,
                "end_day": 1,
                "crosses_midnight": True,
                "start_week_min": 1420,
                "end_week_min": 1480,
                "duration_min": 60,
                "roles": ["r0", "r1"],
                "segments": [
                    {"slot": "L0", "type": "cafe", "start_week_min": 1420, "end_week_min": 1480, "minutes": 60, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False}
                ],
                "role_intervals": {
                    "r0": [(1420, 1480, "cafe", "cafe")],
                    "r1": [(1420, 1480, "cafe", "cafe")],
                },
                "came_from": {},
                "went_to": {},
            },
            # Day 1 event right at 00:05..00:35 (1445..1475) cannot use the 2 overnight carry-over agents
            {
                "group_event_id": "ge-day1-early",
                "start_day": 1,
                "end_day": 1,
                "crosses_midnight": False,
                "start_week_min": DAY_MINUTES + 5,
                "end_week_min": DAY_MINUTES + 35,
                "duration_min": 30,
                "roles": ["r0", "r1"],
                "segments": [
                    {"slot": "L0", "type": "cafe", "start_week_min": DAY_MINUTES + 5, "end_week_min": DAY_MINUTES + 35, "minutes": 30, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False}
                ],
                "role_intervals": {
                    "r0": [(DAY_MINUTES + 5, DAY_MINUTES + 35, "cafe", "cafe")],
                    "r1": [(DAY_MINUTES + 5, DAY_MINUTES + 35, "cafe", "cafe")],
                },
                "came_from": {},
                "went_to": {},
            },
            # Re-entry role event on day 0
            {
                "group_event_id": "ge-reentry",
                "start_day": 0,
                "end_day": 0,
                "crosses_midnight": False,
                "start_week_min": 600,
                "end_week_min": 680,
                "duration_min": 80,
                "roles": ["r0", "r1"],
                "segments": [
                    {"slot": "L0", "type": "cafe", "start_week_min": 600, "end_week_min": 620, "minutes": 20, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                    {"slot": "L1", "type": "library", "start_week_min": 660, "end_week_min": 680, "minutes": 20, "gap_before_min": 40, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                ],
                "role_intervals": {
                    "r0": [(600, 620, "cafe", "cafe"), (660, 680, "library", "library")],
                    "r1": [(600, 680, "cafe", "library")],
                },
                "came_from": {},
                "went_to": {},
            },
        ]
        # Add 5 more simultaneous 2-role events at [600, 620) -> total 6 simultaneous 2-role events = 12 roles > 10 agents!
        for k in range(5):
            events.append(
                {
                    "group_event_id": f"ge-peak-{k}",
                    "start_day": 0,
                    "end_day": 0,
                    "crosses_midnight": False,
                    "start_week_min": 600,
                    "end_week_min": 620,
                    "duration_min": 20,
                    "roles": ["r0", "r1"],
                    "segments": [
                        {"slot": "L0", "type": "cafe", "start_week_min": 600, "end_week_min": 620, "minutes": 20, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False}
                    ],
                    "role_intervals": {
                        "r0": [(600, 620, "cafe", "cafe")],
                        "r1": [(600, 620, "cafe", "cafe")],
                    },
                    "came_from": {},
                    "went_to": {},
                }
            )

        sched, unserved, audit = pack_group_participants(
            bundle, demand, events, scene, 17, stage="test", fold_id="f0"
        )
        # Exactly 5 of the 6 simultaneous [600,620) events can fit in 10 agents, so 1 MUST be unserved (whole episode)!
        self.assertEqual(len(unserved), 1)
        self.assertEqual(audit["unserved_roles"], 2)
        self.assertEqual(audit["requested_events"], len(events))
        self.assertEqual(audit["scheduled_events"] + audit["unserved_events"], len(events))
        self.assertEqual(audit["overlap_violations"], 0)

        # Verify overnight event and day1-early event got disjoint agents!
        by_id = {e["group_event_id"]: e for e in sched}
        self.assertIn("ge-overnight", by_id)
        self.assertIn("ge-day1-early", by_id)
        ov_agents = set(by_id["ge-overnight"]["role_assignments"].values())
        d1_agents = set(by_id["ge-day1-early"]["role_assignments"].values())
        self.assertEqual(ov_agents & d1_agents, set())

        # Verify sampled events run cleanly
        drawn, draw_summary = sample_group_events(bundle, demand, 17, stage="test", fold_id="f0")
        self.assertEqual(draw_summary["sampled_total"], len(drawn))

    def test_instantiate_event_reserves_full_represented_segment_interval(self) -> None:
        # Even when raw role_rel_intervals is shorter than a segment where r is present (e.g., >=50% share),
        # _instantiate_event MUST reserve the full segment [start, end) so emitted stays can never overlap!
        ex = {
            "segments": [
                {
                    "slot": "L0",
                    "type": "cafe",
                    "minutes": 40,
                    "gap_before_min": 0,
                    "rel_start_min": 0,
                    "rel_end_min": 40,
                    "present": ["r0", "r1"],
                    "size": 2,
                    "label": "coordinated",
                    "censored": False,
                }
            ],
            "role_rel_intervals": {"r0": [[0, 40]], "r1": [[0, 20]]},
            "came_from": {},
            "went_to": {},
        }
        ev = _instantiate_event(0, 0, 540, "observed", "complete|k1", ex)
        self.assertEqual(ev["role_intervals"]["r1"], [(540, 580, "cafe", "cafe")])


if __name__ == "__main__":
    unittest.main()
