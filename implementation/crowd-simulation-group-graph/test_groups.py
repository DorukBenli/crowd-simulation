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


def busy_cafe(start, friends_at, other='x'):
    """30 strangers arriving 15 minutes apart (about 13 present at once) and two friends who stay 90 min."""
    week = {f'{other}{i}': {(start + 15 * i, start + 15 * i + 180, CAFE)} for i in range(30)}
    for f in ('f1', 'f2'):
        week[f] = {(friends_at - 30, friends_at, OTHER + f), (friends_at, friends_at + 90, CAFE),
                   (friends_at + 90, friends_at + 120, OTHER + f + 'x')}
    return week


def found_friends(result):
    return any({'f1', 'f2'} <= members(result, tr, k) for tr in result['tracks'] for k in range(len(tr['rosters'])))


class VariantTests(unittest.TestCase):
    def test_every_variant_has_a_descriptive_name(self):
        self.assertEqual(set(gr.DETECTOR_NAMES), set(gr.VARIANTS))
        self.assertEqual(len(set(gr.DETECTOR_NAMES.values())), len(gr.DETECTOR_NAMES))

    def test_v0_is_unchanged_by_the_variant_machinery(self):
        self.assertEqual(gr.VARIANTS['v0'], dict(cohort_discount=0.25, crowd='inverse', sync_bonus=0.0,
                                                 recur_bonus=0.0))

    def test_v0A_without_cohort_discount_groups_lecture_strangers(self):
        slot = TUE + 14 * 60 + 40
        lecture = {f's{i}': {(slot + i % 3, slot + 110, CLASS)} for i in range(12)}
        by_week = {w: lecture for w in WEEKS}
        self.assertEqual(gr.detect(by_week, WEEKS[-1])['tracks'], [])
        self.assertTrue(gr.detect(by_week, WEEKS[-1], variant='v0-A')['tracks'])

    def test_crowded_cafe_friends_missed_by_v0_found_by_v1_and_v3(self):
        noon = TUE + 10 * 60
        week = busy_cafe(noon, noon + 150)
        by_week = {w: week if w == WEEKS[-1] else {} for w in WEEKS}
        base = gr.prepare(by_week, WEEKS[-1])
        names = base['names']
        score = lambda pair, variant: max(gr.evidence(e, e['cohort_event'], gr.VARIANTS[variant])
                                          for e in base['episodes'] if {names[e['u']], names[e['v']]} == pair)
        friends = {'f1', 'f2'}
        self.assertLess(score(friends, 'v0'), gr.EVIDENCE_MIN)            # 90 min / ~12 others
        self.assertGreaterEqual(score(friends, 'v1'), gr.EVIDENCE_MIN)    # arrive and leave together
        self.assertGreaterEqual(score(friends, 'v3'), gr.EVIDENCE_MIN)    # softer crowd penalty
        # Known risk, measured rather than hidden: strangers who overlap 165 min in a crowd of
        # about 9 already pass in v0 (24.6), and the softer v3 penalty inflates them further.
        self.assertGreaterEqual(score({'x2', 'x3'}, 'v0'), gr.EVIDENCE_MIN)
        self.assertGreater(score({'x2', 'x3'}, 'v3'), 2 * score({'x2', 'x3'}, 'v0'))

    def test_v2_uses_meetings_in_earlier_weeks_at_other_times(self):
        times = [TUE + 10 * 60, 3 * 1440 + 13 * 60, 1440 * 0 + 9 * 60]   # Tue, Thu, Mon
        by_week = {w: busy_cafe(t - 150, t) for w, t in zip(WEEKS, times)}
        base = gr.prepare(by_week, WEEKS[-1], recurrence=True)
        self.assertEqual(base['recurrence'][tuple(sorted(('f1', 'f2')))], 2)
        self.assertFalse(found_friends(gr.evaluate(base, 'v0')))
        self.assertTrue(found_friends(gr.evaluate(base, 'v2')))


def labels(by_week, start=None):
    """{frozenset(pair names): [labels]} under v4."""
    start = WEEKS[-1] if start is None else start
    base = gr.prepare(by_week, start, classify_inputs=True, flexible=True)
    out = {}
    for e in base['episodes']:
        out.setdefault(frozenset((base['names'][e['u']], base['names'][e['v']])), []).append(e['label'])
    return base, out


