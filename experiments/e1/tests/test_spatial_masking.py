"""TDD fixtures for pre-binning spatial barriers and censor-aware individual days (T-003)."""
from __future__ import annotations

from collections import Counter
import unittest

from experiments.e1.contracts import DAY_BINS, MASKED, UNKNOWN, WEEK_BINS
from experiments.e1.tracking import import_graph_modules
from experiments.e1.masking import (
    build_barrier_and_filter_sessions,
    extract_days_masked,
    make_states_masked,
)


def _place_table():
    return {
        "CAFE_AP": ("P_CAFE", "cafe", "Cafe"),
        "LIB_AP": ("P_LIB", "library", "Library"),
        "OFF_AP": ("P_OFF", "office", "Office"),
        "R_AP1": ("P_R1", "classroom", "R1"),
        "R_AP2": ("P_R2", "classroom", "R2"),
        "R_AP3": ("P_R3", "office", "R3"),
    }


def _zone_of():
    return {
        "CAFE_AP": "Z_CAFE",
        "LIB_AP": "Z_LIB",
        "OFF_AP": "Z_OFF",
        "R_AP1": "Z_R1",
        "R_AP2": "Z_R2",
        "R_AP3": "Z_R3",
    }


class TestSpatialMasking(unittest.TestCase):
    def _run(self, raw_by_device, masked_aps):
        gm = import_graph_modules()
        filtered, barriers, mask_stats = build_barrier_and_filter_sessions(raw_by_device, masked_aps)
        ranks = {}
        sessions, ap_ids = gm.wt.encode(filtered, ranks)
        barriers_by_rank = {ranks[dev]: barriers[dev] for dev in filtered}
        stats = Counter()
        states, masks, transitions = make_states_masked(sessions, stats, barriers=barriers_by_rank)
        names = {r: k for k, r in ranks.items()}
        places = gm.co.place_of(ap_ids, _place_table())
        days = list(extract_days_masked(states, names, places, ap_ids, _zone_of(), week="2016-10-17"))
        return states, masks, transitions, barriers_by_rank, stats, mask_stats, days, ap_ids, ranks

    def test_cafe_r_cafe_one_bin_two_bin_mixed_and_simultaneous(self) -> None:
        masked = {"R_AP1", "R_AP2", "R_AP3"}
        cases = {
            # bins 10..12 cafe, bin 13 R (1 bin), bins 14..16 cafe
            "one_bin": [(50, 65, "CAFE_AP"), (65, 70, "R_AP1"), (70, 85, "CAFE_AP")],
            # bins 10..12 cafe, bins 13..14 R (2 bins), bins 15..17 cafe
            "two_bin": [(50, 65, "CAFE_AP"), (65, 75, "R_AP1"), (75, 90, "CAFE_AP")],
            # bin 13 has 4 min CAFE + 1 min R -> MUST still become MASKED before majority rule
            "mixed_minute": [(50, 69, "CAFE_AP"), (69, 70, "R_AP1"), (70, 85, "CAFE_AP")],
            # bin 13 has simultaneous CAFE and R -> MUST become MASKED, no non-R ambiguity
            "simultaneous": [(50, 85, "CAFE_AP"), (65, 70, "R_AP1")],
        }
        for label, ivs in cases.items():
            with self.subTest(case=label):
                states, masks, transitions, barriers, stats, _, days, _, ranks = self._run({"d1": ivs}, masked)
                r = ranks["d1"]
                st = states[r]
                self.assertEqual(st[13], MASKED)
                self.assertEqual(stats["ambiguous_device_bins"], 0)
                self.assertEqual(masks[r][0] & (1 << 13), 0)
                self.assertEqual(len(days), 1)
                spans = days[0]["spans"]
                # Must NEVER merge cafe across the masked bin
                self.assertEqual(len(spans), 2)
                self.assertEqual(len(spans[0]), 1)
                self.assertEqual(len(spans[1]), 1)
                self.assertEqual(spans[0][0]["place"], "P_CAFE")
                self.assertEqual(spans[1][0]["place"], "P_CAFE")
                self.assertEqual(spans[0][0]["right_reason"], "mask")
                self.assertEqual(spans[1][0]["left_reason"], "mask")
                self.assertEqual(sum(map(len, transitions.values())), 0)

    def test_cafe_r_library_blocks_transition_and_marks_mask_edges(self) -> None:
        masked = {"R_AP1"}
        cases = {
            "one_bin": [(50, 65, "CAFE_AP"), (65, 70, "R_AP1"), (70, 85, "LIB_AP")],
            "two_bin": [(50, 65, "CAFE_AP"), (65, 75, "R_AP1"), (75, 90, "LIB_AP")],
            "mixed_minute": [(50, 69, "CAFE_AP"), (69, 70, "R_AP1"), (70, 85, "LIB_AP")],
            "simultaneous": [(50, 70, "CAFE_AP"), (65, 70, "R_AP1"), (70, 85, "LIB_AP")],
        }
        for label, ivs in cases.items():
            with self.subTest(case=label):
                states, _, transitions, _, _, _, days, _, ranks = self._run({"d1": ivs}, masked)
                self.assertEqual(states[ranks["d1"]][13], MASKED)
                self.assertEqual(sum(map(len, transitions.values())), 0)
                spans = days[0]["spans"]
                self.assertEqual(len(spans), 2)
                self.assertEqual(spans[0][0]["type"], "cafe")
                self.assertEqual(spans[0][0]["right_reason"], "mask")
                self.assertEqual(spans[1][0]["type"], "library")
                self.assertEqual(spans[1][0]["left_reason"], "mask")

    def test_ordinary_unknown_preserves_original_semantics(self) -> None:
        # 1-bin ordinary gap between cafe (bins 10..12) and library (bins 14..16)
        raw = {"d1": [(50, 65, "CAFE_AP"), (70, 85, "LIB_AP")]}
        states, _, transitions, _, _, _, days, _, ranks = self._run(raw, {"R_AP1"})
        st = states[ranks["d1"]]
        self.assertEqual(st[13], UNKNOWN)
        # Ordinary 1-bin gap DOES yield a stable AP transition (gap <= 2)
        self.assertEqual(sum(map(len, transitions.values())), 1)
        spans = days[0]["spans"]
        self.assertEqual(len(spans), 2)
        self.assertEqual(spans[0][0]["right_reason"], "gap")
        self.assertEqual(spans[1][0]["left_reason"], "gap")

        # Short 1-bin non-R visit is suppressed to UNKNOWN (-1), not MASKED (-2)
        raw_short = {"d1": [(50, 65, "CAFE_AP"), (65, 70, "OFF_AP"), (70, 85, "LIB_AP")]}
        states2, _, transitions2, _, stats2, _, days2, _, ranks2 = self._run(raw_short, {"R_AP1"})
        self.assertEqual(states2[ranks2["d1"]][13], UNKNOWN)
        self.assertEqual(stats2["short_run_bins_suppressed"], 1)
        self.assertEqual(sum(map(len, transitions2.values())), 1)
        self.assertEqual(days2[0]["spans"][0][0]["right_reason"], "gap")

    def test_mask_only_device_dropped_and_week_day_edges(self) -> None:
        raw = {
            "mask_only": [(50, 80, "R_AP1")],
            "week_and_midnight": [
                (0, 15, "CAFE_AP"),  # starts at bin 0 (week_boundary)
                (285 * 5, 291 * 5, "LIB_AP"),  # crosses day 0 -> day 1 midnight
                ((WEEK_BINS - 3) * 5, WEEK_BINS * 5, "OFF_AP"),  # ends at week edge
            ],
        }
        states, masks, _, _, _, mask_stats, days, _, ranks = self._run(raw, {"R_AP1"})
        self.assertNotIn("mask_only", ranks)
        self.assertEqual(len(states), 1)
        self.assertEqual(mask_stats["devices_dropped_mask_only"], 1)

        by_day = {d["day"]: d["spans"] for d in days}
        self.assertEqual(by_day[0][0][0]["left_reason"], "week_boundary")
        self.assertEqual(by_day[0][-1][-1]["right_reason"], "day_boundary")
        self.assertEqual(by_day[1][0][0]["left_reason"], "day_boundary")
        self.assertEqual(by_day[6][-1][-1]["right_reason"], "week_boundary")

    def test_invariance_to_target_ap_identity_and_multiplicity_under_fixed_barrier(self) -> None:
        masked = {"R_AP1", "R_AP2", "R_AP3"}
        v1 = {"d1": [(50, 68, "CAFE_AP"), (66, 70, "R_AP1"), (70, 85, "LIB_AP")]}
        v2 = {
            "d1": [
                (50, 68, "CAFE_AP"),
                (65, 68, "R_AP2"),
                (67, 70, "R_AP3"),
                (66, 69, "R_AP1"),
                (70, 85, "LIB_AP"),
            ]
        }
        r1 = self._run(v1, masked)
        r2 = self._run(v2, masked)
        self.assertEqual(list(r1[0][0]), list(r2[0][0]))  # states
        self.assertEqual(r1[1], r2[1])  # masks
        self.assertEqual(dict(r1[2]), dict(r2[2]))  # transitions
        self.assertEqual(r1[3], r2[3])  # barriers
        self.assertEqual(dict(r1[4]), dict(r2[4]))  # stats
        self.assertEqual(r1[6], r2[6])  # days

    def test_no_mask_matches_original_make_states(self) -> None:
        gm = import_graph_modules()
        raw = {
            "d1": [(10, 30, "CAFE_AP"), (30, 45, "LIB_AP"), (55, 70, "OFF_AP")],
            "d2": [(15, 22, "CAFE_AP"), (18, 25, "LIB_AP"), (40, 60, "CAFE_AP")],
        }
        ranks1, ranks2 = {}, {}
        s1, _ = gm.wt.encode(raw, ranks1)
        st1, mk1, tr1 = gm.bg.make_states(s1, stats1 := Counter())

        filtered, barriers, _ = build_barrier_and_filter_sessions(raw, set())
        s2, _ = gm.wt.encode(filtered, ranks2)
        st2, mk2, tr2 = make_states_masked(s2, stats2 := Counter(), barriers={})
        self.assertEqual(ranks1, ranks2)
        self.assertEqual({k: list(v) for k, v in st1.items()}, {k: list(v) for k, v in st2.items()})
        self.assertEqual(mk1, mk2)
        self.assertEqual(dict(tr1), dict(tr2))
        self.assertEqual(dict(stats1), dict(stats2))


if __name__ == "__main__":
    unittest.main()
