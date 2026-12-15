"""Unit tests for M1 group formation, zero prefix overcount, support, and normalization (T-005)."""
from __future__ import annotations

import unittest

from experiments.e1.formation import fit_group_formation_model


def _make_track(
    *,
    week: str,
    day: int,
    start_bin: int,
    seg_specs: list[tuple[str, str, int]],
    keys: list[str],
    start_reason: str = "observed",
    end_reason: str = "observed",
) -> dict:
    roles = [f"m{i}" for i in range(len(keys))]
    segs = []
    cur = start_bin
    for i, (pid, ptype, nbins) in enumerate(seg_specs):
        segs.append(
            {
                "place_id": pid,
                "place_type": ptype,
                "start_bin": cur,
                "end_bin": cur + nbins,
                "minutes": nbins * 5,
                "observed_bins": nbins,
                "present": list(roles),
                "size": len(roles),
                "label": "coordinated",
                "censored": (i == len(seg_specs) - 1) and (end_reason != "observed"),
                "gap_minutes_before": 0,
            }
        )
        cur += nbins
    return {
        "week": week,
        "day": day,
        "class": "coordinated",
        "start_bin": start_bin,
        "end_bin": cur,
        "roles": roles,
        "_keys": list(keys),
        "segments": segs,
        "membership_events": [],
        "split": False,
        "merged": False,
        "censored": {"start": start_reason != "observed", "end": end_reason != "observed"},
        "start_reason": start_reason,
        "end_reason": end_reason,
        "context": {"starts_after_scheduled_end": False, "arrived_together": True},
        "member_context": {
            "came_from": {r: "circulation" for r in roles},
            "went_to": {r: "circulation" for r in roles},
        },
        "role_active_intervals": {r: [[start_bin, cur]] for r in roles},
    }


class TestFormationModel(unittest.TestCase):
    def test_three_segment_supported_prefixes_contribute_single_formation_and_no_masked_starts(self) -> None:
        # Create 25 unique roster-days across 3 weeks & >= 6 devices of the SAME 3-segment track
        # cafe -> library -> office (so 1-seg, 2-seg, and 3-seg prefixes are ALL supported!)
        records = []
        weeks = ["2016-10-17", "2016-10-24", "2016-10-31"]
        for idx in range(25):
            w = weeks[idx % 3]
            d = idx % 5  # weekday
            start_bin = d * 288 + 120  # 10:00 (hour band 09-12)
            pair = [f"dev_{idx % 10}", f"dev_{(idx % 10) + 10}"]
            records.append(
                _make_track(
                    week=w,
                    day=d,
                    start_bin=start_bin,
                    seg_specs=[("Z_CAFE", "cafe", 4), ("Z_LIB", "library", 6), ("Z_OFF", "office", 5)],
                    keys=pair,
                    start_reason="observed",
                    end_reason="observed",
                )
            )
        # Add 5 masked-start continuations (MUST contribute ZERO starts!)
        for idx in range(5):
            records.append(
                _make_track(
                    week="2016-10-17",
                    day=1,
                    start_bin=288 + 130,
                    seg_specs=[("Z_CAFE", "cafe", 4), ("Z_LIB", "library", 6), ("Z_OFF", "office", 5)],
                    keys=[f"mdev_{idx}", f"mdev_{idx + 100}"],
                    start_reason="masked",
                    end_reason="observed",
                )
            )
        # Add 1 cross-midnight unobserved track (counts ONCE, censored end excluded from uncensored durations!)
        records.append(
            _make_track(
                week="2016-10-17",
                day=0,
                start_bin=286,  # 23:50 -> crosses midnight into day 1
                seg_specs=[("Z_CAFE", "cafe", 6)],
                keys=["night_a", "night_b"],
                start_reason="unobserved",
                end_reason="unobserved",
            )
        )

        # Exposure: 50 device-hours in cafe|09-12|weekday -> lambda MUST be 100 * 25 / 50 = 50.0 (NOT 150.0!)
        exposure = {"cafe|09-12|weekday": 50.0}
        model = fit_group_formation_model(
            records,
            exposure,
            active_device_days_by_dcls={"weekday": 100, "weekend": 20},
            day0_active_devices=20,
            min_roster_days=20,
            min_devices=5,
            min_dates=3,
        )

        rec = model["reconciliation"]
        self.assertEqual(rec["total_tracks"], 31)
        self.assertEqual(rec["eligible_observed_starts"], 25)
        self.assertEqual(rec["masked_excluded_starts"], 5)
        self.assertEqual(rec["eligible_unobserved_starts"], 1)
        self.assertEqual(rec["cross_midnight_tracks"], 1)
        # Partition check
        self.assertEqual(
            rec["eligible_observed_starts"]
            + rec["eligible_unobserved_starts"]
            + rec["eligible_week_edge_starts"]
            + rec["masked_excluded_starts"],
            rec["total_tracks"],
        )

        # Structural support has all supported windows (1-seg, 2-seg, 3-seg -> >= 3 keys),
        # while initiation rate uses ONLY the 25 unique original tracks!
        self.assertGreaterEqual(len(model["structural_support"]), 3)
        self.assertAlmostEqual(model["lambda_by_ctx"]["cafe|09-12|weekday"], 50.0, places=9)
        self.assertEqual(len(model["complete_support"]), 1)

        # Every conditional probability table sums to 1
        for table in (model["outcome_probs_ctx"], model["outcome_probs_type_dcls"], model["outcome_probs_type"]):
            for k, dist in table.items():
                if dist:
                    self.assertAlmostEqual(sum(dist.values()), 1.0, places=12)

        # Censored 30-min night track must NOT enter uncensored duration pool (only 20-min cafe segments!)
        self.assertTrue(all(m == 20 for m in model["uncensored_durations_by_type"]["cafe"]))

    def test_repeated_roster_days_do_not_inflate_unique_support(self) -> None:
        # 25 occurrences of the SAME pair on the SAME (week, day) = only 1 roster-day -> NOT supported!
        records = [
            _make_track(
                week="2016-10-17",
                day=0,
                start_bin=10 + 10 * idx,
                seg_specs=[("Z_CAFE", "cafe", 4)],
                keys=["same_a", "same_b"],
            )
            for idx in range(25)
        ]
        model = fit_group_formation_model(
            records,
            {"cafe|00-06|weekday": 10.0},
            active_device_days_by_dcls={"weekday": 50, "weekend": 0},
            day0_active_devices=10,
            min_roster_days=20,
            min_devices=5,
            min_dates=3,
        )
        self.assertEqual(model["structural_support"], [])
        self.assertEqual(model["complete_support"], [])
        # Zero-exposure cell backs off without ZeroDivisionError
        self.assertGreaterEqual(model["lambda_by_ctx"]["cafe|12-15|weekend"], 0.0)


if __name__ == "__main__":
    unittest.main()
