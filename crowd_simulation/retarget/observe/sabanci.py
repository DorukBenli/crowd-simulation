"""Observe simulated Sabancı stays using the project's original state extractor."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
import sys

from crowd_simulation import PROJECT_ROOT

from .common import Stay, mapped_stays


# The extractor is a directory of scripts with sibling imports. Limit its search
# path to the import itself so other code keeps its usual module lookup order.
_EXTRACTOR = str(PROJECT_ROOT / "implementation" / "crowd-simulation-group-graph")
sys.path.insert(0, _EXTRACTOR)
try:
    from build_graph import BIN, WEEK_BINS, make_states
    from export_dataset import state_records
finally:
    sys.path.remove(_EXTRACTOR)

_WEEK_S = WEEK_BINS * BIN * 60


def sabanci_states(
    stays: Iterable[Stay],
    unit_by_region: Mapping[str, str | None],
    *,
    week_start_s: int = 0,
) -> list[dict]:
    """Return the extractor's full-week run-length records for simulated devices.

    Times are seconds from a local Monday midnight. Select one aligned week,
    clip intersecting half-open stays to it and floor both endpoints to whole
    minutes, matching the source clock's resolution. A region/subregion maps
    to one AP, or to None for uncovered space. Callers representing a place
    with several APs supply the agent's AP-specific subregion for each stay.

    Every device present in the week gets a row, even if all its stays are
    uncovered, too short to observe, or suppressed by the extractor. Run
    endpoints are five-minute bin offsets from the selected Monday.
    """
    if type(week_start_s) is not int or week_start_s % _WEEK_S:
        raise ValueError("week_start_s must be an integer multiple of 604800 seconds")

    week_end_s = week_start_s + _WEEK_S
    sessions = defaultdict(set)
    for stay, ap in mapped_stays(stays, unit_by_region):
        if stay.start_s >= week_end_s or stay.end_s <= week_start_s:
            continue
        agent_sessions = sessions[stay.agent_id]
        start = int((max(week_start_s, stay.start_s) - week_start_s) // 60)
        end = int((min(week_end_s, stay.end_s) - week_start_s) // 60)
        if ap is not None and end > start:
            agent_sessions.add((start, end, ap))

    rows = []
    for agent_id in sorted(sessions):
        # Process devices independently, so only one dense weekly array is live.
        # The extractor uses integer AP codes and exports their original labels.
        ap_codes = {}
        intervals = []
        for start, end, ap in sorted(sessions[agent_id]):
            code = ap_codes.setdefault(ap, len(ap_codes))
            intervals.append((start, end, code))
        device_sessions = {agent_id: intervals}
        states, masks, _ = make_states(device_sessions, Counter())
        ap_labels = {code: ap for ap, code in ap_codes.items()}
        rows.extend(state_records(device_sessions, states, masks, {agent_id: agent_id}, ap_labels))
    return rows
