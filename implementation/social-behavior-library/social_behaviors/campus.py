"""Build named, role-aware campus assets and an offline miniature simulation."""
import argparse
from collections import Counter
from copy import deepcopy
from importlib.resources import files
import json
from pathlib import Path
import platform
import time

from .campus_assets import (ACADEMIC_TYPES, ROLES, compile_agent, describe_route, make_scenario,
                            semantic_asset, validate_semantic_asset)
from .campus_places import resolve_places, schematic_layout
from .evidence import fingerprint, number, read_json, require, write_new
from .pattern_assets import make_asset, validate_asset
from .pattern_data import StateDataset, file_hash, fit_patterns
from .pattern_eval import evaluate, validate_split
from .patterns import TRAIN, TEST


def read_movement_run(path):
    root = Path(path).resolve()
    catalog = read_json(root / 'catalog.json')
    index = read_json(root / 'source-index.local.json')
    assets = {}
    for row in catalog['assets']:
        file = (root / row['file']).resolve()
        require(file.is_relative_to(root), 'Catalog file escapes run directory')
        asset = read_json(file)
        validate_asset(asset)
        require(row['id'] == asset['id'] and asset['id'] not in assets, 'Invalid/duplicate asset index')
        require(asset['id'] in index, 'Missing source route')
        assets[asset['id']] = asset
    return assets, index


def academic_candidates(model, resolved, existing_routes, per_length=4):
    number(per_length, 'academic_per_length', 0, 30, integer=True)
    selected = {}
    for building in ('FENS', 'FASS'):
        for length in (2, 3, 4):
            matches = []
            for route, item in model['candidates'].items():
                if len(route) != length or item['support'] < 20 or route in existing_routes or route in selected:
                    continue
                places = [resolved['places'][resolved['ap_map'][ap]] for ap in route]
                if len({p['id'] for p in places}) > 1 and any(p['building'] == building and p['place_type'] in ACADEMIC_TYPES for p in places):
                    matches.append(route)
            for route in sorted(matches, key=lambda r: (-model['candidates'][r]['support'], r))[:per_length]:
                selected[route] = model['candidates'][route]
    return selected


def semantic_metrics(assets):
    codes = Counter(a['semantics']['code'] for a in assets)
    places = {k: p for a in assets for k, p in a['places'].items()}
    return {'assets': len(assets), 'named_places': len(places), 'semantic_codes': dict(codes),
            'classroom_assets': sum(a['semantics']['code'].startswith('classroom') for a in assets),
            'same_place_only_assets': codes['same_place'],
            'same_place_changes': sum(len(a['place_route']) - len(a['display_route']) for a in assets),
            'unresolved_place_types': sum(p['place_type'] == 'unknown' for p in places.values()),
            'place_types': dict(Counter(p['place_type'] for p in places.values())),
            'buildings': dict(Counter(p['building'] for p in places.values()))}


def verify_semantic_reuse(assets, places):
    checked = 0
    for asset in assets:
        validate_semantic_asset(json.loads(json.dumps(asset)))
        for role in ROLES:
            for seed in (7, 19, 41):
                base = compile_agent(asset, places, role=role, seed=seed)
                require(base == compile_agent(asset, places, role=role, seed=seed), 'Semantic replay not deterministic')
                for scale in (.5, 1, 2):
                    run = compile_agent(asset, places, role=role, seed=seed, time_scale=scale)
                    stays = [e for e in run['events'] if e['type'] == 'stay']
                    require([e['place_id'] for e in stays] == asset['display_route'], 'Semantic route changed')
                    require(sum(e['observed_minutes'] for e in stays) == run['observed_minutes_before_scale'], 'Observed stay time changed')
                    require(run['end'] == base['end'] * scale, 'Semantic scaling differs')
                    require(all(e['from_place'] != e['to_place'] for e in run['events'] if e['type'] == 'move'), 'False same-place movement')
                    checked += 1
    return {'status': 'passed', 'instantiations': checked, 'roles': list(ROLES),
            'seeds': [7, 19, 41], 'time_scales': [.5, 1, 2]}


