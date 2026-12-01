"""Sample simulated stays using the UPC and IIIT-Delhi occupancy protocols."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from itertools import islice

from .common import Stay, _identifier, _seconds, mapped_stays


def _validated_grid(grid, *, windows=False):
    if not isinstance(grid, Mapping):
        raise ValueError("the sampling grid must map each unit ID to its timestamps")
    result = {}
    for unit, points in grid.items():
        _identifier(unit, "sampling unit ID")
        if isinstance(points, (str, bytes, Mapping)) or not isinstance(points, Iterable):
            raise ValueError("timestamps for each unit must be an iterable of seconds")
        times = []
        for point in points:
            _seconds(point, "sampling timestamp")
            if windows:
                if point % 600 != 0:
                    raise ValueError("IIIT window starts must align to 600-second boundaries")
                point = int(point)
            times.append(point)
        if len(times) != len(set(times)):
            raise ValueError(f"duplicate sampling timestamp for unit {unit!r}")
        result[unit] = sorted(times)
    return result


def _merged_intervals(stays, unit_by_region):
    """Yield disjoint intervals per agent after mapping regions to sensor units."""
    by_agent = defaultdict(list)
    for stay, unit in mapped_stays(stays, unit_by_region):
        if unit is not None:
            by_agent[stay.agent_id].append((stay.start_s, stay.end_s, unit))

    for intervals in by_agent.values():
        intervals.sort()
        start, end, unit = intervals[0]
        for next_start, next_end, next_unit in islice(intervals, 1, None):
            if next_start < end and next_unit != unit:
                raise ValueError("one agent occupies overlapping intervals in different sensor units")
            if next_unit == unit and next_start <= end:
                end = max(end, next_end)
                continue
            yield unit, start, end
            start, end, unit = next_start, next_end, next_unit
        yield unit, start, end


def _occupancy_changes(stays, unit_by_region, grid, devices_per_agent):
    _seconds(devices_per_agent, "devices_per_agent")
    if devices_per_agent <= 0:
        raise ValueError("devices_per_agent must be positive")
    changes = {unit: defaultdict(int) for unit in grid}
    for unit, start, end in _merged_intervals(stays, unit_by_region):
        if unit in changes:
            changes[unit][start] += 1
            changes[unit][end] -= 1
    return changes


def _counts_at(changes, times, devices_per_agent):
    """Sweep change points once per unit, treating each stay as [start, end)."""
    events = iter(sorted(changes.items()))
    event = next(events, None)
    count = 0
    for point in times:
        while event is not None and event[0] <= point:
            count += event[1]
            event = next(events, None)
        yield _seconds(count * devices_per_agent, "scaled count")


def upc_counts(stays: Iterable[Stay], unit_by_region, sample_times_by_ap, *, devices_per_agent=1.0):
    """Return expected device counts at the supplied irregular AP timestamps.

    Times are seconds on the same clock as the stays. Stay starts are inclusive
    and ends exclusive. A region mapped to None contributes no coverage. Each
    queried AP gets a row even if no region maps to it or no agents are present.
    Rows are ordered by AP ID and timestamp. A positive fractional scaling
    factor yields expected device counts without rounding.
    """
    grid = _validated_grid(sample_times_by_ap)
    changes = _occupancy_changes(stays, unit_by_region, grid, devices_per_agent)
    rows = []
    for unit in sorted(grid):
        times = grid[unit]
        for point, count in zip(times, _counts_at(changes[unit], times, devices_per_agent)):
            rows.append({"unit_id": unit, "t_s": point, "count": count})
    return rows


def iiit_counts(stays: Iterable[Stay], unit_by_region, window_starts_by_building, *, devices_per_agent=1.0):
    """Return each building's peak minute-sampled occupancy per requested window.

    Window starts are multiples of 600 seconds on the shared local-time clock.
    For start t the ten samples are t, t+60, ..., t+540. The output timestamp
    labels the start. Coverage, scaling and ordering follow upc_counts.
    """
    grid = _validated_grid(window_starts_by_building, windows=True)
    changes = _occupancy_changes(stays, unit_by_region, grid, devices_per_agent)
    rows = []
    for unit in sorted(grid):
        starts = grid[unit]
        minutes = (start + offset for start in starts for offset in range(0, 600, 60))
        counts = _counts_at(changes[unit], minutes, devices_per_agent)
        for start in starts:
            maximum = max(islice(counts, 10))
            rows.append({"unit_id": unit, "t_s": start, "count": maximum})
    return rows
