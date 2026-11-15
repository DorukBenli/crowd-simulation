import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from social_behaviors.evidence import fingerprint
from social_behaviors.pattern_assets import instantiate, make_asset, route_slots, trajectory, validate_asset
from social_behaviors.pattern_data import StateDataset, file_hash, fit_patterns, select_patterns, split_days
from social_behaviors.pattern_eval import evaluate, validate_split
from social_behaviors.patterns import demo_binding, discover


def state_row(runs, device='device-private'):
    known = sum(b - a for a, b, ap in runs if ap is not None)
    return {'id': device, 'known_bins': known, 'unknown_bins': 2016 - known, 'runs': runs}


def sample_asset():
    item = {'support': 10, 'distinct_devices': 5, 'distinct_dates': 3, 'occurrences': 12,
            'samples': [{'durations_minutes': [5, 35, 10], 'censored': [True, False, True],
                         'start_minute': 60, 'weekday': 1}],
            'start_hours': [0, 10] + [0] * 22, 'weekdays': [0, 10, 0, 0, 0, 0, 0]}
    return make_asset(('private-ap-a', 'private-ap-b', 'private-ap-a'), item, {'source': 'synthetic test'})


class MemoryDataset:
    def __init__(self, rows):
        self.rows = rows

    def days(self, weeks, stats=None):
        for week in weeks:
            for row in self.rows[week]:
                if stats is not None:
                    stats['device_days'] += 1
                yield row


def span(route):
    return [(ap, i * 3, (i + 1) * 3, i in (0, len(route) - 1)) for i, ap in enumerate(route)]


