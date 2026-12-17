"""Run Sabancı rolling-week E2 from validated arm-local observations."""
import argparse
import csv
import json
from collections import Counter
from itertools import combinations
from pathlib import Path
from statistics import median

import numpy as np

from crowd_simulation import PROJECT_ROOT
from experiments.measurements.sampling import count_vector, point_samples, jsd_rows
from experiments.measurements.tracking import REPEATS, SEED
from . import groups, individual
from .extract import raw_path, sources, validate_calendar
from .tracking import CONFIG, EXP, ROOT, code_hash, digest, log, run, save

FAMILIES = {'individual': individual, 'groups': groups}
SWAPS = [('A', 'B'), ('B', 'A')]
SIMILARITIES = {'multi_segment_coverage', 'full_sequence_coverage', 'kendall_tau_b'}

# The source digest includes paths. These two builds of the extractor differ
# only in imports and file locations after moving E2 out of retarget (8744204).
# Any later edit to the extractor or a dependency requires a fresh extraction.
EXTRACTOR_MOVE = (
    'fcc0b2b93f896955d1328509a7c7314400002a8243703326a4dd629ac5078ec6',
    '7d3d5598cbf26680736e973fb6fa1d3f492191d85ae4de54ce3bb6545c223a97',
)


def verified_inputs(root, weeks):
    """Refuse partial, stale or mixed detector runs."""
    validate_calendar(weeks)
    extraction = json.loads((root / 'extraction.json').read_text(encoding='utf-8'))
    if extraction['source_sha256'] != digest(raw_path()) or extraction['weeks'] != weeks:
        raise ValueError('Source dataset or split changed')
    saved, current = extraction['extraction_sha256'], code_hash(sources())
    if extraction['overlap'] or (saved != current and (saved, current) != EXTRACTOR_MOVE):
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


def matched_design(weeks):
    """Two preceding weeks and all available earlier same-direction controls."""
    validate_calendar(weeks)
    return [dict(k=2, train_arm=a, test_arm=b, train_weeks=weeks[k-2:k],
                 test_week=weeks[k],
                 controls=[dict(train_weeks=weeks[j-2:j], test_week=weeks[j])
                           for j in range(2, k)])
            for k in CONFIG['training_sizes'] for a, b in SWAPS]


def _histogram(data, family, selection):
    counts = Counter()
    for pair in selection:
        if family == 'individual':
            _, keys, matrix = data[pair]
            totals = np.asarray(matrix.sum(axis=0)).ravel()
            counts.update({key[1]: int(totals[i]) for i, key in enumerate(keys)
                           if key[0] == 'motif' and totals[i]})
        else:
            counts.update(r['seq'] for r in data[pair])
    return counts


def _vocabulary(data, family, selection):
    counts = _histogram(data, family, selection)
    return sorted((k for k, v in counts.items() if v >= (5 if family == 'groups' else 1)), key=repr)


def _counts(data, family, selection, vocabulary):
    return count_vector(_histogram(data, family, selection), vocabulary)


