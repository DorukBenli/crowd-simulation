"""Fit, inspect, sample, compare, and validate the social behavior library."""
import argparse
import json
from collections import Counter
from pathlib import Path

from .evidence import fit_graph, read_json, require, write_new
from .library import ROOT, catalog_query, load_catalog, validate_config
from .planner import generate, validate_plan


def main(argv=None, *, default_graph=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, default=ROOT / 'catalog.json')
    sub = parser.add_subparsers(dest='command', required=True)
    fit = sub.add_parser('fit', help='Summarize the existing behavior graph; never rerun detection')
    fit.add_argument('--graph', type=Path, default=default_graph, required=default_graph is None)
    fit.add_argument('--config', type=Path, default=ROOT / 'examples/campus.json')
    fit.add_argument('--before', help='Exclusive local timestamp boundary, e.g. 2016-12-01T00:00:00')
    fit.add_argument('--bin-minutes', type=int, default=120)
    fit.add_argument('--output', type=Path, required=True)
    for name in ('catalog', 'generate', 'validate', 'compare'):
        command = sub.add_parser(name)
        command.add_argument('--config', type=Path, nargs='+' if name == 'compare' else None,
                             default=[ROOT / 'examples/campus.json', ROOT / 'examples/compact.json'] if name == 'compare' else ROOT / 'examples/campus.json')
        command.add_argument('--model', type=Path)
        if name == 'catalog':
            command.add_argument('--minute', type=int, default=0, help='Offset from configured scene start')
            command.add_argument('--size', type=int, default=2, help='Requested total participants; join evidence uses source size during planning')
            command.add_argument('--output', type=Path)
        elif name == 'generate':
            command.add_argument('--seed', type=int, default=7)
            command.add_argument('--output', type=Path, required=True)
        elif name == 'validate':
            command.add_argument('--plan', type=Path, required=True)
        else:
            command.add_argument('--seeds', type=int, nargs='+', default=[7, 19, 41])
            command.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if getattr(args, 'output', None) and args.output.exists():
            raise ValueError('Output already exists; choose a new filename')
        catalog = load_catalog(args.catalog)
        if args.command == 'fit':
            config = read_json(args.config)
            validate_config(config, catalog)
            result = fit_graph(read_json(args.graph), config['size_bands'], args.bin_minutes, args.before)
            write_new(args.output, result)
            print(json.dumps({'output': str(args.output), **result['counts']}, indent=2))
            return
        model = read_json(args.model) if args.model else None
        if args.command == 'compare':
            configs = [(str(path), read_json(path)) for path in args.config]
            require(len(configs) >= 2, 'Compare requires at least two configurations')
            require(len(set(args.seeds)) == len(args.seeds), 'Use distinct seeds')
            require(all(c['population'] == configs[0][1]['population'] and c['clock'] == configs[0][1]['clock']
                        for _, c in configs), 'Paired comparisons require equal population and clock')
            runs = []
            for path, config in configs:
                for seed in args.seeds:
                    plan = generate(config, catalog, model, seed)
                    rejected = Counter()
                    for interval in plan['intervals']:
                        rejected.update(interval['rejected_candidate_reasons'])
                    runs.append({'config': path, 'seed': seed, **plan['summary'],
                                 'rejected_candidate_reasons': dict(rejected), 'provenance': plan['provenance']})
            result = {'schema_version': 1, 'comparison': 'Paired seeds; illustrative model sensitivity, not causal real-world effects',
                      'runs': runs}
        else:
            config = read_json(args.config)
            if args.command == 'catalog':
                result = catalog_query(catalog, config, model, args.minute, args.size)
            elif args.command == 'generate':
                result = generate(config, catalog, model, args.seed)
            else:
                result = validate_plan(read_json(args.plan), config, catalog, model)
        if getattr(args, 'output', None):
            write_new(args.output, result)
            print(json.dumps({'output': str(args.output), 'result': result.get('summary', {'records': len(result.get('runs', result.get('cards', [])))})}, indent=2))
        else:
            print(json.dumps(result, ensure_ascii=True, indent=2))
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
