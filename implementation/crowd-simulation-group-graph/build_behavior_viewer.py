"""Build a self-contained, offline HTML explorer of saved group behaviors.

Reads the validated dataset; never runs detection or changes its labels.
All weeks and both methods are embedded in compressed, on-demand chunks.
"""
import argparse
import base64
import gzip
import json
from collections import Counter
from pathlib import Path

from graph_files import GraphDataset, digest

HERE = Path(__file__).resolve().parent
METHODS = ('movement', 'recurrence')


def packed(value):
    raw = json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    return base64.b64encode(gzip.compress(raw, compresslevel=6, mtime=0)).decode('ascii')


def prepare_week(dataset, summary):
    week = summary['week']
    payloads, members, source_files = {}, set(), []
    for name, info in summary['files'].items():
        if name == 'states.jsonl.gz' or any(name == f'{method}_{kind}.jsonl.gz'
                                          for method in METHODS for kind in ('pairs', 'snapshots', 'events')):
            path = dataset.path / 'weeks' / week / name
            if digest(path) != info['sha256']:
                raise ValueError('Source checksum mismatch: ' + str(path))
            source_files.append({'path': f'weeks/{week}/{name}', 'sha256': info['sha256']})
    for method in METHODS:
        nodes = list(dataset.read('snapshots', week, method))
        edges = list(dataset.read('events', week, method))
        pairs = list(dataset.read('pairs', week, method))
        expected = summary['methods'][method]
        if (len(nodes) != expected['snapshots'] or len(pairs) != expected['pairs'] or
                dict(Counter(n['category'] for n in nodes)) != expected['categories'] or
                dict(Counter(e['category'] for e in edges)) != expected['events']):
            raise ValueError('Saved counts differ: ' + week + '/' + method)
        by_id = {n['snapshot_id']: n for n in nodes}
        if len(by_id) != len(nodes):
            raise ValueError('Duplicate snapshot ID')
        for edge in edges:
            before, after = by_id[edge['source']], by_id[edge['target']]
            if after['window'] != before['window'] + 1 or before['end'] != after['start']:
                raise ValueError('Non-adjacent temporal edge')
        members.update(d for n in nodes for d in n['members'])
        payloads[method] = {'nodes': nodes, 'edges': edges, 'pairs': pairs}
    states = {row['id']: row['runs'] for row in dataset.read('states', week) if row['id'] in members}
    if set(states) != members:
        raise ValueError('A group member lacks a saved state history')
    return payloads, states, source_files


def build(dataset_path, output):
    dataset = GraphDataset(dataset_path)
    output = Path(output).resolve()
    if output.suffix.lower() != '.html' or output.is_relative_to(dataset.path.resolve()):
        raise ValueError('Write an .html file outside the source evidence dataset')
    manifest = dataset.manifest
    overview = []
    chunks, checks, source_files = [], [], []
    for summary in manifest['weeks']:
        payloads, states, checked_files = prepare_week(dataset, summary)
        source_files.extend(checked_files)
        week = summary['week']
        overview.append({key: summary[key] for key in ('week', 'methods', 'comparison', 'data_quality')})
        chunks.append(f'<script type="application/octet-stream" id="data-{week}-states">{packed(states)}</script>')
        for method, payload in payloads.items():
            chunks.append(f'<script type="application/octet-stream" id="data-{week}-{method}">{packed(payload)}</script>')
            checks.append({'week': week, 'method': method, 'nodes': len(payload['nodes']),
                           'edges': len(payload['edges']), 'pairs': len(payload['pairs'])})
        print(f"Embedded {week}: {len(payloads['movement']['nodes']):,} movement / "
              f"{len(payloads['recurrence']['nodes']):,} recurrence snapshots", flush=True)
    comparison_path = dataset.path / 'comparison.json'
    comparison = json.loads(comparison_path.read_text(encoding='utf-8')) if comparison_path.exists() else {}
    validation_path = dataset.path / 'validation.json'
    validation = json.loads(validation_path.read_text(encoding='utf-8')) if validation_path.exists() else None
    meta = {'schema_version': 1, 'weeks': overview, 'totals': manifest['totals'],
            'quality': manifest['staging']['quality'], 'parameters': manifest['parameters'],
            'time_basis': manifest.get('time_basis'), 'taxonomy': manifest['taxonomy'],
            'access_points': {row['id']: row['name'] for row in dataset.catalog('access_points')},
            'comparison': comparison.get('comparison', {}), 'method_details': comparison.get('methods', {}),
            'validation': validation, 'source_manifest_sha256': digest(dataset.path / 'manifest.json'),
            'scope': 'Every saved group snapshot, temporal event, and accepted pair; full-week filtered histories for devices in groups.'}
    template = (HERE / 'behavior_viewer.template.html').read_text(encoding='utf-8')
    script = (HERE / 'behavior_viewer.js').read_text(encoding='utf-8')
    html = template.replace('__META__', json.dumps(meta, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c'))
    html = html.replace('__CHUNKS__', '\n'.join(chunks)).replace('__APP__', script)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + '.tmp')
    temporary.write_text(html, encoding='utf-8')
    temporary.replace(output)
    result = {'output': str(output), 'bytes': output.stat().st_size, 'sha256': digest(output),
              'source_manifest_sha256': meta['source_manifest_sha256'], 'source_files_checked': source_files,
              'weeks': len(overview), 'partitions': checks, 'labels_changed': 0,
              'assets': {name: digest(HERE / name) for name in ('behavior_viewer.template.html', 'behavior_viewer.js', 'build_behavior_viewer.py')}}
    output.with_suffix('.build.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=HERE / 'output/full-graph')
    parser.add_argument('--output', type=Path, default=HERE / 'output/group-behavior.html')
    args = parser.parse_args()
    result = build(args.dataset, args.output)
    print(json.dumps({k: result[k] for k in ('output', 'bytes', 'weeks', 'labels_changed')}, indent=2))


if __name__ == '__main__':
    main()
