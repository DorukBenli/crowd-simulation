"""Stage I: spells, next events, linking of split / merge, censoring and non-grouped exposure."""
import unittest

import behavior_profile as bp
from test_motifs import seg, lecture_cafe_library


def record(segments, events, roles, keys, start, end, week='2016-10-24', day=1, split=False, merged=False,
           censored_start=False, censored_end=False):
    return {'week': week, 'day': day, 'class': 'coordinated', 'start_bin': start, 'end_bin': end,
            'roles': roles, '_keys': keys, 'segments': segments, 'membership_events': events,
            'split': split, 'merged': merged, 'censored': {'start': censored_start, 'end': censored_end},
            'context': {'starts_after_scheduled_end': False, 'arrived_together': False},
            'member_context': {'came_from': {x: 'unknown' for x in roles},
                               'went_to': {x: 'unknown' for x in roles}}}


def cafe_join_then_leave(keys=('a', 'b', 'c'), day=1, offset=0):
    """Two friends at a cafe; a third joins at the same place, later one of the first two leaves."""
    b = day * 288 + 150 + offset
    return record([seg('cafe', 'cafe', b, b + 18, ['m0', 'm1', 'm2'])],
                  [{'type': 'join', 'bin': b + 4, 'roles': ['m2']}, {'type': 'leave', 'bin': b + 10, 'roles': ['m1']}],
                  ['m0', 'm1', 'm2'], list(keys), b, b + 18, day=day)


class SpellTests(unittest.TestCase):
    def test_same_place_join_and_leave_are_kept(self):
        sp = bp.spells(cafe_join_then_leave())
        self.assertEqual([s['event'] for s in sp], ['join', 'leave', 'dissolve'])
        self.assertEqual([s['size'] for s in sp], [2, 3, 2])
        self.assertEqual([s['end_bin'] - s['start_bin'] for s in sp], [4, 6, 8])
        self.assertEqual([s['size_after'] for s in sp], [3, 2, None])

    def test_move_with_leave_is_one_event(self):
        sp = bp.spells(lecture_cafe_library(['a', 'b', 'c']))
        self.assertEqual([s['event'] for s in sp], ['move_together', 'move_with_membership_change', 'dissolve'])
        self.assertEqual([s['size'] for s in sp], [3, 3, 2])

    def test_stay_is_a_dwell_not_an_event(self):
        self.assertNotIn('stay_together', bp.NEXT_EVENTS)

    def test_unobserved_end_is_censored(self):
        r = cafe_join_then_leave()
        r['censored']['end'] = True
        self.assertEqual(bp.spells(r)[-1]['event'], bp.CENSORED)

    def test_first_spell_of_unobserved_start_has_no_observed_dwell(self):
        r = cafe_join_then_leave()
        r['censored']['start'] = True
        self.assertEqual([s['start_observed'] for s in bp.spells(r)], [False, True, True])

    def test_split_and_merge_are_linked_by_members(self):
        b = 288 + 100
        parent = record([seg('lib', 'library', b, b + 20, ['m0', 'm1', 'm2', 'm3'])],
                        [{'type': 'leave', 'bin': b + 8, 'roles': ['m2']}, {'type': 'leave', 'bin': b + 8, 'roles': ['m3']}],
                        ['m0', 'm1', 'm2', 'm3'], ['p', 'q', 'r', 's'], b, b + 20)
        child = record([seg('cafe', 'cafe', b + 8, b + 16, ['m0', 'm1'])], [], ['m0', 'm1'], ['r', 's'],
                       b + 8, b + 16, split=True)
        splits, merges = bp.links([parent, child])
        self.assertEqual([s['event'] for s in bp.spells(parent, splits, merges)], ['split', 'dissolve'])
        absorbed = record([seg('x', 'cafe', b, b + 6, ['m0', 'm1'])], [], ['m0', 'm1'], ['u', 'v'], b, b + 6, merged=True)
        host = record([seg('y', 'cafe', b, b + 20, ['m0', 'm1', 'm2', 'm3'])],
                      [{'type': 'join', 'bin': b + 6, 'roles': ['m2']}, {'type': 'join', 'bin': b + 6, 'roles': ['m3']}],
                      ['m0', 'm1', 'm2', 'm3'], ['w', 'z', 'u', 'v'], b, b + 20)
        splits, merges = bp.links([absorbed, host])
        self.assertEqual([s['event'] for s in bp.spells(host, splits, merges)], ['absorbs_group', 'dissolve'])
        self.assertEqual(bp.spells(absorbed, splits, merges)[-1]['event'], 'merges_into_group')


