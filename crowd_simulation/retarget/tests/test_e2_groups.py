import gzip
import json
import tempfile
import unittest
from pathlib import Path
from crowd_simulation.retarget import e2_groups as eg


def record(week, day, members, place='class', two=True, censored=False):
    segs = [dict(place_id='x', place_type=place, present=['m0','m1'], size=2, label='coordinated')]
    if two:
        segs.append(dict(place_id='y', place_type='cafe', present=['m0','m1'], size=2, label='coordinated'))
    return dict(week=week, day=day, roles=['m0','m1'], _keys=members, segments=segs,
                membership_events=[dict(type='move_together', to_segment=1)] if two else [],
                censored={'start':False,'end':censored}, start_bin=0, end_bin=6)

class GroupsTest(unittest.TestCase):
    def test_prepare_and_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); weeks=['2020-01-06','2020-01-13','2020-01-20']
            for arm in ('A','B'):
                for week in weeks:
                    with gzip.open(root / f'{arm}-{week}-groups.jsonl.gz','wt',encoding='utf-8') as f:
                        for i in range(10):
                            f.write(json.dumps(record(week,i%5,[f'{arm}{i}',f'{arm}{(i+1)%10}']))+'\n')
            d=eg.prepare(root,weeks)
            args=(d,[('A',w) for w in weeks[:2]],[('B',weeks[2])])
            result=eg.compare(*args,draws=12,seed=7)
            self.assertEqual(result['metrics']['multi_segment_coverage'],1)
            self.assertEqual(result['metrics']['full_sequence_coverage'],1)
            for name in ('sequence_jsd','size_w1','lifetime_w1_minutes','od_jsd'):
                self.assertAlmostEqual(result['metrics'][name],0)
            self.assertEqual(result['intervals']['multi_segment_coverage'],[1,1])
            self.assertEqual(result,eg.compare(*args,draws=12,seed=7))
            # Reversing the lexical order of pseudonyms must not change resampling.
            renamed = {}
            for key, records in d.items():
                renamed[key] = [dict(r, members=tuple(m[0] + str(9-int(m[1:])) for m in r['members'])) for r in records]
            renamed_result = eg.compare(renamed,args[1],args[2],draws=12,seed=7)
            self.assertEqual(result, renamed_result)
            json.dumps(result,allow_nan=False)

    def test_missing_origins_and_censoring(self):
        a=[eg._record(record('a',i,['a','b'],place='one',censored=True)) for i in range(5)]
        b=[eg._record(record('b',i,['c','d'],place='other',two=False)) for i in range(5)]
        result=eg.compare({('A','a'):a,('B','b'):b},[('A','a')],[('B','b')],draws=0,seed=7)
        self.assertIsNone(result['metrics']['od_jsd'])
        self.assertEqual(result['support']['unmatched_right_od_share'],1)
        self.assertIsNone(result['metrics']['lifetime_w1_minutes'])
        self.assertIsNone(result['metrics']['multi_segment_coverage'])
        self.assertIsNone(result['intervals']['size_w1'])

    def test_bootstrap_does_not_depend_on_hash_sort_order(self):
        a = []
        b = []
        for i in range(8):
            ra = record('a', i, [f'a{i}', f'a{(i+1)%8}'])
            rb = record('b', i, [f'b{i}', f'b{(i+1)%8}'])
            ra['end_bin'] = i + 2
            rb['end_bin'] = 10 - i
            a.append(eg._record(ra))
            b.append(eg._record(rb))
        data = {('A', 'a'): a, ('B', 'b'): b}
        def rename(r):
            def swap(m):
                return m[0] + str(7 - int(m[1:]))
            return dict(r, members=tuple(map(swap, r['members'])),
                        windows=[(i, j, key, frozenset(map(swap, members)))
                                 for i, j, key, members in r['windows']])
        changed = {key: [rename(r) for r in records] for key, records in data.items()}
        original = eg.compare(data, [('A', 'a')], [('B', 'b')], draws=30, seed=7)
        renamed = eg.compare(changed, [('A', 'a')], [('B', 'b')], draws=30, seed=7)
        self.assertEqual(original, renamed)

    def test_training_only_sequence_pool(self):
        a=[eg._record(record('a',i,['a','b'],place='one')) for i in range(4)]
        b=[eg._record(record('b',i,['c','d'],place='other')) for i in range(6)]
        result=eg.compare({('A','a'):a,('B','b'):b},[('A','a')],[('B','b')],draws=0,seed=1)
        self.assertIsNone(result['metrics']['sequence_jsd'])
        self.assertEqual(result['support']['left_sequence_pooled_share'], 1)
        self.assertEqual(result['support']['right_sequence_pooled_share'], 1)
        self.assertEqual(result['support']['lifetime_horizon_minutes'], 30)

if __name__ == '__main__':
    unittest.main()
