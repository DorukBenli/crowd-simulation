"""Checks for the planted-group benchmark on small, fully specified weeks."""
import unittest

import planted_groups as pg
import week_trial as wt

DAY = 1440
T = 0          # target week start (week-relative times are used inside each week)
H = -wt.WEEK   # one history week before it


def routine(day_start, aps=('X', 'Y'), days=range(4)):
    """Four hours alternating between two APs every 30 minutes."""
    out = set()
    for day in days:
        for k in range(8):
            a = day * DAY + day_start + 30 * k
            out.add((a, a + 30, aps[k % len(aps)]))
    return out


def plant(kind, follower, weekly=False, windows=((600, 720),)):
    return {'kind': kind, 'weekly': weekly, 'leader': 'L', 'followers': [follower],
            'windows': list(windows), 'seed': 1}


class InjectTests(unittest.TestCase):
    def setUp(self):
        target = {'L': routine(540), 'F': routine(1200, ('Z', 'W')), 'N': routine(1200, ('Q', 'R'))}
        history = {'L': routine(900, ('P',)), 'F': routine(540, ('Z',))}
        self.weeks = {H: history, T: target}

    def leader_window(self):
        return {iv for iv in self.weeks[T]['L'] if 600 <= iv[0] and iv[1] <= 720}

    def test_clean_positive_copies_leader_inside_window_only(self):
        weeks = pg.inject(self.weeks, T, [plant('positive', 'F')], pg.NOISE['clean'])
        week = weeks[T]
        self.assertEqual({iv for iv in week['F'] if iv[0] >= 600 and iv[1] <= 720}, self.leader_window())
        self.assertTrue({iv for iv in self.weeks[T]['F'] if iv[0] >= 720 or iv[1] <= 600} <= week['F'])
        self.assertEqual(week['L'], self.weeks[T]['L'])
        self.assertIs(weeks[H], self.weeks[H])  # one-week plants leave history untouched

    def test_weekly_positive_recurs_in_history_for_leader_and_follower(self):
        weeks = pg.inject(self.weeks, T, [plant('positive', 'F', weekly=True)], pg.NOISE['clean'])
        for device in ('L', 'F'):
            self.assertEqual({iv for iv in weeks[H][device] if 600 <= iv[0] and iv[1] <= 720}, self.leader_window())
        self.assertEqual(self.weeks[H]['F'], routine(540, ('Z',)))  # inputs are not modified

    def test_negative_copy_is_lagged_and_never_simultaneous(self):
        week = pg.inject(self.weeks, T, [plant('negative', 'N')], pg.NOISE['clean'])[T]
        lag = pg.LAG_MINUTES
        copied = {iv for iv in week['N'] if 600 + lag <= iv[0] < 720 + lag}
        self.assertEqual({(a - lag, b - lag, ap) for a, b, ap in copied}, self.leader_window())
        self.assertFalse({iv for iv in week['N'] if 600 <= iv[0] < 720})

    def test_negative_requires_leader_apart_at_lagged_time(self):
        leader = routine(540)
        self.assertTrue(pg.lag_is_apart(leader, [(600, 660)]))            # leader gone by 13:00-14:00
        self.assertFalse(pg.lag_is_apart(routine(540, days=[0]) | {(780, 900, 'X')}, [(600, 660)]))

    def test_noise_is_reproducible_per_plant(self):
        plants = [plant('positive', 'F', weekly=True)]
        self.assertEqual(pg.inject(self.weeks, T, plants, pg.NOISE['heavy']),
                         pg.inject(self.weeks, T, plants, pg.NOISE['heavy']))


class ReproducibilityTests(unittest.TestCase):
    def test_plan_and_noise_do_not_depend_on_python_hash_order(self):
        """Python randomises set iteration order per process; results must not change."""
        import subprocess
        import sys
        code = (
            "import json, planted_groups as pg\n"
            "week = {f'd{i}': {(d * 1440 + 540 + 30 * k, d * 1440 + 570 + 30 * k, f'AP{(i + k) % 5}')"
            " for d in range(5) for k in range(5)} for i in range(200)}\n"
            "plants = pg.plan(week, 10, 5, 0.5, 7)\n"
            "out = pg.inject({0: week}, 0, plants, pg.NOISE['heavy'])[0]\n"
            "print(json.dumps([plants, sorted((d, sorted(v)) for d, v in out.items())]))\n")
        runs = {subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, check=True,
                               cwd=str(pg.bg.HERE), env={'PYTHONHASHSEED': str(seed)}).stdout
                for seed in (1, 2, 3)}
        self.assertEqual(len(runs), 1)


class DescribeTests(unittest.TestCase):
    def test_movement_detectability_and_walking_windows(self):
        moving = pg.describe(plant('positive', 'F'), routine(540))           # X/Y every 30 min
        self.assertTrue(moving['movement_detectable'])
        self.assertEqual(moving['truth_windows'], {20, 21, 22, 23})          # 10:00-12:00
        self.assertTrue(moving['walking_windows'])
        still = pg.describe(plant('positive', 'F'), {(540, 780, 'X')})      # one AP all morning
        self.assertFalse(still['movement_detectable'])
        self.assertFalse(still['walking_windows'])

    def test_recurrence_day_gate_counts_days_across_the_horizon(self):
        three_days = [(600, 660), (DAY + 600, DAY + 660), (4 * DAY + 600, 4 * DAY + 660)]
        self.assertTrue(pg.describe(plant('positive', 'F', windows=three_days), routine(540))['recurrence_day_gate'])
        two_days = three_days[:2]
        self.assertFalse(pg.describe(plant('positive', 'F', windows=two_days), routine(540))['recurrence_day_gate'])
        self.assertTrue(pg.describe(plant('positive', 'F', weekly=True, windows=[(600, 660)]),
                                    routine(540))['recurrence_day_gate'])


class ScoreTests(unittest.TestCase):
    def test_recall_roster_labels_and_negative_rates(self):
        ranks = {d: i for i, d in enumerate('LFGMN')}
        plants = [{'kind': 'positive', 'weekly': False, 'leader': 'L', 'followers': ['F', 'G'],
                   'windows': [(540, 600)], 'seed': 0},
                  {'kind': 'negative', 'weekly': False, 'leader': 'M', 'followers': ['N'],
                   'windows': [(540, 600)], 'seed': 0}]
        facts = [{'truth_windows': {18, 19}, 'walking_windows': {18}, 'movement_detectable': True,
                  'recurrence_day_gate': False, 'length': '1-2h'},
                 {}]
        # Window 18: exact roster, walking. Window 19: two of three members (Jaccard 2/3), mislabelled walking.
        nodes = [{'window': 18, 'members': [0, 1, 2], 'category': 'walking_gathering'},
                 {'window': 19, 'members': [0, 1], 'category': 'walking_gathering'}]
        edges = [{'source': 0, 'target': 1}, {'source': 0, 'target': 2}, {'source': 3, 'target': 4}]
        found = {'movement': (edges, nodes, []), 'recurrence': ([], [], [])}
        movement = pg.score(plants, facts, found, ranks)['movement']
        self.assertEqual(movement['positive']['pair_recall'], round(2 / 3, 3))
        self.assertEqual(movement['positive']['window_recall'], 1.0)
        self.assertEqual(movement['positive']['exact_roster_rate'], 0.5)
        self.assertEqual(movement['positive']['label_agreement'], 0.5)
        self.assertEqual(movement['negative']['accepted_as_relationship'], 1.0)
        self.assertEqual(movement['negative']['grouped_in_a_snapshot'], 0.0)


if __name__ == '__main__':
    unittest.main()
