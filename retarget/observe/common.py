"""Inputs shared by the three observation operators. Times are local simulation seconds."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite


def _identifier(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _seconds(value, name):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError(f"{name} must be a finite number")
    try:
        finite = isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError(f"{name} must be a finite number")
    return value


@dataclass(frozen=True)
class Stay:
    """One agent occupies a region on [start_s, end_s). Gaps are unobserved."""

    agent_id: str
    region_id: str
    start_s: float
    end_s: float

    def __post_init__(self):
        _identifier(self.agent_id, "agent_id")
        _identifier(self.region_id, "region_id")
        _seconds(self.start_s, "start_s")
        _seconds(self.end_s, "end_s")
        if self.end_s <= self.start_s:
            raise ValueError("A stay must end after its start")


def mapped_stays(stays, unit_by_region):
    """Resolve a scene region to one observation unit or explicitly uncovered (None)."""
    if not isinstance(unit_by_region, Mapping):
        raise ValueError("unit_by_region must map region IDs to sensor unit IDs or null")
    for region, unit in unit_by_region.items():
        _identifier(region, "region_id")
        if unit is not None:
            _identifier(unit, "unit_id")
    for stay in stays:
        if not isinstance(stay, Stay):
            raise ValueError("Expected a Stay for each scheduled interval")
        if stay.region_id not in unit_by_region:
            raise ValueError(f"Missing sensor mapping for region {stay.region_id!r}")
        yield stay, unit_by_region[stay.region_id]


def schedule_stays(rows):
    """Read WI-5/6 schedule rows for one run. seq and group_id may also be present."""
    run_id = None
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            raise ValueError("Each schedule row must be an object")
        row_run = _identifier(row["run_id"], "run_id") if "run_id" in row else None
        if index and row_run != run_id:
            raise ValueError("Each observation request must contain one run; run_id differs across rows")
        run_id = row_run
        start = _seconds(row["planned_start_s"], "planned_start_s")
        duration = _seconds(row["stay_s"], "stay_s")
        yield Stay(row["agent_id"], row["region_id"], start, start + duration)


def scenario_stays(scenario, *, offset_s=0):
    """Adapt campus_assets.make_scenario's relative minutes onto a sensor clock."""
    if scenario.get("kind") != "campus_mini_simulation" or scenario.get("schema_version") != 1:
        raise ValueError("Expected a version 1 campus_mini_simulation")
    _seconds(offset_s, "scenario_offset_s")
    for agent in scenario["agents"]:
        agent_id = _identifier(agent["id"], "agent id")
        for event in agent["events"]:
            if event["type"] == "move":
                continue
            if event["type"] != "stay":
                raise ValueError(f"Unknown campus event type {event['type']!r}")
            start = _seconds(event["start"], "start") * 60 + offset_s
            end = _seconds(event["end"], "end") * 60 + offset_s
            yield Stay(agent_id, event["place_id"], start, end)
