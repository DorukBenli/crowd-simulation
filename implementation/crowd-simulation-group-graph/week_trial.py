"""Run both group detectors on one week, straight from the raw CSV, for quick experiments.

Same functions and default parameters as export_dataset.py, but only the target
week plus its recurrence history weeks are read, and nothing but aggregate
counts is written. Example:

    python3 implementation/crowd-simulation-group-graph/week_trial.py \
        --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --week 2016-11-07

--raw-clock reproduces the original, uncorrected timestamp reading (every
row taken as campus time) so the effect of the clock fix can be measured.
"""
import argparse
import csv
import json
import tempfile
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import build_graph as bg
import recurrence_graph as rg
from export_dataset import state_records
from graph_files import write_records

WEEK = bg.WEEK_BINS * bg.BIN
TURKISH = {'ÖÖ': 'AM', 'ÖS': 'PM', 'Ã\u0096Ã\u0096': 'AM', 'Ã\u0096S': 'PM'}


def raw_clock_minute(value):
    """The original reader: every row taken as campus time (no timezone conversion)."""
    day, clock, period = value.strip().split()
    period = TURKISH.get(period, period)
    month, dom, year = map(int, day.split('/'))
    hour, minute = map(int, clock.split(':'))
    if not (1 <= hour <= 12 and 0 <= minute < 60 and period in ('AM', 'PM')):
        raise ValueError('Unexpected clock format')
    return date(year, month, dom).toordinal() * 1440 + (hour % 12 + 12 * (period == 'PM')) * 60 + minute


def read_weeks(path, starts, parse, max_hours, quality):
    """One CSV pass. Returns {week_start: {device: {(a, b, ap_name)}}}, week-relative minutes."""
    sessions = {w: defaultdict(set) for w in starts}
    lo, hi = min(starts), max(starts) + WEEK
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != ['router_name', 'connect_at', 'disconnect_at', 'kbps', 'os', 'device_id']:
            raise ValueError('Unexpected CSV schema')
        for row in reader:
            quality['source_rows'] += 1
            try:
                a, b = parse(row['connect_at']), parse(row['disconnect_at'])
            except (ValueError, TypeError, AttributeError):
                quality['invalid_time'] += 1
                continue
            if b <= a:
                quality['nonpositive_interval'] += 1
                continue
            if b - a > max_hours * 60:
                quality['overlong_interval'] += 1
                continue
            if b <= lo or a >= hi:
                continue
            dev, ap = row['device_id'].strip(), row['router_name'].strip()
            if not dev or not ap:
                quality['missing_identity'] += 1
                continue
            for w in starts:
                if a < w + WEEK and b > w:
                    sessions[w][dev].add((max(a, w) - w, min(b, w + WEEK) - w, ap))
                    quality['fragments_in_selected_weeks'] += 1
    return sessions


def encode(by_device, ranks):
    """Integer devices and per-week AP codes, as export_dataset.load_week produces."""
    routers, sessions = {}, defaultdict(set)
    for dev, intervals in by_device.items():
        d = ranks.setdefault(dev, len(ranks))
        for a, b, ap in intervals:
            sessions[d].add((a, b, routers.setdefault(ap, len(routers))))
    return sessions, {v: k for k, v in routers.items()}


def summarize(nodes, links, edges):
    sizes = Counter(n['size'] for n in nodes)
    return {
        'accepted_pairs': len(edges),
        'snapshots': len(nodes),
        'tracks': len({n['group_id'] for n in nodes}),
        'devices_in_groups': len({d for n in nodes for d in n['members']}),
        'categories': dict(Counter(n['category'] for n in nodes)),
        'size_distribution': {str(k): sizes[k] for k in sorted(sizes)},
        'links': dict(Counter(link['category'] for link in links)),
        'ownership_or_companion_ambiguous_pairs': sum(e['ownership_or_companion_ambiguous'] for e in edges),
    }


def week_starts(args):
    target = date.fromisoformat(args.week)
    if target.weekday() != 0:
        raise SystemExit('--week must be a Monday (YYYY-MM-DD)')
    start = target.toordinal() * 1440
    return start, [start - k * WEEK for k in range(args.history_weeks - 1, -1, -1)]


