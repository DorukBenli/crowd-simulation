"""Fold-local, typed place motifs and empirical joint timing for WI-3."""

from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date
from random import Random

from .identity import digest
from social_behaviors.pattern_assets import route_slots
from social_behaviors.pattern_data import BIN_MINUTES, DAY_BINS


# Shared WI-3/WI-4 scene vocabulary. A generic room code gives no function.
PLACE_TYPES = frozenset({
    "classroom", "lecture_theatre", "corridor", "stairs", "cafe", "gate", "outdoor",
    "courtyard", "parking", "library", "residence", "office", "other",
})
MIN_DAYS, MIN_PEOPLE, MIN_DATES, MAX_SAMPLES = 20, 5, 3, 128


def shared_type(place):
    kind = place["place_type"]
    return kind if kind in PLACE_TYPES and not place.get("encoding_warning") else "other"


def place_spans(spans, ap_places, allowed):
    """Return contiguous, day-local place runs after masking, with boundaries intact."""
    result = []
    for span in spans:
        stays = []
        for ap, start, end, _ in span:
            place = ap_places[ap]
            if place not in allowed:
                if stays:
                    result.append(stays)
                stays = []
                continue
            start, end = start % DAY_BINS, (end - 1) % DAY_BINS + 1
            if stays and stays[-1][0] == place:
                stays[-1] = (place, stays[-1][1], end)
            else:
                stays.append((place, start, end))
        if stays:
            result.append(stays)
    return result


def handoff_interval(last_end, next_start):
    """Bound elapsed travel between observed bin centres; missing bins may hide any activity."""
    if next_start < last_end:
        raise ValueError("Stays overlap")
    return [0, (next_start - last_end + 1) * BIN_MINUTES]


def occurrences(stays, types):
    for start in range(len(stays) - 1):
        for stop in range(start + 2, min(start + 4, len(stays)) + 1):
            window = stays[start:stop]
            places = [place for place, _, _ in window]
            key = tuple(zip(route_slots(places), (types[p] for p in places)))
            yield key, start, stop


def motif_id(key):
    return ">".join(f"{slot}/{kind}" for slot, kind in key)


def timing(stays, start, stop, weekday):
    window = stays[start:stop]
    return {
        "durations_minutes": [(end - begin) * BIN_MINUTES for _, begin, end in window],
        "start_minute": window[0][1] * BIN_MINUTES, "weekday": weekday,
        "left_censored": [i == 0 for i in range(start, stop)],
        "right_censored": [i == len(stays) - 1 for i in range(start, stop)],
        "gap_intervals_minutes": [handoff_interval(a[2], b[1]) for a, b in zip(window, window[1:])],
    }


def draw_joint(motif, rng):
    """Draw all observed times, gaps and flags from the same identity-day."""
    return deepcopy(rng.choice(motif["samples"]))


def dwell_curve(counts):
    """Kaplan–Meier survival at observed times, excluding unknown arrivals upstream."""
    risk = sum(counts.values())
    survival = 1.0
    curve = []
    for minutes in sorted({t for t, _ in counts}):
        departures, censored = counts[minutes, False], counts[minutes, True]
        survival *= (risk - departures) / risk
        curve.append(dict(minutes=minutes, at_risk=risk, departures=departures,
                          right_censored=censored, survival=survival))
        risk -= departures + censored
    return curve


@dataclass
class Pool:
    rng: Random
    people: set = field(default_factory=set)
    dates: set = field(default_factory=set)
    days: int = 0
    samples: list = field(default_factory=list)
    starts: dict = field(default_factory=lambda: defaultdict(Counter))
    dwell: dict = field(default_factory=lambda: defaultdict(Counter))

    def add(self, person, day, sample):
        self.people.add(person)
        self.dates.add(day)
        self.days += 1
        if not sample["left_censored"][0]:
            self.starts[sample["weekday"]][sample["start_minute"]] += 1
        for i, duration in enumerate(sample["durations_minutes"]):
            if not sample["left_censored"][i]:
                self.dwell[i][duration, sample["right_censored"][i]] += 1
        if self.days <= MAX_SAMPLES:
            self.samples.append(sample)
        else:
            index = self.rng.randrange(self.days)
            if index < MAX_SAMPLES:
                self.samples[index] = sample


