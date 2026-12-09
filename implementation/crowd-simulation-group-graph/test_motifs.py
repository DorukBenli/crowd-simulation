"""Stage E: windows, motif keys, support floor, samples and export hygiene on hand-built instances."""
import json
import unittest

import motifs as mo


def seg(place, ptype, start, end, present, label='coordinated', censored=False, gap=0):
    return {'place_id': place, 'place_type': ptype, 'start_bin': start, 'end_bin': end, 'minutes': (end - start) * 5,
            'observed_bins': end - start, 'present': present, 'size': len(present), 'label': label,
            'censored': censored, 'gap_minutes_before': gap}


def lecture_cafe_library(keys, week='2016-10-24', day=1, offset=0):
    """Three classmates: lecture (scheduled) -> cafe -> one leaves -> two go to the library."""
    b = day * 288 + 170 + offset
    return {
        'week': week, 'day': day, 'class': 'coordinated', 'start_bin': b, 'end_bin': b + 42,
        'roles': ['m0', 'm1', 'm2'], '_keys': list(keys),
        'segments': [seg('FENS-1054', 'classroom', b, b + 22, ['m0', 'm1', 'm2'], 'scheduled'),
                     seg('UC-cafe', 'cafe', b + 22, b + 30, ['m0', 'm1', 'm2']),
                     seg('IC-lib', 'library', b + 30, b + 42, ['m0', 'm1'])],
        'membership_events': [
            {'type': 'move_together', 'bin': b + 22, 'from_segment': 0, 'to_segment': 1, 'roles': ['m0', 'm1', 'm2']},
            {'type': 'leave', 'bin': b + 30, 'roles': ['m2']},
            {'type': 'move_together', 'bin': b + 30, 'from_segment': 1, 'to_segment': 2, 'roles': ['m0', 'm1']}],
        'split': False, 'merged': False, 'censored': {'start': False, 'end': False},
        'context': {'starts_after_scheduled_end': False, 'arrived_together': True},
        'member_context': {'came_from': {'m0': 'unknown', 'm1': 'unknown', 'm2': 'unknown'},
                           'went_to': {'m0': 'residence', 'm1': 'unknown', 'm2': 'residence'}},
    }


def many(n_rosters, days=(0, 1, 2, 3, 4)):
    out = []
    for k in range(n_rosters):
        keys = [f'k{k}a', f'k{k}b', f'k{k}c']
        out.append(lecture_cafe_library(keys, day=days[k % len(days)], offset=k))
    return out


