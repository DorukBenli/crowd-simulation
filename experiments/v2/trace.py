"""Replay masked Individual and count transitions at each identifiable stage."""
import gzip
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import experiments.e1.baselines as baselines
from experiments.e1.contracts import FoldSpec, derive_seed, load_config
from experiments.e1.metrics import extract_region_features
from experiments.e1.observation import observe_and_detect_week, schedule_to_ap_sessions
from experiments.e1.population import sample_weekly_demand
from experiments.e1.sabanci_scene import region_zones
from experiments.e1.runner import _write_csv
from experiments.e1.tracking import track_run, digest_file, digest_json

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / 'output/v2/trace'
HERE = Path(__file__).resolve().parent


def bound_pairs(offers, result):
    """Join anonymous template handoffs to assigned places by agent and exact time."""
    lookup = {(aid, s['start_week_min'], s['end_week_min']): s['place_id']
              for aid, seq in result['weekly_agent_stays'].items() for s in seq}
    empty = {b['demand_id'] for b in result['binding_records']
             if str(b.get('reason')).startswith('empty_solo_bank')}
    edges = set()
    dropped = 0
    for d, agents in offers['agent_day_offers'].items():
        for aid, record in agents.items():
            seq = record['solo_visits']
            for a, b in zip(seq, seq[1:]):
                if b['handoff_bounds'] is None:
                    continue
                if f'solo:{d}:{aid}' in empty:
                    dropped += 1
                    continue
                left, right = [(v['start_min'], v['end_min'],
                                lookup[aid, d*1440 + v['start_min'], d*1440 + v['end_min']])
                               for v in (a, b)]
                edges.add((aid, d, left, right))
    if len(edges) + dropped != offered(offers)['transitions']:
        raise ValueError('Unaccounted template handoffs')
    return edges, dropped


def detected_pairs(days):
    def stay(s):
        return 5*s['start_bin'], 5*s['end_bin'], s['place']
    return {(day['id'], day['day'], stay(a), stay(b)) for day in days
            for span in day['spans'] for a, b in zip(span, span[1:])}


def by_kind(edges, places):
    out = Counter()
    for _, _, a, b in edges:
        ai, bi = a[2] in places, b[2] in places
        out['internal' if ai and bi else 'in' if bi else 'out' if ai else 'outside'] += 1
    return dict(out)


def offered(offers):
    counts = Counter()
    for day in offers['agent_day_offers'].values():
        for offer in day.values():
            visits = offer['solo_visits']
            counts['stays'] += len(visits)
            counts['transitions'] += sum(v.get('handoff_bounds') is not None for v in visits[1:])
    return dict(counts)


def assigned(stays, region_places):
    # A short gap is only a proxy for membership of the same detected span.
    counts = Counter()
    for seq in stays.values():
        for a, b in zip(seq, seq[1:]):
            if a['start_week_min'] // 1440 != b['start_week_min'] // 1440:
                continue
            gap = b['start_week_min'] - a['end_week_min']
            if not 0 <= gap <= 10:
                continue
            ai, bi = a['place_id'] in region_places, b['place_id'] in region_places
            if ai or bi:
                counts['internal' if ai and bi else 'in' if bi else 'out'] += 1
    return dict(counts)


def read(path):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        return json.load(f)


