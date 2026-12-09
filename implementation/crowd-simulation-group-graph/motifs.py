"""Stage E of the local group pipeline: mine recurring group motifs from segmented instances.

Input: local instance files written by `groups.py --variant v4 --instances`
(one per training week). Output: `group-motifs.json`, the simulation-input
layer of GROUP_OUTPUT_FORMAT.md. Motifs hold place types, anonymous roles,
exact sizes, membership structure and joint timing samples; no device id,
pseudonym, AP name or place id is exported.

Rules (hand-set, fixed a priori):

  windows     every contiguous run of 1..MAX_SEGMENTS segments of an instance
              that contains at least one coordinated segment.
  roles       canonical per window: ordered by presence pattern across the
              window's segments (present early first), then first appearance;
              roles with the same pattern are interchangeable, so samples of
              one motif line up role by role.
  presence    per segment, the roles present (the segment's exact size is
              its length). leave / join / move_together between consecutive
              segments are derived from presence, so sizes, roles and events
              agree by construction; raw join / leave events inside a segment
              that do not change presence are counted, not used.
  key         'detailed': slot pattern (repeat visits keep the same slot),
              place types, presence, sizes and an event sequence (start marker
              form:arrive_together / form:meet / form:unobserved or
              'continuing'; one marker per boundary: move_together / apart,
              +leave, +join; end marker dissolve / unobserved_end or
              'continues'). 'structural': slot pattern, place types and
              presence only; start / end markers become histograms of the motif.
              Windows with a segment of 6+ roles keep sizes only.
  support     roster-days (distinct member set x week x day), distinct member
              pseudonyms and distinct dates. A motif is exported when it has
              >= MIN_ROSTER_DAYS roster-days, >= MIN_DEVICES members and
              >= MIN_DATES dates (the WI-1 support floor).
  rates       (stage F) two counts over the same denominator (device-hours of
              all devices present at the first segment's place type in the
              same hour band and day type, same weeks, per 100):
                formation   windows that start a group whose formation was
                            observed; None if the motif never does
                occurrence  every window with an observed start, including
                            windows inside longer groups
  coverage    share of coordinated segments covered by an exported window
              (any length / single-segment windows / multi-segment windows,
              the last over instances with >= 2 segments) and share of
              instances whose whole sequence is an exported motif.
  samples     one occurrence per roster-day, then at most MAX_SAMPLES chosen
              with a fixed seed; each sample is a whole vector (start time,
              segment minutes, gaps, leave times, censor flags, exact sizes).

    python3 implementation/crowd-simulation-group-graph/motifs.py \
        --instances output/group-trial/instances-2016-10-24.jsonl.gz ... \
        --output output/group-trial/group-motifs.json
"""
import argparse
import gzip
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import build_graph as bg

MAX_SEGMENTS = 4
MIN_ROSTER_DAYS = 20
MIN_DEVICES = 5
MIN_DATES = 3
MAX_SAMPLES = 128
SEED = 7
HOUR_BANDS = ((0, 6), (6, 9), (9, 12), (12, 15), (15, 18), (18, 24))   # a priori; exposure is stored hourly
DAY_BINS = 24 * 60 // bg.BIN


def size_key(n):
    return n if n < 6 else '6+'


def start_marker(r):
    if r['censored']['start']:
        return 'form:unobserved'
    return 'form:arrive_together' if r['context']['arrived_together'] else 'form:meet'


def windows(r, max_segments=MAX_SEGMENTS):
    """(first, last) segment index pairs of windows with at least one coordinated segment."""
    n = len(r['segments'])
    for i in range(n):
        for j in range(i, min(n, i + max_segments)):
            if any(s['label'] == 'coordinated' for s in r['segments'][i:j + 1]):
                yield i, j


def end_marker(r, j):
    if j < len(r['segments']) - 1:
        return 'continues'
    return 'unobserved_end' if r['censored']['end'] else 'dissolve'


