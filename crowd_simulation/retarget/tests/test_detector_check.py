import json
import unittest

from crowd_simulation.retarget.detector_check import detector_check


WEEK = "2016-10-17"
AP_ONE = "private-first-ap"
AP_TWO = "private-second-ap"


def row(device, runs):
    known = sum(b - a for a, b, ap in runs if ap is not None)
    return {"id": device, "runs": runs, "known_bins": known, "unknown_bins": 2016 - known}


class Week:
    def __init__(self, rows):
        self.records = rows
        self.reads = []

    def rows(self, week):
        self.reads.append(week)
        if week != WEEK:
            raise ValueError("Unexpected week")
        return iter(self.records)


class DetectorCheckTests(unittest.TestCase):
    def test_known_duplicates_and_asymmetric_unchanged_controls(self):
        track = []
        for day in range(7):
            t = 288 * day
            track.extend([[t, t + 6, AP_ONE], [t + 6, t + 12, AP_TWO],
                          [t + 12, t + 18, AP_ONE], [t + 18, t + 288, None]])
        rows = [row("private-a", track), row("private-b", track),
                row("private-c", [[0, 2016, "x"]]), row("private-d", [[0, 2016, "y"]])]
        mapping = {r["id"]: r["id"] for r in rows}
        mapping["private-b"] = "private-a"
        data = Week(rows)
        result = detector_check(data, mapping, WEEK)
        self.assertEqual(data.reads, [WEEK, WEEK])
        self.assertEqual(result, detector_check(Week(list(reversed(rows))), mapping, WEEK))
        self.assertEqual(result["status"], "scored")
        self.assertEqual(result["selection"]["singleton_controls"], 2)
        for method in ("movement", "recurrence"):
            self.assertEqual(result["before"][method]["snapshot_sizes"], {2: 21})
            self.assertEqual(result["before"][method]["tracks"], 7)
            self.assertEqual(result["after"][method]["half_hour_snapshots"], 0)
        self.assertEqual(result["after"]["unchanged_input_traces"], 3)
        self.assertNotIn("private-", json.dumps(result))

    def test_short_conflict_residue_resuppressed_only_for_detector(self):
        rows = [
            row("a", [[0, 4, AP_ONE], [4, 7, AP_TWO], [7, 2016, None]]),
            row("b", [[0, 3, AP_TWO], [3, 2016, None]]),
            row("c", [[0, 2016, "x"]]), row("d", [[0, 2016, "y"]]),
        ]
        result = detector_check(Week(rows), {"a": "a", "b": "a", "c": "c", "d": "d"}, WEEK)
        self.assertEqual(result["before"]["short_bins_suppressed"], 0)
        self.assertEqual(result["after"]["short_bins_suppressed"], 1)
        self.assertEqual(result["after"]["unchanged_input_traces"], 2)
        for arm in ("before", "after"):
            for method in ("recurrence", "movement"):
                self.assertEqual(result[arm][method]["half_hour_snapshots"], 0)

    def test_unavailable_or_unbalanced_linked_population_has_no_scores(self):
        rows = [row("a", [[0, 2016, AP_ONE]]), row("b", [[0, 2016, None]])]
        result = detector_check(Week(rows), {"a": "a", "b": "a"}, WEEK)
        self.assertEqual(result["status"], "not_applicable")
        self.assertEqual(result["reason"], "no_fitted_group_with_two_members_present")
        self.assertNotIn("before", result)
        rows[1] = row("b", [[0, 2016, AP_TWO]])
        result = detector_check(Week(rows), {"a": "a", "b": "a"}, WEEK)
        self.assertEqual(result["status"], "not_applicable")
        self.assertEqual(result["reason"], "insufficient_singleton_controls")
        self.assertNotIn("after", result)


if __name__ == "__main__":
    unittest.main()
