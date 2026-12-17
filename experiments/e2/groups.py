"""Conditional group stability comparisons on pseudonymized detected tracks."""
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy import sparse


def _key(segs):
    slots, places = [], {}
    for segment in segs:
        slots.append(places.setdefault(segment['place_id'], f'L{len(places)}'))
    order = []
    for segment in segs:
        order.extend(x for x in segment['present'] if x not in order)
    canon = sorted(
        order,
        key=lambda x: (tuple(x not in s['present'] for s in segs), order.index(x)),
    )
    presence = [
        [f'r{k}' for k, x in enumerate(canon) if x in segment['present']]
        for segment in segs
    ]
    if any(len(p) >= 6 for p in presence):
        presence = [[len(p) if len(p) < 6 else '6+'] for p in presence]
    key = {
        'slots': slots,
        'place_types': [s['place_type'] for s in segs],
        'presence': presence,
    }
    return json.dumps(key, sort_keys=True), canon


def _record(record):
    segs = record['segments']
    keys = record['_keys']
    if not segs or len(record['roles']) != len(keys) or not keys or len(set(keys)) != len(keys):
        raise ValueError('Invalid group record or member keys')
    rolekeys = dict(zip(record['roles'], keys))
    windows = []
    for i in range(len(segs)):
        for j in range(i, min(len(segs), i + 4)):
            if any(s['label'] == 'coordinated' for s in segs[i:j + 1]):
                key, roles = _key(segs[i:j + 1])
                windows.append((i, j, key, frozenset(rolekeys[x] for x in roles)))
    seq, _ = _key(segs[:4])
    outcomes = Counter()
    for i, segment in enumerate(segs):
        if i + 1 < len(segs):
            moved = any(
                e['type'] == 'move_together' and e['to_segment'] == i + 1
                for e in record['membership_events']
            )
            dest = segs[i + 1]['place_type'] if moved else 'apart'
        else:
            dest = 'unobserved_end' if record['censored']['end'] else 'dissolve'
        outcomes[(segment['place_type'], dest)] += 1
    return {
        'members': tuple(keys),
        'date': (record['week'], record['day']),
        'windows': windows,
        'coord': tuple(i for i, s in enumerate(segs) if s['label'] == 'coordinated'),
        'nseg': len(segs),
        'seq': seq,
        'size': None if record['censored']['start'] else min(segs[0]['size'], 6),
        'life': ((record['end_bin'] - record['start_bin']) * 5, not record['censored']['end']),
        'out': outcomes,
    }


def prepare(root: Path, weeks: list[str]):
    data = {}
    for arm in ('A', 'B'):
        for week in weeks:
            records = []
            path = Path(root) / f'{arm}-{week}-groups.jsonl.gz'
            with gzip.open(path, 'rt', encoding='utf-8') as stream:
                for line in stream:
                    if line.strip():
                        record = json.loads(line)
                        if record['week'] != week:
                            raise ValueError('Group record week does not match file')
                        records.append(_record(record))
            data[(arm, week)] = records
    return data


def _library(records):
    found = defaultdict(lambda: [set(), set(), set()])
    for record in records:
        for _, _, key, members in record['windows']:
            support = found[key]
            support[0].add((members, record['date']))
            support[1].update(members)
            support[2].add(record['date'])
    return {
        key for key, (roster_days, members, dates) in found.items()
        if len(roster_days) >= 20 and len(members) >= 5 and len(dates) >= 3
    }


def _js(a, b):
    sa, sb = a.sum(), b.sum()
    if sa <= 0 or sb <= 0:
        return None
    a, b = a / sa, b / sb
    mean = (a + b) / 2
    aa, bb = a > 0, b > 0
    value = np.sum(a[aa] * np.log2(a[aa] / mean[aa]))
    value += np.sum(b[bb] * np.log2(b[bb] / mean[bb]))
    return float(value / 2)


def _w1(a, b, values):
    if a.sum() <= 0 or b.sum() <= 0:
        return None
    differences = np.abs(np.cumsum(a / a.sum() - b / b.sum())[:-1])
    return float(np.sum(differences * np.diff(values)))


