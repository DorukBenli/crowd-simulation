"""Run Sabancı rolling-week E2 from validated arm-local observations. See research/e2-rolling-stability."""
import argparse
import csv
from itertools import combinations
import json
from pathlib import Path
from statistics import median

from crowd_simulation import PROJECT_ROOT
from . import e2_individual, e2_groups
from .e2_data import raw_path, sources, validate_calendar
from .e2_run import CONFIG, EXP, ROOT, code_hash, digest, log, run, save

FAMILIES = {'individual': e2_individual, 'groups': e2_groups}
SWAPS = [('A', 'B'), ('B', 'A')]
SIMILARITIES = {'multi_segment_coverage', 'full_sequence_coverage', 'kendall_tau_b'}


def verified_inputs(root, weeks):
    """Refuse partial, stale or mixed detector runs."""
    validate_calendar(weeks)
    extraction = json.loads((root / 'extraction.json').read_text(encoding='utf-8'))
    if extraction['source_sha256'] != digest(raw_path()) or extraction['weeks'] != weeks:
        raise ValueError('Source dataset or split changed')
    if extraction['overlap'] or extraction['extraction_sha256'] != code_hash(sources()):
        raise ValueError('Overlapping IDs or modified extraction. Rebuild E2 data.')
    expected = {(arm, w) for arm in CONFIG['arms'] for w in weeks}
    for row in extraction['counts']:
        arm, week = row['arm'], row['week']
        expected.remove((arm, week))
        for part in ('days', 'groups'):
            filename = root / f'{arm}-{week}-{part}.jsonl.gz'
            if digest(filename) != row[part + '_sha256']:
                raise ValueError('Modified observations in ' + filename.name)
    if expected:
        raise ValueError('Missing arm-week observations')
    return extraction


def distance(name, value):
    if value is None:
        return None
    return max(0., 1. - value) if name in SIMILARITIES else value


def add_references(fold, controls, family):
    scores = fold[family]
    history = fold['train_weeks']
    pairs = [p for p in controls if p['left_week'] in history and p['right_week'] in history]
    if len(pairs) != len(history) * (len(history) - 1):
        raise ValueError('Incomplete reference set')
    scores['reference'] = {}
    for name, value in scores['metrics'].items():
        ref = [distance(name, row[family].get(name)) for row in pairs]
        ref = [x for x in ref if x is not None]
        floor = median(ref) if ref else None
        d = distance(name, value)
        ratio = d / floor if d is not None and floor and floor > 0 else None
        scores['reference'][name] = dict(d_real=floor, defined_pairs=len(ref), distance=d, ratio=ratio)


def design(weeks):
    validate_calendar(weeks)
    folds = [dict(k=k, train_arm=a, test_arm=b, train_weeks=weeks[:k], test_week=weeks[k])
             for k in CONFIG['training_sizes'] for a, b in SWAPS]
    controls = [dict(left_week=w1, right_week=w2, left_arm=a, right_arm=b)
                for w1, w2 in combinations(weeks[:-1], 2) for a, b in SWAPS]
    return folds, controls