class MotifMiner:
    def __init__(self, types, seed):
        self.types = types
        self.seed = seed
        self.pools = {}
        self.coverage = defaultdict(Counter)
        self.days = 0

    def add_day(self, person, day, spans):
        """Input has exactly one record per merged identity and calendar date."""
        weekday = date.fromisoformat(day).weekday()
        counts, selected = Counter(), {}
        self.days += 1
        for stays in spans:
            for i, (place, start, end) in enumerate(stays):
                counter = self.coverage[self.types[place]]
                counter["stays"] += 1
                counter["observed_minutes"] += (end - start) * BIN_MINUTES
                counter["left_censored"] += i == 0
                counter["right_censored"] += i == len(stays) - 1
                counter["fully_observed"] += 0 < i < len(stays) - 1
            for key, start, stop in occurrences(stays, self.types):
                if key not in self.pools:
                    self.pools[key] = Pool(Random(digest([self.seed, key])))
                counts[key] += 1
                if self.pools[key].rng.randrange(counts[key]) == 0:
                    selected[key] = stays, start, stop
        for key, (stays, start, stop) in selected.items():
            self.pools[key].add(person, day, timing(stays, start, stop, weekday))

    def finish(self):
        motifs, estimates = [], {}
        for key, pool in sorted(self.pools.items()):
            if pool.days < MIN_DAYS or len(pool.people) < MIN_PEOPLE or len(pool.dates) < MIN_DATES:
                continue
            motifs.append(dict(slots=[s for s, _ in key], place_types=[k for _, k in key],
                               identity_days=pool.days, identities=len(pool.people),
                               dates=len(pool.dates), samples=pool.samples))
            estimates[motif_id(key)] = {
                "known_starts_by_weekday_minute": dict(pool.starts),
                "dwell_by_position": [dwell_curve(pool.dwell[i]) for i in range(len(key))],
            }
        return {"schema_version": 2, "motifs": motifs}, estimates


def validate_export(library):
    """Closed release schema, including every nested field and five-minute clock."""
    def check(condition):
        if not condition:
            raise ValueError("Invalid WI-3 aggregate motif export")

    def integer(value, low, high):
        return type(value) is int and low <= value <= high

    def grid(value, low, high):
        return integer(value, low, high) and value % BIN_MINUTES == 0

    check(type(library) is dict and set(library) == {"schema_version", "motifs"}
          and type(library["schema_version"]) is int and library["schema_version"] == 2
          and type(library["motifs"]) is list)
    seen = set()
    for row in library["motifs"]:
        check(type(row) is dict and set(row) == {
            "slots", "place_types", "identity_days", "identities", "dates", "samples"})
        slots, types = row["slots"], row["place_types"]
        check(type(slots) is list and 2 <= len(slots) <= 4 and all(type(s) is str for s in slots))
        n = len(slots)
        check(slots == route_slots(slots) and all(a != b for a, b in zip(slots, slots[1:])))
        check(type(types) is list and len(types) == n and all(type(t) is str and t in PLACE_TYPES for t in types))
        key = tuple(zip(slots, types))
        check(len(dict(key)) == len(set(key)) and key not in seen)
        seen.add(key)
        days = row["identity_days"]
        check(type(days) is int and days >= MIN_DAYS and integer(row["identities"], MIN_PEOPLE, days)
              and integer(row["dates"], MIN_DATES, days) and days <= row["identities"] * row["dates"])
        check(type(row["samples"]) is list and len(row["samples"]) == min(MAX_SAMPLES, days))
        for sample in row["samples"]:
            check(type(sample) is dict and set(sample) == {
                "start_minute", "weekday", "durations_minutes", "gap_intervals_minutes",
                "left_censored", "right_censored"})
            durations = sample["durations_minutes"]
            check(type(durations) is list and len(durations) == n and all(grid(t, 5, 1440) for t in durations))
            check(grid(sample["start_minute"], 0, 1435) and sample["start_minute"] + sum(durations) <= 1440)
            check(integer(sample["weekday"], 0, 6))
            for side in ("left_censored", "right_censored"):
                flags = sample[side]
                check(type(flags) is list and len(flags) == n and all(type(f) is bool for f in flags))
            check(not any(sample["left_censored"][1:]) and not any(sample["right_censored"][:-1]))
            gaps = sample["gap_intervals_minutes"]
            check(type(gaps) is list and len(gaps) == n - 1 and all(
                type(g) is list and all(type(t) is int for t in g) and g == [0, BIN_MINUTES] for g in gaps))
