import unittest

from crowd_simulation.retarget.corridor_fixture import execute_corridor


class CorridorFixtureTests(unittest.TestCase):
    def test_fifo_by_arrival_not_input_order_with_stable_ties(self):
        # Ready at 6, 2, 2. Agents enter at 2 (row 1), 5 (row 2), 8 (row 0).
        rows = [(4, 1, 5), (0, 1, 5), (0, 1, 5)]
        arrival = execute_corridor(rows, [0, 0, 0], controller="arrival", door_interval_minutes=3)
        self.assertEqual(arrival.door_wait_minutes, [2, 0, 3])
        self.assertEqual(arrival.realised_rows, rows)
        self.assertEqual(arrival.departure_drift_minutes, [2, 0, 3])
        scheduled = execute_corridor(rows, [0, 0, 0], controller="scheduled", door_interval_minutes=3)
        self.assertEqual(scheduled.door_wait_minutes, [2, 0, 3])
        self.assertEqual(scheduled.realised_rows, [(4, 0, 4), (0, 1, 5), (0, 0, 3)])
        self.assertEqual(scheduled.departure_drift_minutes, [0, 0, 0])

    def test_delay_exceeding_all_remaining_dwells_carries_to_departure(self):
        result = execute_corridor([(1, 2, 3), (1, 2, 3)], [0, 0], controller="scheduled",
                                  door_interval_minutes=7, travel_minutes=(0, 0))
        self.assertEqual(result.realised_rows, [(1, 2, 3), (1, 0, 0)])
        self.assertEqual(result.departure_drift_minutes, [0, 2])

    def test_zero_or_uncontended_headway_preserves_durations_for_both_clocks(self):
        rows = [(0.5, 0, 1.25), (0.5, 2, 1.25)]
        for starts, interval in [([0, 10], 10), ([0, 0], 0)]:
            for controller in ("arrival", "scheduled"):
                result = execute_corridor(iter(rows), iter(starts), controller=controller,
                                          door_interval_minutes=interval, travel_minutes=(1.5, 2.25))
                self.assertEqual(result, (rows, [0, 0], [0, 0]))
        self.assertEqual(execute_corridor([], [], controller="arrival"), ([], [], []))

    def test_invalid_inputs(self):
        for kwargs in [
            {"rows": [(1, 2)]}, {"rows": [[1, float("nan"), 2]]}, {"rows": [[1, 2, -1]]},
            {"rows": [None]}, {"rows": [(True, 2, 3)]}, {"rows": None},
            {"start_minutes": []}, {"start_minutes": [float("inf")]}, {"start_minutes": [-1]},
            {"travel_minutes": [2]}, {"travel_minutes": [0, -1]}, {"travel_minutes": [0, True]},
            {"door_interval_minutes": float("nan")}, {"door_interval_minutes": -0.25},
            {"controller": "clock"}, {"rows": [[1e308, 1e308, 1e308]]},
        ]:
            arguments = dict(rows=[(1, 2, 3)], start_minutes=[0], controller="arrival")
            arguments.update(kwargs)
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                execute_corridor(**arguments)


if __name__ == "__main__":
    unittest.main()
