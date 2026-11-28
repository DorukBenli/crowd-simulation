"""Evidence for device pairs that share at least one directed Wi-Fi handoff."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from itertools import combinations


DAY_BINS = 288
WEEK_BINS = 7 * DAY_BINS
_DAY_MASKS = tuple(((1 << DAY_BINS) - 1) << (day * DAY_BINS) for day in range(7))


@dataclass(frozen=True, slots=True)
class PairEvidence:
    left: str
    right: str
    joint_bins: int
    same_bins: int
    days: int
    matched_handoffs: int
    consistent: bool

    @property
    def apart_bins(self):
        return self.joint_bins - self.same_bins


def validated_runs(row):
    """Check the saved weekly state schema, including unknown time and bin totals."""
    if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
        raise ValueError("A weekly state needs a nonempty device identifier")
    runs = row.get("runs")
    if not isinstance(runs, (tuple, list)) or not runs:
        raise ValueError("A weekly state needs a nonempty run-length partition")
    cursor = known = 0
    previous = None
    for run in runs:
        if not isinstance(run, (tuple, list)) or len(run) != 3:
            raise ValueError("Each run needs a start, end and access point")
        start, end, ap = run
        if type(start) is not int or type(end) is not int or start != cursor or not start < end <= WEEK_BINS:
            raise ValueError("Runs must exactly partition the week")
        if ap is not None and (not isinstance(ap, str) or not ap):
            raise ValueError("An access point must be a nonempty string or null")
        if cursor and ap == previous:
            raise ValueError("Adjacent equal states must be coalesced")
        if ap is not None:
            known += end - start
        cursor, previous = end, ap
    if (cursor != WEEK_BINS or type(row.get("known_bins")) is not int
            or type(row.get("unknown_bins")) is not int or known != row["known_bins"]
            or WEEK_BINS - known != row["unknown_bins"]):
        raise ValueError("Bin totals must agree with the full weekly partition")
    return runs


@dataclass(slots=True)
class _WeekState:
    known: int
    by_ap: dict
    daily_handoffs: tuple


def _index_week(rows):
    states, arrivals = {}, defaultdict(list)
    for row in rows:
        runs = validated_runs(row)
        device = row["id"]
        if device in states:
            raise ValueError("A device may occur only once per week")
        known, by_ap, daily = 0, {}, [0] * 7
        previous_ap, previous_end = None, 0
        for start, end, ap in runs:
            if ap is None:
                continue
            length = end - start
            bits = ((1 << length) - 1) << start
            known |= bits
            by_ap[ap] = by_ap.get(ap, 0) | bits
            # Follow the source detector: only stable runs generate handoffs and
            # at most two intervening bins may separate the source and destination.
            if length >= 2:
                if previous_ap is not None and previous_ap != ap and start - previous_end <= 2:
                    arrivals[previous_ap, ap, start].append(device)
                    daily[start // DAY_BINS] += 1
                previous_ap, previous_end = ap, end
        states[device] = _WeekState(known, by_ap, tuple(daily))
    return states, arrivals


def _count_matches(arrivals, matching):
    for (source, dest, t), devices in arrivals.items():
        for a, b in combinations(devices, 2):
            matching[(a, b) if a < b else (b, a)] += 1
        if t % DAY_BINS:
            # A device cannot repeat the same directed handoff within two
            # bins: the two stable runs in a return already require four.
            # Consequently every match within ±1 bin is one-to-one.
            previous = arrivals.get((source, dest, t - 1), ())
            for a in devices:
                for b in previous:
                    matching[(a, b) if a < b else (b, a)] += 1


def _pair_evidence(left, right, matches, weekly_states):
    joint_bins = same_bins = days = possible_matches = 0
    for states in weekly_states:
        a, b = states.get(left), states.get(right)
        if a is None or b is None:
            continue
        joint = a.known & b.known
        joint_bins += joint.bit_count()
        days += sum(bool(joint & mask) for mask in _DAY_MASKS)
        small, large = a.by_ap, b.by_ap
        if len(small) > len(large):
            small, large = large, small
        same_bins += sum((bits & large.get(ap, 0)).bit_count() for ap, bits in small.items())
        possible_matches += sum(map(min, a.daily_handoffs, b.daily_handoffs))
    # Each day's count is bounded by that day's less-active device total;
    # equality of the sums therefore requires equality on every joint handoff day.
    return PairEvidence(left, right, joint_bins, same_bins, days, matches, matches == possible_matches)


def build_evidence(weeks):
    """Return all device IDs and sorted evidence for pairs with a matched handoff.

    Each input is (ISO Monday, iterable of saved weekly state records).
    Co-observation and conflicts count across all supplied weeks, including
    days without handoffs. Day membership of a handoff follows its arrival bin.
    """
    weekly_states, dates, devices, matching = [], set(), set(), Counter()
    for week, rows in weeks:
        monday = date.fromisoformat(week)
        if monday.isoformat() != week or monday.weekday() != 0 or week in dates:
            raise ValueError("Expected distinct ISO Monday dates")
        dates.add(week)
        states, arrivals = _index_week(rows)
        _count_matches(arrivals, matching)
        weekly_states.append(states)
        devices.update(states)
        del arrivals
    if not dates:
        raise ValueError("At least one fitting week is required")
    evidence = [_pair_evidence(a, b, matching[a, b], weekly_states) for a, b in sorted(matching)]
    return devices, evidence
