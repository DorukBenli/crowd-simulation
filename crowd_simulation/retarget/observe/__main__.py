"""Project simulated schedules into Sabancı, UPC or IIIT-Delhi sensor observations."""

import argparse
import json
import sys
from pathlib import Path

from .aggregate import iiit_counts, upc_counts
from .common import scenario_stays, schedule_stays


def observe(sensor, request, *, scenario=None):
    if not isinstance(request, dict):
        raise ValueError("Expected a JSON object containing the observation request")
    fields_by_sensor = {
        "sabanci": {"week_start_s"},
        "upc": {"sample_times_by_ap", "devices_per_agent"},
        "iiit": {"window_starts_by_building", "devices_per_agent"},
    }
    allowed = fields_by_sensor[sensor] | {"unit_by_region", "stays", "scenario_offset_s"}
    extra = set(request) - allowed
    if extra:
        raise ValueError(f"Unexpected fields for {sensor}: {', '.join(sorted(extra))}")

    if scenario is None:
        if "scenario_offset_s" in request:
            raise ValueError("scenario_offset_s applies only when using --scenario")
        rows = request["stays"]
        if not isinstance(rows, list):
            raise ValueError("stays must be a JSON array of schedule rows")
        stays = schedule_stays(rows)
    else:
        if "stays" in request:
            raise ValueError("Supply either stays or --scenario")
        stays = scenario_stays(scenario, offset_s=request.get("scenario_offset_s", 0))

    mapping = request["unit_by_region"]
    if sensor == "sabanci":
        from .sabanci import sabanci_states
        return sabanci_states(stays, mapping, week_start_s=request.get("week_start_s", 0))
    scale = request.get("devices_per_agent", 1.0)
    if sensor == "upc":
        return upc_counts(stays, mapping, request["sample_times_by_ap"], devices_per_agent=scale)
    return iiit_counts(stays, mapping, request["window_starts_by_building"], devices_per_agent=scale)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sensor", choices=("sabanci", "upc", "iiit"))
    parser.add_argument("request", help="JSON request file, or - for standard input")
    parser.add_argument("--scenario", type=Path, help="Existing campus scenario JSON to observe")
    args = parser.parse_args()
    try:
        if args.request == "-":
            request = json.load(sys.stdin)
        else:
            request = json.loads(Path(args.request).read_text(encoding="utf-8-sig"))
        scenario = None
        if args.scenario:
            scenario = json.loads(args.scenario.read_text(encoding="utf-8-sig"))
            if not isinstance(scenario, dict):
                raise ValueError("Expected a JSON object in the scenario file")
        result = observe(args.sensor, request, scenario=scenario)
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.exit(2, f"Observation request failed: {error}\n")
    json.dump(result, sys.stdout, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
