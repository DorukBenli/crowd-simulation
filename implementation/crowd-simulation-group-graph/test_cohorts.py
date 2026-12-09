"""Stays, events, anchors and cohorts on tiny, fully specified weeks."""
import unittest
from array import array

import cohorts as co
import place_map as pm
import week_trial as wt

CLASS, CAFE = 'FENS_1054_34:93@FENS', 'UC_Starbucks_d5:3d@UM'
TUESDAY = 1440


def lecture(day_start, n, offset=0, absent=()):
    """n devices at CLASS from about day_start to day_start + 110 minutes."""
    return {f'm{i}': {(day_start + offset + i % 3, day_start + offset + 110 - i % 2, CLASS)}
            for i in range(n) if i not in absent}


class StayTests(unittest.TestCase):
    def test_short_silence_is_bridged_and_short_stays_dropped(self):
        places = {0: ('a', 'room', 'A'), 1: ('b', 'room', 'B')}
        state = array('h', [0] * 4 + [-1] * 2 + [0] * 4 + [1] * 3 + [-1] * 3 + [1] * 8)
        self.assertEqual(co.stays(state, places), [(('a'), 0, 10), ('b', 16, 24)])


class EventTests(unittest.TestCase):
    def test_synchronous_core_defines_event_and_late_arrivals_attend(self):
        core = [(f'c{i}', 100 + i % 3, 122 - i % 2) for i in range(9)]
        late = [('late', 111, 122), ('brief', 118, 122)]
        [event] = co.find_events(core + late)
        self.assertEqual((event["start_bin"], event["end_bin"]), (101, 122))
        self.assertEqual(event['attendees'], {d for d, _, _ in core} | {'late'})

    def test_staggered_cafe_visits_make_no_event(self):
        visits = [(f'v{i}', 100 + i, 106 + i) for i in range(40)]   # one arrival every 5 minutes
        self.assertEqual(co.find_events(visits), [])


class AnchorTests(unittest.TestCase):
    def test_weekly_lecture_becomes_anchor_and_one_off_stays_non_recurring(self):
        slot = TUESDAY + 14 * 60 + 40
        weeks = {0: lecture(slot, 12),
                 wt.WEEK: lecture(slot, 12, offset=5),
                 2 * wt.WEEK: lecture(slot, 12, absent={0, 1})}
        weeks[0].update({f'x{i}': {(600 + i % 2, 660, CAFE)} for i in range(9)})  # one-off cafe gathering
        anchors, single, _, ranks, _, _ = co.detect(weeks)
        [a] = anchors
        self.assertEqual((a['label'], a['weekday'], a['start_minute'], len(a['weeks'])),
                         ('scheduled_event', 1, 14 * 60 + 40, 3))
        name = {v: k for k, v in ranks.items()}
        self.assertEqual({name[d] for d in a['cohort']}, {f'm{i}' for i in range(12)})
        self.assertEqual([e['place'] for _, e in single], [CAFE])

    def test_different_people_same_slot_is_not_an_anchor(self):
        slot = TUESDAY + 10 * 60 + 40
        first = lecture(slot, 10)
        second = {f'other{d}': v for d, v in lecture(slot, 10).items()}
        anchors, single, _, _, _, _ = co.detect({0: first, wt.WEEK: second})
        self.assertEqual((len(anchors), len(single)), (0, 2))