def render_campus(path, payload):
    template = files('social_behaviors').joinpath('templates/campus.html').read_text(encoding='utf-8')
    core = files('social_behaviors').joinpath('templates/campus-core.js').read_text(encoding='utf-8')
    data = json.dumps(payload, ensure_ascii=True, allow_nan=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    # Replace data last: names cannot become executable template placeholders.
    result = template.replace('__CORE__', core).replace('__DATA__', data)
    with Path(path).open('x', encoding='utf-8') as handle:
        handle.write(result)


def build_campus(dataset_path, movement_run, output, *, overrides=None, academic_per_length=4, seed=7,
                 train_weeks=TRAIN, test_weeks=TEST):
    started = time.perf_counter()
    validate_split(train_weeks, test_weeks)
    output = Path(output)
    require(not output.exists(), 'Choose a new output directory; previous runs are preserved')
    number(academic_per_length, 'academic_per_length', 0, 30, integer=True)
    number(seed, 'seed', 0, integer=True)
    dataset = StateDataset(dataset_path)
    resolved = resolve_places(dataset, overrides)
    no_convention = resolve_places(dataset, overrides, classroom_convention=False)
    movement, source_index = read_movement_run(movement_run)
    original_ids = list(movement)
    # Validate all joins before any potentially lengthy training.
    original = [semantic_asset(a, source_index[key], resolved) for key, a in movement.items()]
    original_baseline = [semantic_asset(a, source_index[key], no_convention) for key, a in movement.items()]
    print(f'Resolved {len(resolved["ap_map"])} routers to {len(resolved["places"])} places; named {len(original)} saved patterns.', flush=True)
    added, evaluation, hashes = {}, None, {}
    if academic_per_length:
        hashes = dataset.verify(list(train_weeks) + list(test_weeks))
        for asset in movement.values():
            require(asset['provenance']['train_files'] == {w: hashes[w] for w in train_weeks},
                    'Saved assets use different training files; choose matching input or disable academic extension')
        print('Selecting additional academic-room patterns from the configured training split...', flush=True)
        model = fit_patterns(dataset, train_weeks, seed=seed)
        existing_routes = {tuple(source_index[key]) for key in original_ids}
        added = academic_candidates(model, resolved, existing_routes, academic_per_length)
        provenance = {'source': 'five-minute filtered AP state runs', 'train_files': {w: hashes[w] for w in train_weeks},
                      'gap_policy': 'split_at_every_unknown_and_midnight', 'config': model['config'],
                      'selection': {'academic_per_length': academic_per_length, 'min_support': 20},
                      'source_fingerprint': fingerprint({w: hashes[w] for w in train_weeks})}
        for route, item in added.items():
            asset = make_asset(route, item, provenance)
            movement[asset['id']] = asset
            source_index[asset['id']] = list(route)
        original_catalog = {route: model['candidates'][route] for route in existing_routes}
        evaluation = evaluate(dataset, test_weeks, model, {'original_90': original_catalog, 'academic_additions': added,
                                                   'combined': {**original_catalog, **added}})
    semantic = [semantic_asset(a, source_index[key], resolved) for key, a in movement.items()]
    used_places = {key: place for asset in semantic for key, place in asset['places'].items()}
    places, layout = schematic_layout(used_places)
    reuse = verify_semantic_reuse(semantic, places)
    scenario = make_scenario(semantic, places, seed=seed)
    payload = {'schema_version': 1, 'assets': semantic, 'places': places, 'layout': layout, 'roles': ROLES,
               'scenario': scenario, 'provenance': resolved['provenance']}
    output.mkdir(parents=True)
    for asset in semantic:
        write_new(output / 'assets' / (asset['id'] + '-semantic.json'), asset)
    write_new(output / 'catalog.json', {'schema_version': 1, 'kind': 'semantic_movement_catalog',
        'assets': [{'id': a['id'], 'name': a['semantics']['label'], 'route': a['semantics']['route_label'],
                    'file': 'assets/' + a['id'] + '-semantic.json', 'roles': list(ROLES)} for a in semantic]})
    write_new(output / 'places.json', {'places': places, 'layout': layout, 'provenance': resolved['provenance']})
    write_new(output / 'all-places.json', {'places': resolved['places'], 'provenance': resolved['provenance']})
    write_new(output / 'source-index.local.json', {key: source_index[key] for key in movement})
    write_new(output / 'scenario.json', scenario)
    render_campus(output / 'campus.html', payload)
    all_no_convention = [semantic_asset(a, source_index[key], no_convention) for key, a in movement.items()]
    code_hashes = {p.name: file_hash(p) for p in Path(__file__).parent.glob('campus*.py')}
    code_hashes.update({p.name: file_hash(p) for p in (Path(__file__).parent / 'templates').glob('campus*')})
    metrics = {'experiment_id': 'semantic-campus', 'status': 'completed', 'seed': seed,
        'train_weeks': list(train_weeks), 'test_weeks': list(test_weeks),
        'academic_per_length': academic_per_length, 'original_assets': len(original_ids), 'added_assets': len(added),
        'all_routers': len(resolved['ap_map']), 'all_canonical_places': len(resolved['places']),
        'all_place_types': dict(Counter(p['place_type'] for p in resolved['places'].values())),
        'encoding_warnings': sum(p['encoding_warning'] for p in resolved['places'].values()),
        'ablations': {'slot_only': {'assets': len(original), 'named_places': 0, 'classroom_assets': 0},
                     'router_names_original': semantic_metrics(original_baseline),
                     'full_original': semantic_metrics(original),
                     'router_names_combined': semantic_metrics(all_no_convention),
                     'full_combined': semantic_metrics(semantic)},
        'source_evidence_unchanged': all(a['movement'] == movement[a['id']] for a in semantic),
        'held_out': evaluation, 'reuse_checks': reuse, 'scenario_agents': len(scenario['agents']),
        'provenance': resolved['provenance'], 'verified_state_files': hashes,
        'code_sha256': code_hashes, 'python': platform.python_version(), 'platform': platform.platform(),
        'runtime_seconds': time.perf_counter() - started, 'external_api_calls': 0,
        'scope': 'semantic coverage and mechanical fidelity; no measured activity/occupation accuracy'}
    write_new(output / 'results.json', metrics)
    print(json.dumps({'output': str(output), 'assets': len(semantic), 'additions': len(added),
                      'semantics': metrics['ablations']['full_combined'], 'reuse': reuse,
                      'runtime_seconds': metrics['runtime_seconds']}, indent=2))
    return metrics


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    build = sub.add_parser('build')
    build.add_argument('--dataset', required=True)
    build.add_argument('--movement-run', required=True)
    build.add_argument('--output', required=True)
    build.add_argument('--overrides')
    build.add_argument('--academic-per-length', type=int, default=4)
    build.add_argument('--seed', type=int, default=7)
    replay = sub.add_parser('instantiate')
    replay.add_argument('--asset', required=True)
    replay.add_argument('--places', required=True)
    replay.add_argument('--role', choices=ROLES, default='student')
    replay.add_argument('--seed', type=int, default=7)
    replay.add_argument('--time-scale', type=float, default=1)
    replay.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'build':
            number(args.academic_per_length, 'academic_per_length', 0, 30, integer=True)
            build_campus(args.dataset, args.movement_run, args.output,
                         overrides=read_json(args.overrides) if args.overrides else None,
                         academic_per_length=args.academic_per_length, seed=args.seed)
        else:
            agent = compile_agent(read_json(args.asset), read_json(args.places)['places'],
                                  role=args.role, seed=args.seed, time_scale=args.time_scale)
            write_new(args.output, agent)
            print(json.dumps({'output': args.output, 'role': agent['role'], 'end_minute': agent['end']}))
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(2, f'error: {error}\n')


if __name__ == '__main__':
    main()
