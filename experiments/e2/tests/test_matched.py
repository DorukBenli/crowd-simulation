import unittest
from unittest.mock import patch
import numpy as np
from scipy.sparse import csr_matrix
from experiments.e2 import groups, individual, runner
from experiments.e2.individual import _matrix
from experiments.e2.tests.test_e2_groups import record
from experiments.measurements.sampling import jsd_rows


class MatchedTests(unittest.TestCase):
    def test_test_volume_and_categories_cannot_change_the_reference(self):
        control = (np.array([12, 8]), np.array([2, 8]))

        def score(test):
            return runner._matched_jsd([(np.array([9, 12]), np.array(test)), control],
                                       "individual", ("A", "week"))

        n, values = score([10, 5])
        self.assertEqual(n, 9)
        self.assertEqual(score([0, 1]), (9, [None, values[1]]))
        self.assertEqual(score([33, 40])[1][1], values[1])
        self.assertEqual(runner._matched_jsd([control], "individual", ()), (0, [None]))

    def test_training_or_test_shortfall_is_classified(self):
        fold = dict(train_arm="A", test_arm="B", train_weeks=["w1"], test_week="w2",
                    controls=[dict(train_weeks=["w0"], test_week="w1")])

        def data_for(a, b):
            return {('A', 'w1'): (['a'], [('motif', 'x')], csr_matrix([[a]])),
                    ('B', 'w2'): (['b'], [('motif', 'x')], csr_matrix([[b]])),
                    ('A', 'w0'): (['a'], [('motif', 'x')], csr_matrix([[120]])),
                    ('B', 'w1'): (['b'], [('motif', 'x')], csr_matrix([[100]]))}

        prior = {'individual': {'reference': {'motif_shape_jsd':
                  dict(distance=0, d_real=1, ratio=0)}}}
        fake = dict(metrics={'motif_shape_jsd': 0.2}, intervals={'motif_shape_jsd': None},
                    support={'bootstrap_valid': {'motif_shape_jsd': 0}})
        with patch.object(runner.individual, 'compare', return_value=fake):
            for a, b in [(50, 100), (100, 50)]:
                row = list(runner._matched_rows(data_for(a, b), 'individual', fold, prior, 0))[0]
                self.assertEqual(row['sample_count'], 90)
                self.assertEqual(row['unavailable_reason'], 'insufficient_windows')

    def test_group_subsamples_exclude_all_other(self):
        counts = [(np.array([1, 99]), np.array([20, 80])),
                  (np.array([10, 90]), np.array([10, 90]))]
        left = np.array([[0, 90], [1, 89]])
        right = np.array([[18, 72], [11, 79]])
        with patch.object(runner, 'point_samples', side_effect=[left, right, left, right]):
            n, values = runner._matched_jsd(counts, 'groups', ())
        self.assertEqual(n, 90)
        self.assertEqual(values[0], float(jsd_rows(left[1:], right[1:], 0).mean()))
        all_other = np.array([[0, 90], [0, 90]])
        with patch.object(runner, 'point_samples', side_effect=[all_other, right, left, right]):
            self.assertIsNone(runner._matched_jsd(counts, 'groups', ())[1][0])
        # When no draw is skipped, preserve the previous mean exactly.
        known = np.array([[1, 89], [2, 88]])
        with patch.object(runner, 'point_samples', side_effect=[known, right, known, right]):
            self.assertEqual(runner._matched_jsd(counts, 'groups', ())[1][0],
                             float(jsd_rows(known, right, 0).mean()))

    def test_invalid_vocabularies_and_matched_counts(self):
        for draws in (True, -1, 1.5):
            with self.assertRaises(ValueError):
                groups.compare({}, [], [], draws=draws, seed=1)
        for vocabulary in [['__OOV__'], ['x', 'x']]:
            with self.assertRaises(ValueError):
                individual.compare({}, [], [], draws=0, seed=1, motif_vocabulary=vocabulary)
        for vocabulary in [['__other__'], ['x', 'x']]:
            with self.assertRaises(ValueError):
                groups.compare({}, [], [], draws=0, seed=1, sequence_vocabulary=vocabulary)
        for count in [0, -1, True, False, 1.0, np.float64(1), '1']:
            with self.subTest(count=count), self.assertRaises(ValueError):
                individual.compare({}, [], [], draws=0, seed=1, matched_count=count)
        for count in [1, np.int64(1)]:
            result = individual.compare({}, [], [], draws=0, seed=1, matched_count=count)
            self.assertEqual(result['support']['matched_valid'], 0)

    def test_calendar_and_directions(self):
        weeks = runner.CONFIG['weeks']
        folds = runner.matched_design(weeks)
        self.assertEqual([len(f['controls']) for f in folds], [1, 1, 2, 2, 3, 3])
        for a, b in zip(folds[::2], folds[1::2]):
            self.assertEqual((a["train_arm"], a["test_arm"]), ("A", "B"))
            self.assertEqual((b["train_arm"], b["test_arm"]), ("B", "A"))
            self.assertEqual(a['train_weeks'], b['train_weeks'])
            self.assertEqual(a['controls'], b['controls'])
            for part in [a, *a["controls"]]:
                index = weeks.index(part["test_week"])
                self.assertEqual(part["train_weeks"], weeks[index-2:index])
            for c in a['controls']:
                self.assertLess(c['test_week'], a['test_week'])
                self.assertNotIn(c['test_week'], c['train_weeks'])

    def test_fixed_vocabulary_and_other(self):
        data = {('A', 'w'): (['x'], [('motif', 'known')], csr_matrix([[3]])),
                ('B', 'w'): (['y'], [('motif', 'new')], csr_matrix([[2]]))}
        vocab = runner._vocabulary(data, 'individual', [('A', 'w')])
        np.testing.assert_array_equal(runner._counts(data, 'individual', [('A', 'w')], vocab), [3, 0])
        np.testing.assert_array_equal(runner._counts(data, 'individual', [('B', 'w')], vocab), [0, 2])
        group = {('A', 'w'): [{'seq': 'known'}] * 5, ('B', 'w'): [{'seq': 'new'}]}
        vocab = runner._vocabulary(group, 'groups', [('A', 'w')])
        np.testing.assert_array_equal(runner._counts(group, 'groups', [('B', 'w')], vocab), [0, 1])

    def test_bootstrap_keeps_absent_bins_and_coalesces_unseen_categories(self):
        left, right = ("A", "1"), ("B", "2")
        keys = [("motif", k) for k in ("known", "new", "rare")]
        data = {left: (["a"], keys, csr_matrix([[3, 0, 0]])),
                right: (["b"], keys, csr_matrix([[0, 1, 2]]))}
        result = individual.compare(data, [left], [right], draws=5, seed=7,
                                    motif_vocabulary=["known", "absent"], matched_count=2)
        expected = jsd_rows([[3, 0, 0]], [[0, 0, 3]])[0]
        self.assertAlmostEqual(result["metrics"]["motif_shape_jsd"], expected)
        np.testing.assert_allclose(result["intervals"]["motif_shape_jsd"], [expected, expected])
        np.testing.assert_allclose(result["support"]["matched_interval"], [expected, expected])

    def test_group_control_cannot_refit_sequence_categories(self):
        # A four-instance sequence would be collapsed if the control fit its own vocabulary.
        left = [groups._record(record("w1", i, ["x", "y"])) for i in range(4)]
        right = [groups._record(record("w2", i, ["u", "v"], place="other")) for i in range(6)]
        data = {("A", "w1"): left, ("B", "w2"): right}
        args = (data, [("A", "w1")], [("B", "w2")])
        self.assertIsNone(groups.compare(*args, draws=0, seed=7)["metrics"]["sequence_jsd"])
        fixed = groups.compare(*args, draws=10, seed=7, sequence_vocabulary=[left[0]["seq"]])
        self.assertEqual(fixed["intervals"]["sequence_jsd"], [1, 1])

    def test_device_history_is_one_bootstrap_unit(self):
        key = ('motif', 'known')
        data = {('A', 'w1'): (['one', 'two'], [key], csr_matrix([[1], [2]])),
                ('A', 'w2'): (['one', 'two'], [key], csr_matrix([[10], [20]]))}
        matrix, ids = _matrix(data, [('A', 'w1'), ('A', 'w2')], {key: 0})
        self.assertEqual(ids, [('A', 'one'), ('A', 'two')])
        np.testing.assert_array_equal(matrix.toarray().ravel(), [11, 22])
        # Multiplicity two applies to the entire concatenated history.
        np.testing.assert_array_equal(np.array([2, 0]) @ matrix, [22])


if __name__ == '__main__':
    unittest.main()
