"""Tests for barrier-aware cohort, pair, group, segment, exposure extraction and E2 parity (T-004)."""
from __future__ import annotations

from array import array
from collections import Counter
import gzip
import json
import unittest

from experiments.e1.contracts import MASKED, UNKNOWN, WEEK_BINS
from experiments.e1.extraction import (
    exposure_masked,
    extract_week_masked,
    pair_edge_masked,
    pair_episodes_masked,
    presence_edge_masked,
    stays_masked,
    to_e2_group_record,
)
from experiments.e1.masking import to_e2_day_record
from experiments.e1.sabanci_scene import build_static_scene
from experiments.e1.tracking import E2_OUT, import_graph_modules


def _mini_scene():
    ap_to_place = {
        "CAFE": "P_CAFE",
        "LIB": "P_LIB",
        "OFF": "P_OFF",
        "HALL": "P_HALL",
        "R1": "P_R1",
        "R2": "P_R2",
    }
    ap_to_type = {
        "CAFE": "cafe",
        "LIB": "library",
        "OFF": "office",
        "HALL": "circulation",
        "R1": "classroom",
        "R2": "classroom",
    }
    ap_to_zone = {
        "CAFE": "Z_CAFE",
        "LIB": "Z_LIB",
        "OFF": "Z_OFF",
        "HALL": "Z_HALL",
        "R1": "Z_R1",
        "R2": "Z_R2",
    }
    ap_to_building = {
        "CAFE": "B1",
        "LIB": "B1",
        "OFF": "B1",
        "HALL": "B1",
        "R1": "R",
        "R2": "R",
    }
    return {
        "ap_to_place": ap_to_place,
        "ap_to_type": ap_to_type,
        "ap_to_zone": ap_to_zone,
        "ap_to_building": ap_to_building,
        "excluded_aps": [],
    }


