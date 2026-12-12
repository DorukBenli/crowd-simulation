"""Post-run support diagnostic. Never change the primary E2 result or choose a threshold here."""
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import median

from .e2_audit import motifs, validate
from .e2_run import EXP, GRAPH, ROOT, digest, run, save


def js(left, right, keep):
    """Base-2 JSD using the same training vocabulary for every pair in a fold."""
    x, y = (validate.pooled(side, keep) for side in (left, right))
    nx, ny = sum(x.values()), sum(y.values())
    terms = []
    for key in x.keys() | y.keys():
        p, q = x[key] / nx, y[key] / ny
        m = (p + q) / 2
        if p:
            terms.append(p * math.log2(p / m))
        if q:
            terms.append(q * math.log2(q / m))
    return math.fsum(terms) / 2


def diagnose(result):
    data = {(a, w): validate.sequence_counts(motifs.read([ROOT / f'{a}-{w}-groups.jsonl.gz']),
                                              key_mode='structural')
            for a in ('A', 'B') for w in result['weeks']}
    out = []
    outside = Counter()
    for f in result['folds']:
        for family in ('individual', 'groups'):
            for metric, value in f[family]['metrics'].items():
                bounds = f[family]['intervals'][metric]
                if value is not None and bounds and not bounds[0] <= value <= bounds[1]:
                    outside[family + '/' + metric] += 1
        a, b, weeks = f['train_arm'], f['test_arm'], f['train_weeks']
        train = sum((data[a, w] for w in weeks), Counter())
        keep = {name for name, n in train.items() if n >= validate.MIN_KEY}
        d = js(train, data[b, f['test_week']], keep)
        if abs(d - f['groups']['metrics']['sequence_jsd']) > 1e-9:
            raise ValueError('Unexpected difference from original group sequence calculation')
        pairs = [js(data[x, w], data[y, v], keep)
                 for w, v in combinations(weeks, 2) for x, y in [('A', 'B'), ('B', 'A')]]
        ref = median(pairs)
        out.append(dict(k=f['k'], train_arm=a, retained_sequences=len(keep), jsd=d,
                        original_ratio=f['groups']['reference']['sequence_jsd']['ratio'],
                        fixed_support_reference=ref, fixed_support_ratio=d / ref if ref else None,
                        fixed_support_pairs=pairs))
    return dict(scope='post-run diagnostic only, vocabulary fitted on each original training arm',
                sequence_support=out, estimate_outside_percentile_interval=dict(outside))


def main():
    with run('T-006', 'Post-run diagnostic of changing group sequence support',
             'fixed training vocabulary for reference weeks',
             [Path(__file__).resolve(), GRAPH/'motifs.py', GRAPH/'validate.py']) as entry:
        data = json.loads((EXP/'results/e2.json').read_text(encoding='utf-8'))
        entry['dataset_sha256'] = data['source_sha256']
        result = diagnose(data)
        result['results_sha256'] = digest(EXP/'results/e2.json')
        save(EXP/'results/support-diagnostic.json', result)
        entry['metrics'] = dict(fixed_ratios=[f['fixed_support_ratio'] for f in result['sequence_support']])
        entry['artifacts'] = ['research/e2-rolling-stability/experiments/results/support-diagnostic.json']
        print(entry['metrics'])


if __name__ == '__main__':
    main()