def score(root, weeks, pilot=False):
    folds, controls = design(weeks)
    if pilot:
        # Exercise all calculations using only earlier development weeks.
        weeks = weeks[:3]
        folds = [dict(k=2, train_arm=a, test_arm=b, train_weeks=weeks[:2], test_week=weeks[2])
                 for a, b in SWAPS]
        controls = controls[:2]
    draws = 8 if pilot else CONFIG['bootstrap_draws']
    for fi, (family, module) in enumerate(FAMILIES.items()):
        log('Reading ' + family)
        data = module.prepare(root, weeks)
        if family == 'individual':
            ids = {a: {p for w in weeks for p in data[a, w][0]} for a in CONFIG['arms']}
            if ids['A'] & ids['B'] or not all(ids.values()):
                raise ValueError('Overlapping or empty observed device arms')
            active = {(a, w): set(data[a, w][0]) for a in CONFIG['arms'] for w in weeks}
        else:
            for key, records in data.items():
                if any(not set(r['members']) <= active[key] for r in records):
                    raise ValueError('Group member outside the arm-week population')
        for ctrl in controls:
            left = [(ctrl['left_arm'], ctrl['left_week'])]
            right = [(ctrl['right_arm'], ctrl['right_week'])]
            ctrl[family] = module.compare(data, left, right, draws=0, seed=CONFIG['seed'])['metrics']
        for i, fold in enumerate(folds):
            left = [(fold['train_arm'], w) for w in fold['train_weeks']]
            right = [(fold['test_arm'], fold['test_week'])]
            seed = CONFIG['seed'] + 100 * fi + i
            fold[family] = module.compare(data, left, right, draws=draws, seed=seed)
            fold[family]['seed'] = seed
            add_references(fold, controls, family)
            log(f"{family} k={fold['k']} {fold['train_arm']} to {fold['test_arm']} complete")
        del data
    return dict(weeks=weeks, draws=draws, folds=folds, controls=controls)


def export_csv(result, dest):
    with dest.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle, lineterminator='\n')
        writer.writerow(['k', 'test_week', 'train_arm', 'test_arm', 'family', 'metric', 'point',
                         'ci025', 'ci975', 'distance', 'd_real', 'defined_pairs', 'ratio'])
        for fold in result['folds']:
            for family in FAMILIES:
                scores = fold[family]
                for name, val in scores['metrics'].items():
                    ref = scores['reference'][name]
                    bounds = scores['intervals'][name] or [None, None]
                    writer.writerow([fold['k'], fold['test_week'], fold['train_arm'], fold['test_arm'],
                                     family, name, val, *bounds, ref['distance'], ref['d_real'],
                                     ref['defined_pairs'], ref['ratio']])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilot', action='store_true', help='First three development weeks, eight draws')
    args = parser.parse_args()
    weeks = CONFIG['weeks']
    purpose = 'Development smoke test' if args.pilot else 'Six rolling comparisons and 20 controls'
    here = Path(__file__).resolve().parent
    files = [here / name for name in ('e2.py', 'e2_run.py', 'e2_individual.py', 'e2_groups.py',
                                      'motif_library.py', 'pilot_metrics.py')]
    files.extend([EXP / 'configs/e2.json', PROJECT_ROOT /
                  'implementation/social-behavior-library/social_behaviors/pattern_assets.py'])
    with run('T-005', purpose, 'expanding history, swapped A/B, cluster bootstrap', files) as entry:
        extraction = verified_inputs(ROOT, weeks)
        entry['dataset_sha256'] = extraction['source_sha256']
        if args.pilot:
            entry['split'] = '1+2 to week 3, both swaps (8 draws)'
        result = score(ROOT, weeks, args.pilot)
        result.update(source_sha256=extraction['source_sha256'],
                      extraction_sha256=extraction['extraction_sha256'], scoring_sha256=entry['code_sha256'])
        # Exclude pseudonyms, local file hashes, and route-level histories from the public summaries.
        result['sample'] = [{k: v for k, v in row.items() if not k.endswith('_sha256')}
                            for row in extraction['counts'] if row['week'] in result['weeks']]
        result['quality'] = extraction['quality']
        result['router_types'] = extraction['router_types']
        base = EXP / 'results' / ('pilot' if args.pilot else 'e2')
        save(base.with_suffix('.json'), result)
        export_csv(result, base.with_suffix('.csv'))
        entry['metrics'] = dict(folds=len(result['folds']), controls=len(result['controls']),
                                draws=result['draws'], result_sha256=digest(base.with_suffix('.json')))
        entry['artifacts'] = [base.with_suffix(s).relative_to(PROJECT_ROOT).as_posix()
                              for s in ('.json', '.csv')]


if __name__ == '__main__':
    main()
