"""Stage D: place segments, roles, membership events, labels and censoring on tiny weeks."""
import unittest

import groups as gr
import segments as sg
import week_trial as wt

CAFE, LIB, CLASS, OTHER = 'UC_Starbucks_d5:3d@UM', 'Kut_Kat1_Sag1_a9:3e@Kütüphane', 'FENS_1054_34:93@FENS', 'X_1@X'
TABLE = {CAFE: ('starbucks', 'cafe', 'Starbucks'), LIB: ('library-1', 'library', 'Library'),
         CLASS: ('fens-1054', 'classroom', 'FENS 1054')}
TUE = 1440
WEEKS = [0, wt.WEEK, 2 * wt.WEEK]


def instances(by_week):
    base = gr.prepare(by_week, WEEKS[-1], table=TABLE, classify_inputs=True, flexible=True)
    result = gr.evaluate(base, 'v4')
    return sg.segment_tracks(result, gr.cohort_events(base['anchors'], WEEKS[-1]))


class SegmentTests(unittest.TestCase):
    def test_lecture_then_cafe_then_two_go_to_the_library(self):
        slot = TUE + 14 * 60 + 40
        end = slot + 110
        lecture = {f's{i}': {(slot + i % 3, end, CLASS)} for i in range(12)}
        week = dict(lecture)
        for f in ('s0', 's1', 's2'):
            week[f] = {(slot - 30, slot, OTHER + f), (slot, end, CLASS), (end, end + 40, CAFE)}
        for f in ('s0', 's1'):
            week[f] |= {(end + 40, end + 100, LIB), (end + 100, end + 130, OTHER + 'x' + f)}
        week['s2'].add((end + 40, end + 70, OTHER + 'home'))
        [r] = instances({w: (week if w == WEEKS[-1] else lecture) for w in WEEKS})

        self.assertEqual([s['place_type'] for s in r['segments']], ['classroom', 'cafe', 'library'])
        self.assertEqual([s['size'] for s in r['segments']], [3, 3, 2])
        self.assertEqual([s['label'] for s in r['segments']], ['scheduled', 'coordinated', 'coordinated'])
        self.assertEqual(r['class'], 'coordinated')
        self.assertEqual([s['minutes'] for s in r['segments']], [110, 40, 60])
        types = [e['type'] for e in r['membership_events']]
        self.assertEqual(types, ['move_together', 'leave', 'move_together'])
        leave = r['membership_events'][1]
        self.assertEqual(len(leave['roles']), 1)
        self.assertNotIn(leave['roles'][0], r['segments'][2]['present'])
        self.assertEqual(r['censored'], {'start': False, 'end': False})
        self.assertFalse(r['context']['starts_after_scheduled_end'])     # it formed inside the lecture
        self.assertEqual(sorted(r['member_context']['went_to'].values()), ['unknown', 'unknown', 'unknown'])

    def test_classmates_going_on_to_the_cafe_form_inside_the_lecture(self):
        # Their pair episode is continuous from the lecture to the cafe, so the group starts in the
        # lecture: a scheduled segment followed by a coordinated one (the mixed case of the format).
        slot = TUE + 10 * 60 + 40
        end = slot + 80
        lecture = {f's{i}': {(slot + i % 3, end, CLASS)} for i in range(12)}
        week = {k: set(v) for k, v in lecture.items()}
        for f in ('s0', 's1'):
            week[f] |= {(end + 5, end + 65, CAFE), (end + 65, end + 90, OTHER + f)}
        [r] = instances({w: (week if w == WEEKS[-1] else lecture) for w in WEEKS})
        self.assertEqual([(s['place_type'], s['label']) for s in r['segments']],
                         [('classroom', 'scheduled'), ('cafe', 'coordinated')])

    def test_after_event_needs_two_members_and_a_recent_end(self):
        names = {1: 'a', 2: 'b', 3: 'c'}
        day = {0: [(100, 120, {'a', 'b'})]}
        self.assertTrue(sg.after_event(122, [1, 2], names, day))
        self.assertFalse(sg.after_event(125, [1, 2], names, day))      # more than 15 minutes later
        self.assertFalse(sg.after_event(121, [1, 3], names, day))      # only one member attended

    def test_zone_level_merges_neighbouring_aps(self):
        a1, a2 = 'Yurt_A1_Kat1_AP1_f8:27@-', 'Yurt_A1_Kat1_AP2_5d:dc@-'
        table = {a1: ('a1', 'residence', 'A1'), a2: ('a2', 'residence', 'A2')}
        levels = {a1: {'place': 'a1', 'zone': 'yurt-a1-1', 'building': 'Yurt'},
                  a2: {'place': 'a2', 'zone': 'yurt-a1-1', 'building': 'Yurt'}}
        night = TUE + 21 * 60
        trip = lambda d: {(night - 30, night, OTHER + d), (night, night + 40, a1), (night + 40, night + 80, a2),
                          (night + 80, night + 110, OTHER + 'x' + d)}
        by_week = {w: ({'a': trip('a'), 'b': trip('b')} if w == WEEKS[-1] else {}) for w in WEEKS}
        base = gr.prepare(by_week, WEEKS[-1], table=table, classify_inputs=True, flexible=True)
        result = gr.evaluate(base, 'v4')
        events = gr.cohort_events(base['anchors'], WEEKS[-1])
        [by_place] = sg.segment_tracks(result, events)
        [by_zone] = sg.segment_tracks(result, events, levels, 'zone')
        self.assertEqual([s['place_id'] for s in by_place['segments']], ['a1', 'a2'])
        self.assertEqual([(s['place_id'], s['place_type'], s['minutes']) for s in by_zone['segments']],
                         [('yurt-a1-1', 'residence', 80)])
        self.assertEqual(by_zone['level'], 'zone')
        with self.assertRaises(ValueError):
            sg.segment_tracks(result, events, None, 'zone')

    def test_runs_absorb_a_short_handoff(self):
        place = lambda ap: ap
        rosters = [(t, frozenset('ab'), 'A') for t in range(4)] + [(4, frozenset('ab'), 'B')] + \
                  [(t, frozenset('ab'), 'A') for t in range(5, 9)]
        self.assertEqual([(p, len(b)) for p, b in sg.runs(rosters, place)], [('A', 9)])
        rosters[4:5] = [(4, frozenset('ab'), 'B'), (5, frozenset('ab'), 'B')]
        self.assertEqual([p for p, _ in sg.runs(rosters, place)], ['A', 'B', 'A'])

    def test_records_hold_no_device_ids(self):
        nine = TUE + 9 * 60
        trip = lambda d: {(nine - 30, nine, OTHER + d), (nine, nine + 40, CAFE), (nine + 40, nine + 80, LIB),
                          (nine + 80, nine + 110, OTHER + 'x' + d)}
        [r] = instances({w: ({'dev-a': trip('a'), 'dev-b': trip('b')} if w == WEEKS[-1] else {}) for w in WEEKS})
        self.assertEqual(sorted(r.pop('_members')), ['dev-a', 'dev-b'])      # in memory only
        self.assertNotIn('dev-', repr(r))
        self.assertEqual(r['roles'], ['m0', 'm1'])
        r['_members'] = ['dev-a', 'dev-b']
        [p] = sg.pseudonymize([r], b'k' * 32, '2016-11-07')
        self.assertNotIn('dev-', repr(p))
        self.assertEqual(len(set(p['_keys'])), 2)
        [q] = sg.pseudonymize([dict(r, _members=['dev-a', 'dev-b'])], b'k' * 32, '2016-11-14')
        self.assertEqual(p['_keys'], q['_keys'])                              # stable across weeks


if __name__ == '__main__':
    unittest.main()
