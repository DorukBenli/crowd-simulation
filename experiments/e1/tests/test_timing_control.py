"""Unit tests for M3 paired duration-dependence control (Ours-Shuffled) (T-012)."""
from __future__ import annotations

import unittest

from crowd_simulation.retarget import timing
from experiments.e1.contracts import PLACE_TYPES
from experiments.e1.formation import structural_key_of_segments
from experiments.e1.timing_control import build_ours_shuffled, immutable_binding_signature


def _scene():
    zones = {
        "Z_CLS": {"zone_id": "Z_CLS", "building": "B1", "type": "classroom", "ap_ids": ["A1"], "place_ids": ["P1"], "capacity": [200] * 96},
        "Z_CAF": {"zone_id": "Z_CAF", "building": "B1", "type": "cafe", "ap_ids": ["A2"], "place_ids": ["P2"], "capacity": [200] * 96},
    }
    travel = {"Z_CLS": {"Z_CLS": 0.0, "Z_CAF": 2.0}, "Z_CAF": {"Z_CLS": 2.0, "Z_CAF": 0.0}}
    return {"schema_version": 1, "time_unit": "minute", "types": list(PLACE_TYPES), "timetable": [0, 540, 720, 780, 1020, 1440], "zone_order": ["Z_CLS", "Z_CAF"], "zones": zones, "travel_minutes": travel}


