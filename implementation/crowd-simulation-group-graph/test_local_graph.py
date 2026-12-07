"""Behavioral and persistence checks using small, fully specified observations."""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import build_graph as bg
import recurrence_graph as rg
import week_trial
from export_dataset import state_records
from graph_files import GraphDataset, write_records
from read_graph import verify

ARGS = SimpleNamespace(recurrence_days=3, recurrence_minutes=45, recurrence_threshold=0.5)


def campus_stamp(moment):
    """Campus-time source stamp: the export's Turkish ÖÖ/ÖS markers are campus time."""
    return moment.strftime('%m/%d/%Y %I:%M ') + ('ÖS' if moment.hour >= 12 else 'ÖÖ')


class ClockTests(unittest.TestCase):
    def test_turkish_markers_are_campus_time(self):
        self.assertEqual(bg.parse_minute('10/17/2016 9:05 ÖÖ') % 1440, 9 * 60 + 5)
        self.assertEqual(bg.parse_minute('10/17/2016 1:30 ÖS') % 1440, 13 * 60 + 30)

    def test_english_markers_are_us_pacific_time(self):
        base = datetime(2016, 1, 1).toordinal() * 1440
        # PDT (UTC-7) to Istanbul (UTC+3): +10 h, crossing into the next day.
        pdt = bg.parse_minute('11/5/2016 11:00 PM')
        self.assertEqual(divmod(pdt - base, 1440)[1], 9 * 60)
        self.assertEqual(pdt // 1440, datetime(2016, 11, 6).toordinal())
        # After the 6 Nov 2016 US fall-back, PST (UTC-8): +11 h.
        pst = bg.parse_minute('11/7/2016 12:00 AM')
        self.assertEqual((pst // 1440, pst % 1440), (datetime(2016, 11, 7).toordinal(), 11 * 60))


def stationary(days, devices=(0, 1, 2)):
    sessions = {d: {(day * 1440 + 540, day * 1440 + 600, 0) for day in days} for d in devices}
    states, masks, transitions = bg.make_states(sessions, Counter())
    return sessions, states, masks, transitions


class LocalGraphTests(unittest.TestCase):
    def setUp(self):
        output = bg.HERE / 'output'
        output.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='local-graph-test-', dir=output)
        self.root = Path(self.temp.name).resolve()
        self.assertTrue(self.root.is_relative_to(output.resolve()))

    def tearDown(self):
        self.temp.cleanup()

    def test_stationary_group_is_new_and_incidental_pair_is_rejected(self):
        _, states, masks, transitions = stationary([0, 1, 2])
        baseline, movement = bg.pair_evidence(transitions, masks, 15, 0.5, Counter())
        self.assertEqual(baseline, [])
        pairs = rg.co_presence(masks, {0: 'ap0'}, Counter())
        edges, active = rg.detect(pairs, masks, {0: 'ap0'}, {i: f'd{i}' for i in masks}, [], movement, ARGS)
        groups, _ = bg.group_snapshots(active, masks, states, datetime(2016, 11, 7).date().toordinal() * 1440)
        self.assertEqual(len(edges), 3)
        self.assertEqual(len(groups), 6)
        self.assertTrue(all(g['size'] == 3 and g['category'] == 'standing_gathering' for g in groups))
        _, _, masks, _ = stationary([0], (0, 1))
        pairs = rg.co_presence(masks, {0: 'ap0'}, Counter())
        self.assertEqual(rg.detect(pairs, masks, {0: 'ap0'}, {0: 'd0', 1: 'd1'}, [], {}, ARGS)[0], [])

    def test_recurrence_accumulates_across_weeks(self):
        aliases = {i: f'd{i}' for i in range(3)}
        history = []
        for index in range(2):
            directory = self.root / str(index)
            sessions, states, masks, _ = stationary([0])
            pairs = rg.co_presence(masks, {0: 'ap0'}, Counter())
            write_records(directory / 'states.jsonl.gz', state_records(sessions, states, masks, aliases, {0: 'ap0'}))
            write_records(directory / 'co_presence.jsonl.gz', rg.presence_records(pairs, aliases))
            history.append(directory)
        edges, _ = rg.detect(pairs, masks, {0: 'ap0'}, aliases, history, {}, ARGS)
        self.assertEqual(len(edges), 3)
        self.assertTrue(all(e['supported_days'] == 3 and e['shared_minutes_in_history'] == 180 for e in edges))

    def test_alone_observations_reduce_similarity(self):
        sessions, _, _, _ = stationary([0, 1, 2], (0, 1))
        for day in range(3):
            sessions[0].add((day * 1440 + 600, day * 1440 + 1200, 1))
            sessions[1].add((day * 1440 + 600, day * 1440 + 1200, 2))
        _, masks, _ = bg.make_states(sessions, Counter())
        aps = {0: 'ap0', 1: 'ap1', 2: 'ap2'}
        pairs = rg.co_presence(masks, aps, Counter())
        self.assertEqual(rg.detect(pairs, masks, aps, {0: 'd0', 1: 'd1'}, [], {}, ARGS)[0], [])

    def test_conflicting_and_short_observations_do_not_make_groups(self):
        sessions = {0: {(540, 600, 0), (540, 600, 1)}, 1: {(540, 600, 0)}, 2: {(540, 545, 0)}}
        _, masks, _ = bg.make_states(sessions, Counter())
        self.assertEqual(set(masks), {1})
        self.assertEqual(rg.co_presence(masks, {0: 'ap0', 1: 'ap1'}, Counter()), {})

    def test_full_files_boundaries_gaps_resume_and_corruption(self):
        source, output = self.root / 'input.csv', self.root / 'graph'
        rows = []
        for day in range(3):
            a = datetime(2016, 11, 7, 9) + timedelta(days=day)
            for dev in ('A', 'B', 'C'):
                rows.append(['AP-X', a, a + timedelta(hours=1), '0', '-', dev])
        rows += [['AP-Y', datetime(2016, 11, 13, 23, 50), datetime(2016, 11, 14, 0, 20), '0', '-', 'isolate'],
                 ['AP-Y', datetime(2016, 11, 28, 9), datetime(2016, 11, 28, 9, 4), '0', '-', 'short'],
                 ['AP-Y', datetime(2016, 11, 7, 9), '', '0', '-', 'invalid']]
        rows.append(rows[0])  # Duplicate kept with provenance, deduplicated for inference.
        with source.open('w', encoding='utf-8', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['router_name', 'connect_at', 'disconnect_at', 'kbps', 'os', 'device_id'])
            for row in reversed(rows):  # Unsorted source.
                writer.writerow([campus_stamp(v) if isinstance(v, datetime) else v for v in row])
        command = [sys.executable, str(bg.HERE / 'export_dataset.py'), '--input', str(source), '--output', str(output)]
        completed = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        dataset = GraphDataset(output)
        self.assertEqual(dataset.weeks, ['2016-11-07', '2016-11-14', '2016-11-21', '2016-11-28'])
        self.assertEqual(dataset.manifest['totals']['movement']['snapshots'], 0)
        self.assertEqual(dataset.manifest['totals']['recurrence']['snapshots'], 6)
        # The single-week runner must reproduce the exporter on the same input.
        trial = week_trial.run(SimpleNamespace(
            input=source, week='2016-11-07', raw_clock=False, history_weeks=3, max_session_hours=24,
            min_shared_minutes=15, score_threshold=0.5, **vars(ARGS)))
        self.assertEqual((trial['movement']['snapshots'], trial['recurrence']['snapshots']), (0, 6))
        self.assertEqual(trial['recurrence']['accepted_pairs'], 3)
        self.assertEqual(len(list(dataset.catalog('devices'))), 6)
        self.assertEqual(len(list(dataset.observations())), 13)
        self.assertEqual(list(dataset.read('states', '2016-11-21')), [])
        self.assertEqual(list(dataset.read('states', '2016-11-28'))[0]['known_bins'], 0)
        self.assertTrue(verify(dataset)['passed'])
        reader = [sys.executable, str(bg.HERE / 'read_graph.py'), '--dataset', str(output)]
        query = subprocess.run(reader + ['--kind', 'states', '--limit', '1'], capture_output=True, text=True)
        self.assertEqual(query.returncode, 0, query.stderr)
        self.assertEqual(json.loads(query.stdout)['week'], '2016-11-07')
        exported = self.root / 'week.json'
        result = subprocess.run(reader + ['--week', '2016-11-07', '--export-week', str(exported)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        graph = json.loads(exported.read_text())
        self.assertEqual(len(graph['group_nodes']), 6)
        self.assertEqual(len(graph['pair_edges']), 3)
        behavior_path = self.root / 'behavior.json'
        behavior_cmd = [sys.executable, str(bg.HERE / 'export_behavior_graph.py'),
                        '--dataset', str(output), '--method', 'recurrence', '--output', str(behavior_path)]
        result = subprocess.run(behavior_cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        behavior = json.loads(behavior_path.read_text())
        self.assertEqual(behavior['counts']['nodes'], 6)
        self.assertEqual(behavior['counts']['edges'], 3)
        self.assertEqual({n['type'] for n in behavior['nodes']}, {'group_snapshot'})
        self.assertEqual({n['category'] for n in behavior['nodes']}, {'standing_gathering'})
        self.assertEqual({e['category'] for e in behavior['edges']}, {'continuation'})
        self.assertNotIn('device_nodes', behavior)
        self.assertNotIn('pair_edges', behavior)
        original_bytes = behavior_path.read_bytes()
        refused = subprocess.run(behavior_cmd, capture_output=True, text=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(behavior_path.read_bytes(), original_bytes)
        empty_cmd = behavior_cmd[:-1] + [str(self.root / 'empty-behavior.json'), '--week', '2016-11-21']
        empty = subprocess.run(empty_cmd, capture_output=True, text=True)
        self.assertEqual(empty.returncode, 0, empty.stderr)
        self.assertEqual(json.loads((self.root / 'empty-behavior.json').read_text())['counts']['nodes'], 0)
        # Simulate interruption after the first completed week; resume uses saved files.
        manifest = dataset.manifest
        manifest['complete'] = False
        manifest['weeks'] = manifest['weeks'][:1]
        (output / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        resumed = subprocess.run(command + ['--resume'], capture_output=True, text=True)
        self.assertEqual(resumed.returncode, 0, resumed.stdout + resumed.stderr)
        self.assertTrue(verify(GraphDataset(output))['passed'])
        target = output / 'weeks/2016-11-07/recurrence_events.jsonl.gz'
        with target.open('ab') as handle:
            handle.write(b'corrupt')
        with self.assertRaisesRegex(ValueError, 'Checksum'):
            verify(GraphDataset(output))


if __name__ == '__main__':
    unittest.main()