def write_history(by_week, history_starts, ranks, aliases, tmp):
    """Recurrence history weeks, written exactly as export_dataset does. Returns their directories."""
    history = []
    for w in history_starts:
        sessions, ap_ids = encode(by_week[w], ranks)
        aliases.update({d: f'd{d}' for d in sessions})
        states, masks, _ = bg.make_states(sessions, Counter())
        directory = Path(tmp) / date.fromordinal(w // 1440).isoformat()
        write_records(directory / 'states.jsonl.gz', state_records(sessions, states, masks, aliases, ap_ids))
        pairs = rg.co_presence(masks, ap_ids, Counter())
        write_records(directory / 'co_presence.jsonl.gz', rg.presence_records(pairs, aliases))
        history.append(directory)
    return history


def detect_week(by_device, start, ranks, aliases, history, args):
    """Both detectors on one week of {device: {(a, b, ap_name)}}; same steps as export_dataset.analyze."""
    stats = Counter()
    sessions, ap_ids = encode(by_device, ranks)
    aliases.update({d: f'd{d}' for d in sessions})
    states, masks, transitions = bg.make_states(sessions, stats)
    movement_edges, movement_activity = bg.pair_evidence(
        transitions, masks, args.min_shared_minutes, args.score_threshold, stats)
    movement_nodes, movement_links = bg.group_snapshots(movement_activity, masks, states, start)
    pairs = rg.co_presence(masks, ap_ids, stats)
    recurrence_edges, recurrence_activity = rg.detect(pairs, masks, ap_ids, aliases, history, movement_activity, args)
    recurrence_nodes, recurrence_links = bg.group_snapshots(recurrence_activity, masks, states, start)
    return {'devices': len(sessions), 'stats': stats,
            'movement': (movement_edges, movement_nodes, movement_links),
            'recurrence': (recurrence_edges, recurrence_nodes, recurrence_links)}


def run(args):
    started = time.perf_counter()
    start, starts = week_starts(args)
    parse = raw_clock_minute if args.raw_clock else bg.parse_minute
    quality = Counter()
    by_week = read_weeks(args.input, starts, parse, args.max_session_hours, quality)

    ranks, aliases = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        history = write_history(by_week, starts[:-1], ranks, aliases, tmp)
        found = detect_week(by_week[start], start, ranks, aliases, history, args)

    stats = found['stats']
    movement_edges, movement_nodes, movement_links = found['movement']
    recurrence_edges, recurrence_nodes, recurrence_links = found['recurrence']
    baseline = {(n['window'], tuple(n['members'])) for n in movement_nodes}
    result = {
        'week': args.week, 'clock': 'raw (uncorrected)' if args.raw_clock else 'campus (corrected)',
        'history_weeks': args.history_weeks,
        'parameters': {k: getattr(args, k) for k in ('max_session_hours', 'min_shared_minutes', 'score_threshold',
                                                      'recurrence_days', 'recurrence_minutes', 'recurrence_threshold')},
        'input_quality': dict(quality),
        'target_week': {'devices': found['devices'], 'devices_with_known_bins': stats['devices_with_known_bins'],
                        'known_device_bins': stats['known_device_bins'],
                        'ambiguous_device_bins': stats['ambiguous_device_bins'],
                        'stable_ap_transitions': stats['stable_ap_transitions']},
        'movement': summarize(movement_nodes, movement_links, movement_edges),
        'recurrence': summarize(recurrence_nodes, recurrence_links, recurrence_edges),
        'identical_roster_windows': sum((n['window'], tuple(n['members'])) in baseline for n in recurrence_nodes),
        'elapsed_seconds': round(time.perf_counter() - started, 1),
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--input', type=Path, required=True, help='Raw Sabancı Wi-Fi CSV')
    parser.add_argument('--week', required=True, help='Monday of the target week, YYYY-MM-DD')
    parser.add_argument('--raw-clock', action='store_true', help='Use the original, uncorrected timestamp reading')
    parser.add_argument('--output', type=Path, help='Write the summary JSON here as well')
    parser.add_argument('--history-weeks', type=int, default=3)
    parser.add_argument('--max-session-hours', type=float, default=24)
    parser.add_argument('--min-shared-minutes', type=int, default=15)
    parser.add_argument('--score-threshold', type=float, default=0.5)
    parser.add_argument('--recurrence-days', type=int, default=3)
    parser.add_argument('--recurrence-minutes', type=int, default=45)
    parser.add_argument('--recurrence-threshold', type=float, default=0.5)
    args = parser.parse_args()
    args.input = args.input.expanduser()
    result = run(args)
    text = json.dumps(result, indent=1)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + '\n', encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
