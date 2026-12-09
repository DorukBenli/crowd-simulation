"""Stage H of the local group pipeline: validation of the extraction output.

  H.1 planted     compact table from a planted_groups.py report: recall on
                  injected groups, acceptance of the negative scenarios,
                  accepted volume and (v4 family) episode classes and
                  recurrence-only acceptances.
  H.2 sanity      per real week, from groups.py reports: episode class
                  shares, companion pairs, groups, share of 6+ groups,
                  lifetime and co-movement share.
  H.3 held-out    leave one training week out: mine the motif library on the
                  other weeks and measure on the left-out week
                    motif_coverage      share of its coordinated segments
                                        covered by a library motif
                    sequence_jsd        Jensen-Shannon divergence (base 2) of
                                        whole-instance sequence keys, keys
                                        rarer than MIN_KEY pooled as 'other'
                    size_w1             W1 between start-size distributions
                                        (6+ counted as 6)
                    lifetime_w1         area between Kaplan-Meier survival
                                        curves (minutes), censor-aware
                    od_jsd              per origin place type, JSD of where
                                        groups go next (incl. dissolve /
                                        apart / unobserved end), weighted
                                        by origin frequency
                  These week-to-week distances are also the noise floor a
                  simulation is judged against. Test weeks are never read
                  here; pass training weeks only.

    python3 implementation/crowd-simulation-group-graph/validate.py \
        --instances output/group-trial/provisional/instances-*.jsonl.gz \
        --groups-reports output/group-trial/provisional/groups-v4direct-*.json \
        --planted output/group-trial/planted-v4family-2016-11-07.json \
        --output output/group-trial/provisional/validation.json
"""
import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import build_graph as bg
import motifs as mo

MIN_KEY = 5


def jsd(p, q):
    """Jensen-Shannon divergence (base 2) of two count or probability dicts."""
    keys = set(p) | set(q)
    sp, sq = sum(p.values()), sum(q.values())
    if not sp or not sq:
        return None
    total = 0.0
    for k in keys:
        a, b = p.get(k, 0) / sp, q.get(k, 0) / sq
        m = (a + b) / 2
        if a:
            total += 0.5 * a * math.log2(a / m)
        if b:
            total += 0.5 * b * math.log2(b / m)
    return round(total, 4)


def w1_discrete(p, q):
    """W1 between two count dicts over numeric values."""
    sp, sq = sum(p.values()), sum(q.values())
    if not sp or not sq:
        return None
    values = sorted(set(p) | set(q))
    cp = cq = 0.0
    total = 0.0
    for a, b in zip(values, values[1:]):
        cp += p.get(a, 0) / sp
        cq += q.get(a, 0) / sq
        total += abs(cp - cq) * (b - a)
    return round(total, 4)


def km_curve(durations):
    """[(time, survival after time)] of a Kaplan-Meier estimate."""
    by_time = defaultdict(lambda: [0, 0])
    for minutes, observed in durations:
        by_time[minutes][0] += bool(observed)
        by_time[minutes][1] += 1
    at_risk, survival, out = len(durations), 1.0, []
    for minutes in sorted(by_time):
        deaths, total = by_time[minutes]
        if deaths:
            survival *= 1 - deaths / at_risk
            out.append((minutes, survival))
        at_risk -= total
    return out


def survival_w1(a, b):
    """Area between two Kaplan-Meier curves up to the shorter follow-up (minutes)."""
    ca, cb = km_curve(a), km_curve(b)
    if not ca or not cb:
        return None
    horizon = min(max(m for m, _ in a), max(m for m, _ in b))
    times = sorted({0, horizon} | {t for t, _ in ca + cb if t <= horizon})

    def at(curve, t):
        s = 1.0
        for m, v in curve:
            if m > t:
                break
            s = v
        return s

    return round(sum(abs(at(ca, t) - at(cb, t)) * (u - t) for t, u in zip(times, times[1:])), 2)


def sequence_counts(records, key_mode='detailed'):
    out = Counter()
    for r in records:
        key = mo.describe(r, 0, min(len(r['segments']), mo.MAX_SEGMENTS) - 1, key_mode)['key']
        out[json.dumps(key, sort_keys=True)] += 1
    return out


def pooled(counter, keep):
    out = Counter()
    for k, n in counter.items():
        out[k if k in keep else 'other'] += n
    return out


def outcomes(records):
    out = defaultdict(Counter)
    for r in records:
        segs = r['segments']
        for i, s in enumerate(segs):
            if i + 1 < len(segs):
                moved = any(e['type'] == 'move_together' and e['to_segment'] == i + 1
                            for e in r['membership_events'])
                out[s['place_type']][segs[i + 1]['place_type'] if moved else 'apart'] += 1
            else:
                out[s['place_type']]['unobserved_end' if r['censored']['end'] else 'dissolve'] += 1
    return out


def coverage(records, library_keys, key_mode='detailed'):
    """Coverage of held-out instances by a library: share of coordinated segments inside an exported
    window of any length / of one segment / of several segments (over instances with >= 2 segments),
    and share of instances whose whole sequence is an exported motif."""
    total = multi_total = any_hit = single_hit = multi_hit = full_total = full_hit = 0
    for r in records:
        hit_any, hit_single, hit_multi = set(), set(), set()
        for i, j in mo.windows(r):
            if json.dumps(mo.describe(r, i, j, key_mode)['key'], sort_keys=True) not in library_keys:
                continue
            span = set(range(i, j + 1))
            hit_any |= span
            (hit_single if i == j else hit_multi).update(span)
            if i == 0 and j == len(r['segments']) - 1:
                full_hit += 1
        coord = [k for k, s in enumerate(r['segments']) if s['label'] == 'coordinated']
        total += len(coord)
        any_hit += sum(k in hit_any for k in coord)
        single_hit += sum(k in hit_single for k in coord)
        if len(r['segments']) > 1:
            multi_total += len(coord)
            multi_hit += sum(k in hit_multi for k in coord)
        full_total += bool(coord) and len(r['segments']) <= mo.MAX_SEGMENTS
    share = lambda a, b: round(a / b, 3) if b else None
    return {'any_window': share(any_hit, total), 'single_segment': share(single_hit, total),
            'multi_segment': share(multi_hit, multi_total), 'full_sequence': share(full_hit, full_total)}


