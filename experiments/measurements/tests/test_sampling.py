import unittest

import numpy as np

from experiments.e1.metrics import fixed_support_jsd
from experiments.measurements.sampling import count_vector, jsd_rows, point_samples, subsamples


class SamplingTests(unittest.TestCase):
    def test_boolean_sizes_rejected_even_on_full_histogram(self):
        for bad in (True, False, np.bool_(True)):
            for n, repeats in ((bad, 2), (1, bad)):
                with self.subTest(n=n, repeats=repeats), self.assertRaises(ValueError):
                    subsamples([1, 0], n, repeats, np.random.default_rng(7))

    def test_numpy_integer_streams_match_native_integers(self):
        expected = point_samples([12, 8], 9, 10, 701, "A", 17, (43, 73))
        actual = point_samples([12, 8], np.int32(9), np.int64(10), np.int64(701),
                               "A", np.int64(17), (np.uint32(43), np.int32(73)))
        np.testing.assert_array_equal(actual, expected)
        with self.assertRaises(TypeError):
            point_samples([12, 8], 9, 10, 701, object())

    def test_without_replacement_and_replay(self):
        counts = [9, 0, 13, 2]
        sample = point_samples(counts, 12, 500, 701, "FENS", "A")
        np.testing.assert_array_equal(sample.sum(axis=1), 12)
        self.assertTrue(np.all((sample <= counts) & (sample >= 0)))
        self.assertFalse(np.array_equal(sample, point_samples(counts, 12, 500, 701, "FENS", "B")))
        np.testing.assert_array_equal(sample, point_samples(counts, 12, 500, 701, "FENS", "A"))
        np.testing.assert_array_equal(point_samples(counts, 24, 2, 1), [counts, counts])
        np.testing.assert_allclose(sample.mean(axis=0), np.array(counts) / 2, atol=0.15)

    def test_mass_and_frozen_support_including_absent_keys(self):
        support = ["a", "b", "c", "d"]
        left, right = {"a": 5, "x": 2, "y": 1}, {"b": 3, "x": 1}
        x, y = (count_vector(c, support) for c in (left, right))
        np.testing.assert_array_equal(x, [5, 0, 0, 0, 3])
        for s in (0, 1e-6, 0.01):
            expected = fixed_support_jsd(left, right, support, smoothing=s)["value"]
            np.testing.assert_allclose(jsd_rows([x, x], [y, x], s), [expected, 0], atol=1e-14)

    def test_missing_or_impossible_draws_cannot_be_upsampled(self):
        for counts, n in (([2, 1], 4), ([0, 0], 0), ([1.5, 2.5], 2), ([-1, 5], 3)):
            with self.assertRaises(ValueError):
                subsamples(counts, n, 1, np.random.default_rng(0))
        with self.assertRaises(ValueError):
            jsd_rows([[1]], [[0]])
        with self.assertRaises(ValueError):
            count_vector({"a": 1}, ["a", "a"])
