import unittest

from crowd_simulation.retarget.observe.common import Stay
from crowd_simulation.retarget.observe.sabanci import sabanci_states


WEEK = 604800
BINS = 2016


class SabanciObservationTests(unittest.TestCase):
    def test_three_minutes_in_each_of_two_bins_survives(self):
        rows = sabanci_states(
            [Stay("device", "room", 32.8, 180), Stay("device", "room", 300, 539.9)],
            {"room": "ap-a"},
        )
        self.assertEqual(rows, [{
            "id": "device", "known_bins": 2, "unknown_bins": 2014,
            "visited_aps": ["ap-a"], "runs": [[0, 2, "ap-a"], [2, BINS, None]],
        }])

    def test_two_minutes_and_isolated_five_minute_run_are_unknown(self):
        rows = sabanci_states(
            [Stay("device", "room", 0, 179.9), Stay("device", "room", 300, 600)],
            {"room": "ap-a"},
        )
        self.assertEqual(rows, [{
            "id": "device", "known_bins": 0, "unknown_bins": BINS,
            "visited_aps": [], "runs": [[0, BINS, None]],
        }])

    def test_conflict_invalidates_entire_bin_and_leaves_a_singleton(self):
        stays = [Stay("device", "west", 0, 1500), Stay("device", "east", 360, 420)]
        row, = sabanci_states(stays, {"west": "ap-a", "east": "ap-b"})
        # AP A covers all five bins. One minute of simultaneous B in bin 1
        # invalidates that bin, and the remaining isolated bin 0 is suppressed.
        self.assertEqual(row["runs"], [[0, 2, None], [2, 5, "ap-a"], [5, BINS, None]])
        self.assertEqual(row["visited_aps"], ["ap-a"])

    def test_multiple_subregions_at_one_ap_do_not_double_count_evidence(self):
        mapping = {"front": "ap-a", "back": "ap-a"}
        stays = [Stay("device", "front", 0, 120), Stay("device", "back", 0, 120),
                 Stay("device", "back", 300, 600)]
        row, = sabanci_states(stays, mapping)
        self.assertEqual(row["known_bins"], 0)
        stays.append(Stay("device", "front", 120, 180))
        row, = sabanci_states(reversed(stays), mapping)
        self.assertEqual(row["runs"], [[0, 2, "ap-a"], [2, BINS, None]])

    def test_ap_subregions_distinguish_handoffs_within_a_place(self):
        mapping = {"library-west": "ap-a", "library-east": "ap-b"}
        stays = [Stay("device", "library-west", 0, 720),
                 Stay("device", "library-east", 720, 1200)]
        row, = sabanci_states(stays, mapping)
        # In bin 2 the sequential AP stays have no overlap and AP B wins 3:2.
        self.assertEqual(row["runs"], [[0, 2, "ap-a"], [2, 4, "ap-b"], [4, BINS, None]])
        self.assertEqual(row["visited_aps"], ["ap-a", "ap-b"])

    def test_week_clipping_carry_in_carry_out_and_boundary_exclusion(self):
        mapping = {"room": "ap-a"}
        stays = [
            Stay("after", "room", 2 * WEEK, 2 * WEEK + 600),
            Stay("late", "room", 2 * WEEK - 600, 2 * WEEK + 600),
            Stay("before", "room", WEEK - 600, WEEK),
            Stay("early", "room", WEEK - 300, WEEK + 600),
        ]
        early, late = sabanci_states(stays, mapping, week_start_s=WEEK)
        self.assertEqual((early["id"], early["runs"]),
                         ("early", [[0, 2, "ap-a"], [2, BINS, None]]))
        self.assertEqual((late["id"], late["runs"]),
                         ("late", [[0, BINS - 2, None], [BINS - 2, BINS, "ap-a"]]))

    def test_uncovered_and_subminute_devices_retain_all_unknown_rows(self):
        rows = sabanci_states(
            [Stay("outside", "garden", 0, 900), Stay("short", "room", 10.1, 11.2)],
            {"room": "ap-a", "garden": None},
        )
        self.assertEqual([row["id"] for row in rows], ["outside", "short"])
        self.assertTrue(all(row["runs"] == [[0, BINS, None]] for row in rows))

    def test_missing_mapping_requires_explicit_coverage_decision(self):
        with self.assertRaises((KeyError, ValueError)):
            sabanci_states([Stay("device", "unknown", 0, 600)], {})

    def test_empty_input_and_week_alignment(self):
        self.assertEqual(sabanci_states([], {}, week_start_s=-WEEK), [])
        for start in (5, True, 0.0):
            with self.subTest(start=start), self.assertRaises(ValueError):
                sabanci_states([], {}, week_start_s=start)
