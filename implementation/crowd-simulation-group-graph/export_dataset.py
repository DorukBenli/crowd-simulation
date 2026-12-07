"""Build a complete local Wi-Fi graph dataset. CSV/JSON/gzip only; no database.

Run from the repository root. --resume continues completed staging/weekly files.
The original CSV and existing pilot reports are never modified.
"""
import argparse
import csv
import gzip
import hashlib
import json
import math
import sys
import time
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import date, timedelta
from pathlib import Path

import build_graph as bg
import recurrence_graph as rg
from audit_unclassified import explain
from graph_files import digest, records, write_json, write_records

WEEK = bg.WEEK_BINS * bg.BIN
OBS_FIELDS = ['source_row', 'device', 'ap', 'start_minute', 'end_minute',
              'source_start_minute', 'source_end_minute']
METHODS = ('movement', 'recurrence')


def dataset_taxonomy():
    taxonomy = json.loads(json.dumps(bg.TAXONOMY))
    taxonomy['version'] = '1.0-local-graph'
    taxonomy['categories']['standing_gathering']['limitation'] = (
        'Association stability does not establish standing. The movement detector misses '
        'stationary-only cohorts; the recurrence detector can extract repeated stationary co-presence.')
    return taxonomy


def monday(minute):
    day = date.fromordinal(minute // 1440)
    return (day - timedelta(days=day.weekday())).toordinal() * 1440


def week_name(minute):
    return date.fromordinal(minute // 1440).isoformat()


def pseudonym(value, prefix):
    return prefix + hashlib.sha256(value.encode('utf-8')).hexdigest()[:16]


def stage(path, out, max_hours):
    """A single unsorted CSV pass, with plain compressed weekly partitions."""
    quality, devices, aps, weekly = Counter(), {}, {}, defaultdict(Counter)
    first = last = last_interval = None
    with ExitStack() as stack:
        writers = {}
        handle = stack.enter_context(path.open(encoding='utf-8-sig', newline=''))
        reader = csv.DictReader(handle)
        if reader.fieldnames != ['router_name', 'connect_at', 'disconnect_at', 'kbps', 'os', 'device_id']:
            raise ValueError('Unexpected CSV schema')
        for source_row, row in enumerate(reader, 2):
            quality['source_rows'] += 1
            if quality['source_rows'] % 1000000 == 0:
                print(f"Staging: {quality['source_rows']:,} input rows", flush=True)
            if None in row or any(v is None for v in row.values()):
                quality['malformed_rows'] += 1
                continue
            dev, ap = row['device_id'].strip(), row['router_name'].strip()
            if dev:
                devices.setdefault(dev, {'id': pseudonym(dev, 'd'), 'source_rows': 0, 'valid_rows': 0})['source_rows'] += 1
            if ap:
                aps.setdefault(ap, {'id': pseudonym(ap, 'ap'), 'name': ap, 'source_rows': 0})['source_rows'] += 1
            try:
                a = bg.parse_minute(row['connect_at'])
            except (ValueError, TypeError, OverflowError):
                quality['invalid_start'] += 1
                continue
            first = a if first is None else min(first, a)
            last = a if last is None else max(last, a)
            try:
                b = bg.parse_minute(row['disconnect_at'])
            except (ValueError, TypeError, OverflowError):
                quality['missing_or_invalid_end'] += 1
                continue
            reason = ('nonpositive_interval' if b <= a else
                      'overlong_interval' if b - a > max_hours * 60 else
                      'missing_identity' if not ap or not dev else None)
            if reason:
                quality[reason] += 1
                continue
            quality['valid_interval_rows'] += 1
            devices[dev]['valid_rows'] += 1
            last_interval = b - 1 if last_interval is None else max(last_interval, b - 1)
            for w in range(monday(a), monday(b - 1) + WEEK, WEEK):
                name = week_name(w)
                if name not in writers:
                    directory = out / 'weeks' / name
                    directory.mkdir(parents=True, exist_ok=True)
                    stream = stack.enter_context(gzip.open(directory / 'observations.csv.gz.tmp', 'wt',
                                                         encoding='utf-8', newline='', compresslevel=1))
                    writers[name] = csv.writer(stream)
                    writers[name].writerow(OBS_FIELDS)
                writers[name].writerow([source_row, devices[dev]['id'], aps[ap]['id'],
                                       max(a, w), min(b, w + WEEK), a, b])
                weekly[name]['observation_fragments'] += 1
                weekly[name]['carry_in_fragments'] += int(a < w)
    if first is None:
        raise ValueError('No valid start timestamps')
    if len({v['id'] for v in devices.values()}) != len(devices) or len({v['id'] for v in aps.values()}) != len(aps):
        raise ValueError('Identifier hash collision')
    planned = [week_name(w) for w in range(monday(first), monday(max(last, last_interval or last)) + WEEK, WEEK)]
    files = {}
    for name in planned:
        directory = out / 'weeks' / name
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / 'observations.csv.gz'
        temporary = target.with_name(target.name + '.tmp')
        if name not in writers:
            with gzip.open(temporary, 'wt', encoding='utf-8', newline='') as stream:
                csv.writer(stream).writerow(OBS_FIELDS)
        temporary.replace(target)
        files[name] = {'rows': weekly[name]['observation_fragments'], 'bytes': target.stat().st_size,
                       'sha256': digest(target), **weekly[name]}
    # Preserve the old detector's lexical device tie-breaks without exporting raw IDs.
    for rank, dev in enumerate(sorted(devices)):
        devices[dev]['sort_index'] = rank
    catalogs = {
        'devices.jsonl.gz': write_records(out / 'devices.jsonl.gz', (devices[d] for d in sorted(devices))),
        'access_points.jsonl.gz': write_records(out / 'access_points.jsonl.gz', (aps[a] for a in sorted(aps))),
    }
    result = {'complete': True, 'quality': dict(quality), 'planned_weeks': planned, 'observations': files,
              'catalogs': catalogs, 'connection_time_bounds': [bg.format_minute(first), bg.format_minute(last)]}
    write_json(out / 'staging.json', result)
    return result


def load_week(directory, ranks, stats):
    start = date.fromisoformat(directory.name).toordinal() * 1440
    sessions, routers = defaultdict(set), {}
    with gzip.open(directory / 'observations.csv.gz', 'rt', encoding='utf-8', newline='') as handle:
        for row in csv.DictReader(handle):
            dev = ranks[row['device']]
            ap = routers.setdefault(row['ap'], len(routers))
            interval = (int(row['start_minute']) - start, int(row['end_minute']) - start, ap)
            stats['duplicate_association_intervals'] += int(interval in sessions[dev])
            sessions[dev].add(interval)
    stats['devices_with_retained_intervals'] = len(sessions)
    return sessions, {v: k for k, v in routers.items()}, start


def state_records(sessions, states, masks, aliases, ap_ids):
    for dev in sorted(sessions):
        state = states.get(dev)
        runs = []
        if state is None:
            runs = [[0, bg.WEEK_BINS, None]]
        else:
            left = 0
            for right in range(1, bg.WEEK_BINS + 1):
                if right == bg.WEEK_BINS or state[right] != state[left]:
                    runs.append([left, right, ap_ids.get(state[left])])
                    left = right
        known, per_ap = masks.get(dev, (0, {}))
        yield {'id': aliases[dev], 'known_bins': known.bit_count(), 'unknown_bins': bg.WEEK_BINS - known.bit_count(),
               'visited_aps': sorted(ap_ids[a] for a in per_ap), 'runs': runs}


def export_method(directory, method, edges, activity, nodes, links, states, aliases, ap_ids, history_start):
    prefix = method + ':' + directory.name + ':'
    windows = defaultdict(list)
    for w, active in activity.items():
        for u, v, score, moving in active:
            windows[u, v].append([w, round(score, 6), moving])
    def pair_rows():
        for edge in edges:
            u, v = edge['source'], edge['target']
            yield {**edge, 'source': aliases[u], 'target': aliases[v], 'method': method,
                   'active_windows': windows[u, v], 'history_start': history_start,
                   'history_end_exclusive': bg.format_minute(date.fromisoformat(directory.name).toordinal() * 1440 + WEEK),
                   'evidence_level': 'wifi_proxy'}
    def snapshot_rows():
        for node in nodes:
            diagnostics = explain(node, states)
            for phase in diagnostics['phases']:
                phase['ap_id'] = ap_ids.get(phase['ap_id'])
            yield {**node, 'snapshot_id': prefix + node['snapshot_id'], 'group_id': prefix + node['group_id'],
                   'members': [aliases[d] for d in node['members']], 'ap_id': ap_ids.get(node['ap_id']),
                   'method': method, 'diagnostics': diagnostics,
                   'detector_reference': rg.SOURCE if method == 'recurrence' else None}
    def event_rows():
        for link in links:
            yield {**link, 'source': prefix + link['source'], 'target': prefix + link['target'], 'method': method,
                   'added_members': [aliases[d] for d in link['added_members']],
                   'removed_members': [aliases[d] for d in link['removed_members']]}
    files = {}
    for kind, iterator in [('pairs', pair_rows()), ('snapshots', snapshot_rows()), ('events', event_rows())]:
        name = method + '_' + kind + '.jsonl.gz'
        files[name] = write_records(directory / name, iterator)
    metrics = {'pairs': len(edges), 'snapshots': len(nodes), 'tracks': len({n['group_id'] for n in nodes}),
               'devices_in_groups': len({d for n in nodes for d in n['members']}),
               'max_group_size': max((n['size'] for n in nodes), default=0),
               'categories': dict(Counter(n['category'] for n in nodes)),
               'events': dict(Counter(e['category'] for e in links))}
    return files, metrics


def analyze(directory, aliases, ranks, previous, args):
    started, stats = time.perf_counter(), Counter()
    sessions, ap_ids, start = load_week(directory, ranks, stats)
    states, masks, transitions = bg.make_states(sessions, stats)
    files = {'states.jsonl.gz': write_records(directory / 'states.jsonl.gz', state_records(sessions, states, masks, aliases, ap_ids))}
    del sessions
    movement_edges, movement_activity = bg.pair_evidence(transitions, masks, args.min_shared_minutes, args.score_threshold, stats)
    movement_nodes, movement_links = bg.group_snapshots(movement_activity, masks, states, start)
    print(f"  Movement: {len(movement_edges):,} pairs, {len(movement_nodes):,} snapshots. Finding co-presence...", flush=True)
    pairs = rg.co_presence(masks, ap_ids, stats)
    files['co_presence.jsonl.gz'] = write_records(directory / 'co_presence.jsonl.gz', rg.presence_records(pairs, aliases))
    history = previous[-(args.history_weeks - 1):] if args.history_weeks > 1 else []
    recurrence_edges, recurrence_activity = rg.detect(pairs, masks, ap_ids, aliases, history, movement_activity, args)
    del pairs
    recurrence_nodes, recurrence_links = bg.group_snapshots(recurrence_activity, masks, states, start)
    methods = {}
    for method, edges, activity, nodes, links in [
        ('movement', movement_edges, movement_activity, movement_nodes, movement_links),
        ('recurrence', recurrence_edges, recurrence_activity, recurrence_nodes, recurrence_links),
    ]:
        history_start = (history[0].name if history and method == 'recurrence' else directory.name) + 'T00:00:00'
        saved, methods[method] = export_method(directory, method, edges, activity, nodes, links,
                                               states, aliases, ap_ids, history_start)
        files.update(saved)
    baseline = {(n['window'], tuple(n['members'])) for n in movement_nodes}
    exact = sum((n['window'], tuple(n['members'])) in baseline for n in recurrence_nodes)
    movement_members = {(n['window'], d) for n in movement_nodes for d in n['members']}
    recurrence_members = {(n['window'], d) for n in recurrence_nodes for d in n['members']}
    comparison = {'identical_roster_windows': exact,
                  'recurrence_only_roster_windows': len(recurrence_nodes) - exact,
                  'movement_only_roster_windows': len(movement_nodes) - exact,
                  'additional_device_windows_in_recurrence': len(recurrence_members - movement_members),
                  'additional_device_windows_in_movement': len(movement_members - recurrence_members)}
    summary = {'week': directory.name, 'complete': True, 'data_quality': dict(stats), 'methods': methods,
               'comparison': comparison, 'files': files, 'elapsed_seconds': round(time.perf_counter() - started, 2)}
    write_json(directory / 'summary.json', summary)
    print(f"  Recurrence: {len(recurrence_edges):,} pairs, {len(recurrence_nodes):,} snapshots; {summary['elapsed_seconds']}s", flush=True)
    return summary


def report(out, manifest):
    totals = {method: Counter() for method in METHODS}
    categories = {method: Counter() for method in METHODS}
    events = {method: Counter() for method in METHODS}
    for week in manifest['weeks']:
        for method in METHODS:
            data = week['methods'][method]
            for key in ('pairs', 'snapshots', 'tracks'):
                totals[method][key] += data[key]
            totals[method]['max_group_size'] = max(totals[method]['max_group_size'], data['max_group_size'])
            categories[method].update(data['categories'])
            events[method].update(data['events'])
    manifest['totals'] = {m: {**totals[m], 'categories': dict(categories[m]), 'events': dict(events[m])} for m in METHODS}
    write_json(out / 'manifest.json', manifest)
    lines = ['# Local Wi-Fi graph dataset', '',
             f"Status: **{'complete' if manifest['complete'] else 'in progress'}**. Completed weeks: {len(manifest['weeks'])}.", '',
             'All data remain in local compressed CSV/JSON files. No database or service is required.', '',
             '| Method | Pair-week edges | Group snapshots | Within-week tracks | Maximum group size |',
             '| --- | ---: | ---: | ---: | ---: |']
    for m in METHODS:
        t = totals[m]
        lines.append(f"| {m} | {t['pairs']:,} | {t['snapshots']:,} | {t['tracks']:,} | {t['max_group_size']} |")
    lines += ['', 'Counts describe detections, not validated social groups or unique people. The two methods overlap; do not add them.', '',
              'The recurrence method is an AP-level W4-Groups-inspired adaptation with uncalibrated thresholds. '
              'It is evaluated retrospectively using the current week and preceding weeks. Roles are not assigned.', '',
              '| Week | Movement snapshots | Recurrence snapshots | Identical roster/windows | Additional device/windows in recurrence |',
              '| --- | ---: | ---: | ---: | ---: |']
    for w in manifest['weeks']:
        c = w['comparison']
        lines.append(f"| {w['week']} | {w['methods']['movement']['snapshots']:,} | {w['methods']['recurrence']['snapshots']:,} | {c['identical_roster_windows']:,} | {c['additional_device_windows_in_recurrence']:,} |")
    lines += ['', 'See [LOCAL_GRAPH_GUIDE.md](../../LOCAL_GRAPH_GUIDE.md) for the schema and read/query commands.', '',
              'Entry point: [manifest.json](manifest.json). Every week has observations, states, co-presence evidence, '
              'both pair graphs, both temporal group graphs, and a summary. All generated data files have SHA-256 checksums.', '',
              'Snapshot membership lists are group-to-device edges; pair records are device-to-device edges; '
              'events link consecutive group snapshots. Observation records link devices to APs over time.']
    (out / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    sys.stdout.reconfigure(errors='backslashreplace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path)
    parser.add_argument('--output', type=Path, default=bg.HERE / 'output' / 'full-graph')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--resume-code-update-reason', help='Explicitly allow a reviewed code update on resume, logging provenance; prefer a fresh folder for method changes')
    parser.add_argument('--max-session-hours', type=float, default=24)
    parser.add_argument('--min-shared-minutes', type=int, default=15)
    parser.add_argument('--score-threshold', type=float, default=0.5)
    parser.add_argument('--history-weeks', type=int, default=3)
    parser.add_argument('--recurrence-days', type=int, default=3)
    parser.add_argument('--recurrence-minutes', type=int, default=45)
    parser.add_argument('--recurrence-threshold', type=float, default=0.5)
    args = parser.parse_args()
    if not math.isfinite(args.max_session_hours) or args.max_session_hours <= 0 or args.min_shared_minutes < 1:
        parser.error('Durations must be positive and finite')
    if not 0 <= args.score_threshold <= 1 or not 0 <= args.recurrence_threshold <= 1:
        parser.error('Thresholds must be in [0,1]')
    if args.history_weeks < 1 or not 1 <= args.recurrence_days <= args.history_weeks * 7 or args.recurrence_minutes < 1:
        parser.error('Invalid recurrence/history parameters')
    candidates = list((bg.ROOT / 'data').glob('*SabanciWifiLogs.csv'))
    if args.input is None and len(candidates) != 1:
        parser.error('Specify --input')
    path, out = (args.input or candidates[0]).resolve(), args.output.resolve()
    if path == out or out in path.parents:
        parser.error('Input must be outside the output directory')
    if args.resume_code_update_reason and not args.resume:
        parser.error('--resume-code-update-reason requires --resume')
    parameters = {k: v for k, v in vars(args).items() if k not in ('input', 'output', 'resume', 'resume_code_update_reason')}
    code_paths = [bg.HERE / n for n in ('export_dataset.py', 'graph_files.py', 'recurrence_graph.py', 'build_graph.py', 'audit_unclassified.py', 'taxonomy.json')]
    code_paths.append(bg.HERE / 'profile_sessions.py')
    code_hashes = {p.name: digest(p) for p in code_paths}
    source = {'name': path.name, 'bytes': path.stat().st_size, 'sha256': digest(path)}
    if args.resume:
        manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
        if manifest['source'] != source or manifest['parameters'] != parameters:
            parser.error('Resume requires identical input and parameters; use another output folder')
        manifest.setdefault('code_revisions', [{'code_sha256': manifest['code_sha256'], 'reason': 'Initial extraction'}])
        if manifest['code_sha256'] != code_hashes:
            if not args.resume_code_update_reason:
                parser.error('Extraction code changed; use another output folder or explicitly log a reviewed compatible code update')
            if manifest['complete']:
                parser.error('Cannot change the provenance of an already completed dataset; use another output folder')
            for completed_week in manifest['weeks']:
                completed_week.setdefault('code_revision', 0)
            manifest['code_revisions'].append({'code_sha256': code_hashes, 'reason': args.resume_code_update_reason})
            manifest['code_sha256'] = code_hashes
            manifest['taxonomy'] = dataset_taxonomy()
            write_json(out / 'manifest.json', manifest)
        if manifest['complete']:
            print('Dataset is already complete. Use read_graph.py --verify to check it.')
            return
        if not (out / 'staging.json').exists():
            parser.error('Staging was interrupted; use a fresh output folder')
        staged = json.loads((out / 'staging.json').read_text(encoding='utf-8'))
        for filename, info in staged['catalogs'].items():
            if digest(out / filename) != info['sha256']:
                parser.error('Catalog checksum mismatch')
    else:
        if out.exists() and any(out.iterdir()):
            parser.error('Output is not empty; use --resume or a new output directory')
        out.mkdir(parents=True, exist_ok=True)
        manifest = {'schema_version': 1, 'complete': False, 'source': source, 'parameters': parameters,
                    'code_sha256': code_hashes, 'code_revisions': [{'code_sha256': code_hashes, 'reason': 'Initial extraction'}],
                    'weeks': [], 'bin_minutes': 5, 'window_minutes': 30,
                    'time_basis': 'campus time (Europe/Istanbul): Turkish-marker rows as recorded, English AM/PM rows converted from US Pacific; minute = Gregorian ordinal day * 1440 + clock minute',
                    'method_versions': {'movement': 'existing-daily-handoff-v1', 'recurrence': 'ap-recurrence-adaptation-v1'},
                    'recurrence_reference': rg.SOURCE, 'taxonomy': dataset_taxonomy()}
        write_json(out / 'manifest.json', manifest)
        staged = stage(path, out, args.max_session_hours)
    manifest['staging'] = staged
    aliases = {r['sort_index']: r['id'] for r in records(out / 'devices.jsonl.gz')}
    ranks = {v: k for k, v in aliases.items()}
    previous = []
    completed = {w['week']: w for w in manifest['weeks']}
    for index, name in enumerate(staged['planned_weeks'], 1):
        directory = out / 'weeks' / name
        if digest(directory / 'observations.csv.gz') != staged['observations'][name]['sha256']:
            raise ValueError('Observation checksum mismatch: ' + name)
        if name in completed:
            for filename, info in completed[name]['files'].items():
                if digest(directory / filename) != info['sha256']:
                    raise ValueError('Completed partition checksum mismatch: ' + name + '/' + filename)
        else:
            print(f'Analyzing {name} ({index}/{len(staged["planned_weeks"])})', flush=True)
            summary = analyze(directory, aliases, ranks, previous, args)
            summary['code_revision'] = len(manifest['code_revisions']) - 1
            summary['files']['observations.csv.gz'] = staged['observations'][name]
            write_json(directory / 'summary.json', summary)
            manifest['weeks'].append(summary)
            report(out, manifest)
        previous.append(directory)
    manifest['complete'] = True
    report(out, manifest)
    print(f'Complete: {out / "manifest.json"}', flush=True)


if __name__ == '__main__':
    main()
