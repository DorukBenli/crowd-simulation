"""Read, query, verify, or export the local graph files without a database."""
import argparse
import json
import time
from collections import Counter
from datetime import date
from itertools import combinations, islice
from pathlib import Path

from graph_files import GraphDataset, digest, records, write_json


def verify(dataset, cache=None):
    """Check persisted checksums, references, timelines, and pair-supported groups."""
    root, manifest = dataset.path, dataset.manifest
    cache = {} if cache is None else cache
    def check(condition, message):
        if not condition:
            raise ValueError(message)
    devices = {d['id'] for d in dataset.catalog('devices')}
    aps = {a['id'] for a in dataset.catalog('access_points')}
    files_checked = rows_checked = 0
    for filename, info in manifest['staging']['catalogs'].items():
        check(digest(root / filename) == info['sha256'], 'Catalog checksum: ' + filename)
        check(sum(1 for _ in records(root / filename)) == info['rows'], 'Catalog count: ' + filename)
        files_checked += 1
    for week in manifest['weeks']:
        name = week['week']
        directory = root / 'weeks' / name
        signature = json.dumps(week['files'], sort_keys=True)
        if name in cache and cache[name]['signature'] == signature:
            # Finished partitions are immutable during extraction. Recheck every
            # cached checksum once more before certifying the complete dataset.
            if manifest['complete']:
                for filename, info in week['files'].items():
                    check(digest(directory / filename) == info['sha256'], 'Checksum: ' + name + '/' + filename)
            files_checked += cache[name]['files']
            rows_checked += cache[name]['rows']
            continue
        counts = Counter()
        week_start = date.fromisoformat(name).toordinal() * 1440
        for filename, info in week['files'].items():
            check(digest(directory / filename) == info['sha256'], 'Checksum: ' + name + '/' + filename)
            files_checked += 1
        observed = set()
        for row in dataset.observations(name):
            counts['observations.csv.gz'] += 1
            check(row['device'] in devices and row['ap'] in aps, 'Observation identity')
            check(2 <= row['source_row'] <= manifest['staging']['quality']['source_rows'] + 1, 'Source row reference')
            check(row['source_start_minute'] <= row['start_minute'] < row['end_minute'] <= row['source_end_minute'], 'Observation interval')
            check(week_start <= row['start_minute'] < row['end_minute'] <= week_start + 10080, 'Observation week bounds')
            observed.add(row['device'])
        state_ids = set()
        for row in dataset.read('states', name):
            counts['states.jsonl.gz'] += 1
            check(row['id'] in devices and row['id'] not in state_ids, 'State identity')
            state_ids.add(row['id'])
            cursor = known = 0
            visited = set()
            for a, b, ap in row['runs']:
                check(a == cursor and a < b <= 2016 and (ap is None or ap in aps), 'State run coverage')
                if ap is not None:
                    known += b - a
                    visited.add(ap)
                cursor = b
            check(cursor == 2016 and known == row['known_bins'] and 2016 - known == row['unknown_bins'], 'State counts')
            check(set(row['visited_aps']) == visited, 'Visited APs')
        check(state_ids == observed, 'Missing observed device states')
        for row in dataset.read('co_presence', name):
            counts['co_presence.jsonl.gz'] += 1
            bits, windows = int(row['shared_bins_hex'], 16), int(row['windows_hex'], 16)
            check(row['source'] in state_ids and row['target'] in state_ids and row['source'] != row['target'], 'Co-presence identity')
            check(bits.bit_length() <= 2016 and windows.bit_length() <= 336, 'Co-presence bounds')
            check(bits.bit_count() * 5 == row['shared_minutes'] and set(row['shared_aps']) <= aps, 'Co-presence evidence')
            expected_windows, remaining = 0, bits
            while remaining:
                w = ((remaining & -remaining).bit_length() - 1) // 6
                check(((remaining >> (w * 6)) & 63).bit_count() >= 3, 'Short co-presence window')
                expected_windows |= 1 << w
                remaining &= ~(63 << (w * 6))
            check(windows == expected_windows, 'Co-presence window support')
            check(row['day_indices'] == [d for d in range(7) if bits & (((1 << 288) - 1) << (d * 288))], 'Co-presence days')
        for method in ('movement', 'recurrence'):
            support = {}
            for edge in dataset.read('pairs', name, method):
                counts[method + '_pairs.jsonl.gz'] += 1
                key = frozenset((edge['source'], edge['target']))
                check(len(key) == 2 and key <= state_ids and key not in support, 'Pair reference/duplicate')
                support[key] = {w for w, score, move in edge['active_windows'] if 0 <= w < 336 and 0 <= score <= 1 and isinstance(move, bool)}
                check(len(support[key]) == len(edge['active_windows']), 'Pair window validity')
                check(0 <= edge['score'] <= 1, 'Pair similarity outside [0,1]')
            snapshots = {}
            for node in dataset.read('snapshots', name, method):
                counts[method + '_snapshots.jsonl.gz'] += 1
                members = set(node['members'])
                check(node['snapshot_id'] not in snapshots and node['snapshot_id'].startswith(method + ':' + name + ':'), 'Snapshot identifier')
                check(len(members) == node['size'] >= 2 and members <= state_ids, 'Snapshot membership')
                check(node['ap_id'] is None or node['ap_id'] in aps, 'Snapshot AP')
                check(all(node['window'] in support.get(frozenset(pair), set()) for pair in combinations(members, 2)), 'Group lacks all-pair evidence')
                snapshots[node['snapshot_id']] = node
            for edge in dataset.read('events', name, method):
                counts[method + '_events.jsonl.gz'] += 1
                check(edge['source'] in snapshots and edge['target'] in snapshots, 'Temporal reference')
                before, after = snapshots[edge['source']], snapshots[edge['target']]
                check(after['window'] == before['window'] + 1 and before['end'] == after['start'], 'Temporal adjacency')
                check(set(edge['added_members']) == set(after['members']) - set(before['members']), 'Added members')
                check(set(edge['removed_members']) == set(before['members']) - set(after['members']), 'Removed members')
            check(len(snapshots) == week['methods'][method]['snapshots'], 'Snapshot summary count')
        for filename, info in week['files'].items():
            check(counts[filename] == info['rows'], 'Record count: ' + name + '/' + filename)
            rows_checked += counts[filename]
        cache[name] = {'signature': signature, 'files': len(week['files']), 'rows': sum(counts.values())}
        print(f'Verified {name}', flush=True)
    planned = manifest['staging']['planned_weeks']
    check(dataset.weeks == (planned if manifest['complete'] else planned[:len(dataset.weeks)]), 'Incomplete calendar coverage')
    result = {'passed': True, 'complete': manifest['complete'], 'weeks': len(dataset.weeks), 'files_checked': files_checked,
              'records_checked': rows_checked, 'devices': len(devices), 'access_points': len(aps),
              'manifest_sha256': digest(root / 'manifest.json'),
              'scope': 'Structural correctness and persisted evidence, not accuracy of real-world behaviors'}
    write_json(root / ('validation.json' if manifest['complete'] else 'validation-progress.json'), result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=Path(__file__).resolve().parent / 'output/full-graph')
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--follow-verify', action='store_true', help='Verify each completed week while extraction continues')
    parser.add_argument('--week')
    parser.add_argument('--method', choices=['movement', 'recurrence'], default='recurrence')
    parser.add_argument('--kind', choices=['states', 'co_presence', 'pairs', 'snapshots', 'events', 'observations'])
    parser.add_argument('--device')
    parser.add_argument('--limit', type=int, default=5)
    parser.add_argument('--export-week', type=Path, help='Write a self-contained JSON graph for --week and --method')
    args = parser.parse_args()
    if args.limit < 1:
        parser.error('--limit must be positive')
    if args.follow_verify:
        cache, last_count = {}, -1
        while True:
            dataset = GraphDataset(args.dataset, allow_partial=True)
            if 'staging' in dataset.manifest and (len(dataset.weeks) != last_count or dataset.manifest['complete']):
                result = verify(dataset, cache)
                last_count = len(dataset.weeks)
                if dataset.manifest['complete']:
                    print(json.dumps(result, indent=2))
                    return
            time.sleep(5)
    dataset = GraphDataset(args.dataset)
    if args.verify:
        print(json.dumps(verify(dataset), indent=2))
    elif args.export_week:
        if not args.week or args.week not in dataset.weeks:
            parser.error('Export requires a completed --week')
        if args.device:
            parser.error('--device applies to queries, not complete week exports')
        payload = {'schema_version': 1, 'week': args.week, 'method': args.method,
                   'parameters': dataset.manifest['parameters'],
                   'access_points': list(dataset.catalog('access_points')),
                   'device_nodes': list(dataset.read('states', args.week)),
                   'pair_edges': list(dataset.read('pairs', args.week, args.method)),
                   'group_nodes': list(dataset.read('snapshots', args.week, args.method)),
                   'temporal_edges': list(dataset.read('events', args.week, args.method))}
        # Exclusive creation prevents accidentally overwriting source or graph files.
        with args.export_week.open('x', encoding='utf-8') as handle:
            json.dump(payload, handle, ensure_ascii=False, separators=(',', ':'))
        print(f'Exported {args.export_week}')
    elif args.kind:
        def query():
            for selected in ([args.week] if args.week else dataset.weeks):
                iterator = (dataset.observations(selected, args.device) if args.kind == 'observations' else
                            dataset.read(args.kind, selected, args.method, args.device))
                for row in iterator:
                    yield {'week': selected, **row}
        for row in islice(query(), args.limit):
            print(json.dumps(row, ensure_ascii=True))
    else:
        print(json.dumps({'complete': dataset.manifest['complete'], 'weeks': dataset.weeks,
                          'source_quality': dataset.manifest['staging']['quality'],
                          'totals': dataset.manifest['totals']}, indent=2))


if __name__ == '__main__':
    main()