def _horizon(a, b, times):
    if a.sum() <= 0 or b.sum() <= 0:
        return None
    last_a = times[np.flatnonzero(a.sum(axis=1) > 0)[-1]]
    last_b = times[np.flatnonzero(b.sum(axis=1) > 0)[-1]]
    return float(min(last_a, last_b))


def _km_w1(a, b, times):
    # Rows are durations, columns are censored and observed event weights.
    horizon = _horizon(a, b, times)
    if horizon is None or a[:, 1].sum() <= 0 or b[:, 1].sum() <= 0:
        return None

    def survival(values):
        risk = np.cumsum(values.sum(axis=1)[::-1])[::-1]
        hazard = np.divide(values[:, 1], risk, out=np.zeros_like(risk), where=risk > 0)
        return np.cumprod(1 - hazard)

    mask = times < horizon
    boundaries = np.r_[0, times[mask], horizon]
    diff = np.r_[0, np.abs(survival(a)[mask] - survival(b)[mask])]
    return float(np.sum(diff * np.diff(boundaries)))


def compare(data, left, right, *, draws, seed, sequence_vocabulary=None):
    if type(draws) is not int or draws < 0:
        raise ValueError('draws must be a nonnegative integer')
    if len(set(left)) != len(left) or len(set(right)) != len(right) or set(left) & set(right):
        raise ValueError('Comparison inputs must be distinct')
    a = [r for key in left for r in data[key]]
    b = [r for key in right for r in data[key]]
    if sequence_vocabulary is None:
        counts = Counter(r['seq'] for r in a)
        sequence_vocabulary = [key for key, count in counts.items() if count >= 5]
    keep = set(sequence_vocabulary)
    if len(keep) != len(sequence_vocabulary) or '__other__' in keep:
        raise ValueError('sequence vocabulary must be unique and exclude __other__')
    library = _library(a)
    seqs = sorted(keep) + ['__other__']
    sizes = sorted({r['size'] for r in a + b if r['size'] is not None})
    times = np.array(sorted({r['life'][0] for r in a + b}), dtype=float)
    origins = sorted({p for r in a + b for p, _ in r['out']})
    outcomes = {
        p: sorted({d for r in a + b for q, d in r['out'] if q == p})
        for p in origins
    }
    names = [
        'multi_segment_coverage', 'full_sequence_coverage', 'sequence_jsd',
        'size_w1', 'lifetime_w1_minutes', 'od_jsd',
    ]
    # Each feature is attributed equally to all members of its track.
    offsets = {}
    nfeatures = 4
    for key, values in [('seq', seqs), ('size', sizes), ('life', list(times))]:
        offsets[key] = (nfeatures, {v: i for i, v in enumerate(values)})
        nfeatures += len(values) * (2 if key == 'life' else 1)
    for origin in origins:
        offsets[('od', origin)] = (nfeatures, {v: i for i, v in enumerate(outcomes[origin])})
        nfeatures += len(outcomes[origin])

    def matrix(records, held):
        # First appearance makes the random stream independent of hash values.
        devices = list(dict.fromkeys(m for r in records for m in r['members']))
        device_index = {member: i for i, member in enumerate(devices)}
        rows, cols, vals = [], [], []
        for record in records:
            features = Counter()
            if held:
                hits = set()
                full = False
                for i, j, key, _ in record['windows']:
                    if key in library:
                        if i != j:
                            hits.update(range(i, j + 1))
                        if i == 0 and j == record['nseg'] - 1:
                            full = True
                if record['nseg'] > 1:
                    features[0] = sum(i in hits for i in record['coord'])
                    features[1] = len(record['coord'])
                if record['coord'] and record['nseg'] <= 4:
                    features[2] = int(full)
                    features[3] = 1
            off, index = offsets['seq']
            seq = record['seq'] if record['seq'] in keep else '__other__'
            features[off + index[seq]] += 1
            if record['size'] is not None:
                off, index = offsets['size']
                features[off + index[record['size']]] += 1
            off, index = offsets['life']
            duration, observed = record['life']
            features[off + 2 * index[duration] + int(observed)] += 1
            for (origin, dest), count in record['out'].items():
                off, index = offsets[('od', origin)]
                features[off + index[dest]] += count
            for member in record['members']:
                for col, value in features.items():
                    if value:
                        rows.append(device_index[member])
                        cols.append(col)
                        vals.append(value / len(record['members']))
        result = sparse.csr_matrix((vals, (rows, cols)), shape=(len(devices), nfeatures))
        return result, len(devices)

    ma, na = matrix(a, False)
    mb, nb = matrix(b, True)

    def evaluate(x, y):
        result = [float(y[0] / y[1]) if y[1] > 0 else None,
                  float(y[2] / y[3]) if y[3] > 0 else None]
        off, index = offsets['seq']
        # A draw with no weight on known training sequences has no identifiable comparison.
        seq_js = _js(x[off:off + len(index)], y[off:off + len(index)])
        result.append(seq_js if x[off:off + len(index) - 1].sum() > 0 else None)
        off, index = offsets['size']
        result.append(_w1(x[off:off + len(index)], y[off:off + len(index)], np.array(sizes)))
        off, index = offsets['life']
        end = off + 2 * len(index)
        result.append(_km_w1(x[off:end].reshape(-1, 2), y[off:end].reshape(-1, 2), times))
        od, total = 0., 0.
        for origin in origins:
            off, index = offsets[('od', origin)]
            xx, yy = x[off:off + len(index)], y[off:off + len(index)]
            value = _js(xx, yy)
            if value is not None:
                od += yy.sum() * value
                total += yy.sum()
        result.append(float(od / total) if total > 0 else None)
        return result

    x = np.asarray(ma.sum(axis=0)).ravel()
    y = np.asarray(mb.sum(axis=0)).ravel()
    point = evaluate(x, y)
    samples = [[] for _ in names]
    rng = np.random.default_rng(seed)
    for _ in range(draws):
        wa = rng.multinomial(na, np.full(na, 1 / na)) if na else np.zeros(0)
        wb = rng.multinomial(nb, np.full(nb, 1 / nb)) if nb else np.zeros(0)
        sample = evaluate(np.asarray(wa @ ma).ravel(), np.asarray(wb @ mb).ravel())
        for acc, value in zip(samples, sample):
            if value is not None:
                acc.append(value)
    intervals = {
        name: [float(z) for z in np.percentile(values, [2.5, 97.5])] if values else None
        for name, values in zip(names, samples)
    }
    missing = []
    unmatched, total = 0., 0.
    for origin in origins:
        off, index = offsets[('od', origin)]
        left_count = x[off:off + len(index)].sum()
        right_count = y[off:off + len(index)].sum()
        total += right_count
        if right_count > 0 and left_count == 0:
            missing.append(origin)
            unmatched += right_count
    off, index = offsets['seq']
    def pooled_share(values):
        seq_values = values[off:off + len(index)]
        return float(seq_values[-1] / seq_values.sum()) if seq_values.sum() else None

    life_off, life_index = offsets['life']
    life_end = life_off + 2 * len(life_index)
    horizon = _horizon(x[life_off:life_end].reshape(-1, 2), y[life_off:life_end].reshape(-1, 2), times)
    return {
        'metrics': dict(zip(names, point)),
        'intervals': intervals,
        'support': {
            'left_instances': len(a), 'right_instances': len(b),
            'left_devices': na, 'right_devices': nb,
            'library_motifs': len(library),
            'multi_segment_denominator': float(y[1]),
            'full_sequence_denominator': float(y[3]),
            'left_sequence_pooled_share': pooled_share(x),
            'right_sequence_pooled_share': pooled_share(y),
            'lifetime_horizon_minutes': horizon,
            'missing_left_od_origins': missing,
            'unmatched_right_od_share': float(unmatched / total) if total else None,
            'valid_bootstrap_draws': dict(zip(names, map(len, samples))),
            'bootstrap': 'conditional on detected groups and fixed library; fractional member attribution',
        },
    }
