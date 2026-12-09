"""Stage G of the local group pipeline: group statistics, the evaluation reference.

Input: local instance files (`groups.py --instances`) and exposure files
(`groups.py --exposure`) for the same weeks; optionally the episode class
counts from the groups.py reports. Output: `group-statistics.json`, aggregate
only (no device id, pseudonym, AP name or place id). The same code is meant to
run on real weeks and on synthetic logs of a simulation, so real and simulated
groups are compared under the same observation.

Statistics (hand-set rules, fixed a priori):

  size_at_formation   start size of groups whose formation was observed
  lifetime            Kaplan-Meier quantiles; unobserved ends are censored
  formation_rate      observed formations per 100 device-hours, by first place
                      type x hour band x day type
  participation       share of present device-hours spent in a group, by place
                      type x hour band x day type (segment bins are split into
                      the hours they cover)
  transitions         what a group does when it leaves a place: next place
                      type (moving on together), dissolve, or unobserved end
  group_od            group-level origin-destination table: per origin type,
                      destination type and context (hour band, day type,
                      origin scheduled?), exact size of the moving group,
                      shared dwell at the destination and what follows it
  membership_change   leaves and joins per member-hour at risk, by place type
  sequence_frequencies  share of each group sequence (motif key of the whole
                      instance, at most MAX_SEGMENTS segments)
  motif_coverage      from motifs.mine, when given
  class_shares        coordinated / scheduled / passive episode shares, when given

Cells with fewer than MIN_CELL observations are left out of the tables that
are broken down by context and counted under 'suppressed_cells'.

    python3 implementation/crowd-simulation-group-graph/group_statistics.py \
        --instances output/group-trial/provisional/instances-*.jsonl.gz \
        --exposure output/group-trial/provisional/exposure-*.json \
        --output output/group-trial/provisional/group-statistics.json
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import build_graph as bg
import motifs as mo

MIN_CELL = 20
DAY_BINS = 24 * 60 // bg.BIN
QUANTILES = (0.1, 0.25, 0.5, 0.75, 0.9)


def size_key(n):
    return str(n) if n < 6 else '6+'


def context(bin_of_week):
    return mo.band_of(bin_of_week % DAY_BINS * bg.BIN // 60), mo.day_type(bin_of_week // DAY_BINS)


def km_quantiles(durations, qs=QUANTILES):
    """durations: [(minutes, observed)] -> {q: minutes or None}; Kaplan-Meier with right censoring."""
    by_time = defaultdict(lambda: [0, 0])
    for minutes, observed in durations:
        by_time[minutes][0] += bool(observed)
        by_time[minutes][1] += 1
    at_risk, survival, out = len(durations), 1.0, {}
    for minutes in sorted(by_time):
        deaths, total = by_time[minutes]
        if deaths:
            survival *= 1 - deaths / at_risk
            for q in qs:
                if q not in out and survival <= 1 - q:
                    out[q] = minutes
        at_risk -= total
    return {f'p{int(q * 100)}': out.get(q) for q in qs}


def quantiles(values, qs=(0.25, 0.5, 0.75)):
    values = sorted(values)
    if not values:
        return None
    return {f'p{int(q * 100)}': values[min(len(values) - 1, int(q * len(values)))] for q in qs}


def distribution(counter):
    total = sum(counter.values())
    return {k: round(v / total, 4) for k, v in sorted(counter.items())} if total else {}


def hours_covered(start_bin, end_bin):
    """{(band, day_type): hours} of a run of bins."""
    out = Counter()
    for t in range(start_bin, end_bin):
        out[context(t)] += bg.BIN / 60
    return out


def compute(records, exposure, motif_summary=None, class_counts=None, min_cell=MIN_CELL, key_mode='structural'):
    """records: instances of the same weeks as exposure (motifs.combine_exposure output)."""
    suppressed = Counter()
    formed = [r for r in records if not r['censored']['start']]

    # size and lifetime
    size = Counter(size_key(r['segments'][0]['size']) for r in formed)
    lifetimes = [((r['end_bin'] - r['start_bin']) * bg.BIN, not r['censored']['end']) for r in records]

    # formation rate and participation
    starts = Counter((r['segments'][0]['place_type'],) + context(r['segments'][0]['start_bin']) for r in formed)
    grouped = Counter()
    for r in records:
        for s in r['segments']:
            for ctx, h in hours_covered(s['start_bin'], s['end_bin']).items():
                grouped[(s['place_type'],) + ctx] += h * s['size']
    formation, participation = [], []
    for ptype, cells in sorted(exposure.items()):
        for (band, dt), device_hours in sorted(cells.items()):
            if device_hours <= 0:
                continue
            n = starts.get((ptype, band, dt), 0)
            row = {'place_type': ptype, 'hour_band': band, 'day_type': dt, 'device_hours': round(device_hours, 1)}
            if n >= min_cell:
                formation.append({**row, 'formations': n, 'per_100_device_hours': round(100 * n / device_hours, 4)})
            elif n:
                suppressed['formation_rate'] += 1
            g = grouped.get((ptype, band, dt), 0.0)
            participation.append({**row, 'share_in_groups': round(min(1.0, g / device_hours), 4)})

    # transitions and group OD
    outcome = defaultdict(Counter)
    od = defaultdict(lambda: {'sizes': Counter(), 'dwell': [], 'censored': 0, 'next': Counter()})
    member_hours, changes = Counter(), defaultdict(Counter)
    for r in records:
        segs = r['segments']
        for i, s in enumerate(segs):
            if i + 1 < len(segs):
                moved = any(e['type'] == 'move_together' and e['to_segment'] == i + 1
                            for e in r['membership_events'])
                outcome[s['place_type']][segs[i + 1]['place_type'] if moved else 'apart'] += 1
            else:
                outcome[s['place_type']]['unobserved_end' if r['censored']['end'] else 'dissolve'] += 1
            member_hours[s['place_type']] += s['size'] * s['minutes'] / 60
        for e in r['membership_events']:
            if e['type'] in ('join', 'leave'):
                at = next((s for s in segs if s['start_bin'] <= e['bin'] <= s['end_bin']), segs[-1])
                changes[at['place_type']][e['type']] += len(e['roles'])
        for e in r['membership_events']:
            if e['type'] != 'move_together':
                continue
            o, d = segs[e['from_segment']], segs[e['to_segment']]
            band, dt = context(d['start_bin'])
            key = (o['place_type'], d['place_type'], band, dt, o['label'] == 'scheduled')
            cell = od[key]
            cell['sizes'][size_key(len(e['roles']))] += 1
            cell['dwell'].append(d['minutes'])
            last = e['to_segment'] == len(segs) - 1
            cell['censored'] += last and r['censored']['end']
            if not last:
                moved_on = any(x['type'] == 'move_together' and x['from_segment'] == e['to_segment']
                               for x in r['membership_events'])
                cell['next']['moves_on_together' if moved_on else 'apart'] += 1
            else:
                cell['next']['unobserved_end' if r['censored']['end'] else 'dissolves'] += 1
    group_od = []
    for (o, d, band, dt, after), cell in sorted(od.items()):
        n = sum(cell['sizes'].values())
        if n < min_cell:
            suppressed['group_od'] += 1
            continue
        group_od.append({'origin_type': o, 'destination_type': d,
                         'context': {'hour_band': band, 'day_type': dt, 'origin_scheduled': after},
                         'group_size': distribution(cell['sizes']),
                         'shared_dwell_minutes': {**quantiles(cell['dwell']),
                                                  'censored_share': round(cell['censored'] / n, 3)},
                         'continuation': distribution(cell['next']),
                         'support': {'transitions': n}})

    # sequences
    keys = Counter()
    for r in records:
        j = min(len(r['segments']), mo.MAX_SEGMENTS) - 1
        key = mo.describe(r, 0, j, key_mode)['key']
        keys[json.dumps(key, sort_keys=True)] += 1
    total = sum(keys.values())
    sequences = [{'key': json.loads(k), 'share': round(n / total, 4), 'occurrences': n}
                 for k, n in keys.most_common() if n >= min_cell]
    suppressed['sequence_frequencies'] = sum(1 for n in keys.values() if n < min_cell)

    out = {
        'schema_version': 1, 'kind': 'group_statistics',
        'instances': len(records), 'formations_observed': len(formed),
        'size_at_formation': distribution(size),
        'lifetime_minutes': {**km_quantiles(lifetimes),
                             'censored_share': round(sum(not o for _, o in lifetimes) / max(1, len(lifetimes)), 3)},
        'formation_rate': formation,
        'participation': participation,
        'transitions': {o: distribution(c) for o, c in sorted(outcome.items())},
        'group_od': group_od,
        'membership_change': {p: {'member_hours': round(member_hours[p], 1),
                                  'leaves_per_member_hour': round(changes[p]['leave'] / member_hours[p], 4),
                                  'joins_per_member_hour': round(changes[p]['join'] / member_hours[p], 4)}
                              for p in sorted(member_hours) if member_hours[p] > 0},
        'sequence_frequencies': sequences,
        'motif_coverage': motif_summary.get('coverage') if motif_summary else None,
        'sequence_key_mode': key_mode,
        'class_shares': distribution(class_counts) if class_counts else None,
        'suppressed_cells': dict(suppressed), 'min_cell': min_cell,
    }
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--instances', type=Path, nargs='+', required=True)
    parser.add_argument('--exposure', type=Path, nargs='+', required=True)
    parser.add_argument('--groups-reports', type=Path, nargs='*', default=[],
                        help='groups.py --output reports of the same weeks, for class shares')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    records = mo.read(args.instances)
    weeks = sorted({r['week'] for r in records})
    total, exposure_weeks = mo.combine_exposure([json.loads(p.read_text()) for p in args.exposure])
    if exposure_weeks != weeks:
        raise SystemExit(f'Exposure weeks {exposure_weeks} differ from instance weeks {weeks}')
    classes = Counter()
    for p in args.groups_reports:
        classes.update(json.loads(p.read_text())['summary'].get('episode_classes') or {})
    _, motif_summary = mo.mine(records, key_mode='structural')
    out = {'weeks': weeks, **compute(records, total, motif_summary, classes or None)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({k: out[k] for k in ('instances', 'formations_observed', 'size_at_formation',
                                          'lifetime_minutes', 'motif_coverage', 'suppressed_cells')}, indent=1))


if __name__ == '__main__':
    main()