def canonical_roles(segs):
    """Instance roles of a window in canonical order: by presence pattern (present early first), then by
    first appearance. Roles with the same pattern are interchangeable, so samples line up."""
    order = []
    for s in segs:
        order.extend(x for x in s['present'] if x not in order)
    pattern = {x: tuple(x not in s['present'] for s in segs) for x in order}
    return sorted(order, key=lambda x: (pattern[x], order.index(x)))


def describe(r, i, j, key_mode='detailed'):
    """Everything the miner needs about one window, as a dict. Membership events are derived from the
    per-segment presence lists, so sizes, roles and events agree by construction."""
    segs = r['segments'][i:j + 1]
    slots, slot_of = [], {}
    for s in segs:
        slots.append(slot_of.setdefault(s['place_id'], f'L{len(slot_of)}'))
    canon = canonical_roles(segs)
    local = {x: f'r{k}' for k, x in enumerate(canon)}
    presence = [[local[x] for x in canon if x in s['present']] for s in segs]
    big = any(len(p) >= 6 for p in presence)
    membership, markers = [], []
    for k in range(1, len(segs)):
        before, after = set(presence[k - 1]), set(presence[k])
        moved = sorted(before & after, key=lambda x: int(x[1:]))
        leaves = sorted(before - after, key=lambda x: int(x[1:]))
        joins = sorted(after - before, key=lambda x: int(x[1:]))
        markers.append('+'.join((['move_together'] if len(moved) >= 2 else ['apart'])
                                + (['leave'] if leaves else []) + (['join'] if joins else [])))
        for kind, roles in (('move_together', moved if len(moved) >= 2 else []), ('leave', leaves), ('join', joins)):
            if roles:
                membership.append({'type': kind, 'between_segments': [k - 1, k], 'roles': roles})
    start, last = (start_marker(r) if i == 0 else 'continuing'), end_marker(r, j)
    structure = {'slots': slots, 'place_types': [s['place_type'] for s in segs],
                 'presence': [[size_key(len(p))] for p in presence] if big else presence}
    key = dict(structure) if key_mode == 'structural' else {
        **structure, 'sizes': [size_key(len(p)) for p in presence], 'events': [start] + markers + [last]}

    start_bin, end_bin = segs[0]['start_bin'], segs[-1]['end_bin']
    raw = defaultdict(list)
    for e in r['membership_events']:
        if e['type'] in ('leave', 'join') and start_bin < e['bin'] <= end_bin:
            for x in e['roles']:
                if x in local:
                    raw[e['type'], local[x]].append(e['bin'])
    timing, unexplained = {'leave': {}, 'join': {}}, 0
    for ev in membership:
        if ev['type'] in ('leave', 'join'):
            k = ev['between_segments'][1]
            boundary = segs[k]['start_bin'] if ev['type'] == 'join' else segs[k - 1]['end_bin']
            for x in ev['roles']:
                bins = raw.get((ev['type'], x))
                timing[ev['type']][x] = ((min(bins, key=lambda b: abs(b - boundary)) if bins else boundary)
                                         - start_bin) * bg.BIN
    explained = {(ev['type'], x) for ev in membership for x in ev['roles']}
    unexplained = sum(len(v) for k, v in raw.items() if k not in explained)
    sample = {
        'start_minute_of_week': start_bin * bg.BIN,
        'segment_minutes': [s['minutes'] for s in segs],
        'gap_minutes': [s['gap_minutes_before'] for s in segs[1:]],
        'sizes': [len(p) for p in presence],
        'leave_minute': timing['leave'], 'join_minute': timing['join'],
        'censor': {'start': i == 0 and r['censored']['start'], 'segments': [s['censored'] for s in segs]},
    }
    keys, roles = r['_keys'], list(r['roles'])
    came = r['member_context']['came_from'] if i == 0 else {}
    leavers = {x for ev in membership if ev['type'] == 'leave' for x in ev['roles']}
    went = {local[x]: r['member_context']['went_to'][x] for x in canon
            if local[x] in leavers or j == len(r['segments']) - 1}
    return {'key': key, 'start': start, 'end': last, 'roles': [local[x] for x in canon],
            'presence': presence, 'membership': membership, 'labels': [s['label'] for s in segs],
            'sample': sample, 'members': frozenset(keys[roles.index(x)] for x in canon),
            'came': {local[x]: came[x] for x in canon if x in came}, 'went': went,
            'unexplained_raw_events': unexplained}