class MotifTests(unittest.TestCase):
    def test_windows_need_a_coordinated_segment(self):
        r = lecture_cafe_library(['a', 'b', 'c'])
        self.assertNotIn((0, 0), set(mo.windows(r)))          # the lecture alone is timetable behaviour
        self.assertIn((0, 2), set(mo.windows(r)))
        self.assertEqual(len(list(mo.windows(r))), 5)

    def test_key_of_the_full_window(self):
        d = mo.describe(lecture_cafe_library(['a', 'b', 'c']), 0, 2)
        self.assertEqual(d['key'], {'slots': ['L0', 'L1', 'L2'], 'place_types': ['classroom', 'cafe', 'library'],
                                    'presence': [['r0', 'r1', 'r2'], ['r0', 'r1', 'r2'], ['r0', 'r1']],
                                    'sizes': [3, 3, 2],
                                    'events': ['form:arrive_together', 'move_together',
                                               'move_together+leave', 'dissolve']})
        self.assertEqual(d['labels'], ['scheduled', 'coordinated', 'coordinated'])
        self.assertEqual(d['sample']['segment_minutes'], [110, 40, 60])
        self.assertEqual(d['sample']['leave_minute'], {'r2': 150})
        self.assertEqual(d['membership'], [
            {'type': 'move_together', 'between_segments': [0, 1], 'roles': ['r0', 'r1', 'r2']},
            {'type': 'move_together', 'between_segments': [1, 2], 'roles': ['r0', 'r1']},
            {'type': 'leave', 'between_segments': [1, 2], 'roles': ['r2']}])
        self.assertEqual(d['went'], {'r0': 'residence', 'r1': 'unknown', 'r2': 'residence'})
        self.assertTrue(mo.consistent(d))

    def test_inner_window_is_continuing(self):
        d = mo.describe(lecture_cafe_library(['a', 'b', 'c']), 1, 1)
        self.assertEqual(d['key']['events'], ['continuing', 'continues'])
        self.assertEqual(d['key']['sizes'], [3])

    def test_the_leaver_gets_the_same_role_whoever_it_is(self):
        # In one instance m2 leaves, in another m0 leaves: canonical roles make both 'r2 leaves'.
        a = lecture_cafe_library(['a', 'b', 'c'])
        b = lecture_cafe_library(['d', 'e', 'f'])
        b['segments'][2]['present'] = ['m1', 'm2']
        for e in b['membership_events']:
            if e['type'] == 'leave':
                e['roles'] = ['m0']
        da, db = mo.describe(a, 0, 2), mo.describe(b, 0, 2)
        self.assertEqual(da['key'], db['key'])
        self.assertEqual(db['sample']['leave_minute'], {'r2': 150})

    def test_events_follow_presence_not_raw_events(self):
        r = lecture_cafe_library(['a', 'b', 'c'])
        r['membership_events'].append({'type': 'leave', 'bin': r['segments'][1]['start_bin'] + 2, 'roles': ['m0']})
        d = mo.describe(r, 0, 2)          # m0 is still present in most of the cafe and in the library
        self.assertTrue(mo.consistent(d))
        self.assertEqual([e['roles'] for e in d['membership'] if e['type'] == 'leave'], [['r2']])
        self.assertEqual(d['unexplained_raw_events'], 1)
        broken = dict(d, membership=[{'type': 'leave', 'between_segments': [1, 2], 'roles': ['r0']}])
        self.assertFalse(mo.consistent(broken))

    def test_structural_key_pools_start_and_end_markers(self):
        observed = lecture_cafe_library(['a', 'b', 'c'])
        censored = lecture_cafe_library(['d', 'e', 'f'])
        censored['censored'] = {'start': True, 'end': True}
        dk = lambda r, mode: mo.describe(r, 0, 2, mode)['key']
        self.assertNotEqual(dk(observed, 'detailed'), dk(censored, 'detailed'))
        self.assertEqual(dk(observed, 'structural'), dk(censored, 'structural'))
        self.assertNotIn('events', dk(observed, 'structural'))

    def test_support_floor(self):
        exported, summary = mo.mine(many(20))
        full = [m for m in exported if len(m['key']['slots']) == 3]
        self.assertEqual(len(full), 1)
        self.assertEqual(full[0]['support']['roster_days'], 20)
        self.assertEqual(full[0]['support']['distinct_devices'], 60)
        self.assertEqual(full[0]['segments'][2]['present'], ['r0', 'r1'])
        self.assertEqual(summary['motif_coverage'], 1.0)
        exported, summary = mo.mine(many(19))
        self.assertEqual(exported, [])
        self.assertEqual(summary['motif_coverage'], 0.0)

    def test_one_roster_on_one_day_counts_once(self):
        same = [lecture_cafe_library(['a', 'b', 'c'], day=1, offset=k) for k in range(30)]
        exported, _ = mo.mine(same)
        self.assertEqual(exported, [])                      # 1 roster-day, 3 devices, 1 date

    def test_samples_are_capped_and_export_holds_no_ids(self):
        exported, _ = mo.mine(many(200), max_samples=16)
        self.assertTrue(all(len(m['samples']) <= 16 for m in exported))
        text = json.dumps(exported)
        for secret in ('k0a', 'FENS-1054', 'UC-cafe', 'IC-lib', '_keys', 'place_id'):
            self.assertNotIn(secret, text)


def exposure_file(week, classroom_weekday_hour14=100.0):
    hours = [0.0] * 24
    hours[14] = classroom_weekday_hour14
    hours[16] = 50.0
    return {'week': week, 'exposure': {'classroom': {'weekday': hours, 'weekend': [0.0] * 24},
                                       'cafe': {'weekday': [10.0] * 24}}}


