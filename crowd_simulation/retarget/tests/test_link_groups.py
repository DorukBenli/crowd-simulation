import itertools
import unittest
from types import SimpleNamespace

from crowd_simulation.retarget.link_groups import group_devices, merge_week


def edge(left, right, **kwargs):
    fields = dict(joint_bins=200, same_bins=200, days=10, matched_handoffs=4, consistent=True)
    fields.update(kwargs)
    return SimpleNamespace(left=left, right=right, **fields)


def row(device, runs):
    known = sum(b - a for a, b, ap in runs if ap is not None)
    return {"id": device, "runs": runs, "known_bins": known, "unknown_bins": 2016 - known}


class GroupDeviceTests(unittest.TestCase):
    def test_pair_must_pass_each_gate(self):
        separated = {"a": "a", "b": "b"}
        self.assertEqual(group_devices("ab", [edge("a", "b", same_bins=196, days=5)]),
                         {"a": "a", "b": "a"})
        for failed in ({"joint_bins": 199, "same_bins": 199}, {"days": 4}, {"same_bins": 195},
                       {"matched_handoffs": 0}, {"consistent": False}):
            with self.subTest(failed):
                self.assertEqual(group_devices("ab", [edge("a", "b", **failed)]), separated)
        self.assertEqual(group_devices("ab", [edge("a", "b", same_bins=196)],
                                       min_colocation=0.99), separated)

    def test_stronger_edge_wins_in_nonclique_chain(self):
        edges = [edge("a", "b", days=7), edge("c", "b", days=10)]
        expected = {"a": "a", "b": "b", "c": "b", "d": "d"}
        self.assertEqual(group_devices("abcd", edges), expected)
        self.assertEqual(group_devices(reversed("abcd"), reversed(edges)), expected)

    def test_equal_score_shared_office_is_capped_and_deterministic(self):
        clique = [edge(v, u) for u, v in itertools.combinations("abcde", 2)]
        expected = {"a": "a", "b": "a", "c": "a", "d": "d", "e": "d"}
        self.assertEqual(group_devices("abcde", clique), expected)
        self.assertEqual(group_devices("edcba", reversed(clique)), expected)
        # At a static desk the same co-location evidence alone supplies no link.
        stationary = [edge(u, v, matched_handoffs=0) for u, v in itertools.combinations("abcde", 2)]
        self.assertEqual(group_devices("abcde", stationary), dict(zip("abcde", "abcde")))

    def test_bad_threshold_or_unknown_endpoint(self):
        for options in (dict(min_bins=0), dict(min_days=1.5), dict(min_colocation=1.2),
                        dict(max_apart=-0.1)):
            with self.subTest(options), self.assertRaises(ValueError):
                group_devices("ab", [], **options)
        for pair in (edge("a", "z"), edge("a", "a")):
            with self.assertRaises(ValueError):
                group_devices("ab", [pair])


class MergeWeekTests(unittest.TestCase):
    def test_union_conflict_and_unknowns(self):
        a = row("a", [[0, 4, "X"], [4, 9, None], [9, 2016, "Z"]])
        b = row("b", [[0, 2, None], [2, 6, "Y"], [6, 10, None], [10, 2016, "Z"]])
        c = row("c", [[0, 4, "X"], [4, 2016, None]])
        expected = row("a", [[0, 2, "X"], [2, 4, None], [4, 6, "Y"],
                             [6, 9, None], [9, 2016, "Z"]])
        for order in itertools.permutations((a, b, c)):
            with self.subTest(order=[r["id"] for r in order]):
                self.assertEqual(list(merge_week(order, dict.fromkeys("abc", "a"))), [expected])

    def test_representative_absent_and_unseen_singletons(self):
        b = row("b", [[0, 2016, "X"]])
        d = row("d", [[0, 2016, None]])
        mapping = {"a": "a", "b": "a", "c": "c"}
        self.assertEqual(list(merge_week([d, b], mapping)),
                         [row("a", [[0, 2016, "X"]]), d])
        self.assertNotIn("d", mapping)
        self.assertEqual(list(merge_week([], mapping)), [])

    def test_rejects_broken_states_duplicate_rows_and_indirect_maps(self):
        a = row("a", [[0, 2016, None]])
        for rows, mapping in (([row("a", [[1, 2016, None]])], {}), ([a, a], {}),
                              ([a], {"a": "b", "b": "c", "c": "c"}),
                              ([row(k, [[0, 2016, None]]) for k in "abcd"], dict.fromkeys("abcd", "a"))):
            with self.subTest(mapping=mapping), self.assertRaises(ValueError):
                list(merge_week(rows, mapping))


if __name__ == "__main__":
    unittest.main()
