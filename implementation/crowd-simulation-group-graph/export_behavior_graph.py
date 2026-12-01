"""Export one detector's behavior results as a single directed graph.

Only group snapshots are nodes. Device memberships and AP references are
attributes; temporal events are edges. This reads saved results, without
rerunning detection or blending the two detectors.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from graph_files import GraphDataset, digest


def behavior_graph(dataset, method, week=None):
    if method not in ('movement', 'recurrence'):
        raise ValueError('Choose movement or recurrence')
    if week is not None and week not in dataset.weeks:
        raise ValueError('Week is not a completed partition')
    weeks = [week] if week else dataset.weeks
    nodes, edges, by_id, sources = [], [], {}, []
    summaries = {entry['week']: entry for entry in dataset.manifest['weeks']}
    for selected in weeks:
        summary = summaries[selected]
        for kind in ('snapshots', 'events'):
            filename = method + '_' + kind + '.jsonl.gz'
            relative = Path('weeks') / selected / filename
            expected = summary['files'][filename]['sha256']
            if digest(dataset.path / relative) != expected:
                raise ValueError('Source checksum mismatch: ' + str(relative))
            sources.append({'path': relative.as_posix(), 'sha256': expected})
        start_nodes, start_edges = len(nodes), len(edges)
        for row in dataset.read('snapshots', selected, method):
            node_id = row['snapshot_id']
            if node_id in by_id or row['method'] != method:
                raise ValueError('Duplicate snapshot or mixed detector results')
            if len(set(row['members'])) != row['size'] or row['size'] < 2:
                raise ValueError('Invalid snapshot membership')
            node = {'id': node_id, 'type': 'group_snapshot', 'week': selected,
                    **{k: v for k, v in row.items() if k != 'snapshot_id'}}
            nodes.append(node)
            by_id[node_id] = node
        for row in dataset.read('events', selected, method):
            before, after = by_id.get(row['source']), by_id.get(row['target'])
            if before is None or after is None:
                raise ValueError('Temporal edge has a missing endpoint')
            if (row['method'] != method or before['week'] != selected or
                    after['week'] != selected or after['window'] != before['window'] + 1 or
                    before['end'] != after['start']):
                raise ValueError('Temporal edge is not within adjacent windows of one method/week')
            if (set(row['added_members']) != set(after['members']) - set(before['members']) or
                    set(row['removed_members']) != set(before['members']) - set(after['members'])):
                raise ValueError('Temporal edge membership change is inconsistent')
            edges.append({'id': f'e{len(edges):08d}', 'type': 'temporal_transition',
                          'week': selected, **row})
        expected = summary['methods'][method]
        if (len(nodes) - start_nodes != expected['snapshots'] or
                len(edges) - start_edges != sum(expected['events'].values())):
            raise ValueError('Behavior counts differ from source manifest')
    return {
        'schema_version': 1, 'graph_type': 'behavior', 'directed': True,
        'method': method, 'weeks': weeks,
        'semantics': {
            'node': 'One inferred group roster in one 30-minute window',
            'edge': 'A recorded temporal relationship between adjacent group snapshots',
            'members_and_ap_id': 'Attributes referencing the source evidence dataset; not graph nodes',
            'score': 'Supporting relationship score; not a calibrated behavior probability',
            'scope': 'Retrospective Wi-Fi proxies; includes unclassified nodes and administrative events',
            'tracks': 'Contiguous episodes within a week; no cross-week identity assertion',
        },
        'provenance': {
            'manifest_sha256': digest(dataset.path / 'manifest.json'),
            'exporter_sha256': digest(Path(__file__)),
            'source_files': sources,
        },
        'parameters': dataset.manifest['parameters'],
        'taxonomy': dataset.manifest.get('taxonomy'),
        'counts': {'nodes': len(nodes), 'edges': len(edges),
                   'node_categories': dict(Counter(n['category'] for n in nodes)),
                   'edge_categories': dict(Counter(e['category'] for e in edges))},
        'nodes': nodes, 'edges': edges,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=Path(__file__).resolve().parent / 'output/full-graph')
    parser.add_argument('--method', choices=['movement', 'recurrence'], required=True)
    parser.add_argument('--week', help='Optional Monday; omit for all saved weeks')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a new filename')
    try:
        payload = behavior_graph(GraphDataset(args.dataset), args.method, args.week)
    except ValueError as error:
        parser.error(str(error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        handle.write('\n')
    print(json.dumps({'output': str(args.output), 'method': args.method, **payload['counts']}, indent=2))


if __name__ == '__main__':
    main()
