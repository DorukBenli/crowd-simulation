import itertools
import random
import unittest
from collections import Counter, defaultdict

from crowd_simulation.retarget.link_evidence import DAY_BINS, WEEK_BINS, PairEvidence, build_evidence, validated_runs


def state(device, runs):
    dense = [None] * WEEK_BINS
    for start, end, ap in runs:
        dense[start:end] = [ap] * (end - start)
    cursor, encoded = 0, []
    for ap, group in itertools.groupby(dense):
        end = cursor + len(list(group))
        encoded.append([cursor, end, ap])
        cursor = end
    missing = dense.count(None)
    return {"id": device, "runs": encoded, "known_bins": WEEK_BINS - missing, "unknown_bins": missing}


def brute_pair(left, right):
    """Binwise overlap and chronological event matching, independent of the sparse index."""
    def expand(row):
        bins = [ap for start, end, ap in row["runs"] for _ in range(end - start)]
        moving = [r for r in row["runs"] if r[2] is not None and r[1] - r[0] >= 2]
        events = defaultdict(list)
        for (a, b) in zip(moving, moving[1:]):
            if b[0] - a[1] <= 2 and a[2] != b[2]:
                events[b[0] // DAY_BINS, a[2], b[2]].append(b[0])
        return bins, events

    x, y = expand(left), expand(right)
    jointly_seen = [(i, a == b) for i, (a, b) in enumerate(zip(x[0], y[0]))
                    if a is not None and b is not None]
    totals_x, totals_y, matched = Counter(), Counter(), Counter()
    for key in x[1].keys() | y[1].keys():
        day = key[0]
        a, b = x[1][key], y[1][key]
        totals_x[day] += len(a)
        totals_y[day] += len(b)
        i = j = 0
        while i < len(a) and j < len(b):
            if a[i] < b[j] - 1:
                i += 1
            elif b[j] < a[i] - 1:
                j += 1
            else:
                matched[day] += 1
                i += 1
                j += 1
    count = sum(matched.values())
    if count:
        return PairEvidence(left["id"], right["id"], len(jointly_seen),
                            sum(equal for _, equal in jointly_seen),
                            len({i // DAY_BINS for i, _ in jointly_seen}), count,
                            all(matched[d] == min(totals_x[d], totals_y[d]) for d in range(7)))


class LinkEvidenceTests(unittest.TestCase):
    def test_all_fitting_weeks_contribute_including_stationary_and_unmatched_days(self):
        left = state("a", [(0, 4, "X"), (5, 8, "Y"), (20, 30, "Z")])
        right = state("b", [(0, 5, "X"), (6, 8, "Y"), (20, 30, "Z")])
        # The second week has two jointly known days, one entirely apart.
        left2 = state("a", [(8, 12, "X"), (288, 292, "Z")])
        right2 = state("b", [(8, 12, "W"), (288, 292, "Z")])
        weeks = [("2016-10-17", [left, right, state("silent", [])]),
                 ("2016-10-31", [right2, left2])]
        devices, evidence = build_evidence(weeks)
        self.assertEqual(devices, {"a", "b", "silent"})
        self.assertEqual(evidence, [PairEvidence("a", "b", 24, 20, 3, 1, True)])
        self.assertEqual(evidence[0].apart_bins, 4)
        self.assertEqual(build_evidence((d, reversed(rows)) for d, rows in reversed(weeks)),
                         (devices, evidence))

    def test_unmatched_mutually_active_day_and_asymmetric_sleep(self):
        def route(device, other=None):
            runs = [(0, 4, "A"), (4, 8, "B"), (8, 12, "C")]
            if other:
                runs.extend([(288, 292, "X"), (292, 296, other)])
            return state(device, runs)
        _, edges = build_evidence([("2016-10-17", [route("a", "Y"), route("b", "Z"),
                                                   state("c", [(0, 4, "A"), (4, 8, "B")])])])
        a_b, a_c, _ = edges
        self.assertEqual(a_b.matched_handoffs, 2)
        self.assertFalse(a_b.consistent)
        self.assertEqual(a_c.matched_handoffs, 1)
        self.assertTrue(a_c.consistent)

    def test_handoff_gap_direction_and_calendar_boundaries(self):
        common = [(0, 4, "A"), (6, 10, "B")]
        def pair(right):
            return build_evidence([("2016-10-17", [state("a", common), state("b", right)])])[1]
        self.assertEqual(len(pair([(0, 4, "A"), (6, 10, "B")])), 1)
        self.assertEqual(pair([(0, 3, "A"), (6, 10, "B")]), [])
        self.assertEqual(pair([(0, 6, "A"), (8, 12, "B")]), [])
        self.assertEqual(pair([(0, 4, "B"), (6, 10, "A")]), [])
        self.assertEqual(pair([(4, 5, "A"), (6, 10, "B")]), [])
        _, edges = build_evidence([("2016-10-17", [state("a", [(280, 287, "A"), (287, 295, "B")]),
                                                  state("b", [(280, 288, "A"), (288, 296, "B")])])])
        self.assertEqual(edges, [])
        _, edges = build_evidence([("2016-10-17", [state("a", common)]),
                                   ("2016-10-24", [state("b", common)])])
        self.assertEqual(edges, [])

    def test_random_dense_reference_agrees_with_rle_and_sparse_matching(self):
        for seed in range(3):
            rng = random.Random(seed)
            rows = []
            for device in "abcdefgh":
                runs = []
                for day in range(3):
                    t = DAY_BINS * day
                    for _ in range(18):
                        length = rng.randint(1, 6)
                        runs.append((t, t + length, rng.choice(("A", "B", "C", None))))
                        t += length
                rows.append(state(device, runs))
            expected = [edge for a, b in itertools.combinations(rows, 2)
                        if (edge := brute_pair(a, b)) is not None]
            _, actual = build_evidence([("2016-10-17", rows)])
            self.assertEqual(expected, actual)

    def test_duplicate_weeks_or_rows_and_invalid_partitions(self):
        ok = state("a", [])
        for weeks in ([], [("2016-10-18", [])], [("2016-10-17", [])] * 2,
                      [("2016-10-17", [ok, ok])]):
            with self.subTest(weeks=weeks), self.assertRaises(ValueError):
                build_evidence(weeks)
        for change in ({"known_bins": 2}, {"unknown_bins": None}, {"id": ""},
                       {"runs": [[True, WEEK_BINS, None]]}, {"runs": [[0, 1, None]]},
                       {"runs": [[0, 1, None], [1, WEEK_BINS, None]]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validated_runs({**ok, **change})


if __name__ == "__main__":
    unittest.main()