def source(arm):
    bundle_path = next((ROOT / 'output/e1/cache').glob(f'FENS_{arm}_d100_*/bundle.json.gz'))
    bundle = read(bundle_path)
    template = Counter()
    for pool in bundle['all_day_templates'].values():
        template['days'] += len(pool)
        for item in pool:
            visits = item['visits']
            template['stays'] += len(visits)
            template['transitions'] += sum(v.get('handoff_bounds') is not None for v in visits[1:])
    del bundle
    real = Counter()
    campus = 0
    inputs = []
    for week in ('2016-10-17', '2016-10-24', '2016-10-31'):
        path = next((ROOT / 'output/e1/cache/eval_features').glob(f'real_eval_v2_{arm}_{week}_FENS_d100_sNone_cw1_*.json.gz'))
        real.update(read(path)['transitions_kind'])
        inputs.append(hashlib.sha256(path.read_bytes()).hexdigest())
        path = ROOT / 'output/e1/cache/eval_features' / f'real_campus_det_{arm}_{week}_d100_sNone_cw1.json.gz'
        days = read(path)['days']
        campus += sum(max(0, len(span) - 1) for day in days for span in day['spans'])
        inputs.append(hashlib.sha256(path.read_bytes()).hexdigest())
    record = {'arm': arm, 'masked_templates': dict(template), 'real_fens': dict(real),
              'real_campus_transitions': campus, 'input_sha256': inputs,
              'bundle_sha256': hashlib.sha256(bundle_path.read_bytes()).hexdigest()}
    (ROOT / 'output/v2/trace' / f'source_{arm}.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps(record), flush=True)


def run(arm):
    other = 'B' if arm == 'A' else 'A'
    fold = FoldSpec('m4', 'FENS', arm, other, ('2016-10-17', '2016-10-24', '2016-10-31'), '2016-11-07', 1.0, 17)
    bundle_path = next((ROOT / 'output/e1/cache').glob(f'FENS_{arm}_d100_*/bundle.json.gz'))
    bundle = read(bundle_path)
    scene = bundle['scene']
    places = {p for p, z in scene['place_to_zone'].items() if z in region_zones(scene, 'FENS')}
    demand = sample_weekly_demand(bundle, 17, stage='m4', fold_id=fold.fold_id)
    cfg = load_config()
    original = baselines.bind_weekly_offers
    capture = {}
    def instrument(offers, *args, **kwargs):
        capture['offered'] = offered(offers)
        result = original(offers, *args, **kwargs)
        capture['edges'], capture['empty_bank'] = bound_pairs(offers, result)
        capture['assigned'] = assigned(result['weekly_agent_stays'], places)
        return result
    baselines.bind_weekly_offers = instrument
    try:
        result = baselines.generate_ours_individual(bundle, demand, scene, 17, stage='m4', fold_id=fold.fold_id,
            width=int(cfg['binding']['width']), daily_time_limit=float(cfg['binding']['initial_solver_seconds_per_attempt']), release_templates=True)
    finally:
        baselines.bind_weekly_offers = original
    sessions, _ = schedule_to_ap_sessions(result['weekly_agent_stays'], scene, bundle['ap_weights_by_place'],
        derive_seed(17, 'm4', fold.fold_id, 'Ours-Individual', 'sensor'))
    det = observe_and_detect_week(sessions, scene, week=fold.eval_week, cohort_window=1)
    edges = capture.pop('edges')
    detected = detected_pairs(det['days'])
    capture.update(bound=by_kind(edges, places), unchanged=by_kind(edges & detected, places),
                   unmatched=by_kind(detected - edges, places), detected=by_kind(detected, places))
    del edges, detected
    feat = extract_region_features(det['days'], det['groups'], scene, 'FENS', group_structural_support=set(bundle['group_model']['structural_support']))
    p = ROOT / 'output/e1/runs/m4' / fold.cell_id('Ours-Individual') / 'region_features.json.gz'
    done = json.loads((p.parent / 'done.json').read_text(encoding='utf-8'))
    if digest_file(p) != done['prediction_sha256']:
        raise ValueError('Sealed file changed')
    sealed = read(p)
    for k in ('in', 'out', 'internal'):
        if capture['detected'].get(k, 0) != feat['transitions_kind'].get(k, 0):
            raise ValueError('Transition reconstruction failed')
    if any(feat[k] != sealed[k] for k in ('volume', 'transitions_kind')):
        raise ValueError('Replay diverged from sealed output')
    real_path = next((ROOT / 'output/e1/cache/eval_features').glob(f'real_eval_v2_{other}_2016-11-07_FENS_d100_sNone_cw1_*.json.gz'))
    real = read(real_path)
    record = {'fold': fold.fold_id, 'bundle_sha256': hashlib.sha256(bundle_path.read_bytes()).hexdigest(),
              'sealed_sha256': done['prediction_sha256'], 'real_sha256': hashlib.sha256(real_path.read_bytes()).hexdigest(),
              **capture, 'observed': feat['transitions_kind'], 'real': real['transitions_kind'], 'volume': feat['volume']}
    out = PRIVATE / f'linked_{arm}.json'
    out.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps(record), flush=True)


def export():
    rows = []
    for arm, direction in [('A', 'A2B'), ('B', 'B2A')]:
        src = json.loads((PRIVATE / f'source_{arm}.json').read_text(encoding='utf-8'))
        data = json.loads((PRIVATE / f'linked_{arm}.json').read_text(encoding='utf-8'))
        for stage, values in [
                ('october_real_fens', src['real_fens']),
                ('october_real_campus', {'total': src['real_campus_transitions']}),
                ('october_masked_template_campus', {'total': src['masked_templates']['transitions']}),
                ('sampled_template_campus', {'total': data['offered']['transitions']}),
                ('unbound_empty_bank_campus', {'total': data['empty_bank']}),
                ('bound_template_edges', data['bound']), ('unchanged_after_detection', data['unchanged']),
                ('detected_without_exact_match', data['unmatched']),
                ('assigned_proxy_fens', data['assigned']), ('sim_detected_fens', data['observed']),
                ('november_real_fens', data['real'])]:
            for kind, count in sorted(values.items()):
                rows.append(dict(direction=direction, stage=stage, kind=kind, count=count))
    _write_csv(HERE / 'results/transitions.csv', rows)


if __name__ == '__main__':
    PRIVATE.mkdir(parents=True, exist_ok=True)
    for arm in sys.argv[1:] or ['A', 'B']:
        with track_run(task_id='T-007', purpose='Exact Individual handoff trace', stage='m4',
                       fold=f'FENS-{arm}-2016-11-07', seed=17, config_digest=digest_json(load_config()),
                       registry_path=HERE / 'registry.jsonl', code_files=[Path(__file__)]) as entry:
            if not (PRIVATE / f'source_{arm}.json').exists():
                source(arm)
            run(arm)
            path = PRIVATE / f'linked_{arm}.json'
            data = json.loads(path.read_text(encoding='utf-8'))
            entry['input_sha256'] = data['bundle_sha256']
            entry['metrics'] = {k: data[k] for k in ('bound', 'unchanged', 'unmatched', 'empty_bank')}
            entry['output_digests'] = {path.name: digest_file(path)}
    if all((PRIVATE / f'linked_{a}.json').exists() for a in 'AB'):
        export()