def event(day, start_minute, end_minute, people, place='room-1'):
    return {'place': place, 'day': day, 'start_bin': (day * 1440 + start_minute) // 5,
            'end_bin': (day * 1440 + end_minute) // 5, 'core': set(people), 'attendees': set(people)}


class MergeAndLabelTests(unittest.TestCase):
    INFO = {'room-1': ('room', 'Room 1')}

    def test_second_hour_anchor_merges_into_the_full_lecture(self):
        cohort = {f'p{i}' for i in range(12)}
        long_ = lambda: event(0, 10 * 60 + 50, 12 * 60 + 30, cohort)
        second = lambda: event(0, 11 * 60 + 45, 12 * 60 + 30, set(list(sorted(cohort))[:10]))
        weeks = {0: [long_()], 1: [long_()], 2: [second()], 3: [second()]}
        [a] = co.link_anchors(weeks, self.INFO)[0]
        self.assertEqual((a['start_minute'], a['end_minute'], a['merged_from'], len(a['weeks'])),
                         (10 * 60 + 50, 12 * 60 + 30, 2, 4))
        self.assertEqual(a['cohort'], sorted(cohort))

    def test_back_to_back_lectures_of_one_cohort_stay_apart(self):
        cohort = {f'p{i}' for i in range(12)}
        weeks = {0: [event(1, 10 * 60 + 45, 12 * 60 + 35, cohort)], 1: [event(1, 10 * 60 + 45, 12 * 60 + 35, cohort)],
                 2: [event(1, 11 * 60 + 55, 13 * 60 + 30, cohort)], 3: [event(1, 11 * 60 + 55, 13 * 60 + 30, cohort)]}
        self.assertEqual(len(co.link_anchors(weeks, self.INFO)[0]), 2)   # 40 of 95 minutes overlap

    def test_overlapping_anchors_of_different_people_stay_apart(self):
        first, other = {f'p{i}' for i in range(12)}, {f'q{i}' for i in range(12)}
        weeks = {0: [event(0, 650, 750, first)], 1: [event(0, 650, 750, first)],
                 2: [event(0, 705, 750, other)], 3: [event(0, 705, 750, other)]}
        self.assertEqual(len(co.link_anchors(weeks, self.INFO)[0]), 2)


class PlaceMapTests(unittest.TestCase):
    def test_off_campus_aps_are_excluded_before_extraction(self):
        karakoy = 'Karakoy_2.Kat_8a:d8@-'
        [row] = pm.propose([karakoy])
        self.assertEqual(row['place_type'], 'excluded')
        table = {karakoy: ('x', 'excluded', 'x'), CLASS: ('fens-1054', 'classroom', 'FENS 1054')}
        weeks = {0: {'a': {(600, 660, karakoy), (700, 760, CLASS)}, 'b': {(600, 660, karakoy)}}}
        kept, removed = pm.drop_excluded(weeks, table)
        self.assertEqual((kept, removed), ({0: {'a': {(700, 760, CLASS)}}}, 2))

    def test_proposal_merges_room_instances_only(self):
        rows = {r['ap_name']: r for r in pm.propose(['FASS_G062_1_33:e6@FASS', 'FASS_G062_2_3b:53@FASS',
                                                    'SGM_27:ec@SGM', 'SGM_28:9e@SGM', CLASS])}
        self.assertEqual(rows['FASS_G062_1_33:e6@FASS']['place_id'], rows['FASS_G062_2_3b:53@FASS']['place_id'])
        self.assertNotEqual(rows['SGM_27:ec@SGM']['place_id'], rows['SGM_28:9e@SGM']['place_id'])
        self.assertEqual((rows[CLASS]['place_id'], rows[CLASS]['place_type']), ('fens-1054', 'classroom'))
        self.assertEqual(rows['SGM_27:ec@SGM']['place_type'], 'unknown')

    def test_table_round_trip_and_two_ap_hall_becomes_one_place(self):
        import tempfile
        from pathlib import Path
        left, right = 'HALL_A_1@X', 'HALL_A_2@X'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'map.csv'
            pm.write(path, [{'ap_name': ap, 'place_id': 'hall-a', 'place_type': 'lecture_theatre',
                             'label': 'Hall A', 'rule': 'manual'} for ap in (left, right)])
            table = pm.read(path)
        slot = TUESDAY + 10 * 60 + 40
        week = {d: {(a, b, left if i % 2 else right) for a, b, _ in v}
                for i, (d, v) in enumerate(sorted(lecture(slot, 12).items()))}   # 6 + 6 devices per AP
        weeks = {0: week, wt.WEEK: week}
        self.assertEqual(co.detect(weeks)[0], [])                     # each AP alone is below 8 devices
        [a] = co.detect(weeks, table)[0]
        self.assertEqual((a['place'], a['label'], len(a['cohort'])), ('hall-a', 'scheduled_event', 12))


if __name__ == '__main__':
    unittest.main()
