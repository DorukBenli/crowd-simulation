"""Stage H: distances, coverage and leave-one-week-out validation on hand-built instances."""
import copy
import unittest

import validate as va
from test_motifs import many


def weeks_of(records_by_week):
    out = []
    for week, records in records_by_week.items():
        for r in records:
            r = copy.deepcopy(r)
            r['week'] = week
            out.append(r)
    return out


class DistanceTests(unittest.TestCase):
    def test_jsd(self):
        self.assertEqual(va.jsd({'a': 3, 'b': 1}, {'a': 6, 'b': 2}), 0.0)
        self.assertEqual(va.jsd({'a': 1}, {'b': 1}), 1.0)
        self.assertIsNone(va.jsd({}, {'a': 1}))

    def test_w1_discrete(self):
        self.assertEqual(va.w1_discrete({2: 1}, {2: 5}), 0.0)
        self.assertEqual(va.w1_discrete({2: 1}, {3: 1}), 1.0)
        self.assertEqual(va.w1_discrete({2: 1, 4: 1}, {2: 1}), 1.0)

    def test_survival_w1(self):
        a = [(10, True), (20, True), (30, True)]
        self.assertEqual(va.survival_w1(a, a), 0.0)
        b = [(20, True), (30, True), (40, True)]
        self.assertGreater(va.survival_w1(a, b), 0)
        censored = [(10, False), (20, True), (30, True)]
        self.assertGreater(va.survival_w1(a, censored), 0)     # censoring changes the curve


class HeldOutTests(unittest.TestCase):
    def test_identical_weeks_give_zero_distance_and_full_coverage(self):
        records = weeks_of({w: many(20) for w in ('2016-10-24', '2016-10-31', '2016-11-07')})
        out = va.held_out(records)
        self.assertEqual(len(out['folds']), 3)
        for fold in out['folds']:
            self.assertNotIn(fold['held_out_week'], fold['train_weeks'])
            self.assertEqual(fold['motif_coverage'], 1.0)
            self.assertEqual(fold['sequence_jsd'], 0.0)
            self.assertEqual(fold['size_w1'], 0.0)
            self.assertEqual(fold['lifetime_w1_minutes'], 0.0)
            self.assertEqual(fold['od_jsd'], 0.0)

    def test_a_changed_week_is_detected(self):
        changed = many(20)
        for r in changed:                       # nobody leaves at the cafe: 3 go on to the library
            r['segments'][2]['present'] = ['m0', 'm1', 'm2']
            r['segments'][2]['size'] = 3
            r['membership_events'] = [e for e in r['membership_events'] if e['type'] != 'leave']
        records = weeks_of({'2016-10-24': many(20), '2016-10-31': many(20), '2016-11-07': changed})
        fold = next(f for f in va.held_out(records)['folds'] if f['held_out_week'] == '2016-11-07')
        self.assertEqual(fold['motif_coverage'], 0.5)        # cafe still covered by shorter motifs, library not
        self.assertEqual(fold['coverage']['full_sequence'], 0.0)    # the whole changed walk is new
        self.assertGreater(fold['sequence_jsd'], 0.5)
        self.assertEqual(fold['size_w1'], 0.0)               # start size is still 3

    def test_coverage_counts_only_coordinated_segments(self):
        records = many(20)
        self.assertEqual(va.coverage(records, set()),
                         {'any_window': 0.0, 'single_segment': 0.0, 'multi_segment': 0.0, 'full_sequence': 0.0})


if __name__ == '__main__':
    unittest.main()
