"""Unit tests for M2 two-phase coupled allocation, resource accounting, and verification (T-009)."""
from __future__ import annotations

import unittest

from experiments.e1.allocation import bind_weekly_offers
from experiments.e1.benchmark import build_planted_coupled_fixture
from experiments.e1.contracts import CAPACITY_BINS, PLACE_TYPES


class TestTwoPhaseAllocation(unittest.TestCase):
    def test_exact_24_agent_planted_optimum_and_zero_colocation_error(self) -> None:
        scene, offers, truth = build_planted_coupled_fixture(24, copies=1)
        res = bind_weekly_offers(offers, scene, 17, stage="test", fold_id="p24", width=50, mip_rel_gap=0.0)
        ver = res["verification"]
        self.assertEqual(ver["unexplained_roster_loss"], 0)
        self.assertEqual(ver["unserved_group_events"], 0)
        self.assertEqual(ver["incorrect_colocation"], 0)
        self.assertEqual(ver["overlap_violations"], 0)
        self.assertEqual(ver["overflow_person_bins"], 0)
        self.assertEqual(ver["envelope_travel_violations"], 0)
        self.assertEqual(res["daily_solver_reports"][0]["phase_a_status"], "optimal")
        self.assertEqual(res["daily_solver_reports"][0]["phase_b_status"], "optimal")
        # Exact planted visit recovery == 100%
        for aid, exp in truth.items():
            actual = [s["zone"].split("_")[1] for s in res["weekly_agent_stays"][aid]]
            self.assertEqual(actual, exp)

    def test_cross_phase_single_occupancy_count_and_joins_leaves_and_midnight_split(self) -> None:
        # Scene with capacity=1 at Z_CAFE! One agent is in a group at Z_CAFE [600, 610) (qbin 40)
        # AND has a suffix fragment at Z_CAFE [610, 615) (SAME qbin 40!).
        # Because the agent is the SAME person in Phase A and Phase B, load in (Z_CAFE, 40) MUST be 1 (0 overflow)!
        zones = {
            "Z_CAFE": {"zone_id": "Z_CAFE", "building": "B1", "type": "cafe", "ap_ids": ["A1", "A2"], "place_ids": ["P1", "P2"], "capacity": [2] * CAPACITY_BINS},
            "Z_LIB": {"zone_id": "Z_LIB", "building": "B1", "type": "library", "ap_ids": ["A3"], "place_ids": ["P3"], "capacity": [2] * CAPACITY_BINS},
        }
        travel = {
            "Z_CAFE": {"Z_CAFE": 0.0, "Z_LIB": 2.0},
            "Z_LIB": {"Z_CAFE": 2.0, "Z_LIB": 0.0},
        }
        scene = {
            "schema_version": 1,
            "time_unit": "minute",
            "types": list(PLACE_TYPES),
            "timetable": [0, 540, 720, 780, 1020, 1440],
            "zone_order": ["Z_CAFE", "Z_LIB"],
            "zones": zones,
            "travel_minutes": travel,
            "excluded_aps": [],
        }
        # Group event with partial role presence (r2 joins in seg 1) + midnight split event
        group_events = [
            {
                "group_event_id": "ge-000",
                "start_day": 0,
                "end_day": 0,
                "crosses_midnight": False,
                "start_week_min": 600,
                "end_week_min": 630,
                "duration_min": 30,
                "roles": ["r0", "r1", "r2"],
                "role_assignments": {"r0": "syn-0", "r1": "syn-1", "r2": "syn-2"},
                "segments": [
                    # Only r0, r1 in seg 0 (qbin 40) -> load 2 == cap 2
                    {"slot": "L0", "type": "cafe", "start_week_min": 600, "end_week_min": 610, "minutes": 10, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                    # r1, r2 in seg 1 at Z_LIB [610, 630) (r0 left at 610!)
                    {"slot": "L1", "type": "library", "start_week_min": 610, "end_week_min": 630, "minutes": 20, "gap_before_min": 0, "present": ["r1", "r2"], "size": 2, "label": "coordinated", "censored": False},
                ],
            },
            # Overnight event [1430, 1460) crossing midnight from day 0 into day 1
            {
                "group_event_id": "ge-overnight",
                "start_day": 0,
                "end_day": 1,
                "crosses_midnight": True,
                "start_week_min": 1430,
                "end_week_min": 1460,
                "duration_min": 30,
                "roles": ["r0", "r1"],
                "role_assignments": {"r0": "syn-0", "r1": "syn-1"},
                "segments": [
                    {"slot": "L0", "type": "cafe", "start_week_min": 1430, "end_week_min": 1460, "minutes": 30, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                ],
            },
        ]
        # syn-0 has a suffix fragment at cafe [610, 615) (same qbin 40 as its group seg 0!)
        agent_day_offers = {
            0: {
                "syn-0": {
                    "synthetic_id": "syn-0",
                    "day": 0,
                    "is_participant": True,
                    "anchors": [{"group_event_id": "ge-000", "segment_index": 0, "start_min": 600, "end_min": 610}],
                    "fragments": [
                        {
                            "visits": [
                                {"zone_slot": "Z0", "place_slot": "P0", "type": "cafe", "start_min": 610, "end_min": 615, "handoff_bounds": None}
                            ]
                        }
                    ],
                    "solo_visits": [],
                }
            }
        }
        res = bind_weekly_offers({"group_events": group_events, "agent_day_offers": agent_day_offers}, scene, 17)
        ver = res["verification"]
        # syn-0 touching Z_CAFE in qbin 40 in both Phase A and Phase B counts ONCE -> total load 2 == cap 2 -> 0 overflow!
        self.assertEqual(ver["overflow_person_bins"], 0)
        self.assertEqual(ver["incorrect_colocation"], 0)
        self.assertEqual(ver["bound_group_events"], 2)

    def test_infeasible_episode_and_consecutive_group_conflict_cuts(self) -> None:
        # Two buildings 25 minutes apart; syn-0 is in ge-1 [600, 615) and ge-2 [615, 630) (0 gap, slack=7.5).
        # ge-1 can be at B1_CAF or B2_CAF; ge-2 can ONLY be at B2_LIB!
        # Lazy conflict cut MUST force ge-1 to B2_CAF so syn-0 makes the 2-min transition to B2_LIB!
        # Plus ge-bad requests unsupported type 'office' -> explicit unserved record (no hidden drop)!
        zones = {
            "B1_CAF": {"zone_id": "B1_CAF", "building": "B1", "type": "cafe", "ap_ids": ["A1"], "place_ids": ["P1"], "capacity": [10] * 96},
            "B2_CAF": {"zone_id": "B2_CAF", "building": "B2", "type": "cafe", "ap_ids": ["A2"], "place_ids": ["P2"], "capacity": [10] * 96},
            "B2_LIB": {"zone_id": "B2_LIB", "building": "B2", "type": "library", "ap_ids": ["A3"], "place_ids": ["P3"], "capacity": [10] * 96},
        }
        travel = {
            "B1_CAF": {"B1_CAF": 0.0, "B2_CAF": 25.0, "B2_LIB": 25.0},
            "B2_CAF": {"B1_CAF": 25.0, "B2_CAF": 0.0, "B2_LIB": 2.0},
            "B2_LIB": {"B1_CAF": 25.0, "B2_CAF": 2.0, "B2_LIB": 0.0},
        }
        scene = {"schema_version": 1, "time_unit": "minute", "types": list(PLACE_TYPES), "timetable": [0, 540, 720, 780, 1020, 1440], "zone_order": ["B1_CAF", "B2_CAF", "B2_LIB"], "zones": zones, "travel_minutes": travel, "excluded_aps": []}
        group_events = [
            {
                "group_event_id": "ge-1",
                "start_day": 0, "end_day": 0, "crosses_midnight": False,
                "start_week_min": 600, "end_week_min": 615, "duration_min": 15,
                "roles": ["r0", "r1"], "role_assignments": {"r0": "syn-0", "r1": "syn-1"},
                "segments": [{"slot": "L0", "type": "cafe", "start_week_min": 600, "end_week_min": 615, "minutes": 15, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False}],
            },
            {
                "group_event_id": "ge-2",
                "start_day": 0, "end_day": 0, "crosses_midnight": False,
                "start_week_min": 615, "end_week_min": 630, "duration_min": 15,
                "roles": ["r0", "r1"], "role_assignments": {"r0": "syn-0", "r1": "syn-2"},
                "segments": [{"slot": "L0", "type": "library", "start_week_min": 615, "end_week_min": 630, "minutes": 15, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False}],
            },
            {
                "group_event_id": "ge-bad",
                "start_day": 0, "end_day": 0, "crosses_midnight": False,
                "start_week_min": 700, "end_week_min": 715, "duration_min": 15,
                "roles": ["r0", "r1"], "role_assignments": {"r0": "syn-3", "r1": "syn-4"},
                "segments": [{"slot": "L0", "type": "office", "start_week_min": 700, "end_week_min": 715, "minutes": 15, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False}],
            },
        ]
        res = bind_weekly_offers({"group_events": group_events, "agent_day_offers": {}}, scene, 17)
        ver = res["verification"]
        self.assertEqual(ver["requested_group_events"], 3)
        self.assertEqual(ver["bound_group_events"], 2)
        self.assertEqual(ver["unserved_group_events"], 1)
        self.assertEqual(ver["unexplained_roster_loss"], 0)
        self.assertEqual(ver["envelope_travel_violations"], 0)
        ge1 = next(e for e in res["bound_group_events"] if e["group_event_id"] == "ge-1")
        self.assertEqual(ge1["segments"][0]["zone"], "B2_CAF")


if __name__ == "__main__":
    unittest.main()