def held_out(records, mine_kwargs=None):
    """Leave-one-week-out distances between the left-out week and the other weeks."""
    weeks = sorted({r['week'] for r in records})
    rows = []
    for w in weeks:
        test = [r for r in records if r['week'] == w]
        train = [r for r in records if r['week'] != w]
        library, _ = mo.mine(train, **(mine_kwargs or {}))
        mode = (mine_kwargs or {}).get('key_mode', 'detailed')
        keys = {json.dumps(m['key'], sort_keys=True) for m in library}
        cov = coverage(test, keys, mode)
        seq_train, seq_test = sequence_counts(train, mode), sequence_counts(test, mode)
        common = {k for k, n in seq_train.items() if n >= MIN_KEY} | {k for k, n in seq_test.items() if n >= MIN_KEY}
        size = lambda rs: Counter(min(r['segments'][0]['size'], 6) for r in rs if not r['censored']['start'])
        life = lambda rs: [((r['end_bin'] - r['start_bin']) * bg.BIN, not r['censored']['end']) for r in rs]
        o_train, o_test = outcomes(train), outcomes(test)
        n_test = sum(sum(c.values()) for c in o_test.values())
        od = sum(sum(o_test[p].values()) / n_test * (jsd(o_train.get(p, {}), o_test[p]) or 0)
                 for p in o_test) if n_test else None
        rows.append({'held_out_week': w, 'train_weeks': [x for x in weeks if x != w],
                     'library_motifs': len(library), 'instances_held_out': len(test),
                     'motif_coverage': cov['any_window'],
                     'coverage': cov,
                     'sequence_jsd': jsd(pooled(seq_train, common), pooled(seq_test, common)),
                     'size_w1': w1_discrete(size(train), size(test)),
                     'lifetime_w1_minutes': survival_w1(life(train), life(test)),
                     'od_jsd': round(od, 4) if od is not None else None})
    avg = lambda vals: round(sum(v for v in vals if v is not None) / max(1, sum(v is not None for v in vals)), 4)
    mean = {k: avg([r[k] for r in rows]) for k in ('motif_coverage', 'sequence_jsd', 'size_w1',
                                                     'lifetime_w1_minutes', 'od_jsd')}
    mean['coverage'] = {k: avg([r['coverage'][k] for r in rows]) for k in rows[0]['coverage']} if rows else {}
    return {'folds': rows, 'mean': mean}


def sanity(reports):
    out = []
    for path, rep in reports:
        s = rep['summary']
        classes = s.get('episode_classes') or {}
        total = sum(classes.values())
        sizes = s['max_size']
        out.append({'week': rep['week'], 'variant': s.get('variant'),
                    'class_shares': {k: round(v / total, 4) for k, v in classes.items()} if total else None,
                    'companion_episodes': s['companion_episodes'], 'companion_pairs': s['companion_pairs'],
                    'groups': s['groups'],
                    'share_size_6_plus': round(sizes.get('6', 0) / max(1, s['groups']), 3),
                    'lifetime_km_median_minutes': s['lifetime_km_median_minutes'],
                    'co_movement_share': s['co_movement_share'],
                    'diagnostics': s.get('classification_diagnostics')})
    return out


def planted(report, level='clean'):
    res, scen = report['results'][level], report.get('scenario_results', {}).get(level, {})
    out = {}
    for method, r in res.items():
        row = {'pair_recall': r['positive']['pair_recall'], 'window_recall': r['positive']['window_recall'],
               'exact_roster': r['positive']['exact_roster_rate'],
               'negatives_accepted': r['negative']['accepted_as_relationship']}
        for name, v in scen.get(method, {}).items():
            row[name] = ({'pair': v['pair_recall'], 'exact': v['exact_roster_rate']} if v['polarity'] == 'positive'
                         else {'accepted': v['accepted_as_relationship'], 'grouped': v['grouped_in_a_snapshot']})
        row['volume'] = report.get('volume', {}).get(level, {}).get(method)
        row['classification'] = report.get('classification', {}).get(level, {}).get(method)
        out[method] = row
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--instances', type=Path, nargs='*', default=[])
    parser.add_argument('--groups-reports', type=Path, nargs='*', default=[])
    parser.add_argument('--planted', type=Path)
    parser.add_argument('--min-roster-days', type=int, default=mo.MIN_ROSTER_DAYS)
    parser.add_argument('--key', choices=('detailed', 'structural'), default='structural')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = {'schema_version': 1, 'kind': 'group_validation'}
    if args.planted:
        out['planted'] = planted(json.loads(args.planted.read_text()))
    if args.groups_reports:
        out['sanity'] = sanity([(p, json.loads(p.read_text())) for p in args.groups_reports])
    if args.instances:
        records = mo.read(args.instances)
        if len({r['week'] for r in records}) < 2:
            raise SystemExit('Held-out validation needs at least two training weeks')
        out['held_out'] = held_out(records, {'min_roster_days': args.min_roster_days, 'key_mode': args.key})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(out.get('held_out', {}).get('mean'), indent=1))


if __name__ == '__main__':
    main()