class V4Tests(unittest.TestCase):
    def test_v0_and_other_variants_untouched(self):
        for v in ('v0', 'v0-A', 'v1', 'v2', 'v3'):
            self.assertNotIn('classify', gr.VARIANTS[v])
        self.assertEqual(gr.needs(['v0']), (False, False, False))
        self.assertEqual(gr.needs(['v2', 'v4']), (True, True, True))
        self.assertEqual(gr.needs(['v4-direct']), (False, True, False))

    def test_crowd_factor(self):
        self.assertEqual(gr.crowd_factor(2), 1.0)
        self.assertEqual(gr.crowd_factor(6), 1.0)
        self.assertAlmostEqual(gr.crowd_factor(53), 5 / 52)

    def test_small_group_moving_together_is_coordinated(self):
        nine = TUE + 9 * 60
        trip = lambda d: {(nine - 30, nine, OTHER + d), (nine, nine + 40, CAFE), (nine + 40, nine + 80, LIB),
                          (nine + 80, nine + 110, OTHER + 'x' + d)}
        base, lab = labels({w: ({'a': trip('a'), 'b': trip('b')} if w == WEEKS[-1] else {}) for w in WEEKS})
        self.assertIn('coordinated', lab[frozenset('ab')])
        result = gr.evaluate(base, 'v4')
        self.assertEqual([members(result, tr) for tr in result['tracks']], [{'a', 'b'}])

    def test_single_shared_move_inside_a_flow_is_not_coordination(self):
        # 40 people leave one room for the same corridor AP in the same bin, stay 30 min, then scatter.
        start = TUE + 12 * 60
        flow = {f'p{i}': {(start - 60, start, CLASS), (start, start + 30, CAFE),
                          (start + 30 + i, start + 60, OTHER + str(i))} for i in range(40)}
        base, lab = labels({w: (flow if w == WEEKS[-1] else {}) for w in WEEKS})
        self.assertTrue(lab)
        self.assertNotIn('coordinated', {x for ls in lab.values() for x in ls})
        self.assertEqual(gr.evaluate(base, 'v4')['tracks'], [])
        self.assertTrue(gr.evaluate(base, 'v0')['tracks'])        # v0 groups this flow

    def test_strangers_sharing_a_busy_cafe_are_passive(self):
        noon = TUE + 10 * 60
        week = busy_cafe(noon, noon + 150)
        _, lab = labels({w: (week if w == WEEKS[-1] else {}) for w in WEEKS})
        self.assertEqual(lab[frozenset(('x2', 'x3'))], ['passive'])

    def test_lecture_strangers_are_scheduled(self):
        slot = TUE + 14 * 60 + 40
        lecture = {f's{i}': {(slot + i % 3, slot + 110, CLASS)} for i in range(12)}
        base, lab = labels({w: lecture for w in WEEKS})
        self.assertEqual({x for ls in lab.values() for x in ls}, {'scheduled'})
        self.assertEqual(gr.evaluate(base, 'v4')['tracks'], [])

    def test_flexible_friends_found_through_meetings_at_other_times(self):
        times = [TUE + 15 * 60, 3 * 1440 + 13 * 60, 9 * 60]     # Tue 15:00, Thu 13:00, then Mon 09:00
        # Different strangers each week; recurring strangers are the planted cafe_regulars negative.
        by_week = {w: busy_cafe(t - 150, t, other='x' if w == WEEKS[-1] else f'y{k}')
                   for k, (w, t) in enumerate(zip(WEEKS, times))}
        base, lab = labels(by_week)
        friends = [e for e in base['episodes']
                   if {base['names'][e['u']], base['names'][e['v']]} == {'f1', 'f2'}]
        self.assertEqual(friends[0]['flexible_weeks'], 2)
        self.assertEqual(lab[frozenset(('f1', 'f2'))], ['coordinated'])
        self.assertTrue(found_friends(gr.evaluate(base, 'v4')))
        self.assertEqual(lab[frozenset(('x2', 'x3'))], ['passive'])

    def test_roommates_repeating_place_and_hours_get_no_recurrence(self):
        night = 22 * 60
        room = 'Yurt_A_1@Yurt'
        week = {d: {(day * 1440 + night, day * 1440 + night + 9 * 60, room) for day in range(5)} for d in 'rs'}
        base, lab = labels({w: week for w in WEEKS})
        self.assertTrue(all(e['flexible_weeks'] == 0 for e in base['episodes']))
        self.assertEqual({x for ls in lab.values() for x in ls}, {'passive'})


