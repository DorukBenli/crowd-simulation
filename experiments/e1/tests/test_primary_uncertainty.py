import unittest

import numpy as np

from experiments.e1.uncertainty import compute_primary_contrasts_with_bootstrap


class PrimaryUncertaintyTests(unittest.TestCase):
    def test_primary_paired_identical_and_missing(self):
        occ = [0.0] * 288
        occ[1] = 2.0
        feat = {'motifs_all': {'a': 4, 'z': 2}, 'dwell_overall': {(30, False): 2}, 'occupancy_all': occ}
        real = dict(feat, devices=['d1', 'd2'], per_device_indiv={
            'd1': {('motif', 'a'): 2, ('dwell', 'overall', 30, False): 1},
            'd2': {('motif', 'a'): 2, ('motif', 'z'): 2, ('dwell', 'overall', 30, False): 1}},
            per_device_occ={'d1': {'all': np.array(occ)/2}, 'd2': {'all': np.array(occ)/2}})
        f = {'region':'R', 'eval_week':'w', 'train_arm':'A', 'eval_arm':'B', 'individual_support':['a'], 'real_feat':real,
             'seeds': {17: {'B2':feat, 'B4':feat, 'Ours-Individual':feat}, 43: {'B2':None, 'B4':None, 'Ours-Individual':feat}}}
        for count in (None, 2):
            out = compute_primary_contrasts_with_bootstrap([f], window_count=count, draws=20, repeats=4, inner_repeats=3)
            for name in ('motif','dwell','occupancy'):
                c = out['folds'][0]['contrasts'][name]
                self.assertEqual(c['point_delta'], 0)
                self.assertEqual(c['valid_seed_pairs'], 1)
                self.assertEqual(c['ci_95'], [0, 0])
                self.assertTrue(0 < c['valid_bootstrap_draws'] <= 20)
        out = compute_primary_contrasts_with_bootstrap([f], window_count=100, draws=5)
        self.assertIsNone(out['folds'][0]['contrasts']['motif']['point_delta'])
        self.assertEqual(out['pooled']['motif']['valid_bootstrap_draws'], 0)

    def test_distinct_seeds_are_paired_even_when_their_distances_differ(self):
        occ = [1] + [0] * 287
        real = dict(devices=['a'], occupancy_all=occ, per_device_occ={'a': {'all': occ}},
                    dwell_overall={(5, True): 1}, motifs_all={'x': 4},
                    per_device_indiv={'a': {('motif', 'x'): 4, ('dwell', 'overall', 5, True): 1}})
        seeds = {}
        for seed, t in ((17, 1), (43, 3), (73, 4)):
            sim = dict(occupancy_all=[0] * t + [1] + [0] * (287 - t),
                       dwell_overall={(5*t, True): 1}, motifs_all={'x': 4-t, 'y': t})
            seeds[seed] = {'B2': sim, 'B4': sim, 'Ours-Individual': sim}
        fold = dict(region='R', eval_week='w', train_arm='A', eval_arm='B',
                    individual_support=['x', 'y'], real_feat=real, seeds=seeds)
        result = compute_primary_contrasts_with_bootstrap([fold], draws=30, window_count=3)
        for comparison in result['pooled'].values():
            self.assertEqual(comparison['ci_95'], [0, 0])
            self.assertEqual(comparison['valid_bootstrap_draws'], 30)

    def test_known_dwell_and_occupancy_delta(self):
        real_occ = [0.0] * 288
        real_occ[0] = 1
        late_occ = [0.0] * 288
        late_occ[2] = 1
        real = {'devices': ['a'], 'motifs_all': {'x': 1},
                'dwell_overall': {(5, True): 1}, 'occupancy_all': real_occ,
                'per_device_indiv': {'a': {('motif', 'x'): 1, ('dwell', 'overall', 5, True): 1}},
                'per_device_occ': {'a': {'all': real_occ}}}
        individual = {'motifs_all': {'x': 1}, 'dwell_overall': {(5, True): 1}, 'occupancy_all': real_occ}
        baseline = {'motifs_all': {'x': 1}, 'dwell_overall': {(15, True): 1}, 'occupancy_all': late_occ}
        fold = {'region': 'R', 'eval_week': 'week', 'train_arm': 'A', 'eval_arm': 'B',
                'individual_support': ['x'], 'real_feat': real,
                'seeds': {1: {'B2': baseline, 'B4': baseline, 'Ours-Individual': individual}}}
        result = compute_primary_contrasts_with_bootstrap([fold], draws=10)
        for name in ('dwell', 'occupancy'):
            contrast = result['folds'][0]['contrasts'][name]
            self.assertAlmostEqual(contrast['point_delta'], 10)
            np.testing.assert_allclose(contrast['ci_95'], [10, 10])

    def test_missing_occupancy_is_rejected(self):
        real = {'devices': ['a'], 'motifs_all': {}, 'dwell_overall': {},
                'occupancy_all': [1] + [0] * 287, 'per_device_indiv': {}, 'per_device_occ': {}}
        fold = {'region': 'R', 'eval_week': 'w', 'train_arm': 'A', 'eval_arm': 'B',
                'individual_support': [], 'real_feat': real, 'seeds': {}}
        with self.assertRaisesRegex(ValueError, 'per-device occupancy'):
            compute_primary_contrasts_with_bootstrap([fold], draws=1)

    def test_shared_device_draws_cancel_across_regions(self):
        early = [0.0] * 288
        late = [0.0] * 288
        early[0] = 1
        late[2] = 1
        real = {'devices': ['a', 'b'], 'motifs_all': {'x': 2},
                'dwell_overall': {(5, True): 1, (15, True): 1},
                'occupancy_all': (np.array(early) + late).tolist(),
                'per_device_indiv': {'a': {('motif', 'x'): 1, ('dwell', 'overall', 5, True): 1},
                                     'b': {('motif', 'x'): 1, ('dwell', 'overall', 15, True): 1}},
                'per_device_occ': {'a': {'all': early}, 'b': {'all': late}}}
        low = {'motifs_all': {'x': 1}, 'dwell_overall': {(5, True): 1}, 'occupancy_all': early}
        high = {'motifs_all': {'x': 1}, 'dwell_overall': {(15, True): 1}, 'occupancy_all': late}
        def fold(region, week, baseline, individual):
            return {'region': region, 'eval_week': week, 'train_arm': 'A', 'eval_arm': 'B',
                    'individual_support': ['x'], 'real_feat': real,
                    'seeds': {1: {'B2': baseline, 'B4': baseline, 'Ours-Individual': individual}}}
        result = compute_primary_contrasts_with_bootstrap(
            [fold('R1', 'w1', low, high), fold('R2', 'w2', high, low)], draws=40)
        for name in ('dwell', 'occupancy'):
            np.testing.assert_allclose(result['pooled'][name]['ci_95'], [0, 0], atol=1e-12)

    def test_fixed_membership_for_missing_seed_draws(self):
        early = [1.0] + [0.0] * 287
        late = [0.0, 0.0, 1.0] + [0.0] * 285
        real = {'devices': ['a'], 'motifs_all': {'x': 1},
                'dwell_overall': {(5, True): 1}, 'occupancy_all': early,
                'per_device_indiv': {'a': {('motif', 'x'): 1, ('dwell', 'overall', 5, True): 1}},
                'per_device_occ': {'a': {'all': early}}}
        good = {'motifs_all': {'x': 1}, 'dwell_overall': {(5, True): 1}, 'occupancy_all': early}
        bad = {'motifs_all': {'x': 1}, 'dwell_overall': {(15, True): 1}, 'occupancy_all': late}

        def fold(region, week, left, right, incomplete=False):
            seeds = {1: {'B2': left, 'B4': left, 'Ours-Individual': right}}
            if incomplete:
                seeds[2] = {'B2': None, 'B4': None, 'Ours-Individual': right}
            return {'region': region, 'eval_week': week, 'train_arm': 'A', 'eval_arm': 'B',
                    'individual_support': ['x'], 'real_feat': real, 'seeds': seeds}

        first = fold('R1', 'w1', bad, good, True)
        second = fold('R2', 'w2', good, bad)
        result = compute_primary_contrasts_with_bootstrap([first, second], draws=200)
        for metric in ('dwell', 'occupancy'):
            r1 = result['buildings']['R1'][metric]
            pooled = result['pooled'][metric]
            self.assertEqual(pooled['pooled_mean_delta'], 0)
            np.testing.assert_allclose(pooled['ci_95'], [0, 0])
            self.assertEqual(r1['valid_bootstrap_draws'], 153)
            self.assertEqual(pooled['valid_bootstrap_draws'], r1['valid_bootstrap_draws'])
        second['region'] = 'R1'
        result = compute_primary_contrasts_with_bootstrap([first, second], draws=200)
        for metric in ('dwell', 'occupancy'):
            building = result['buildings']['R1'][metric]
            np.testing.assert_allclose(building['ci_95'], [0, 0])
            self.assertEqual(building['valid_bootstrap_draws'], result['folds'][0]['contrasts'][metric]['valid_bootstrap_draws'])

    def test_aggregation_excludes_undefined_points_and_invalidates_draws(self):
        from experiments.e1.uncertainty import _aggregate_contrasts
        samples = {'dwell': [('R1', 10., np.array([10., np.nan, np.nan])),
                             ('R1', None, np.array([np.nan, np.nan, np.nan])),
                             ('R2', -10., np.array([-10., -10., np.nan])),
                             ('R3', None, np.array([np.nan, np.nan, np.nan]))]}
        result = _aggregate_contrasts([], samples, 3, 701, .95)
        self.assertEqual(result['buildings']['R1']['dwell']['total_defined_folds'], 1)
        self.assertEqual(result['buildings']['R1']['dwell']['valid_bootstrap_draws'], 1)
        self.assertEqual(result['pooled']['dwell']['buildings_represented'], 2)
        self.assertEqual(result['pooled']['dwell']['valid_bootstrap_draws'], 1)
        self.assertEqual(result['pooled']['dwell']['ci_95'], [0., 0.])
        samples['dwell'][2] = ('R2', -10., np.array([np.nan, -10., np.nan]))
        result = _aggregate_contrasts([], samples, 3, 701, .95)
        self.assertEqual(result['pooled']['dwell']['valid_bootstrap_draws'], 0)
        self.assertIsNone(result['pooled']['dwell']['ci_95'])