class PatternTests(unittest.TestCase):
    def test_unknowns_split_and_report_hypothetical_bridge(self):
        from collections import Counter
        stats = Counter()
        row = state_row([[0, 2, 'A'], [2, 3, None], [3, 6, 'B'], [6, 8, 'C'], [8, 2016, None]])
        days = list(split_days(row, stats))
        self.assertEqual([[e[0] for e in s] for s in days[0][1]], [['A'], ['B', 'C']])
        self.assertEqual(stats['hypothetical_extra_transitions_if_bridge_5min'], 1)
        self.assertTrue(all(e[3] for s in days[0][1] for e in s))

    def test_midnight_splits_and_censors(self):
        row = state_row([[0, 280, None], [280, 290, 'A'], [290, 294, 'B'], [294, 2016, None]])
        days = list(split_days(row))
        self.assertEqual(len(days), 2)
        self.assertEqual(days[0][1][0][0], ('A', 280, 288, True))
        self.assertEqual(days[1][1][0][0], ('A', 288, 290, True))

    def test_invalid_runs_rejected(self):
        for runs in ([[0, 2, 'A'], [3, 2016, None]], [[0, 2, 'A'], [2, 2016, 'A']], [[0, 10, None]]):
            with self.subTest(runs=runs), self.assertRaises(ValueError):
                list(split_days(state_row(runs)))

    def test_support_counts_device_days_not_bounces(self):
        rows = [('single', f'2016-10-{17 + d}', [span(['A', 'B'] * 20)]) for d in range(3)]
        data = MemoryDataset({'2016-10-17': rows})
        fit = fit_patterns(data, ['2016-10-17'], candidate_support=1, min_devices=1, min_dates=3)
        self.assertEqual(fit['candidates'][('A', 'B')]['support'], 3)
        self.assertEqual(fit['candidates'][('A', 'B')]['occurrences'], 60)
        strict = fit_patterns(data, ['2016-10-17'], candidate_support=1, min_devices=2, min_dates=3)
        self.assertFalse(strict['candidates'])

    def test_reservoir_bounds_and_reproducibility(self):
        rows = [(str(i), '2016-10-17', [span(['A', 'B', 'C'])]) for i in range(30)]
        data = MemoryDataset({'2016-10-17': rows})
        config = dict(candidate_support=1, min_devices=1, min_dates=1, reservoir_size=4)
        a = fit_patterns(data, ['2016-10-17'], **config)
        b = fit_patterns(data, ['2016-10-17'], **config)
        self.assertEqual(a, b)
        self.assertEqual(len(a['candidates'][('A', 'B', 'C')]['samples']), 4)
        self.assertEqual(a['candidates'][('A', 'B', 'C')]['support'], 30)

    def test_temporal_split_rejects_overlap_and_reversal(self):
        for train, test in [(['2016-10-17'], ['2016-10-17']), (['2016-10-24'], ['2016-10-17'])]:
            with self.assertRaises(ValueError):
                validate_split(train, test)

    def test_shape_quota_preserves_support_floor_and_cap(self):
        model = {'config': {'candidate_support': 1, 'max_length': 3}, 'candidates': {
            ('A', 'B', 'A'): {'support': 100}, ('C', 'D', 'C'): {'support': 90},
            ('E', 'F', 'E'): {'support': 80}, ('A', 'B', 'C'): {'support': 30},
            ('D', 'E', 'F'): {'support': 5}}}
        ranked = select_patterns(model, 20, 3)
        diverse = select_patterns(model, 20, 3, shape_quota=1)
        self.assertNotIn(('A', 'B', 'C'), ranked)
        self.assertIn(('A', 'B', 'C'), diverse)
        self.assertNotIn(('D', 'E', 'F'), diverse)
        self.assertEqual(len(diverse), 3)

    def test_prediction_baselines_same_denominator_no_test_training(self):
        rows = [('one', '2016-10-17', [span(['A', 'B', 'A']), span(['C', 'B', 'C'])])]
        test = [('one', '2016-10-24', [span(['A', 'B', 'A']), span(['C', 'B', 'C'])])]
        data = MemoryDataset({'2016-10-17': rows, '2016-10-24': test})
        fit = fit_patterns(data, ['2016-10-17'], candidate_support=1, min_devices=1, min_dates=1)
        before = fit['second'].copy()
        result = evaluate(data, ['2016-10-24'], fit, {'test': select_patterns(fit, 1)})
        self.assertEqual(fit['second'], before)
        self.assertEqual(result['next_ap_prediction']['n'], 2)
        self.assertEqual(result['next_ap_prediction']['first_order_accuracy'], .5)
        self.assertEqual(result['next_ap_prediction']['second_order_accuracy'], 1)

    def test_unseen_test_context_in_denominator(self):
        data = MemoryDataset({'2016-10-17': [('a', '2016-10-17', [span(['A', 'B', 'A'])])],
                              '2016-10-24': [('b', '2016-10-24', [span(['X', 'Y', 'Z'])])]})
        fit = fit_patterns(data, ['2016-10-17'], candidate_support=1, min_devices=1, min_dates=1)
        p = evaluate(data, ['2016-10-24'], fit, {'test': select_patterns(fit, 1)})['next_ap_prediction']
        self.assertEqual(p['n'], 1)
        self.assertEqual(p['second_order_context_coverage'], 0)
        self.assertEqual(p['second_order_accuracy'], 0)

    def test_portable_equality_preserving_slots_and_no_identifiers(self):
        self.assertEqual(route_slots(['A', 'B', 'A', 'C']), ['L0', 'L1', 'L0', 'L2'])
        asset = sample_asset()
        self.assertNotIn('private-ap', json.dumps(asset))
        self.assertEqual(asset['shape'], 'return')
        self.assertEqual(asset['observed_stay_signature'], ['brief', 'long', 'medium'])

    def test_roundtrip_and_tampering(self):
        asset = json.loads(json.dumps(sample_asset()))
        validate_asset(asset)
        asset['timing']['samples'][0]['durations_minutes'][0] = 20
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            validate_asset(asset)

    def test_rehashed_invalid_structure_rejected(self):
        for change in ('censor', 'duration', 'quantiles', 'histogram'):
            asset = sample_asset()
            if change == 'censor':
                asset['timing']['samples'][0]['censored'][0] = 'yes'
            elif change == 'duration':
                asset['timing']['samples'][0]['durations_minutes'][0] = 7
            elif change == 'quantiles':
                asset['timing']['position_quantiles'][0]['median'] = 500
            else:
                asset['timing']['weekday_histogram'][0] = 10
            asset['sha256'] = fingerprint({k: v for k, v in asset.items() if k != 'sha256'})
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_asset(asset)

    def test_binding_seed_time_scale_and_context_provenance(self):
        asset = sample_asset()
        binding = demo_binding(asset)
        binding['context'] = {'label': 'lecture attendance scenario', 'source': 'authored example, not source-data truth'}
        base = instantiate(asset, binding, seed=19)
        self.assertEqual(base, instantiate(asset, binding, seed=19))
        scaled = instantiate(asset, binding, seed=19, time_scale=2)
        self.assertEqual(scaled['duration_minutes'], 2 * base['duration_minutes'])
        self.assertEqual(base['events'][0]['location'], base['events'][-1]['location'])
        self.assertEqual(base['context']['status'], 'user_supplied_not_inferred')
        self.assertEqual(trajectory(base)[-1]['position'], binding['locations']['L0']['position'])

    def test_invalid_binding_controls_and_unprovenanced_label(self):
        asset = sample_asset()
        for kwargs in ({'time_scale': 0}, {'time_scale': float('nan')}, {'travel_minutes': -1}, {'seed': True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                instantiate(asset, demo_binding(asset), **kwargs)
        binding = demo_binding(asset)
        binding['context'] = {'label': 'professor'}
        with self.assertRaises(ValueError):
            instantiate(asset, binding)
        del binding['context']
        del binding['locations']['L1']
        with self.assertRaises(ValueError):
            instantiate(asset, binding)

    def test_zero_travel_and_trajectory_limit(self):
        asset = sample_asset()
        run = instantiate(asset, demo_binding(asset), travel_minutes=0)
        points = trajectory(run, 5)
        self.assertEqual(points[-1]['minute'], run['duration_minutes'])
        with self.assertRaises(ValueError):
            trajectory(run, 0.000001)

    def test_full_workflow_integrity_and_preserved_outputs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            weeks = []
            for week in ('2016-10-17', '2016-10-24'):
                file = root / 'data' / 'weeks' / week / 'states.jsonl.gz'
                file.parent.mkdir(parents=True)
                with gzip.open(file, 'wt') as handle:
                    for i in range(5):
                        row = state_row([[0, 100, None], [100, 103, 'A'], [103, 108, 'B'],
                                         [108, 112, 'A'], [112, 2016, None]], str(i))
                        handle.write(json.dumps(row) + '\n')
                weeks.append({'week': week, 'complete': True, 'files': {'states.jsonl.gz': {
                    'rows': 5, 'bytes': file.stat().st_size, 'sha256': file_hash(file)}}})
            (root / 'data/manifest.json').write_text(json.dumps({'schema_version': 1, 'complete': True, 'weeks': weeks}))
            result = discover(root / 'data', root / 'out', ['2016-10-17'], ['2016-10-24'],
                              min_support=1, min_devices=2, min_dates=1)
            self.assertEqual(result['catalogs']['1']['asset_count'], 3)
            self.assertTrue((root / 'out/catalog.html').is_file())
            with self.assertRaisesRegex(ValueError, 'existing runs'):
                discover(root / 'data', root / 'out', ['2016-10-17'], ['2016-10-24'])
            file.write_bytes(b'corruption')
            with self.assertRaisesRegex(ValueError, 'manifest'):
                StateDataset(root / 'data').verify(['2016-10-24'])


if __name__ == '__main__':
    unittest.main()
