"""A deterministic three-stop synthetic route with one FIFO doorway, in minutes."""

from math import isfinite
from numbers import Real
from typing import NamedTuple


class CorridorResult(NamedTuple):
    realised_rows: list[tuple[float, float, float]]
    door_wait_minutes: list[float]
    departure_drift_minutes: list[float]


def _minutes(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must contain finite nonnegative minutes")
    try:
        value = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} is outside the simulation clock range") from error
    if not isfinite(value) or value < 0:
        raise ValueError(f"{name} must contain finite nonnegative minutes")
    return value


def _values(values, name, size=None):
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} must be a sequence of minutes")
    try:
        result = tuple(_minutes(value, name) for value in values)
    except TypeError as error:
        raise ValueError(f"{name} must be a sequence of minutes") from error
    if size is not None and len(result) != size:
        raise ValueError(f"{name} must contain {size} values")
    return result


def execute_corridor(rows, start_minutes, *, controller, door_interval_minutes=1.5,
                     travel_minutes=(2.0, 3.0)):
    """Execute three dwells with fixed leg times and a capacity-one door at stop two.

    The door interval is the minimum separation between admissions. The first
    agent enters immediately. Equal arrival times are resolved by input index.
    'arrival' agents stay for the full duration from their actual arrivals.
    'scheduled' agents leave at each planned absolute end, or immediately if late.
    Results are in input order. Drift is actual minus planned last departure.
    """
    if controller not in ("arrival", "scheduled"):
        raise ValueError("controller must be 'arrival' or 'scheduled'")
    headway = _minutes(door_interval_minutes, "door_interval_minutes")
    leg_one, leg_two = _values(travel_minutes, "travel_minutes", 2)
    starts = _values(start_minutes, "start_minutes")
    try:
        durations = [_values(row, "dwell row", 3) for row in rows]
    except TypeError as error:
        raise ValueError("rows must contain three-stop dwell vectors") from error
    if len(starts) != len(durations):
        raise ValueError("start_minutes must contain one start per row")

    ready = [_minutes(start + first + leg_one, "door arrival")
             for start, (first, _, _) in zip(starts, durations)]
    waits = [0.0] * len(starts)
    last_entry = None
    for index in sorted(range(len(ready)), key=ready.__getitem__):
        entry = ready[index] if last_entry is None else max(ready[index], last_entry + headway)
        last_entry = _minutes(entry, "door admission")
        waits[index] = entry - ready[index]

    realised = []
    drift = []
    for index, (first, second, third) in enumerate(durations):
        late = waits[index]
        if controller == "arrival":
            realised.append((first, second, third))
            drift.append(late)
        else:
            # Fixed leg times preserve remaining lateness in transit. Each stay can
            # absorb at most its own duration before the agent departs immediately.
            late_at_third = max(0.0, late - second)
            realised.append((first, max(0.0, second - late), max(0.0, third - late_at_third)))
            drift.append(max(0.0, late_at_third - third))
        _minutes(ready[index] + second + leg_two + third + drift[-1], "last departure")
    return CorridorResult(realised, waits, drift)