class TestTimingControl(unittest.TestCase):
    def test_linked_vs_independent_and_immutable_binding_hash(self) -> None:
        scene = _scene()
        # Construct 60 bound 2-segment group events where segment 0 and segment 1 durations are PERFECTLY LINKED:
        # half are (20, 20), half are (60, 60)!
        events = []
        stays = {}
        for i in range(60):
            dur = 20 if i % 2 == 0 else 60
            a1, a2 = f"syn-{2*i:04d}", f"syn-{2*i+1:04d}"
            geid = f"ge-{i:04d}"
            start0 = 600
            segs = [
                {"slot": "L0", "type": "classroom", "zone": "Z_CLS", "place_id": "P1", "start_week_min": start0, "end_week_min": start0 + dur, "minutes": dur, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                {"slot": "L1", "type": "cafe", "zone": "Z_CAF", "place_id": "P2", "start_week_min": start0 + dur, "end_week_min": start0 + 2 * dur, "minutes": dur, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
            ]
            events.append({"group_event_id": geid, "start_day": 0, "end_day": 0, "roles": ["r0", "r1"], "role_assignments": {"r0": a1, "r1": a2}, "segments": segs})
            for a in (a1, a2):
                stays[a] = [
                    {"synthetic_id": a, "start_week_min": start0, "end_week_min": start0 + dur, "zone": "Z_CLS", "place_id": "P1", "type": "classroom", "source": "group_anchor", "group_event_id": geid, "segment_index": 0, "role": "r0" if a == a1 else "r1"},
                    {"synthetic_id": a, "start_week_min": start0 + dur, "end_week_min": start0 + 2 * dur, "zone": "Z_CAF", "place_id": "P2", "type": "cafe", "source": "group_anchor", "group_event_id": geid, "segment_index": 1, "role": "r0" if a == a1 else "r1"},
                ]

        k_str, _, _, _ = structural_key_of_segments([{"place_id": "Z_CLS", "place_type": "classroom", "present": ["r0", "r1"]}, {"place_id": "Z_CAF", "place_type": "cafe", "present": ["r0", "r1"]}])
        bundle = {
            "group_model": {
                "shuffle_marginals": {
                    "full": {
                        f"{k_str}|0|09-12|weekday": [20, 60] * 30,
                        f"{k_str}|1|09-12|weekday": [20, 60] * 30,
                    },
                    "key_dcls": {}, "type_pos_band_dcls": {}, "type_pos_dcls": {}, "type": {},
                }
            }
        }
        group_res = {"bound_group_events": events, "weekly_agent_stays": stays, "unserved_group_events": []}
        shuf_res = build_ours_shuffled(group_res, bundle, scene, 17, stage="test", fold_id="t1")
        audit = shuf_res["timing_control_audit"]
        self.assertTrue(audit["immutable_bindings_verified"])
        self.assertEqual(audit["eligible_multi_segment_events"], 60)
        self.assertEqual(audit["shuffled_events"], 60)
        self.assertEqual(audit["infeasible_events"], 0)
        self.assertEqual(shuf_res["verification"]["overlap_violations"], 0)

        # Linked law: intact vectors match reference exactly (0.0), while shuffled vectors break (20,20)/(60,60) coupling!
        intact_vecs = [(e["segments"][0]["minutes"], e["segments"][1]["minutes"]) for e in events]
        shuf_vecs = [(e["segments"][0]["minutes"], e["segments"][1]["minutes"]) for e in shuf_res["bound_group_events"]]
        dirs = timing.unit_directions(2, count=128, seed=271)
        d_intact = timing.sliced_w1(intact_vecs, intact_vecs, dirs)
        d_shuf = timing.sliced_w1(intact_vecs, shuf_vecs, dirs)
        self.assertAlmostEqual(d_intact, 0.0, places=9)
        self.assertGreater(d_shuf, 4.0)

        # Independent law: when reference has all four combinations (20,20),(20,60),(60,20),(60,60) equally,
        # shuffled distance to independent reference is small!
        indep_ref = [(20, 20), (20, 60), (60, 20), (60, 60)] * 15
        d_shuf_vs_indep = timing.sliced_w1(indep_ref, shuf_vecs, dirs)
        self.assertLess(d_shuf_vs_indep, d_shuf)

    def test_joiner_segment_shrink_never_collides_with_earlier_event(self) -> None:
        scene = _scene()
        # Agent syn-2 participates in ge-block [600, 660), then joins ge-long segment 1 originally at [670, 690).
        # Meanwhile syn-0 and syn-1 started ge-long at 580 with segment 0 duration 90 -> [580, 670).
        # If shuffled draws duration=20 for segment 0, segment 1 would slide back to [600, 620) onto ge-block!
        # build_ours_shuffled MUST detect the joiner collision and avoid overlap (overlap_violations == 0).
        events = [
            {
                "group_event_id": "ge-long",
                "start_day": 0,
                "end_day": 0,
                "roles": ["r0", "r1", "r2"],
                "role_assignments": {"r0": "syn-0", "r1": "syn-1", "r2": "syn-2"},
                "segments": [
                    {"slot": "L0", "type": "classroom", "zone": "Z_CLS", "place_id": "P1", "start_week_min": 580, "end_week_min": 670, "minutes": 90, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                    {"slot": "L1", "type": "cafe", "zone": "Z_CAF", "place_id": "P2", "start_week_min": 670, "end_week_min": 690, "minutes": 20, "gap_before_min": 0, "present": ["r0", "r1", "r2"], "size": 3, "label": "coordinated", "censored": False},
                ],
            },
            {
                "group_event_id": "ge-block",
                "start_day": 0,
                "end_day": 0,
                "roles": ["r0", "r1"],
                "role_assignments": {"r0": "syn-2", "r1": "syn-3"},
                "segments": [
                    {"slot": "L0", "type": "cafe", "zone": "Z_CAF", "place_id": "P2", "start_week_min": 600, "end_week_min": 660, "minutes": 60, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                ],
            },
        ]
        stays = {
            "syn-0": [
                {"synthetic_id": "syn-0", "start_week_min": 580, "end_week_min": 670, "zone": "Z_CLS", "place_id": "P1", "type": "classroom", "source": "group_anchor", "group_event_id": "ge-long", "segment_index": 0, "role": "r0"},
                {"synthetic_id": "syn-0", "start_week_min": 670, "end_week_min": 690, "zone": "Z_CAF", "place_id": "P2", "type": "cafe", "source": "group_anchor", "group_event_id": "ge-long", "segment_index": 1, "role": "r0"},
            ],
            "syn-1": [
                {"synthetic_id": "syn-1", "start_week_min": 580, "end_week_min": 670, "zone": "Z_CLS", "place_id": "P1", "type": "classroom", "source": "group_anchor", "group_event_id": "ge-long", "segment_index": 0, "role": "r1"},
                {"synthetic_id": "syn-1", "start_week_min": 670, "end_week_min": 690, "zone": "Z_CAF", "place_id": "P2", "type": "cafe", "source": "group_anchor", "group_event_id": "ge-long", "segment_index": 1, "role": "r1"},
            ],
            "syn-2": [
                {"synthetic_id": "syn-2", "start_week_min": 600, "end_week_min": 660, "zone": "Z_CAF", "place_id": "P2", "type": "cafe", "source": "group_anchor", "group_event_id": "ge-block", "segment_index": 0, "role": "r0"},
                {"synthetic_id": "syn-2", "start_week_min": 670, "end_week_min": 690, "zone": "Z_CAF", "place_id": "P2", "type": "cafe", "source": "group_anchor", "group_event_id": "ge-long", "segment_index": 1, "role": "r2"},
            ],
            "syn-3": [
                {"synthetic_id": "syn-3", "start_week_min": 600, "end_week_min": 660, "zone": "Z_CAF", "place_id": "P2", "type": "cafe", "source": "group_anchor", "group_event_id": "ge-block", "segment_index": 0, "role": "r1"},
            ],
        }
        bundle = {
            "group_model": {
                "shuffle_marginals": {
                    "full": {},
                    "key_dcls": {},
                    "type_pos_band_dcls": {},
                    "type_pos_dcls": {},
                    "type": {"classroom": [20], "cafe": [20]},
                }
            }
        }
        res = build_ours_shuffled({"bound_group_events": events, "weekly_agent_stays": stays, "unserved_group_events": []}, bundle, scene, 17, stage="test", fold_id="t2")
        self.assertEqual(res["verification"]["overlap_violations"], 0)
        self.assertEqual(res["timing_control_audit"]["infeasible_events"], 1)

    def test_cross_midnight_group_redraw_never_overlaps_next_day_solo_stay(self) -> None:
        scene = _scene()
        # Agent syn-1 participates in ge-night [1410, 1430) + [1430, 1440) on day 0,
        # and has an immutable solo stay [1440, 1470) on day 1.
        # Extending durations to [40, 20] would cross midnight into [1440, 1470) -> MUST be rejected!
        events = [
            {
                "group_event_id": "ge-night",
                "start_day": 0,
                "end_day": 0,
                "roles": ["r0", "r1"],
                "role_assignments": {"r0": "syn-0", "r1": "syn-1"},
                "segments": [
                    {"slot": "L0", "type": "classroom", "zone": "Z_CLS", "place_id": "P1", "start_week_min": 1410, "end_week_min": 1430, "minutes": 20, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                    {"slot": "L1", "type": "cafe", "zone": "Z_CAF", "place_id": "P2", "start_week_min": 1430, "end_week_min": 1440, "minutes": 10, "gap_before_min": 0, "present": ["r0", "r1"], "size": 2, "label": "coordinated", "censored": False},
                ],
            }
        ]
        stays = {
            "syn-0": [
                {"synthetic_id": "syn-0", "start_week_min": 1410, "end_week_min": 1430, "zone": "Z_CLS", "place_id": "P1", "type": "classroom", "source": "group_anchor", "group_event_id": "ge-night", "segment_index": 0, "role": "r0"},
                {"synthetic_id": "syn-0", "start_week_min": 1430, "end_week_min": 1440, "zone": "Z_CAF", "place_id": "P2", "type": "cafe", "source": "group_anchor", "group_event_id": "ge-night", "segment_index": 1, "role": "r0"},
            ],
            "syn-1": [
                {"synthetic_id": "syn-1", "start_week_min": 1410, "end_week_min": 1430, "zone": "Z_CLS", "place_id": "P1", "type": "classroom", "source": "group_anchor", "group_event_id": "ge-night", "segment_index": 0, "role": "r1"},
                {"synthetic_id": "syn-1", "start_week_min": 1430, "end_week_min": 1440, "zone": "Z_CAF", "place_id": "P2", "type": "cafe", "source": "group_anchor", "group_event_id": "ge-night", "segment_index": 1, "role": "r1"},
                {"synthetic_id": "syn-1", "start_week_min": 1440, "end_week_min": 1470, "zone": "Z_CAF", "place_id": "P2", "type": "cafe", "source": "solo", "group_event_id": None, "segment_index": None, "role": None},
            ],
        }
        bundle = {
            "group_model": {
                "shuffle_marginals": {
                    "full": {},
                    "key_dcls": {},
                    "type_pos_band_dcls": {},
                    "type_pos_dcls": {},
                    "type": {"classroom": [40], "cafe": [20]},
                }
            }
        }
        res = build_ours_shuffled({"bound_group_events": events, "weekly_agent_stays": stays, "unserved_group_events": []}, bundle, scene, 17, stage="test", fold_id="t3")
        self.assertTrue(res["timing_control_audit"]["immutable_bindings_verified"])
        self.assertEqual(res["verification"]["overlap_violations"], 0)
        self.assertEqual(res["timing_control_audit"]["infeasible_events"], 1)


if __name__ == "__main__":
    unittest.main()
