"""Integration checks start from raw CSV, without any historical run folders."""
from copy import deepcopy
import csv
from datetime import datetime, timedelta
import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('behavior_pipeline', Path(__file__).with_name('run.py'))
pipeline = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pipeline)


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='behavior-pipeline-')
        cls.root = Path(cls.temporary.name)
        cls.source = cls.root / 'input.csv'
        cls.config = pipeline.read(pipeline.HERE / 'config.json')
        cls.config.update(train_weeks=['2017-01-02', '2017-01-09'], test_weeks=['2017-01-16'])
        cls.config['patterns'].update(per_length=1, shape_quota=0)
        with cls.source.open('w', encoding='utf-8', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['router_name', 'connect_at', 'disconnect_at', 'kbps', 'os', 'device_id'])
            for week in cls.config['train_weeks'] + cls.config['test_weeks']:
                for day in range(4):
                    start = datetime.fromisoformat(week) + timedelta(days=day, hours=9)
                    for device in range(5):
                        for step, room in enumerate(['1086', '1099', '1086', '1099', '1086']):
                            a, b = start + timedelta(minutes=30 * step), start + timedelta(minutes=30 * (step + 1))
                            writer.writerow([f'FASS_{room}_aa:bb@FASS', a.strftime('%m/%d/%Y %I:%M %p'),
                                             b.strftime('%m/%d/%Y %I:%M %p'), '0', '-', f'fixture-device-{device}'])
        cls.completed = cls.root / 'completed'
        cls.state = pipeline.execute(cls.source, cls.completed, cls.config)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def copy_output(self):
        target = self.root / self._testMethodName
        shutil.copytree(self.completed, target)
        return target

    def test_cold_raw_csv_to_named_role_assigned_assets(self):
        self.assertEqual(self.state['status'], 'completed')
        self.assertEqual(set(self.state['stages']), {'extraction', 'behaviors', 'movements', 'campus'})
        self.assertFalse(self.state['stages']['extraction']['reused_extraction'])
        self.assertGreater(self.state['summary']['assets'], 3)  # academic extension also ran
        self.assertGreater(pipeline.read(self.completed / 'behaviors/graph.json')['counts']['nodes'], 0)
        catalog = pipeline.read(self.completed / 'campus/catalog.json')
        self.assertTrue(all('FASS 10' in a['route'] for a in catalog['assets']))
        scenario = pipeline.read(self.completed / 'campus/scenario.json')
        self.assertEqual({a['role'] for a in scenario['agents']}, {'student', 'professor', 'staff', 'visitor'})
        self.assertNotIn('fixture-device-', (self.completed / 'campus/campus.html').read_text(encoding='utf-8'))

    def test_resume_verifies_without_recomputing(self):
        target = self.copy_output()
        before = (target / 'campus/campus.html').stat().st_mtime_ns
        with patch.object(pipeline, 'discover', side_effect=AssertionError('must reuse')):
            result = pipeline.execute(self.source, target, self.config)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(before, (target / 'campus/campus.html').stat().st_mtime_ns)

    def test_changed_input_or_config_is_rejected(self):
        target = self.copy_output()
        config = deepcopy(self.config)
        config['seed'] += 1
        with self.assertRaisesRegex(ValueError, 'changed'):
            pipeline.execute(self.source, target, config)
        source = self.root / 'changed.csv'
        source.write_bytes(self.source.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'changed'):
            pipeline.execute(source, target, self.config)

    def test_corruption_is_rejected_in_each_cached_layer(self):
        for relative in ['extraction/access_points.jsonl.gz', 'movements/catalog.json', 'campus/scenario.json']:
            target = self.root / ('corrupt-' + relative.split('/')[0])
            shutil.copytree(self.completed, target)
            with (target / relative).open('ab') as handle:
                handle.write(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                pipeline.execute(self.source, target, self.config)
            self.assertEqual(pipeline.read(target / 'pipeline.json')['status'], 'failed')

    def test_failed_stage_can_resume_and_does_not_publish_partial_assets(self):
        target = self.root / 'failure'
        shutil.copytree(self.completed / 'extraction', target / 'extraction')
        with patch.object(pipeline, 'discover', side_effect=ValueError('injected mining failure')):
            with self.assertRaisesRegex(ValueError, 'injected'):
                pipeline.execute(self.source, target, self.config)
        self.assertFalse((target / 'movements').exists())
        self.assertFalse((target / 'campus').exists())
        self.assertFalse((target / '.pipeline.lock').exists())
        result = pipeline.execute(self.source, target, self.config)
        self.assertEqual(result['status'], 'completed')
        self.assertTrue(result['stages']['extraction']['reused_extraction'])

    def test_missing_weeks_and_unowned_outputs_fail_before_mining(self):
        target = self.root / 'missing-weeks'
        shutil.copytree(self.completed / 'extraction', target / 'extraction')
        config = deepcopy(self.config)
        config['test_weeks'] = ['2017-01-23']
        with self.assertRaisesRegex(ValueError, 'missing from the raw data'):
            pipeline.execute(self.source, target, config)
        self.assertFalse((target / 'movements').exists())
        target = self.root / 'unowned'
        target.mkdir()
        (target / 'keep.txt').write_text('keep')
        with self.assertRaisesRegex(ValueError, 'Unowned'):
            pipeline.execute(self.source, target, self.config)
        self.assertEqual((target / 'keep.txt').read_text(), 'keep')

    def test_lock_and_invalid_configuration_are_rejected(self):
        target = self.copy_output()
        (target / '.pipeline.lock').write_text('another run')
        with self.assertRaisesRegex(ValueError, 'Another run'):
            pipeline.execute(self.source, target, self.config)
        self.assertTrue((target / '.pipeline.lock').exists())
        for key, value in [('seed', -1), ('academic_per_length', 40)]:
            config = deepcopy(self.config)
            config[key] = value
            with self.assertRaises(ValueError):
                pipeline.validate_config(config)


if __name__ == '__main__':
    unittest.main()