def consistent(d):
    """Sizes, presence and membership events of one described window agree."""
    p = [set(x) for x in d['presence']]
    if d['sample']['sizes'] != [len(x) for x in p]:
        return False
    for ev in d['membership']:
        a, b = ev['between_segments']
        roles = set(ev['roles'])
        if ev['type'] == 'leave' and not (roles <= p[a] and not roles & p[b]):
            return False
        if ev['type'] == 'join' and not (roles <= p[b] and not roles & p[a]):
            return False
        if ev['type'] == 'move_together' and not roles <= p[a] & p[b]:
            return False
    return True


def band_of(hour):
    return next(f'{a:02d}-{b:02d}' for a, b in HOUR_BANDS if a <= hour < b)


def day_type(day):
    return 'weekday' if day < 5 else 'weekend'


def combine_exposure(files):
    """Sum weekly exposure files -> ({place_type: {(band, day_type): device_hours}}, weeks)."""
    total, weeks = defaultdict(Counter), []
    for f in files:
        weeks.append(f['week'])
        for ptype, days in f['exposure'].items():
            for dt, hours in days.items():
                for h, v in enumerate(hours):
                    total[ptype][band_of(h), dt] += v
    return total, sorted(weeks)


def rates(starts, ptype, total, what):
    """starts: Counter((band, day_type)) -> rate block of one motif for one kind of count."""
    rows, occ, hours = [], 0, 0.0
    for (band, dt), device_hours in sorted(total.get(ptype, {}).items()):
        n = starts.get((band, dt), 0)
        occ, hours = occ + n, hours + device_hours
        if device_hours > 0:
            rows.append({'hour_band': band, 'day_type': dt, 'count': n,
                         'device_hours': round(device_hours, 1),
                         'per_100_device_hours': round(100 * n / device_hours, 4)})
    return {'place_type': ptype, 'counts': what,
            'units': 'per 100 device-hours present at the first place type',
            'overall_per_100_device_hours': round(100 * occ / hours, 4) if hours else None,
            'total': occ, 'by_context': rows}


def motif_id(key):
    return 'gmotif-' + hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]


