"""Independently verify all six E2 splits against source histories and the original group miner."""
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import median
import sys

from . import verify_e2
from .e2_run import CONFIG, EXP, GRAPH, ROOT, digest, log, run, save

sys.path.insert(0, str(GRAPH))
try:
    import motifs
    import validate
finally:
    sys.path.pop(0)


def check_groups(fold):
    train = [ROOT / f"{fold['train_arm']}-{w}-groups.jsonl.gz" for w in fold['train_weeks']]
    test = ROOT / f"{fold['test_arm']}-{fold['test_week']}-groups.jsonl.gz"
    library, summary = motifs.mine(motifs.read(train), key_mode='structural')
    scores = fold['groups']
    if len(library) != scores['support']['library_motifs']:
        raise ValueError('Training library size differs from the original miner')
    keys = {json.dumps(item['key'], sort_keys=True) for item in library}
    coverage = validate.coverage(motifs.read([test]), keys, key_mode='structural')
    for name in ('multi_segment', 'full_sequence'):
        if round(scores['metrics'][name + '_coverage'], 3) != coverage[name]:
            raise ValueError('Coverage differs from original miner at 3-decimal precision')
    return dict(k=fold['k'], train_arm=fold['train_arm'], library_motifs=len(library),
                lengths=summary['exported_by_length'], coverage=coverage)


def check_references(result):
    if result['weeks'] != CONFIG['weeks'] or result['draws'] != CONFIG['bootstrap_draws']:
        raise ValueError('Unplanned calendar or bootstrap size')
    controls = result['controls']
    expected = {(a, b, x, y) for a, b in combinations(result['weeks'][:-1], 2)
                for x, y in [('A', 'B'), ('B', 'A')]}
    found = {(r['left_week'], r['right_week'], r['left_arm'], r['right_arm']) for r in controls}
    if expected != found or len(controls) != len(expected):
        raise ValueError('Invalid or duplicated training pairs')
    checked = undefined = interval_count = 0
    for f in result['folds']:
        past = [r for r in controls if r['right_week'] < f['test_week']]
        for level in ('groups', 'individual'):
            family = f[level]
            for name, point in family['metrics'].items():
                invert = name.endswith('_coverage') or name == 'kendall_tau_b'
                values = [r[level].get(name) for r in past]
                values = [1 - x if invert else x for x in values if x is not None]
                ref = family['reference'][name]
                floor = median(values) if values else None
                dist = None if point is None else (1 - point if invert else point)
                ratio = dist / floor if floor and dist is not None else None
                if ref['defined_pairs'] != len(values):
                    raise ValueError('Wrong number of reference distances')
                for key, val in [('d_real', floor), ('distance', dist), ('ratio', ratio)]:
                    verify_e2.compare(name + '/' + key, ref[key], val)
                if ratio is None:
                    undefined += 1
                interval = family['intervals'][name]
                if point is not None:
                    if not interval or not all(map(math.isfinite, interval)) or interval[0] > interval[1]:
                        raise ValueError('Invalid bootstrap bounds for ' + name)
                    interval_count += 1
                checked += 1
    return dict(controls=len(controls), checked_references=checked, undefined_ratios=undefined,
                reported_intervals=interval_count)


def main():
    files = [Path(__file__).resolve(), Path(verify_e2.__file__).resolve(),
             GRAPH / 'motifs.py', GRAPH / 'validate.py']
    results = EXP / 'results/e2.json'
    with run('T-006', 'Independent recomputation', 'stream day records and original miner', files) as entry:
        result = json.loads(results.read_text(encoding='utf-8'))
        entry['dataset_sha256'] = result['source_sha256']
        log('Checking calendar, membership and numerical references')
        audit = check_references(result)
        audit.update(verify_e2.audit(), results_sha256=digest(results))
        audit['original_group_miner'] = []
        for fold in result['folds']:
            log(f"Original miner k={fold['k']}, training arm {fold['train_arm']}")
            audit['original_group_miner'].append(check_groups(fold))
        save(EXP/'results/audit.json', audit)
        entry['metrics'] = dict(folds=audit['folds'], overlap=audit['cross_arm_device_overlap'],
                                references=audit['checked_references'], group_folds=len(audit['original_group_miner']))
        entry['artifacts'] = ['research/e2-rolling-stability/experiments/results/audit.json']
        log('All E2 checks passed')


if __name__ == '__main__':
    main()
