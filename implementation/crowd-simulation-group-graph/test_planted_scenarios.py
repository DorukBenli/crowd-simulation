"""Checks for the cohort, flexible-meeting and cafe-regular scenarios."""
import random
import unittest
from types import SimpleNamespace

import planted_scenarios as ps
import week_trial as wt

CLASS, CAFE, LIB = 'FENS_1054_34:93@FENS', 'UC_Starbucks_d5:3d@UM', 'Kut_Kat1_Sag1_a9:3e@Kütüphane'
T, H1, H2 = 0, -wt.WEEK, -2 * wt.WEEK
WEEKS = [H2, H1, T]


def background(n):
    """n devices with a little activity at each place so the AP catalogue knows them."""
    return {f'd{i}': {(600, 630, CLASS), (700, 730, CAFE), (800, 830, LIB)} for i in range(n)}


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.catalog = ps.ap_catalog(background(3))

    def test_catalog_finds_teaching_cafe_and_library(self):
        self.assertEqual((self.catalog['teaching'], self.catalog['cafe'], self.catalog['library']),
                         ([CLASS], [CAFE], [LIB]))

    def test_cohort_friends_move_together_and_others_attend_independently(self):
        members = [f'm{i}' for i in range(40)]
        plant = ps.lecture_cohort(random.Random(3), members, self.catalog, WEEKS)
        friends = members[:3]
        self.assertEqual(plant['positive_groups'], [friends])
        self.assertEqual(len(plant['negative_pairs']), 40 * 39 // 2 - 3)
        for w in WEEKS:
            visits = [plant['schedule'][f].get(w) for f in friends]
            if visits[0]:
                # Same three places, endpoints within 2 minutes of each other.
                for a, b in zip(visits, visits[1:]):
                    self.assertEqual([x[2] for x in a], [CAFE, CLASS, LIB])
                    self.assertTrue(all(abs(p[0] - q[0]) <= 2 and abs(p[1] - q[1]) <= 2 for p, q in zip(a, b)))
            else:
                self.assertFalse(any(visits))
        starts = {iv[0][0] for m in members[3:] for iv in [plant['schedule'][m].get(T)] if iv}
        self.assertGreater(len(starts), 5)  # independent arrivals, not one shared time

    def test_flexible_meetings_change_day_or_time_each_week(self):
        plant = ps.flexible_friends(random.Random(5), ['a', 'b'], self.catalog, WEEKS)
        meetings = [plant['schedule']['a'][w][0] for w in WEEKS]
        self.assertEqual(len({m[0] for m in meetings}), 3)
        self.assertEqual(plant['schedule']['a'], plant['schedule']['b'])

    def test_inject_cuts_own_sessions_and_keeps_inputs(self):
        weeks = {w: {'a': {(600, 700, 'OTHER')}, 'b': set()} for w in WEEKS}
        plant = {'schedule': {'a': {T: [(620, 680, CAFE)]}}, 'seed': 1, 'swap_aps': {CAFE: [CAFE]}}
        out = ps.inject_scenarios(weeks, [plant], (0.0, 0, 0.0))
        self.assertEqual(out[T]['a'], {(600, 620, 'OTHER'), (680, 700, 'OTHER'),
                                       (620, 635, CAFE), (635, 650, CAFE), (650, 665, CAFE), (665, 680, CAFE)})
        self.assertEqual(weeks[T]['a'], {(600, 700, 'OTHER')})
        self.assertEqual(out[H1]['a'], {(600, 700, 'OTHER')})


class ScoreScenarioTests(unittest.TestCase):
    def test_positive_recall_and_cafe_overlap_split(self):
        ranks = {d: i for i, d in enumerate(['f1', 'f2', 'r1', 'r2', 'r3'])}
        friends = {'scenario': 'flexible_friends', 'positive_scenario': 'flexible_friends',
                   'positive_groups': [['f1', 'f2']], 'negative_pairs': [],
                   'schedule': {'f1': {T: [(540, 600, CAFE)]}, 'f2': {T: [(540, 600, CAFE)]}}}
        regulars = {'scenario': 'cafe_regulars', 'positive_groups': [],
                    'negative_pairs': [('r1', 'r2'), ('r1', 'r3')],
                    'schedule': {'r1': {T: [(700, 760, CAFE)]}, 'r2': {T: [(720, 780, CAFE)]},
                                 'r3': {T: [(900, 960, CAFE)]}}}
        nodes = [{'window': 18, 'members': [0, 1]}, {'window': 24, 'members': [2, 3]}]
        edges = [{'source': 0, 'target': 1}, {'source': 2, 'target': 3}]
        found = {'movement': (edges, nodes, []), 'recurrence': ([], [], [])}
        result = ps.score_scenarios([friends, regulars], T, found, ranks)['movement']
        self.assertEqual(result['flexible_friends']['pair_recall'], 1.0)
        self.assertEqual(result['flexible_friends']['window_recall'], 0.5)  # windows 18 and 19
        self.assertEqual(result['cafe_regulars (overlap >= 15 min)']['grouped_in_a_snapshot'], 1.0)
        self.assertEqual(result['cafe_regulars (no overlap)']['accepted_as_relationship'], 0.0)


class PlanTests(unittest.TestCase):
    def test_plan_uses_only_unused_devices(self):
        week = background(200)
        by_week = {w: week for w in WEEKS}
        args = SimpleNamespace(cohorts=2, cohort_size=40, flexible=5, cafe_groups=2, cafe_size=10)
        plants = ps.plan_scenarios(by_week, T, WEEKS, {'d0', 'd1'}, args, 7)
        used = [m for p in plants for m in p['members']]
        self.assertEqual(len(used), len(set(used)))
        self.assertFalse({'d0', 'd1'} & set(used))


if __name__ == '__main__':
    unittest.main()