def context_of(first_bin):
    return band_of(first_bin % DAY_BINS * bg.BIN // 60), day_type(first_bin // DAY_BINS)


def mine(records, min_roster_days=MIN_ROSTER_DAYS, min_devices=MIN_DEVICES, min_dates=MIN_DATES,
         max_samples=MAX_SAMPLES, seed=SEED, exposure=None, key_mode='detailed'):
    """records: pseudonymized instances (any weeks). exposure: combine_exposure() over the same
    weeks, or None to skip rates. key_mode: 'detailed' (start / end markers in the key) or
    'structural' (slots, place types and presence only). Returns (exported motifs, summary)."""
    found = defaultdict(lambda: {'occurrences': 0, 'by_roster_day': {}, 'members': set(), 'dates': set(),
                                 'labels': Counter(), 'came': defaultdict(Counter),
                                 'went': defaultdict(Counter), 'hours': Counter(), 'weekdays': Counter(),
                                 'after_event': 0, 'first_scheduled': 0, 'formations': Counter(),
                                 'occurrence_starts': Counter(), 'start_markers': Counter(),
                                 'end_markers': Counter()})
    coordinated_segments, multi_denominator, inconsistent, unexplained = 0, 0, 0, 0
    covered = defaultdict(set)          # key -> {(record, segment)} of coordinated segments
    full_key = {}                       # record -> key of the whole instance (<= MAX_SEGMENTS segments)
    eligible_full = 0
    for n, r in enumerate(records):
        coord = [k for k, s in enumerate(r['segments']) if s['label'] == 'coordinated']
        coordinated_segments += len(coord)
        multi_denominator += len(coord) if len(r['segments']) > 1 else 0
        for i, j in windows(r):
            d = describe(r, i, j, key_mode)
            inconsistent += not consistent(d)
            unexplained += d['unexplained_raw_events']
            k = json.dumps(d['key'], sort_keys=True)
            if i == 0 and j == len(r['segments']) - 1:
                full_key[n] = k
            m = found[k]
            m['key'], m['roles'], m['presence'], m['membership'] = d['key'], d['roles'], d['presence'], d['membership']
            m['occurrences'] += 1
            date = (r['week'], r['day'])
            m['by_roster_day'].setdefault((d['members'], date), d['sample'])
            m['members'] |= d['members']
            m['dates'].add(date)
            m['labels'][tuple(d['labels'])] += 1
            m['start_markers'][d['start']] += 1
            m['end_markers'][d['end']] += 1
            for role, t in d['came'].items():
                m['came'][role][t] += 1
            for role, t in d['went'].items():
                m['went'][role][t] += 1
            minute = d['sample']['start_minute_of_week']
            m['hours'][minute % 1440 // 60] += 1
            m['weekdays'][minute // 1440] += 1
            m['after_event'] += i == 0 and r['context']['starts_after_scheduled_end']
            m['first_scheduled'] += d['labels'][0] == 'scheduled'
            first_bin = r['segments'][i]['start_bin']
            observed_start = i > 0 or not r['censored']['start']
            if observed_start and first_bin % (7 * DAY_BINS) > 2:
                m['occurrence_starts'][context_of(first_bin)] += 1
                if i == 0:
                    m['formations'][context_of(first_bin)] += 1
            covered[k].update((n, s) for s in range(i, j + 1) if r['segments'][s]['label'] == 'coordinated')
        if coord and len(r['segments']) <= MAX_SEGMENTS:
            eligible_full += 1

    rng = random.Random(seed)
    exported, cover_any, cover_single, cover_multi, exported_keys = [], set(), set(), set(), set()
    for k in sorted(found):
        m = found[k]
        roster_days = len(m['by_roster_day'])
        if roster_days < min_roster_days or len(m['members']) < min_devices or len(m['dates']) < min_dates:
            continue
        exported_keys.add(k)
        length = len(m['key']['slots'])
        cover_any |= covered[k]
        (cover_single if length == 1 else cover_multi).update(covered[k])
        samples = [m['by_roster_day'][x] for x in sorted(m['by_roster_day'], key=lambda x: (x[1], sorted(x[0])))]
        if len(samples) > max_samples:
            samples = rng.sample(samples, max_samples)
            samples.sort(key=lambda s: s['start_minute_of_week'])
        labels = m['labels'].most_common(1)[0][0]
        ptype = m['key']['place_types'][0]
        formation_possible = sum(m['formations'].values()) > 0
        exported.append({
            'schema_version': 2, 'kind': 'empirical_group_motif', 'key_mode': key_mode,
            'id': motif_id({'mode': key_mode, **m['key']}), 'key': m['key'],
            'roles': m['roles'],
            'segments': [{'slot': sl, 'place_type': t, 'present': p, 'size': size_key(len(p)), 'label': lb}
                         for sl, t, p, lb in zip(m['key']['slots'], m['key']['place_types'], m['presence'], labels)],
            'membership': m['membership'],
            'start_markers': dict(m['start_markers']), 'end_markers': dict(m['end_markers']),
            'member_context': {'came_from': {r: dict(c) for r, c in sorted(m['came'].items())},
                               'went_to': {r: dict(c) for r, c in sorted(m['went'].items())}},
            'context': {'start_hour_histogram': dict(sorted(m['hours'].items())),
                        'weekday_histogram': dict(sorted(m['weekdays'].items())),
                        'starts_after_scheduled_end_share': round(m['after_event'] / m['occurrences'], 3),
                        'first_segment_scheduled_share': round(m['first_scheduled'] / m['occurrences'], 3)},
            'rates': None if exposure is None else {
                'formation': rates(m['formations'], ptype, exposure, 'observed formations of a group in this motif')
                if formation_possible else None,
                'occurrence': rates(m['occurrence_starts'], ptype, exposure,
                                    'occurrences with an observed start, including inside longer groups')},
            'samples': samples,
            'support': {'occurrences': m['occurrences'], 'roster_days': roster_days,
                        'distinct_devices': len(m['members']), 'distinct_dates': len(m['dates']),
                        'observed_formations': sum(m['formations'].values())},
            'timing': {'units': 'minutes', 'resolution_minutes': 10,
                       'meaning': 'observed_AP_co_association_proxy',
                       'sampling': f'whole vectors; one per roster-day; at most {max_samples} per motif'},
            'limitations': [
                'Co-presence at AP level; social interaction is not verified.',
                'Logging was polled about every 10 minutes; sub-10-minute timing is not signal.',
                'Censored segments are lower bounds; unobserved ends are not dissolutions.',
                'Location binding and travel times in a new environment are authored by the binder.'],
        })
    full_covered = sum(1 for n, k in full_key.items() if k in exported_keys)
    share = lambda a, b: round(a / b, 3) if b else None
    summary = {
        'key_mode': key_mode,
        'instances': len(records),
        'candidate_motifs': len(found),
        'exported_motifs': len(exported),
        'exported_by_length': dict(sorted(Counter(len(m['key']['slots']) for m in exported).items())),
        'coordinated_segments': coordinated_segments,
        'coverage': {
            'any_window': share(len(cover_any), coordinated_segments),
            'single_segment': share(len(cover_single), coordinated_segments),
            'multi_segment': share(len(cover_multi), multi_denominator),
            'full_sequence': share(full_covered, eligible_full),
            'multi_segment_denominator': 'coordinated segments of instances with >= 2 segments',
            'full_sequence_denominator': f'instances with a coordinated segment and <= {MAX_SEGMENTS} segments',
            'instances_longer_than_max': sum(len(r['segments']) > MAX_SEGMENTS for r in records)},
        'motif_coverage': share(len(cover_any), coordinated_segments),
        'roles_and_events': {'inconsistent_windows': inconsistent,
                             'raw_join_leave_not_at_a_boundary': unexplained},
        'support_floor': {'roster_days': min_roster_days, 'devices': min_devices, 'dates': min_dates},
    }
    return exported, summary


def read(paths):
    records = []
    for p in paths:
        with gzip.open(p, 'rt', encoding='utf-8') as f:
            records.extend(json.loads(line) for line in f)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--instances', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--exposure', type=Path, nargs='+',
                        help='Weekly exposure files from groups.py --exposure, for the same weeks (stage F)')
    parser.add_argument('--min-roster-days', type=int, default=MIN_ROSTER_DAYS)
    parser.add_argument('--key', choices=('detailed', 'structural'), default='structural')
    args = parser.parse_args()
    records = read(args.instances)
    weeks = sorted({r['week'] for r in records})
    total = None
    if args.exposure:
        total, exposure_weeks = combine_exposure([json.loads(p.read_text()) for p in args.exposure])
        if exposure_weeks != weeks:
            raise SystemExit(f'Exposure weeks {exposure_weeks} differ from instance weeks {weeks}')
    motifs, summary = mine(records, min_roster_days=args.min_roster_days, exposure=total, key_mode=args.key)
    out = {'schema_version': 2, 'kind': 'group_motif_library', 'key_mode': args.key, 'train_weeks': weeks, 'summary': summary,
           'motifs': motifs}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