class ProfileTests(unittest.TestCase):
    floor = {'roster_days': 3, 'devices': 3, 'dates': 2}

    def records(self, n=10):
        return [cafe_join_then_leave((f'a{k}', f'b{k}', f'c{k}'), day=k % 5, offset=k) for k in range(n)]

    def test_probabilities_exclude_censored_and_report_its_share(self):
        recs = self.records()
        for r in recs[:5]:
            r['censored']['end'] = True
        profile, _ = bp.build(recs, floor=self.floor)
        row = next(x for x in profile['next_event'] if x['level'] == 'size' and x['context']['size'] == 2)
        self.assertEqual(row['censored'], 5)
        self.assertEqual(row['observed_endings'], row['count'] - 5)
        self.assertAlmostEqual(row['probability_sum'], 1.0, places=6)
        self.assertEqual(set(row['probabilities']), set(bp.NEXT_EVENTS))
        self.assertNotIn(bp.CENSORED, row['probabilities'])

    def test_rows_below_the_floor_are_not_exported(self):
        profile, _ = bp.build(self.records(2), floor=self.floor)
        self.assertEqual(profile['next_event'], [])

    def test_rates_use_non_grouped_device_hours(self):
        recs = self.records()
        exposure = {'cafe': {}}
        for r in recs:
            for t in range(r['start_bin'], r['end_bin']):
                ctx = bp.mo.context_of(t)
                exposure['cafe'][ctx] = exposure['cafe'].get(ctx, 0) + 10 * 5 / 60
        profile, _ = bp.build(recs, exposure=exposure, floor=self.floor)
        row = next(x for x in profile['join_rate'] if x['level'] == 'all')
        self.assertEqual(row['count'], 10)
        self.assertGreater(row['grouped_device_hours'], 0)
        self.assertAlmostEqual(row['non_grouped_device_hours'], row['all_device_hours'] - row['grouped_device_hours'],
                               places=0)
        self.assertAlmostEqual(row['per_100_non_grouped_device_hours'], 100 * 10 / row['non_grouped_device_hours'],
                               places=3)

    def test_formation_and_initial_size(self):
        profile, _ = bp.build(self.records(), exposure={'cafe': {}}, floor=self.floor)
        row = next(x for x in profile['initial_size'] if x['level'] == 'all')
        self.assertEqual(row['counts'], {'2': 10})
        self.assertEqual(next(x for x in profile['formation_rate'] if x['level'] == 'all')['count'], 10)
        self.assertEqual(next(x for x in profile['founding_member_rate'] if x['level'] == 'all')['count'], 20)

    def test_size_transition_and_dwell(self):
        profile, _ = bp.build(self.records(), floor=self.floor)
        two = next(x for x in profile['size_transition'] if x['context'] == {'size': 2})
        self.assertEqual(two['counts'], {'3': 10, 'end': 10})
        self.assertEqual(two['probabilities_given_change'], {'3': 0.5, 'end': 0.5})
        dwell = next(x for x in profile['spell_dwell'] if x['level'] == 'size' and x['context']['size'] == 3)
        self.assertEqual(dwell['observed_quantiles_minutes']['p50'], 30)

    def test_transition_counts_place_only_moves_as_unchanged(self):
        from test_motifs import lecture_cafe_library
        recs = [lecture_cafe_library([f'a{k}', f'b{k}', f'c{k}'], day=k % 5, offset=k) for k in range(10)]
        profile, _ = bp.build(recs, floor=self.floor)
        three = next(x for x in profile['size_transition'] if x['context'] == {'size': 3})
        self.assertEqual(three['counts'], {'unchanged': 10, '2': 10})
        self.assertEqual(three['probabilities'], {'unchanged': 0.5, '2': 0.5})
        self.assertEqual(three['probabilities_given_change'], {'2': 1.0})

    def test_rare_place_sequences_are_pooled(self):
        recs = self.records()
        recs[0]['segments'][0]['place_type'] = 'library'
        profile, _ = bp.build(recs, floor=self.floor)
        row = next(x for x in profile['place_sequence'] if x['level'] == 'initial_size_band')
        self.assertEqual(row['counts'], {'cafe': 9, 'other': 1})

    def test_export_has_no_member_keys(self):
        import json
        profile, summary = bp.build(self.records(), exposure={'cafe': {}}, floor=self.floor)
        text = json.dumps([profile, summary])
        self.assertNotIn('a1', text)
        self.assertNotIn('_keys', text)


if __name__ == '__main__':
    unittest.main()
