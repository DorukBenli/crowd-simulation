import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from crowd_simulation import PROJECT_ROOT
from crowd_simulation.retarget.validate_motif_export import validate_file


class ReleaseFileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "motifs.json"

    def test_serialized_minimum_support_and_nested_duplicate(self):
        sample = dict(start_minute=100, weekday=3, durations_minutes=[5, 10],
                      left_censored=[True, False], right_censored=[False, True],
                      gap_intervals_minutes=[[0, 5]])
        motif = dict(slots=["L0", "L1"], place_types=["office", "other"], dates=4,
                     identities=5, identity_days=20, samples=[sample] * 20)
        payload = json.dumps(dict(schema_version=2, motifs=[motif]))
        self.path.write_text(payload, encoding="utf-8")
        self.assertEqual(validate_file(self.path), 1)
        self.path.write_text(payload.replace('"weekday": 3', '"weekday": "private", "weekday": 3', 1),
                             encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate_file(self.path)

    def test_cli_rejects_template_without_echoing_contents(self):
        self.path.write_text('{"identity":"private-test-identity","date":"2016-10-17","spans":[]}',
                             encoding="utf-8")
        run = subprocess.run([sys.executable, "-m", "crowd_simulation.retarget.validate_motif_export",
                              str(self.path)], cwd=PROJECT_ROOT, capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn("Rejected", run.stderr)
        self.assertNotIn("private-test-identity", run.stdout + run.stderr)
