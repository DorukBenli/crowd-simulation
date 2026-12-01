import math
import random
import unittest

from crowd_simulation.retarget.timing import marginal_w1, shuffle_stop, sliced_w1, unit_directions


class TimingMetricTests(unittest.TestCase):
    def test_unequal_sizes_integrate_quantile_steps(self):
        left = [(0, 1), (6, 1)]
        right = [(1, 1), (4, 1), (4, 1)]
        # First-coordinate distances on sixths of quantile mass: 1, 1, 4, 2, 2, 2.
        self.assertEqual(marginal_w1(left, right), (2, 0))
        self.assertEqual(sliced_w1(left, right, [(1, 0), (0, -1)]), 1)
        self.assertEqual(sliced_w1(right, left, [(1, 0), (0, -1)]), 1)

    def test_known_dependence_with_identical_marginals(self):
        aligned = [(0, 0), (2, 2)]
        crossed = [(0, 2), (2, 0)]
        self.assertEqual(marginal_w1(aligned, crossed), (0, 0))
        self.assertEqual(sliced_w1(aligned, crossed, [(1, 0), (0, 1)]), 0)
        # On the positive diagonal one distribution collapses to a single point.
        diagonal = (math.sqrt(0.5), math.sqrt(0.5))
        self.assertAlmostEqual(sliced_w1(aligned, crossed, [diagonal]), math.sqrt(2))

    def test_one_dimensional_sliced_equals_ordinary_w1(self):
        left = [(0,), (4,), (4,)]
        right = [(1,), (5,), (6,), (6,)]
        directions = unit_directions(1, count=40, seed=7)
        self.assertAlmostEqual(sliced_w1(left, right, directions), marginal_w1(left, right)[0])

    def test_invariance_to_row_order_and_replication(self):
        original = [(0.5, 2, 8), (0, 3, 3), (1, 1, 4)]
        replicated = list(reversed(original)) * 3
        directions = unit_directions(3, count=48, seed=19)
        self.assertEqual(sliced_w1(original, replicated, directions), 0)
        self.assertEqual(marginal_w1(original, replicated), (0, 0, 0))

    def test_directions_count_seed_and_unit_norm(self):
        before = random.getstate()
        directions = unit_directions(4, seed=391)
        self.assertEqual(len(directions), 500)
        for direction in directions:
            self.assertEqual(len(direction), 4)
            self.assertAlmostEqual(math.hypot(*direction), 1)
        self.assertEqual(directions, unit_directions(4, seed=391))
        self.assertNotEqual(directions, unit_directions(4, seed=392))
        self.assertEqual(random.getstate(), before)

    def test_exact_w1_against_discrete_cdf_oracle(self):
        rng = random.Random(3)
        for n, m in [(1, 5), (5, 3), (6, 3), (13, 11), (7, 7)]:
            x = [rng.randrange(12) for _ in range(n)]
            y = [rng.randrange(12) for _ in range(m)]
            # Integral of |F-G| over the twelve unit bins of the integer support.
            expected = sum(
                abs(sum(a <= t for a in x) / n - sum(b <= t for b in y) / m)
                for t in range(12)
            )
            self.assertAlmostEqual(marginal_w1(zip(x), zip(y))[0], expected)

    def test_rejects_invalid_durations_and_projections(self):
        for sample in [[], [()], [1, 2], [(1, 2), (3,)], [(True,)], [("4",)],
                       [(float("nan"),)], [(float("inf"),)], [(-1,)]]:
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                marginal_w1(sample, [(1,)])
        with self.assertRaisesRegex(ValueError, "same dimension"):
            marginal_w1([(1, 2)], [(3,)])
        for directions in [[], [(0, 0)], [(1, 1)], [(1,)], [(float("nan"), 0)]]:
            with self.subTest(directions=directions), self.assertRaises(ValueError):
                sliced_w1([(1, 2)], [(3, 4)], directions)
        for dim, count in [(0, 3), (2, -1), (True, 1), (1, 1.5)]:
            with self.subTest(dim=dim, count=count), self.assertRaises(ValueError):
                unit_directions(dim, count=count)


class ShuffleTests(unittest.TestCase):
    def test_changes_only_selected_stop_and_preserves_its_multiset(self):
        original = [[i // 3, i // 2, 20 - i] for i in range(16)]
        saved = [row.copy() for row in original]
        shuffled = shuffle_stop(original, 1, seed=493)
        self.assertEqual(original, saved)
        self.assertNotEqual([r[1] for r in shuffled], [r[1] for r in original])
        self.assertEqual([(r[0], r[2]) for r in original], [(r[0], r[2]) for r in shuffled])
        self.assertCountEqual([r[1] for r in original], [r[1] for r in shuffled])
        self.assertEqual(marginal_w1(original, shuffled), (0, 0, 0))
        self.assertEqual(shuffled, shuffle_stop(iter(original), 1, seed=493))

    def test_singleton_and_constant_columns_are_valid_permutations(self):
        self.assertEqual(shuffle_stop([(2, 3)], 0, seed=4), [(2, 3)])
        rows = [(2, 3), (2, 4), (2, 5)]
        self.assertEqual(shuffle_stop(rows, 0, seed=6), rows)

    def test_rejects_invalid_stop_and_incomplete_rows(self):
        for stop in [-1, 2, 0.5, True]:
            with self.subTest(stop=stop), self.assertRaises(ValueError):
                shuffle_stop([(1, 2)], stop, seed=3)
        for rows in [[], [(1, 2), (3, None)], [(1, 2), (3,)]]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                shuffle_stop(rows, 0, seed=5)


if __name__ == "__main__":
    unittest.main()