class TestBarrierDetectionAndParity(unittest.TestCase):
    def test_cohort_stays_flushes_at_mask_but_bridges_ordinary_unknown(self) -> None:
        places = {0: ("P_CAFE", "cafe", "Cafe")}
        # 4 bins cafe, 1 bin UNKNOWN, 4 bins cafe -> bridged into one 9-bin stay
        s_unk = array("h", [UNKNOWN]) * WEEK_BINS
        for t in (10, 11, 12, 13, 15, 16, 17, 18):
            s_unk[t] = 0
        self.assertEqual(stays_masked(s_unk, places, min_bins=6), [("P_CAFE", 10, 19)])

        # 4 bins cafe, 1 bin MASKED, 4 bins cafe -> flushed immediately; neither half reaches min_bins=6
        s_mask = array("h", [UNKNOWN]) * WEEK_BINS
        for t in (10, 11, 12, 13, 15, 16, 17, 18):
            s_mask[t] = 0
        s_mask[14] = MASKED
        self.assertEqual(stays_masked(s_mask, places, min_bins=6), [])

    def test_pair_episodes_and_edges_blocked_by_mask_not_ordinary_gap(self) -> None:
        # Device 0 and 1 together at CAFE (bins 10..12), bin 13 is gap/mask, together at LIB (14..16).
        # At bin 9 they are apart (0 at OFF=2, 1 at HALL=3); at bin 17 both leave to OFF=2 (separate bins 17 vs 18).
        su = array("h", [UNKNOWN]) * WEEK_BINS
        sv = array("h", [UNKNOWN]) * WEEK_BINS
        su[9], sv[9] = 2, 3
        for t in (10, 11, 12):
            su[t] = sv[t] = 0
        for t in (14, 15, 16):
            su[t] = sv[t] = 1

        masks = {
            0: (sum(1 << t for t in (9, 10, 11, 12, 14, 15, 16)), {0: sum(1 << t for t in (10, 11, 12)), 1: sum(1 << t for t in (14, 15, 16)), 2: 1 << 9}),
            1: (sum(1 << t for t in (9, 10, 11, 12, 14, 15, 16)), {0: sum(1 << t for t in (10, 11, 12)), 1: sum(1 << t for t in (14, 15, 16)), 3: 1 << 9}),
        }
        crowd = {0: Counter({10: 2, 11: 2, 12: 2}), 1: Counter({14: 2, 15: 2, 16: 2}), 2: Counter({9: 1}), 3: Counter({9: 1})}

        # Ordinary 1-bin unknown bridges into 1 co-movement episode
        eps_unk = pair_episodes_masked(0, 1, {0: su, 1: sv}, masks, crowd, barriers={})
        self.assertEqual(len(eps_unk), 1)
        self.assertEqual(eps_unk[0]["moves_together"], 1)
        self.assertEqual(eps_unk[0]["bridged_bins"], [13])

        # 1-bin mask on ONLY device 0 at bin 13 splits into 2 episodes, kills movement & context bonus
        su_m = array("h", su)
        su_m[13] = MASKED
        eps_mask = pair_episodes_masked(0, 1, {0: su_m, 1: sv}, masks, crowd, barriers={0: 1 << 13})
        self.assertEqual(len(eps_mask), 2)
        self.assertEqual(eps_mask[0]["moves_together"], 0)
        self.assertEqual(eps_mask[0]["end_reason"], "masked")
        self.assertFalse(eps_mask[0]["left_to_same_place"])
        self.assertIsNone(eps_mask[0]["departure_lag_minutes"])
        self.assertIsNone(eps_mask[0]["gap_to_next_minutes"])
        self.assertEqual(eps_mask[1]["start_reason"], "masked")
        self.assertFalse(eps_mask[1]["came_from_same_place"])
        self.assertIsNone(eps_mask[1]["arrival_lag_minutes"])

        # Presence scan loop 2 (lookahead after > gap_bins ordinary silence) must stop at MASKED
        s_look = array("h", [UNKNOWN]) * WEEK_BINS
        s_look[10] = 0
        # 3 ordinary unknowns at 11, 12, 13 (> gap_bins=2), MASKED at 14, known AP 1 at 15
        s_look[14] = MASKED
        s_look[15] = 1
        edge, reason, after = presence_edge_masked(s_look, 10, 0, 1)
        self.assertEqual((edge, reason, after), (10, "unobserved", None))
        # Without mask at 14, loop 2 sees AP 1 at 15
        s_look[14] = UNKNOWN
        self.assertEqual(presence_edge_masked(s_look, 10, 0, 1), (10, "unobserved", 1))
        self.assertEqual(pair_edge_masked(su_m, sv, 12, 1), "masked")

    def test_one_member_masked_breaks_group_while_bystander_leaves_unrelated_intact(self) -> None:
        scene = _mini_scene()
        # Group 1: {a, b, c} co-move CAFE (bins 10..12) -> LIB (bins 13..15), then bin 16 a visits R1
        # while b,c stay at LIB (bins 16..18), then {a, b, c} together at LIB (19..21) -> HALL (22..24).
        # Unrelated group 2: {x, y} co-move OFF (10..15) -> HALL (16..24); bystander z visits R1 at bin 16.
        raw = {
            "a": [(50, 65, "CAFE"), (65, 80, "LIB"), (80, 85, "R1"), (95, 110, "LIB"), (110, 125, "HALL")],
            "b": [(50, 65, "CAFE"), (65, 110, "LIB"), (110, 125, "HALL")],
            "c": [(50, 65, "CAFE"), (65, 110, "LIB"), (110, 125, "HALL")],
            "x": [(50, 80, "OFF"), (80, 125, "HALL")],
            "y": [(50, 80, "OFF"), (80, 125, "HALL")],
            "z_bystander": [(50, 80, "CAFE"), (80, 85, "R1"), (85, 125, "CAFE")],
        }
        res_masked = extract_week_masked(
            raw,
            week="2016-10-17",
            scene=scene,
            masked_aps={"R1", "R2"},
            ranks={},
            cohort_events_hist={},
            place_info={},
        )
        # Unrelated group {x, y} must survive as ONE continuous track 10..25!
        xy_tracks = [g for g in res_masked["groups"] if set(g["_keys"]) == {"x", "y"}]
        self.assertEqual(len(xy_tracks), 1)
        self.assertEqual(xy_tracks[0]["start_bin"], 10)
        self.assertEqual(xy_tracks[0]["end_bin"], 25)
        self.assertNotEqual(xy_tracks[0]["start_reason"], "masked")
        self.assertNotEqual(xy_tracks[0]["end_reason"], "masked")

        # No track involving 'a' may bridge across bin 16!
        a_tracks = [g for g in res_masked["groups"] if "a" in g["_keys"]]
        self.assertTrue(len(a_tracks) >= 2)
        for g in a_tracks:
            self.assertFalse(g["start_bin"] < 16 < g["end_bin"], f"Track bridged masked bin 16: {g}")
            self.assertFalse(g["split"] and g["start_bin"] >= 16)
            self.assertFalse(g["merged"] and g["end_bin"] <= 16)
        # Track ending before bin 16 must have end_reason == 'masked'
        pre_a = [g for g in a_tracks if g["end_bin"] == 16]
        self.assertEqual(len(pre_a), 1)
        self.assertEqual(pre_a[0]["end_reason"], "masked")

        # Changing target AP from R1 to R2 + simultaneous R1/R2 leaves extraction bit-identical
        raw_perturbed = dict(raw)
        raw_perturbed["a"] = [(50, 65, "CAFE"), (65, 80, "LIB"), (80, 83, "R2"), (82, 85, "R1"), (95, 110, "LIB"), (110, 125, "HALL")]
        res_pert = extract_week_masked(
            raw_perturbed,
            week="2016-10-17",
            scene=scene,
            masked_aps={"R1", "R2"},
            ranks={},
            cohort_events_hist={},
            place_info={},
        )
        self.assertEqual(res_masked["groups"], res_pert["groups"])
        self.assertEqual(res_masked["days"], res_pert["days"])
        self.assertEqual(res_masked["exposure"], res_pert["exposure"])

    def test_exposure_excludes_masked_lookback_and_matches_e2_unmasked(self) -> None:
        gm = import_graph_modules()
        places = {0: ("P_CAFE", "cafe", "Cafe")}
        st = array("h", [UNKNOWN]) * WEEK_BINS
        for t in range(10, 20):
            st[t] = 0
        # Unmasked parity with groups.exposure
        occ = gm.ep.occupancy({0: st})
        exp_orig = gm.gr.exposure(occ, places)
        exp_e1 = exposure_masked({0: st}, places, barriers={})
        self.assertEqual(exp_e1["excluded_mask_lookback_bins"], 0)
        for ptype, days in exp_orig.items():
            for dcls, hrs in days.items():
                for h1, h2 in zip(hrs, exp_e1["hourly"][ptype][dcls]):
                    self.assertAlmostEqual(h1, h2, places=2)

        # With mask at bin 9, bin 10 has masked lookback -> excluded from eligible exposure!
        st_m = array("h", st)
        st_m[9] = MASKED
        exp_m = exposure_masked({0: st_m}, places, barriers={0: 1 << 9})
        self.assertEqual(exp_m["excluded_mask_lookback_bins"], 1)
        self.assertEqual(exp_m["eligible_bins"], 9)

    def test_real_unmasked_week_matches_e2_exact_parity(self) -> None:
        gm = import_graph_modules()
        scene = build_static_scene(validate_snapshot=True)
        table = gm.pm.read(E2_OUT / "places.csv")
        levels = gm.pm.read_levels(E2_OUT / "places.csv")

        week = "2016-10-17"
        with gzip.open(E2_OUT / f"A-{week}-sessions.jsonl.gz", "rt", encoding="utf-8") as handle:
            raw = {key: [tuple(x) for x in ivs] for key, ivs in map(json.loads, handle)}

        res = extract_week_masked(
            raw,
            week=week,
            scene=scene,
            masked_aps=set(),
            ranks={},
            cohort_events_hist={},
            place_info={},
            cohort_window=3,
            place_table=table,
            levels_table=levels,
        )

        # Compare day records against E2
        with gzip.open(E2_OUT / f"A-{week}-days.jsonl.gz", "rt", encoding="utf-8") as handle:
            e2_days = [json.loads(line) for line in handle]
        e1_days = [to_e2_day_record(d) for d in res["days"]]
        self.assertEqual(len(e1_days), len(e2_days))
        self.assertEqual(e1_days, e2_days)

        # Compare group records against E2
        with gzip.open(E2_OUT / f"A-{week}-groups.jsonl.gz", "rt", encoding="utf-8") as handle:
            e2_groups = [json.loads(line) for line in handle]
        e1_groups = [to_e2_group_record(g) for g in res["groups"]]
        self.assertEqual(len(e1_groups), len(e2_groups))
        self.assertEqual(e1_groups, e2_groups)


if __name__ == "__main__":
    unittest.main()
