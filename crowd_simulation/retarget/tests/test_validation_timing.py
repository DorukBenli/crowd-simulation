import json
import unittest
from unittest.mock import Mock, patch

from crowd_simulation.retarget.validation_timing import (
    adjacent_training_weeks, collect_arm, diagnostic, partition, select_route, triplets, week_split,
)
from crowd_simulation.retarget.timing import unit_directions
from social_behaviors.pattern_data import split_days


WEEKS = ["2016-10-17", "2016-10-24", "2016-10-31", "2016-11-07"]
CONFIG = {"train_weeks": WEEKS, "test_weeks": ["2016-11-14", "2016-11-21"]}
REGISTRY = {
    "ap_map": {**{k: k for k in "xyzbcdef"}, "alias_x": "x"},
    "places": {k: {"building": "elsewhere" if k == "e" else "pilot",
                   "place_type": "unknown" if k == "f" else "room"} for k in "xyzbcdef"},
}


def sample_span(letters):
    return [(k, i, i + 1, i in (0, len(letters) - 1)) for i, k in enumerate(letters)]


def ids(arm, count):
    return [str(i) for i in range(2000) if partition(str(i)) == arm][:count]


class ValidationTimingTests(unittest.TestCase):
    def test_alias_union_duration_and_censoring(self):
        events = list(triplets([sample_span(["z", "x", "alias_x", "y", "x", "d"])], REGISTRY))
        self.assertIn((("x", "y", "x"), (10, 5, 5), True), events)
        self.assertIn((("z", "x", "y"), (5, 10, 5), False), events)
        censored = list(triplets([sample_span(["alias_x", "x", "y", "x", "d"])], REGISTRY))
        self.assertEqual(censored[0], (("x", "y", "x"), (10, 5, 5), False))
        self.assertFalse(list(triplets([sample_span("xef")], REGISTRY)))
        self.assertFalse(list(triplets([sample_span("xyz")[:2], sample_span("z")], REGISTRY)))

    def test_real_extractor_breaks_unknown_and_midnight(self):
        # First three matches would require crossing the unknown or midnight.
        runs = [[0, 1, "x"], [1, 2, "y"], [2, 3, None], [3, 4, "x"],
                [4, 286, None], [286, 287, "x"], [287, 288, "y"], [288, 289, "x"],
                [289, 2016, None]]
        row = {"runs": runs, "known_bins": 6, "unknown_bins": 2010}
        self.assertFalse([r for _, spans in split_days(row) for r in triplets(spans, REGISTRY)])

    def test_select_on_a_count_complete_device_days_once_break_ties_by_route(self):
        a, b = ids("A", 1)[0], ids("B", 1)[0]
        rows = [(a, "d1", [sample_span("zxyxd")] * 12), (a, "d2", [sample_span("zbybd")]),
                (a, "d3", [sample_span("xyx")]), (b, "d1", [sample_span("zxyxd")])]
        self.assertEqual(select_route(rows, REGISTRY), (("b", "y", "b"), 2))

    def test_reservoir_weights_days_counts_both_censored_and_uncensored_matches(self):
        a = ids("A", 130)
        complete = [sample_span("zxyxd")]
        rows = [(d, "day-" + str(i % 7), complete * (2 if i % 2 else 1))
                for i, d in enumerate(a)]
        rows.extend([(a[0], "extra", [sample_span("xyx")]), (ids("B", 1)[0], "d1", complete)])
        counts, samples = collect_arm(rows, REGISTRY, ("x", "y", "x"), "A", 73)
        self.assertEqual((counts["eligible_devices"], counts["eligible_dates"]), (130, 7))
        self.assertEqual((counts["candidate_device_days"], counts["complete_device_days"]), (131, 130))
        self.assertEqual((len(samples), counts["retained_devices"]), (128, 128))
        self.assertEqual((counts, samples), collect_arm(rows, REGISTRY, ("x", "y", "x"), "A", 73))

    def test_overlap_reordering_and_non_mondays(self):
        for cfg in [
            dict(CONFIG, test_weeks=[WEEKS[-1]]),
            dict(CONFIG, train_weeks=WEEKS[:3] + [WEEKS[2]]),
            dict(CONFIG, train_weeks=WEEKS[:3] + ["2016-11-08"]),
            dict(CONFIG, train_weeks=WEEKS[::-1]),
        ]:
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                week_split(cfg)

    def test_validation_cannot_change_selection_low_support_emits_no_score_or_ids(self):
        a, b = ids("A", 1)[0], ids("B", 1)[0]

        class FakeDataset:
            def __init__(self):
                self.calls = []

            def verify(self, weeks):
                self.calls.append(("verify", weeks))

            def days(self, weeks):
                self.calls.append(("read", weeks))
                if weeks == WEEKS[:3]:
                    return [(a, "d", [sample_span("zxyxd")])]
                if len(weeks) == 1 and weeks[0] in WEEKS[:3]:
                    return [(a, "d", [sample_span("zxyxd")])]
                if weeks == WEEKS[3:]:
                    return [(b, "d", [sample_span("zbybd")] * 10)]
                raise AssertionError("Unexpected week")

        data = FakeDataset()
        result = diagnostic(data, REGISTRY, CONFIG)
        self.assertEqual(result["status"], "insufficient_support")
        self.assertEqual(result["support"]["validation"]["candidate_device_days"], 0)
        self.assertNotIn("comparison", result)
        self.assertNotIn('"x"', json.dumps(result))
        self.assertEqual(data.calls, [("verify", WEEKS[:3]), ("read", WEEKS[:3]),
                                      ("read", WEEKS[:3]), ("verify", WEEKS[3:]),
                                      ("read", WEEKS[3:]), *(("read", [w]) for w in WEEKS[:3])])

    def test_floor_accepts_twenty_days_and_rejects_too_few_dates_or_devices(self):
        def population(arm, devices, dates):
            return [(d, f"day-{i}", [sample_span("zxyxd")])
                    for d in ids(arm, devices) for i in range(dates)]

        ref = population("A", 5, 4)
        for devices, dates, expected in [(5, 4, "scored"), (10, 2, "insufficient_support"),
                                         (4, 5, "insufficient_support"), (6, 3, "insufficient_support")]:
            with self.subTest(devices=devices, dates=dates):
                dataset = Mock()
                dataset.days.side_effect = [ref, ref, population("B", devices, dates), [], [], []]
                with patch("crowd_simulation.retarget.validation_timing.evaluate_request",
                           return_value={"status": "scored"}) as compare:
                    result = diagnostic(dataset, REGISTRY, CONFIG)
                self.assertEqual(result["status"], expected)
                if expected == "scored":
                    request, *settings = compare.call_args.args
                    self.assertEqual(settings, [1, 500, 73, 31])
                    self.assertEqual(len(request["evaluation"]), 20)
                    self.assertEqual(result["slots"], ["L0", "L1", "L0"])
                    self.assertNotIn("durations_minutes", json.dumps(result))
                else:
                    compare.assert_not_called()

    def test_adjacent_training_weeks_known_shift_and_independent_pair_support(self):
        # Visit #2 is one bin longer in week two. Every projection's distance
        # is 5 * abs(the unit direction's second component).
        x = sample_span("zxyxd")
        y = [(ap, start + (i > 2), end + (i >= 2), flag)
             for i, (ap, start, end, flag) in enumerate(x)]
        a = ids("A", 5)
        def days(span):
            return [(d, f"day-{i}", [span]) for d in a for i in range(4)]
        dataset = Mock()
        dataset.days.side_effect = [days(x), days(y), days(y)[:19]]
        report = adjacent_training_weeks(dataset, REGISTRY, ("x", "y", "x"), WEEKS[:3])
        first, second = report["adjacent_pairs"]
        expected = 5 * sum(abs(v[1]) for v in unit_directions(3, count=500, seed=73)) / 500
        self.assertAlmostEqual(first["sliced_w1_min"], expected)
        self.assertEqual(second, {"weeks": WEEKS[1:3], "status": "insufficient_support",
                                  "sliced_w1_min": None})
        self.assertEqual(dataset.days.call_count, 3)
        self.assertEqual([s["retained_device_days"] for s in report["support"].values()], [20, 20, 19])
