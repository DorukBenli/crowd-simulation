"""Companion evidence, group assembly and tracking on tiny, fully specified weeks."""
import unittest

import groups as gr
import week_trial as wt

CAFE, LIB, CLASS, OTHER = 'UC_Starbucks_d5:3d@UM', 'Kut_Kat1_Sag1_a9:3e@Kütüphane', 'FENS_1054_34:93@FENS', 'X_1@X'
TUE = 1440
WEEKS = [0, wt.WEEK, 2 * wt.WEEK]


def run(week, history=None):
    by_week = {w: dict(history or {}) for w in WEEKS[:-1]}
    by_week[WEEKS[-1]] = week
    return gr.detect(by_week, WEEKS[-1])


def members(result, tr, t=0):
    return {result['names'][m] for m in tr['rosters'][t][1]}


class GroupTests(unittest.TestCase):
    def test_friends_meet_walk_and_part_with_observed_edges(self):
        nine = TUE + 9 * 60
        trip = lambda late: {(nine - 30, nine + late, OTHER + str(late)), (nine + late, nine + 40, CAFE),
                             (nine + 40, nine + 80, LIB), (nine + 80, nine + 110, OTHER + 'x' + str(late))}
        result = run({'a': trip(0), 'b': trip(5)})
        [tr] = result['tracks']
        self.assertEqual(members(result, tr), {'a', 'b'})
        self.assertEqual(len(tr['aps']), 2)                     # cafe -> library together
        self.assertTrue(tr['formation_observed'] and tr['dissolution_observed'])

    def test_strangers_in_a_weekly_lecture_are_not_companions(self):
        slot = TUE + 14 * 60 + 40
        lecture = {f's{i}': {(slot + i % 3, slot + 110, CLASS)} for i in range(12)}
        by_week = {w: lecture for w in WEEKS}
        stats = gr.Counter()
        result = gr.detect(by_week, WEEKS[-1], stats=stats)
        self.assertEqual(result['tracks'], [])
        self.assertEqual(stats['episodes_in_cohort_events'], stats['episodes'])   # all 66 pairs discounted
        self.assertEqual(stats['episodes'], 66)

    def test_classmates_who_arrive_from_the_cafe_together_stay_companions(self):
        slot = TUE + 14 * 60 + 40
        lecture = {f's{i}': {(slot + i % 3, slot + 110, CLASS)} for i in range(12)}
        week = dict(lecture)
        for f in ('s0', 's1'):
            week[f] = {(slot - 40, slot, CAFE), (slot, slot + 110, CLASS)}
        result = run(week, history=lecture)
        rosters = [members(result, tr) for tr in result['tracks']]
        self.assertIn({'s0', 's1'}, rosters)
        self.assertTrue(all(r <= {'s0', 's1'} for r in rosters))


class PieceTests(unittest.TestCase):
    def test_prune_breaks_chains(self):
        links = {'a': {'b'}, 'b': {'a', 'c'}, 'c': {'b', 'd'}, 'd': {'c'}}
        self.assertEqual(gr.prune({'a', 'b', 'c', 'd'}, links), {'b', 'c'})
        triangle = {'a': {'b', 'c'}, 'b': {'a', 'c'}, 'c': {'a', 'b'}}
        self.assertEqual(gr.prune({'a', 'b', 'c'}, triangle), {'a', 'b', 'c'})

    def test_tracking_counts_joins_and_splits(self):
        ab, abc, cd = frozenset('ab'), frozenset('abc'), frozenset('cd')
        groups = {0: [(ab, 'X')], 1: [(abc, 'X')], 2: [(abc, 'X')], 3: [(ab, 'X'), (frozenset('ce'), 'Y')]}
        tracks = gr.track(groups)
        self.assertEqual((tracks[0]['joins'], tracks[0]['leaves']), (1, 1))
        self.assertEqual(len(tracks), 2)
        groups = {0: [(frozenset('abcd'), 'X')], 1: [(ab, 'X'), (cd, 'Y')]}
        tracks = gr.track(groups)
        self.assertEqual([t['split_from'] for t in tracks], [None, 0])

    def test_kaplan_meier_median_handles_censoring(self):
        self.assertEqual(gr.kaplan_meier_median([(10, True), (20, False), (30, True), (40, True)]), 30)
        self.assertIsNone(gr.kaplan_meier_median([(10, False), (20, False)]))


if __name__ == '__main__':
    unittest.main()