class RateTests(unittest.TestCase):
    def test_bands_and_day_types(self):
        self.assertEqual(mo.band_of(0), '00-06')
        self.assertEqual(mo.band_of(14), '12-15')
        self.assertEqual(mo.band_of(23), '18-24')
        self.assertEqual((mo.day_type(4), mo.day_type(5)), ('weekday', 'weekend'))

    def test_exposure_sums_weeks_into_bands(self):
        total, weeks = mo.combine_exposure([exposure_file('2016-10-24'), exposure_file('2016-10-31', 300.0)])
        self.assertEqual(weeks, ['2016-10-24', '2016-10-31'])
        self.assertEqual(total['classroom']['12-15', 'weekday'], 400.0)
        self.assertEqual(total['classroom']['15-18', 'weekday'], 100.0)
        self.assertEqual(total['cafe']['12-15', 'weekday'], 60.0)

    def test_formation_and_occurrence_rates_are_separate(self):
        total, _ = mo.combine_exposure([exposure_file('2016-10-24')])
        exported, _ = mo.mine(many(20), exposure=total)
        [full] = [m for m in exported if len(m['key']['slots']) == 3]
        formation, occurrence = full['rates']['formation'], full['rates']['occurrence']
        self.assertEqual(formation['place_type'], 'classroom')
        self.assertEqual((formation['total'], occurrence['total']), (20, 20))
        by = {(r['hour_band'], r['day_type']): r for r in formation['by_context']}
        early = sum(1 for k in range(20) if (170 + k) * 5 // 60 < 15)
        self.assertEqual(by['12-15', 'weekday']['count'], early)
        self.assertEqual(formation['overall_per_100_device_hours'], round(100 * 20 / 150, 4))
        [inner] = [m for m in exported if m['key']['events'][0] == 'continuing' and len(m['key']['slots']) == 1
                   and m['key']['place_types'] == ['cafe']]
        self.assertIsNone(inner['rates']['formation'])               # it never starts a group
        self.assertEqual(inner['rates']['occurrence']['total'], 20)
        self.assertEqual(full['support']['observed_formations'], 20)

    def test_unobserved_formation_gives_no_formation_rate(self):
        total, _ = mo.combine_exposure([exposure_file('2016-10-24')])
        records = many(20)
        for r in records:
            r['censored']['start'] = True
        exported, _ = mo.mine(records, exposure=total)
        [full] = [m for m in exported if len(m['key']['slots']) == 3]
        self.assertEqual(full['key']['events'][0], 'form:unobserved')
        self.assertIsNone(full['rates']['formation'])
        self.assertEqual(full['rates']['occurrence']['total'], 0)    # its start is not observed either
        inner = [m for m in exported if m['key']['events'][0] == 'continuing' and m['key']['place_types'][0] == 'cafe']
        self.assertTrue(inner and all(m['rates']['occurrence']['total'] == 20 for m in inner))


class CoverageTests(unittest.TestCase):
    def test_coverage_is_split(self):
        exported, summary = mo.mine(many(20))
        cov = summary['coverage']
        self.assertEqual((cov['any_window'], cov['single_segment'], cov['multi_segment'], cov['full_sequence']),
                         (1.0, 1.0, 1.0, 1.0))
        self.assertEqual(summary['roles_and_events']['inconsistent_windows'], 0)

    def test_only_short_motifs_survive(self):
        # 20 rosters share the cafe segment; their full walks differ, so only short motifs pass the floor.
        records = many(20)
        for k, r in enumerate(records):
            r['segments'][2]['place_type'] = f'type{k}'
        _, summary = mo.mine(records)
        cov = summary['coverage']
        # cafe is covered (alone and as classroom > cafe); the last, unique segment never is
        self.assertEqual((cov['any_window'], cov['single_segment'], cov['multi_segment'], cov['full_sequence']),
                         (0.5, 0.5, 0.5, 0.0))

    def test_structural_mode_merges_variants(self):
        records = many(20)
        for r in records[:10]:
            r['censored'] = {'start': True, 'end': True}
        detailed, _ = mo.mine(records)
        structural, _ = mo.mine(records, key_mode='structural')
        self.assertFalse([m for m in detailed if len(m['key']['slots']) == 3])     # 10 + 10, both under 20
        [full] = [m for m in structural if len(m['key']['slots']) == 3]
        self.assertEqual(full['start_markers'], {'form:arrive_together': 10, 'form:unobserved': 10})
        self.assertEqual(full['end_markers'], {'dissolve': 10, 'unobserved_end': 10})
        self.assertEqual(full['support']['observed_formations'], 10)



if __name__ == '__main__':
    unittest.main()
