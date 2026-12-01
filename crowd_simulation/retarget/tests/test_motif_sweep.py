from datetime import date, timedelta
import json
import unittest

from crowd_simulation.retarget.identity import partition
from crowd_simulation.retarget.motif_sweep import _rank_training, _sample, sweep


FIT = ["2016-10-17", "2016-10-24", "2016-10-31"]
VALID = "2016-11-07"
CONFIG = {"train_weeks": FIT + [VALID], "test_weeks": ["2016-11-14", "2016-11-21"]}
REGISTRY = {"ap_map": {k: k for k in "abcdef"},
            "places": {k: {"building": "building-private", "place_type": "classroom"} for k in "abcdef"}}
ROUTE = ("a", "b", "a")
OTHER = ("c", "d", "c")
UNSEEN = ("d", "a", "d")


def histories(week, arm, routes, *, n=5, dates=4, salt="id"):
    ids = [f"{salt}-{i}" for i in range(1000) if partition(f"{salt}-{i}") == arm][:n]
    for person in ids:
        for day in range(dates):
            spans = []
            for route in routes:
                pos, events = 0, []
                for i, ap in enumerate(("e", *route, "f")):
                    end = pos + 2 + (day + i) % 3
                    events.append((ap, pos, end, i in (0, 4)))
                    pos = end
                spans.append(events)
            yield person, (date.fromisoformat(week) + timedelta(days=day)).isoformat(), spans


class TinyDataset:
    def __init__(self, data):
        self.data = data
        self.calls = []

    def verify(self, weeks):
        self.calls.append(("verify", list(weeks)))

    def days(self, weeks):
        self.calls.append(("days", list(weeks)))
        for week in weeks:
            yield from self.data.get(week, ())


class MotifSweepTests(unittest.TestCase):
    def test_train_eligibility_requires_independent_days_people_dates_and_censoring(self):
        rows = list(histories(FIT[0], "A", [ROUTE, ROUTE]))
        ranked, n = _rank_training(rows, REGISTRY)
        self.assertEqual((ranked, n), ([ROUTE], 1))
        for insufficient in [rows[:-1], list(histories(FIT[0], "A", [ROUTE], n=4, dates=5)),
                             list(histories(FIT[0], "A", [ROUTE], n=10, dates=2)),
                             list(histories(FIT[0], "B", [ROUTE]))]:
            self.assertFalse(_rank_training(insufficient, REGISTRY)[0])
        for _, _, spans in rows:
            for events in spans:
                events[1] = (*events[1][:3], True)
        self.assertEqual(_rank_training(rows, REGISTRY), ([], 0))

    def test_all_routes_and_validation_only_route_never_affects_selection(self):
        train = list(histories(FIT[0], "A", [OTHER, ROUTE, ROUTE]))
        # Second-ranked OTHER has only one complete validation identity-day.
        valid = list(histories(VALID, "B", [UNSEEN, ROUTE]))
        valid[0][2].append(list(histories(VALID, "B", [OTHER]))[0][2][0])
        data = TinyDataset({FIT[0]: train, VALID: valid})
        result = sweep(data, REGISTRY, CONFIG)
        self.assertEqual(data.calls, [("verify", FIT), ("days", FIT), ("days", FIT),
                                      ("verify", [VALID]), ("days", [VALID])])
        self.assertTrue(result["all_training_eligible_selected"])
        self.assertEqual(result["training_eligible"], 2)
        self.assertEqual(result["statuses"]["validation_below_retained_support"], 1)
        self.assertEqual(result["scored"], 1)
        only = result["rows"][0]
        self.assertEqual(only["fit_rank"], 1)
        self.assertEqual(only["reference"]["complete_days"], 20)
        self.assertEqual(only["scores"]["largest_change_to_any_stop_marginal_min"], 0)
        self.assertNotIn("building-private", json.dumps(result))
        self.assertNotIn('"a"', json.dumps(result))
        self.assertNotIn("id-", json.dumps(result))
        partial = sweep(data, REGISTRY, CONFIG, limit=1)
        self.assertFalse(partial["all_training_eligible_selected"])
        self.assertEqual(result["rows"], partial["rows"])

    def test_reservoir_cap_reproducible_and_independent_across_routes(self):
        rows = list(histories(FIT[0], "A", [ROUTE, OTHER], n=40, dates=5))
        pools = _sample(rows, REGISTRY, "A", (ROUTE, OTHER))
        self.assertEqual(pools[ROUTE].support()["complete_days"], 200)
        self.assertEqual(len(pools[ROUTE].sample), 128)
        self.assertEqual(pools[ROUTE].sample, _sample(rows, REGISTRY, "A", (ROUTE,))[ROUTE].sample)
        self.assertNotEqual(pools[ROUTE].sample, pools[OTHER].sample)
        self.assertEqual(len({(p, d) for p, d, _ in pools[ROUTE].sample}), 128)

    def test_no_eligible_route_skips_validation(self):
        data = TinyDataset({})
        result = sweep(data, REGISTRY, CONFIG)
        self.assertEqual(data.calls, [("verify", FIT), ("days", FIT)])
        self.assertEqual(result["scored"], 0)
        self.assertIsNone(result["median_route_penalty_min"])
        with self.assertRaises(ValueError):
            sweep(data, REGISTRY, CONFIG, limit=0)


if __name__ == "__main__":
    unittest.main()