def _matched_jsd(counts, family, labels):
    """Choose the budget and generate control draws independently of the test."""
    historical_min = min((int(x.sum()) for pair in counts[1:] for x in pair), default=0)
    n = max(1, historical_min * 9 // 10) if historical_min else 0
    smoothing = 0 if family == 'groups' else 1e-6
    values = []
    for j, (x, y) in enumerate(counts):
        if not n or min(x.sum(), y.sum()) < n or (family == 'groups' and not x[:-1].sum()):
            values.append(None)
            continue
        left, right = (point_samples(v, n, REPEATS, SEED, family, *labels, j, side)
                       for side, v in enumerate((x, y)))
        if family == 'groups':
            # As in groups.compare, training must contain a recognized sequence.
            # Exclude the paired target draw too if only the pooled bucket was sampled.
            valid = left[:, :-1].sum(axis=1) > 0
            left, right = left[valid], right[valid]
        values.append(float(jsd_rows(left, right, smoothing).mean()) if len(left) else None)
    return n, values


def _matched_rows(data, family, fold, prior, index):
    a, b = fold['train_arm'], fold['test_arm']
    pairs = [([(a, w) for w in part['train_weeks']], [(b, part['test_week'])])
             for part in [fold, *fold['controls']]]
    vocab = _vocabulary(data, family, pairs[0][0])
    counts = [tuple(_counts(data, family, side, vocab) for side in pair) for pair in pairs]
    n, estimates = _matched_jsd(counts, family, (a, fold['test_week']))
    is_individual = family == 'individual'
    special = 'motif_shape_jsd' if is_individual else 'sequence_jsd'
    comparisons = []
    for j, (left, right) in enumerate(pairs):
        kwargs = (dict(motif_vocabulary=vocab, matched_count=n if j == 0 and estimates[0] is not None else None)
                  if is_individual else dict(sequence_vocabulary=vocab))
        comparisons.append(FAMILIES[family].compare(
            data, left, right, draws=CONFIG['bootstrap_draws'] if j == 0 else 0,
            seed=CONFIG['seed'] + (0 if is_individual else 100) + index, **kwargs))
    support = comparisons[0]['support']
    valid = support['bootstrap_valid' if is_individual else 'valid_bootstrap_draws']
    for name in comparisons[0]['metrics']:
        full = [distance(name, c['metrics'].get(name)) for c in comparisons]
        revised = estimates if name == special else full
        target = revised[0]
        controls = sum(v is not None for v in revised[1:])
        ref = median(revised[1:]) if controls and controls == len(pairs) - 1 else None
        full_ref = median(full[1:]) if full[1:] and None not in full[1:] else None
        reason = None
        if not fold['controls']:
            reason = 'no_earlier_control'
        elif ref is None:
            reason = 'incomplete_reference'
        elif target is None:
            short = name == special and min(side.sum() for side in counts[0]) < n
            reason = 'insufficient_windows' if short else 'undefined_target'
        elif not ref:
            reason = 'zero_reference'
        interval = comparisons[0]['intervals'][name]
        if name in SIMILARITIES and interval is not None:
            interval = [distance(name, interval[1]), distance(name, interval[0])]
        old = prior[family]['reference'][name]
        yield dict(test_week=fold['test_week'], train_arm=a, test_arm=b, family=family, metric=name,
                   old_distance=old['distance'], old_reference=old['d_real'], old_ratio=old['ratio'],
                   full_distance=full[0], full_reference=full_ref,
                   matched_distance=target, matched_reference=ref,
                   matched_ratio=target / ref if reason is None else None, unavailable_reason=reason,
                   controls=controls, expected_controls=len(pairs) - 1,
                   sample_count=n if name == special else None,
                   vocabulary_size=len(vocab) + 1 if name == special else None,
                   full_counts=[[int(x.sum()) for x in p] for p in counts] if name == special else None,
                   full_control_distances=full[1:], revised_control_distances=revised[1:],
                   full_count_interval=interval, interval_valid_draws=valid[name],
                   matched_motif_interval=support.get('matched_interval') if name == special else None,
                   matched_valid_draws=support.get('matched_valid') if name == special else None)


def run_matched(dest: Path):
    """Run a separate two-week replay. Original E2 outputs remain read-only."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    weeks = CONFIG['weeks']
    extraction = verified_inputs(ROOT, weeks)
    old = json.loads((EXP / 'results/e2.json').read_text(encoding='utf-8'))
    if old['source_sha256'] != extraction['source_sha256'] or old['weeks'] != weeks:
        raise ValueError('Original E2 result and replay inputs differ')
    folds = matched_design(weeks)
    rows = []
    for family, module in FAMILIES.items():
        data = module.prepare(ROOT, weeks)
        if family == 'individual':
            active = {key: set(item[0]) for key, item in data.items()}
            ids = {a: set().union(*(active[a, w] for w in weeks)) for a in CONFIG['arms']}
            if ids['A'] & ids['B'] or not all(ids.values()):
                raise ValueError('Overlapping or empty observed device arms')
        elif any(not set(r['members']) <= active[key] for key, records in data.items() for r in records):
            raise ValueError('Group member outside the arm-week population')
        for i, fold in enumerate(folds):
            prior = next(f for f in old['folds'] if f['test_week'] == fold['test_week']
                         and f['train_arm'] == fold['train_arm'] and f['test_arm'] == fold['test_arm'])
            rows.extend(_matched_rows(data, family, fold, prior, i))
            log(f"Matched {family} {fold['test_week']} {fold['train_arm']} to {fold['test_arm']}")
        del data
    reasons = dict(Counter(r['unavailable_reason'] for r in rows if r['unavailable_reason']))
    result = dict(design=folds, rows=rows, unavailable_reason_counts=reasons,
                  sampling=dict(repeats=REPEATS, seed=SEED, draws=CONFIG['bootstrap_draws'],
                                device_seed=CONFIG['seed'], matched_inner_draws=8,
                                budget='90% of smallest historical control side, rounded down',
                                interval='Percentile, full counts except separate matched individual motif interval',
                                vocabulary='Fixed from fold training pool with one unseen category'))
    path = dest / 'e2-matched.json'
    save(path, result)
    csv_path = dest / 'e2-matched.csv'
    with csv_path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v) if isinstance(v, list) else v for k, v in row.items()})
    return dict(folds=len(folds), rows=len(rows), json=str(path), csv=str(csv_path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilot', action='store_true', help='First three development weeks, eight draws')
    args = parser.parse_args()
    weeks = CONFIG['weeks']
    purpose = 'Development smoke test' if args.pilot else 'Six rolling comparisons and 20 controls'
    files = [EXP / name for name in ('runner.py', 'tracking.py', 'individual.py', 'groups.py')]
    files.extend(PROJECT_ROOT / 'crowd_simulation/retarget' / name
                 for name in ('motif_library.py', 'pilot_metrics.py'))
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