def regular_strangers(week_index):
    """Two cafe regulars who come alone every weekday; once a week they overlap 40 min, at a different
    time each week. Ten other devices keep a crowd of about a dozen."""
    week = {}
    for d in range(5):
        base = d * 1440 + 9 * 60
        week.setdefault('r1', set()).add((base + 60 * d, base + 60 * d + 45, CAFE))
        week.setdefault('r2', set()).add((base + 60 * d + 300, base + 60 * d + 345, CAFE))
        for i in range(10):
            week.setdefault(f'c{week_index}_{i}', set()).add((base, base + 600, CAFE))
    meet = 1440 + (10 + 3 * week_index) * 60          # Tuesday, a different hour every week
    week['r1'].add((meet, meet + 40, CAFE))
    week['r2'].add((meet, meet + 40, CAFE))
    return week


class V4FamilyTests(unittest.TestCase):
    def labels_by_variant(self, by_week, pair):
        base = gr.prepare(by_week, WEEKS[-1], classify_inputs=True, flexible=True)
        names = base['names']
        out = {}
        for v in ('v4', 'v4-direct', 'v4.1', 'v4.2'):
            result = gr.evaluate(base, v)
            out[v] = [lab for e, lab in zip(base['episodes'], result['labels'])
                      if {names[e['u']], names[e['v']]} == pair]
        return base, out

    def test_crowded_cafe_friends(self):
        times = [TUE + 15 * 60, 3 * 1440 + 13 * 60, 9 * 60]
        by_week = {w: busy_cafe(t - 150, t, other='x' if w == WEEKS[-1] else f'y{k}')
                   for k, (w, t) in enumerate(zip(WEEKS, times))}
        base, out = self.labels_by_variant(by_week, {'f1', 'f2'})
        self.assertEqual(out['v4-direct'], ['passive'])          # direct signals alone are too weak here
        self.assertEqual(out['v4'], ['coordinated'])
        self.assertEqual(out['v4.1'], ['coordinated'])           # 90 min among ~13 devices passes 5
        self.assertEqual(out['v4.2'], ['coordinated'])           # they only ever come together
        [e] = [e for e in base['episodes'] if {base['names'][e['u']], base['names'][e['v']]} == {'f1', 'f2'}]
        self.assertEqual(e['recur'], {'flexible': 2, 'crowd': 2, 'local': 2.0})

    def test_cafe_regulars_who_overlap_by_chance(self):
        by_week = {w: regular_strangers(k) for k, w in enumerate(WEEKS)}
        base, out = self.labels_by_variant(by_week, {'r1', 'r2'})
        self.assertEqual(out['v4'], ['coordinated'])             # the false positive v4 makes
        self.assertEqual(out['v4-direct'], ['passive'])
        self.assertEqual(out['v4.1'], ['passive'])               # 40 min among ~12 devices < 5
        self.assertEqual(out['v4.2'], ['passive'])               # 2 shared days out of ~12 visit days
        [e] = [e for e in base['episodes'] if {base['names'][e['u']], base['names'][e['v']]} == {'r1', 'r2'}]
        self.assertLess(e['recur']['local'], 0.5)

    def test_diagnostics_count_recurrence_only_acceptances(self):
        by_week = {w: regular_strangers(k) for k, w in enumerate(WEEKS)}
        base = gr.prepare(by_week, WEEKS[-1], classify_inputs=True, flexible=True)
        self.assertGreaterEqual(gr.evaluate(base, 'v4')['diagnostics']['recurrence_only'], 1)
        self.assertEqual(gr.evaluate(base, 'v4-direct')['diagnostics'].get('recurrence_only', 0), 0)


class ExposureTests(unittest.TestCase):
    def test_device_hours_by_type_day_and_hour(self):
        place = {0: ('cafe-1', 'cafe', 'Cafe'), 1: ('lib-1', 'library', 'Library')}
        twelve = 12 * 12
        occupancy = {0: {twelve: 6, twelve + 1: 6, 5 * gr.DAY_BINS + twelve: 12}, 1: {1: 50, twelve: 3}}
        out = gr.exposure(occupancy, place)
        self.assertEqual(out['cafe']['weekday'][12], 1.0)       # 2 bins x 6 devices x 5 min
        self.assertEqual(out['cafe']['weekend'][12], 1.0)
        self.assertEqual(out['library']['weekday'][0], 0.0)     # week-edge bin dropped
        self.assertEqual(out['library']['weekday'][12], 0.25)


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
