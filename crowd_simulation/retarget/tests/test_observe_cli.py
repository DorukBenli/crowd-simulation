"""Exercise the operator entry point with small, fully specified schedules."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from crowd_simulation.retarget.observe.common import Stay


ROOT = Path(__file__).resolve().parents[3]


def cli(sensor, request, *args):
    return subprocess.run(
        [sys.executable, "-m", "crowd_simulation.retarget.observe", sensor, "-", *args],
        cwd=ROOT, input=json.dumps(request), text=True, capture_output=True, check=False,
    )


class ObservationInterfaceTests(unittest.TestCase):
    def test_schedule_file_to_each_sensor(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "request.json")
            request = {
                "stays": [{"agent_id": "a", "region_id": "room",
                           "planned_start_s": 0, "stay_s": 600, "group_id": None}],
                "unit_by_region": {"room": "unit"},
            }
            for sensor, grid in [
                ("sabanci", {}),
                ("upc", {"sample_times_by_ap": {"unit": [15, 600]}}),
                ("iiit", {"window_starts_by_building": {"unit": [0, 600]}}),
            ]:
                with self.subTest(sensor=sensor):
                    path.write_text(json.dumps(request | grid), encoding="utf-8-sig")
                    run = subprocess.run(
                        [sys.executable, "-m", "crowd_simulation.retarget.observe", sensor, str(path)],
                        cwd=ROOT, text=True, capture_output=True, check=True,
                    )
                    result = json.loads(run.stdout)
                    if sensor == "sabanci":
                        self.assertEqual(result[0]["runs"], [[0, 2, "unit"], [2, 2016, None]])
                    else:
                        self.assertEqual([row["count"] for row in result], [1, 0])

    def test_current_campus_scenario_converts_minutes_and_skips_travel(self):
        scenario = {"schema_version": 1, "kind": "campus_mini_simulation", "agents": [
            {"id": "a", "events": [
                {"type": "stay", "place_id": "room", "start": 0, "end": 0.5},
                {"type": "move", "from_place": "room", "to_place": "yard", "start": 0.5, "end": 1},
                {"type": "stay", "place_id": "yard", "start": 1, "end": 2},
            ]}
        ]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "scenario.json")
            path.write_text(json.dumps(scenario), encoding="utf-8")
            request = {"unit_by_region": {"room": "A", "yard": None}, "scenario_offset_s": 60,
                       "sample_times_by_ap": {"A": [59, 60, 89, 90, 121]}}
            run = cli("upc", request, "--scenario", str(path))
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual([row["count"] for row in json.loads(run.stdout)], [0, 1, 1, 0, 0])

    def test_unmapped_place_and_unexpected_options_fail_at_cli(self):
        row = {"agent_id": "a", "region_id": "unmapped", "planned_start_s": 0, "stay_s": 30}
        request = {"unit_by_region": {}, "sample_times_by_ap": {"A": [0]}, "stays": [row]}
        for payload, message in [(request, "Missing sensor mapping"),
                                 (request | {"week_start_s": 0}, "Unexpected fields"),
                                 (request | {"stays": {}}, "array")]:
            with self.subTest(message=message):
                run = cli("upc", payload)
                self.assertEqual(run.returncode, 2, run.stderr)
                self.assertIn(message, run.stderr)
                self.assertEqual(run.stdout, "")

    def test_bad_stay_fields_fail_before_aggregation(self):
        for values in [("", "r", 0, 1), ("a", " ", 0, 1), ("a", "r", True, 1),
                       ("a", "r", 0, float("inf")), ("a", "r", 0, float("nan")),
                       ("a", "r", 2, 1), ("a", "r", 1, 1), ("a", "r", 0, 10**400)]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                Stay(*values)

    def test_seeds_and_methods_cannot_be_pooled_accidentally(self):
        row = {"agent_id": "a", "region_id": "r", "planned_start_s": 0, "stay_s": 60}
        request = {"sample_times_by_ap": {"ap": [0]}, "unit_by_region": {"r": "ap"}}
        for second in [row | {"run_id": "seed-2"}, row]:
            run = cli("upc", request | {"stays": [row | {"run_id": "seed-1"}, second]})
            self.assertEqual(run.returncode, 2, run.stderr)
            self.assertIn("one run", run.stderr)
