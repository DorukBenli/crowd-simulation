"""Boundaries, support and reference integrity for the E2 study."""
import gzip
import json
from pathlib import Path
import tempfile
import unittest

from crowd_simulation.retarget import e2, e2_data as ed
from crowd_simulation.retarget.e2_run import CONFIG


class ExtractionTests(unittest.TestCase):
    def test_clock(self):
        self.assertEqual(ed.bg.parse_minute('10/24/2016 1:00 AM') % 1440, 660)
        self.assertEqual(ed.bg.parse_minute('11/07/2016 1:00 AM') % 1440, 720)
        self.assertEqual(ed.bg.parse_minute('10/17/2016 1:00 ÖÖ') % 1440, 60)

    def test_day_gap_and_room(self):
        state = [-1] * 2016
        state[280:290] = [0, 0, 1, 1, -1, -1, 2, 2, 2, 2]
        places = {0: ('a', 'cafe', ''), 1: ('a', 'cafe', ''), 2: ('b', 'classroom', '')}
        first, second = list(ed.days({0: state}, {0: 'X'}, places))
        self.assertEqual(first['spans'], [[['a', 'cafe', 280, 284]], [['b', 'classroom', 286, 288]]])
        self.assertEqual(second['spans'], [[['b', 'classroom', 0, 2]]])

    def test_original_detector_parity(self):
        start = ed.origin(CONFIG['weeks'][0])
        raw = {str(i): {(25, 45, 'FENS_1'), (45, 75, 'FENS_2'), (75, 105, 'FENS_3')}
               for i in range(3)}
        raw['4'] = {(25, 75, 'FENS_1')}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ed.pm.write(root/'map', ed.pm.refine(ed.pm.propose(['FENS_1', 'FENS_2', 'FENS_3'])))
            table, levels = ed.pm.read(root/'map'), ed.pm.read_levels(root/'map')
            ref = ed.gr.detect({start: raw}, start, table, variant='v4-direct')
            expected = ed.sg.segment_tracks(ref, ed.gr.cohort_events(ref['anchors'], start), levels, 'zone')
            counts = ed.extract_week(raw, start, {}, {}, {}, table, levels, root, 'A', 'w')
            self.assertGreater(counts['groups'], 0)
            with gzip.open(root/'A-w-groups.jsonl.gz') as f:
                actual = [json.loads(line) for line in f]
            for record in expected:
                record['week'] = 'w'
                record['_keys'] = record.pop('_members')
            self.assertEqual(expected, actual)


class RollingTests(unittest.TestCase):
    def test_reference_excludes_test_and_later(self):
        folds, controls = e2.design(CONFIG['weeks'])
        self.assertEqual(len(folds), 6)
        self.assertEqual(len(controls), 20)
        for f in folds:
            self.assertNotEqual(f['train_arm'], f['test_arm'])
            self.assertLess(max(f['train_weeks']), f['test_week'])
            f['groups'] = {'metrics': {'sequence_jsd': 0.2, 'full_sequence_coverage': .7}}
            for pair in controls:
                self.assertLess(pair['left_week'], pair['right_week'])
                self.assertNotEqual(pair['left_arm'], pair['right_arm'])
                earlier = pair['right_week'] < f['test_week']
                pair['groups'] = {'sequence_jsd': .1 if earlier else 1,
                                  'full_sequence_coverage': .9 if earlier else 0}
            e2.add_references(f, controls, 'groups')
            ref = f['groups']['reference']
            self.assertAlmostEqual(ref['sequence_jsd']['ratio'], 2)
            self.assertEqual(ref['sequence_jsd']['defined_pairs'], f['k'] * (f['k'] - 1))
            self.assertAlmostEqual(ref['full_sequence_coverage']['ratio'], 3)

    def test_undefined_and_zero_references(self):
        folds, controls = e2.design(CONFIG['weeks'])
        f = folds[0]
        f['groups'] = {'metrics': {'od_jsd': .2, 'size_w1': .5}}
        for row in controls:
            row['groups'] = {'size_w1': 0.}
        e2.add_references(f, controls, 'groups')
        ref = f['groups']['reference']
        self.assertIsNone(ref['od_jsd']['d_real'])
        self.assertIsNone(ref['size_w1']['ratio'])
        with self.assertRaises(ValueError):
            e2.add_references(f, controls[1:], 'groups')

    def test_invalid_weeks(self):
        with self.assertRaises(ValueError):
            e2.design(CONFIG['weeks'][::-1])
