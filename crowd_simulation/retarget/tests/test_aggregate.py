import random
import unittest

from crowd_simulation.retarget.observe.aggregate import iiit_counts, upc_counts
from crowd_simulation.retarget.observe.common import Stay


class AggregateObservationTests(unittest.TestCase):
    def test_upc_irregular_clocks_changes_of_ap_and_fractional_counts(self):
        mapping = {"desk": "AP1", "lobby": "AP1", "shop": "AP2", "outside": None}
        stays = [
            Stay("b", "desk", 4, 7),
            Stay("a", "shop", 5.5, 9),
            Stay("a", "lobby", 3, 5.5),
            Stay("c", "outside", 2, 11),
            Stay("a", "desk", 2.25, 5),
        ]
        rows = upc_counts(iter(stays), mapping, {
            "unused": [4], "AP2": [5.5, 5.25], "AP1": [7, 4, 5.5, 2.25, 0],
        }, devices_per_agent=1.5)
        self.assertEqual(rows, [
            {"unit_id": "AP1", "t_s": 0, "count": 0},
            {"unit_id": "AP1", "t_s": 2.25, "count": 1.5},
            {"unit_id": "AP1", "t_s": 4, "count": 3},
            {"unit_id": "AP1", "t_s": 5.5, "count": 1.5},
            {"unit_id": "AP1", "t_s": 7, "count": 0},
            {"unit_id": "AP2", "t_s": 5.25, "count": 0},
            {"unit_id": "AP2", "t_s": 5.5, "count": 1.5},
            {"unit_id": "unused", "t_s": 4, "count": 0},
        ])

    def test_iiit_maximum_of_ten_simultaneous_minute_counts(self):
        mapping = {"floor1": "library", "floor2": "library", "hall": "lecture"}
        stays = [
            Stay("a", "floor1", 0, 60),     # touches b, never concurrent
            Stay("b", "floor2", 60, 120),
            Stay("c", "floor1", 90, 119),   # between minute samples
            Stay("d", "floor1", 539, 600),  # final minute of first window
            Stay("e", "floor2", 540, 600),
            Stay("f", "floor1", 600, 606),  # belongs to next window
            Stay("g", "floor1", 599, 600),  # instantaneous spike is unobserved
            Stay("h", "hall", 120, 160),
        ]
        self.assertEqual(iiit_counts(stays, mapping, {
            "library": [600, 0], "lecture": [0], "unused": [1200],
        }, devices_per_agent=2), [
            {"unit_id": "lecture", "t_s": 0, "count": 2},
            {"unit_id": "library", "t_s": 0, "count": 4},
            {"unit_id": "library", "t_s": 600, "count": 2},
            {"unit_id": "unused", "t_s": 1200, "count": 0},
        ])

    def test_conflicting_units_rejected_even_if_not_queried(self):
        stays = [Stay("a", "r", 0, 50), Stay("a", "s", 25, 60)]
        for operator in [upc_counts, iiit_counts]:
            with self.subTest(operator=operator), self.assertRaisesRegex(ValueError, "overlapping"):
                operator(stays, {"r": "AP1", "s": "AP2"}, {"other": [0]})

    def test_nested_stays_and_uncovered_intervals(self):
        rows = upc_counts([
            Stay("a", "r", 2, 3), Stay("a", "r", 4, 5), Stay("a", "r", 0, 9),
            Stay("a", "uncovered", 0, 10),
        ], {"r": "unit", "uncovered": None}, {"unit": [1, 2.5, 3.5, 4, 6, 9]})
        self.assertEqual([row["count"] for row in rows], [1, 1, 1, 1, 1, 0])

    def test_iiit_rejects_misaligned_windows(self):
        for point in [60, 600.5, -1]:
            with self.subTest(point=point), self.assertRaisesRegex(ValueError, "600"):
                iiit_counts([], {}, {"library": [point]})

    def test_invalid_grid_and_duplicate_samples(self):
        for operator in [upc_counts, iiit_counts]:
            for grid in [[0], {"": [0]}, {"a": None}, {"a": "600"}, {"a": [True]},
                         {"a": [float("inf")]}, {"a": [float("nan")]}, {"a": [0, 0.0]}]:
                with self.subTest(operator=operator, grid=grid), self.assertRaises(ValueError):
                    operator([], {}, grid)
            self.assertEqual(operator([], {}, {"empty": []}), [])

    def test_invalid_scale_and_missing_mapping(self):
        for operator in [upc_counts, iiit_counts]:
            for scale in [0, -1, float("nan"), float("inf"), True, "1"]:
                with self.subTest(operator=operator, scale=scale), self.assertRaises(ValueError):
                    operator([], {}, {}, devices_per_agent=scale)
            with self.subTest(operator=operator), self.assertRaisesRegex(ValueError, "mapping"):
                operator([Stay("a", "missing", 0, 10)], {}, {})
            with self.subTest(operator=operator), self.assertRaisesRegex(ValueError, "scaled count"):
                operator([Stay("a", "r", 0, 10), Stay("b", "r", 0, 10)], {"r": "unit"},
                         {"unit": [0]}, devices_per_agent=1e308)

    def test_sweep_matches_direct_occupancy_on_synthetic_schedules(self):
        rng = random.Random(73)
        mapping = {"a": "east", "b": "east", "c": "west"}
        stays = []
        for agent in range(12):
            end = -600
            for _ in range(12):
                start = end + rng.randrange(30)
                end = start + rng.randrange(1, 180)
                stays.append(Stay(str(agent), rng.choice(list(mapping)), start, end))
        rng.shuffle(stays)

        def direct_count(unit, t):
            return len({s.agent_id for s in stays
                        if mapping[s.region_id] == unit and s.start_s <= t < s.end_s})

        grid = {unit: rng.sample(range(-900, 1800), 40) for unit in ("east", "west")}
        for row in upc_counts(stays, mapping, grid):
            self.assertEqual(row["count"], direct_count(row["unit_id"], row["t_s"]))
        for row in iiit_counts(stays, mapping, {"east": [-600, 0, 600], "west": [0, 1200]}):
            expected = max(direct_count(row["unit_id"], row["t_s"] + offset)
                           for offset in range(0, 600, 60))
            self.assertEqual(row["count"], expected)
