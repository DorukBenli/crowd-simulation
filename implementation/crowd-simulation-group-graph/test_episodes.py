"""Episode extraction on tiny, fully specified weeks (minutes from Monday 00:00)."""
import unittest

import episodes as ep

NINE = 9 * 60


def run(by_device):
    found, ap_ids, ranks, _ = ep.extract(by_device, 0)
    name = {v: k for k, v in ranks.items()}
    return [{**e, 'pair': {name[e['u']], name[e['v']]}, 'aps': [ap_ids[a] for a in e['aps']]} for e in found]


class EpisodeTests(unittest.TestCase):
    def test_two_devices_together_for_an_hour(self):
        [e] = run({'a': {(NINE, NINE + 60, 'X')}, 'b': {(NINE, NINE + 60, 'X')}})
        self.assertEqual((e['together_minutes'], e['weighted_minutes'], e['median_crowd']), (60, 60.0, 2))
        self.assertEqual((e['start_bin'], e['end_bin'], e['moves_together']), (NINE // 5, (NINE + 60) // 5, 0))

    def test_moving_together_keeps_one_episode(self):
        trip = {(NINE, NINE + 30, 'X'), (NINE + 30, NINE + 60, 'Y')}
        [e] = run({'a': set(trip), 'b': set(trip)})
        self.assertEqual((e['aps'], e['moves_together'], e['together_minutes']), (['X', 'Y'], 1, 60))

    def test_apart_bins_split_episodes(self):
        a = {(NINE, NINE + 60, 'X')}
        b = {(NINE, NINE + 20, 'X'), (NINE + 20, NINE + 35, 'Y'), (NINE + 35, NINE + 60, 'X')}
        found = run({'a': a, 'b': b})
        self.assertEqual(sorted(e['together_minutes'] for e in found), [20, 25])

    def test_short_unknown_gap_is_bridged_long_gap_is_not(self):
        a = {(NINE, NINE + 90, 'X')}
        short = {(NINE, NINE + 20, 'X'), (NINE + 30, NINE + 50, 'X')}           # 10-minute silence
        long_gap = {(NINE, NINE + 20, 'X'), (NINE + 40, NINE + 60, 'X')}        # 20-minute silence
        [e] = run({'a': a, 'b': short})
        self.assertEqual((e['together_minutes'], e['unknown_minutes']), (40, 10))
        self.assertEqual(len(run({'a': a, 'b': long_gap})), 2)

    def test_crowd_weight_and_minimum_length(self):
        crowd = {d: {(NINE, NINE + 30, 'X')} for d in 'abc'}
        found = run(crowd)
        self.assertEqual(len(found), 3)
        self.assertTrue(all(e['weighted_minutes'] == 15.0 and e['median_crowd'] == 3 for e in found))
        self.assertEqual(run({'a': {(NINE, NINE + 10, 'X')}, 'b': {(NINE, NINE + 10, 'X')}}), [])


class ContextTests(unittest.TestCase):
    def test_arrival_from_the_same_place_is_observed(self):
        a = {(NINE - 30, NINE, 'Z'), (NINE, NINE + 60, 'X')}
        b = {(NINE - 10, NINE + 5, 'Z'), (NINE + 5, NINE + 60, 'X')}   # only 10 min together at Z
        [e] = run({'a': a, 'b': b})
        self.assertEqual((e['start_reason'], e['arrival_lag_minutes'], e['came_from_same_place']), ('apart', 5, True))
        self.assertEqual(e['u_before_ap'], e['v_before_ap'])

    def test_unobserved_start_is_censored(self):
        [e] = run({'a': {(NINE, NINE + 60, 'X')}, 'b': {(NINE, NINE + 60, 'X')}})
        self.assertEqual((e['start_reason'], e['end_reason'], e['arrival_lag_minutes']), ('unobserved', 'unobserved', None))
        self.assertFalse(e['came_from_same_place'])

    def test_lagged_joint_move_splits_but_links(self):
        a = {(NINE, NINE + 30, 'X'), (NINE + 30, NINE + 60, 'Y')}
        b = {(NINE, NINE + 35, 'X'), (NINE + 35, NINE + 60, 'Y')}
        first, second = sorted(run({'a': a, 'b': b}), key=lambda e: e['start_bin'])
        self.assertEqual((first['end_reason'], first['left_to_same_place'], first['departure_lag_minutes']),
                         ('apart', True, 5))
        self.assertEqual((first['gap_to_next_minutes'], first['kind'], second['aps']), (5, 'co_dwelling', ['Y']))
        self.assertEqual(second['start_reason'], 'apart')

    def test_presence_edge_bridges_short_silence_and_reports_week_edge(self):
        state = [-1, 0, 0, -1, 0, 0, 1, -1, -1, -1, 2]
        self.assertEqual(ep.presence_edge(state, 4, 0, -1), (1, 'week_edge', None))
        self.assertEqual(ep.presence_edge(state, 1, 0, 1), (5, 'observed', 1))
        self.assertEqual(ep.presence_edge(state[:6] + [-1, -1, -1, 2], 5, 0, 1), (5, 'unobserved', 2))


class CandidateAndProfileTests(unittest.TestCase):
    def test_exact_candidates_keep_episode_the_prefilter_misses(self):
        week = {'a': {(620, 635, 'X')}, 'b': {(620, 635, 'X')}}     # straddles windows 20 and 21
        self.assertEqual(len(ep.extract(week, 0)[0]), 1)
        self.assertEqual(len(ep.extract(week, 0, candidates='prefilter')[0]), 0)

    def test_crowd_profile_rebuilds_per_bin_crowd_across_moves_and_gaps(self):
        a = {(NINE, NINE + 15, 'X'), (NINE + 15, NINE + 30, 'Y')}
        b = {(NINE, NINE + 15, 'X'), (NINE + 20, NINE + 30, 'Y')}   # silent 9:15-9:20
        c = {(NINE, NINE + 10, 'X')}                                  # third device in X briefly
        found, ap_ids, ranks, stats = ep.extract({'a': a, 'b': b, 'c': c}, 0)
        [e] = [e for e in found if len(e['aps']) == 2]
        self.assertEqual(([ap_ids[x] for x in e['aps']], e['ap_change_bins'], e['bridged_bins']),
                         (['X', 'Y'], [NINE // 5 + 4], [NINE // 5 + 3]))
        self.assertEqual(ep.crowd_profile(e, stats['occupancy']), [3, 3, 2, 2, 2])


class AuditTests(unittest.TestCase):
    def test_episode_straddling_two_windows_is_counted_as_missed(self):
        # 10:20-10:35: two bins in window 20, one in window 21 -> prefilter never pairs them.
        week = {'a': {(620, 635, 'X')}, 'b': {(620, 635, 'X')}}
        _, _, _, stats = ep.extract(week, 0, audit=2, candidates='prefilter')
        audit = stats['candidate_audit']
        self.assertEqual((stats['episodes'], audit['episodes_exact'], audit['episodes_missed']), (0, 1, 1))


if __name__ == '__main__':
    unittest.main()
