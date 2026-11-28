"""Local, gap-preserving mining of observed AP sequences. No model/API calls."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import gzip
import hashlib
import json
from pathlib import Path
import random

from .evidence import fingerprint, number, read_json, require
from .pattern_assets import route_slots, shape_of

BIN_MINUTES = 5
DAY_BINS = 288
WEEK_BINS = 2016


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


class StateDataset:
    def __init__(self, path):
        self.path = Path(path)
        self.manifest = read_json(self.path / 'manifest.json')
        require(self.manifest.get('schema_version') == 1 and
                self.manifest.get('complete') is True, 'Need a complete schema-1 graph dataset')
        self.weeks = {w['week']: w for w in self.manifest['weeks']}

    def verify(self, weeks):
        require(weeks and len(weeks) == len(set(weeks)), 'Weeks must be nonempty and unique')
        result = {}
        for week in weeks:
            require(week in self.weeks and self.weeks[week]['complete'], 'Unknown/incomplete week')
            require(date.fromisoformat(week).weekday() == 0, 'Week must start on Monday')
            meta = self.weeks[week]['files']['states.jsonl.gz']
            path = self.path / 'weeks' / week / 'states.jsonl.gz'
            actual = file_hash(path)
            require(path.stat().st_size == meta['bytes'] and actual == meta['sha256'],
                    'State file differs from manifest: ' + week)
            result[week] = {'sha256': actual, 'rows': meta['rows']}
        return result

    def rows(self, week):
        seen = set()
        with gzip.open(self.path / 'weeks' / week / 'states.jsonl.gz', 'rt', encoding='utf-8') as handle:
            for line in handle:
                row = json.loads(line)
                require(isinstance(row['id'], str) and row['id'] not in seen, 'Duplicate/invalid device row')
                seen.add(row['id'])
                yield row
        require(len(seen) == self.weeks[week]['files']['states.jsonl.gz']['rows'], 'Row count mismatch')

    def days(self, weeks, stats=None):
        stats = stats if stats is not None else Counter()
        for week in sorted(weeks):
            monday = date.fromisoformat(week)
            for row in self.rows(week):
                stats['device_weeks'] += 1
                for day, spans in split_days(row, stats):
                    stats['device_days'] += 1
                    stats['spans'] += len(spans)
                    yield row['id'], (monday + timedelta(days=day)).isoformat(), spans


def split_days(row, stats=None):
    """Each span contains (AP, start bin, end bin, censored). Unknown/day boundaries split."""
    stats = stats if stats is not None else Counter()
    by_day = defaultdict(list)
    cursor, known, last_ap, previous = 0, 0, object(), None
    for run in row['runs']:
        require(isinstance(run, list) and len(run) == 3, 'Invalid run')
        start, end, ap = run
        require(type(start) is int and type(end) is int and start == cursor and
                start < end <= WEEK_BINS, 'Runs must exactly partition the week')
        require(ap is None or isinstance(ap, str) and bool(ap), 'Invalid AP')
        require(ap != last_ap, 'Adjacent equal runs must be compressed')
        cursor, last_ap = end, ap
        if ap is None:
            continue
        known += end - start
        if previous is not None:
            old_start, old_end, old_ap = previous
            if start - old_end == 1 and old_ap != ap and (old_end - 1) // DAY_BINS == start // DAY_BINS:
                stats['hypothetical_extra_transitions_if_bridge_5min'] += 1
        previous = (start, end, ap)
        for day in range(start // DAY_BINS, (end - 1) // DAY_BINS + 1):
            by_day[day].append((ap, max(start, day * DAY_BINS), min(end, (day + 1) * DAY_BINS)))
    require(cursor == WEEK_BINS and row['known_bins'] == known and
            row['unknown_bins'] == WEEK_BINS - known, 'Invalid run totals')
    stats['known_bins'] += known
    stats['unknown_bins'] += WEEK_BINS - known
    for day, events in sorted(by_day.items()):
        spans, span = [], []
        for event in events:
            if span and event[1] != span[-1][2]:
                spans.append(span)
                span = []
            span.append(event)
        if span:
            spans.append(span)
        result = [[(*event, i == 0 or i == len(span) - 1) for i, event in enumerate(span)] for span in spans]
        yield day, result


def windows(spans, max_length=4):
    for span in spans:
        aps = tuple(event[0] for event in span)
        for length in range(2, max_length + 1):
            for start in range(len(span) - length + 1):
                yield aps[start:start + length], span[start:start + length]


def weighted_median(counts):
    total = sum(counts.values())
    require(total > 0, 'No uncensored observed stays in training data')
    # Lower median is a valid absolute-error minimizer, including even samples.
    target, cumulative = (total - 1) // 2, 0
    for value, count in sorted(counts.items()):
        cumulative += count
        if cumulative > target:
            return value


def argmax(counter):
    return min(counter, key=lambda key: (-counter[key], key)) if counter else None


def fit_patterns(dataset, weeks, *, candidate_support=10, min_devices=5, min_dates=3,
                 max_length=4, reservoir_size=128, seed=7):
    number(candidate_support, 'candidate_support', 1, integer=True)
    number(min_devices, 'min_devices', 1, integer=True)
    number(min_dates, 'min_dates', 1, integer=True)
    number(max_length, 'max_length', 2, 6, integer=True)
    number(reservoir_size, 'reservoir_size', 1, 2048, integer=True)
    support, first, second, global_next = Counter(), defaultdict(Counter), defaultdict(Counter), Counter()
    dwell, ap_dwell, stats = Counter(), defaultdict(Counter), Counter()
    for _, _, spans in dataset.days(weeks, stats):
        support.update(set(route for route, _ in windows(spans, max_length)))
        for span in spans:
            for i, (ap, start, end, censored) in enumerate(span):
                if not censored:
                    duration = (end - start) * BIN_MINUTES
                    dwell[duration] += 1
                    ap_dwell[ap][duration] += 1
                if i:
                    first[span[i - 1][0]][ap] += 1
                    global_next[ap] += 1
                    stats['transitions'] += 1
                if i >= 2:
                    second[(span[i - 2][0], span[i - 1][0])][ap] += 1
    candidates = {route: {'support': count, 'devices': set(), 'dates': set(), 'samples': [],
                          'occurrences': 0, 'sampled_days': 0, 'start_hours': [0] * 24,
                          'weekdays': [0] * 7}
                  for route, count in support.items() if count >= candidate_support}
    rng = random.Random(seed)
    for device, day, spans in dataset.days(weeks):
        day_samples, day_counts = {}, Counter()
        for route, events in windows(spans, max_length):
            if route not in candidates:
                continue
            item = candidates[route]
            item['occurrences'] += 1
            day_counts[route] += 1
            if rng.randrange(day_counts[route]) == 0:
                day_samples[route] = {
                    'durations_minutes': [(e[2] - e[1]) * BIN_MINUTES for e in events],
                    'censored': [e[3] for e in events],
                    'start_minute': events[0][1] % DAY_BINS * BIN_MINUTES,
                    'weekday': date.fromisoformat(day).weekday()}
        for route, sample in day_samples.items():
            item = candidates[route]
            item['devices'].add(device)
            item['dates'].add(day)
            item['sampled_days'] += 1
            item['start_hours'][sample['start_minute'] // 60] += 1
            item['weekdays'][sample['weekday']] += 1
            if len(item['samples']) < reservoir_size:
                item['samples'].append(sample)
            else:
                position = rng.randrange(item['sampled_days'])
                if position < reservoir_size:
                    item['samples'][position] = sample
    accepted = {}
    for route, item in candidates.items():
        if len(item['devices']) >= min_devices and len(item['dates']) >= min_dates:
            require(item['sampled_days'] == item['support'], 'Support pass mismatch')
            item['distinct_devices'], item['distinct_dates'] = len(item.pop('devices')), len(item.pop('dates'))
            accepted[route] = item
    return {'candidates': accepted, 'stats': dict(stats), 'candidate_count_before_device_filter': len(candidates),
            'first': {k: argmax(v) for k, v in first.items()},
            'second': {k: argmax(v) for k, v in second.items()}, 'global_next': argmax(global_next),
            'global_dwell': weighted_median(dwell),
            'ap_dwell': {k: weighted_median(v) for k, v in ap_dwell.items()},
            'config': {'candidate_support': candidate_support, 'min_devices': min_devices,
                       'min_dates': min_dates, 'max_length': max_length, 'reservoir_size': reservoir_size,
                       'seed': seed, 'train_weeks': sorted(weeks)}}


def select_patterns(model, min_support=20, per_length=30, shape_quota=0):
    number(min_support, 'min_support', model['config']['candidate_support'], integer=True)
    number(per_length, 'per_length', 1, 1000, integer=True)
    number(shape_quota, 'shape_quota', 0, integer=True)
    result = {}
    for length in range(2, model['config']['max_length'] + 1):
        routes = [r for r, item in model['candidates'].items() if len(r) == length and item['support'] >= min_support]
        ranked = sorted(routes, key=lambda r: (-model['candidates'][r]['support'], r))
        groups = defaultdict(list)
        for route in ranked:
            groups[shape_of(route_slots(route))].append(route)
        quota = min(shape_quota, per_length // max(1, len(groups)))
        reserved = {route for group in groups.values() for route in group[:quota]}
        selected = reserved | set([route for route in ranked if route not in reserved][:per_length - len(reserved)])
        for route in ranked:
            if route not in selected:
                continue
            result[route] = model['candidates'][route]
    return result
