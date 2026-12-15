"""Build arm-local E2 histories from the original CSV, without accessing older extracts."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date
import gzip
import hashlib
import hmac
from itertools import groupby
import json
from pathlib import Path
import sys

from crowd_simulation import PROJECT_ROOT
from crowd_simulation.retarget.identity import partition
from .tracking import CONFIG, GRAPH, ROOT, code_hash, digest, log, run, save

sys.path.insert(0, str(GRAPH))
try:
    import build_graph as bg
    import groups as gr
    import episodes as ep
    import cohorts as co
    import place_map as pm
    import segments as sg
    import week_trial as wt
finally:
    sys.path.pop(0)


def sources():
    return [Path(__file__).resolve(), PROJECT_ROOT / 'crowd_simulation/retarget/identity.py',
            PROJECT_ROOT / 'implementation/social-behavior-library/social_behaviors/campus_places.py',
            *(GRAPH / (name + '.py') for name in ('build_graph', 'profile_sessions', 'groups',
               'episodes', 'cohorts', 'segments', 'place_map', 'week_trial'))]


def origin(week):
    return date.fromisoformat(week).toordinal() * 1440


def validate_calendar(weeks):
    if (len(weeks) != 6 or date.fromisoformat(weeks[0]).weekday() or
            any(origin(b) - origin(a) != wt.WEEK for a, b in zip(weeks, weeks[1:]))):
        raise ValueError('E2 needs six consecutive Monday weeks')


def dump_rows(path, rows):
    # No embedded timestamp or filename. Re-running with the same local salt produces identical bytes.
    tmp = path.with_suffix('.part')
    with tmp.open('wb') as raw, gzip.GzipFile(filename='', mode='wb', fileobj=raw,
                                             compresslevel=3, mtime=0) as f:
        for row in rows:
            f.write((json.dumps(row, separators=(',', ':')) + '\n').encode())
    tmp.replace(path)


def split_raw(csv, root, weeks):
    validate_calendar(weeks)
    quality = Counter()
    log('Reading corrected sessions for six weeks')
    data = wt.read_weeks(csv, list(map(origin, weeks)), bg.parse_minute,
                         CONFIG['max_session_hours'], quality)
    salt = sg.load_salt(root / '.member-salt')
    labels = {}
    arms = {'A': set(), 'B': set()}
    routers = set()
    for week in weeks:
        sessions = data.pop(origin(week))
        if not sessions:
            raise ValueError('Empty source week ' + week)
        for device, intervals in sessions.items():
            if device not in labels:
                key = hmac.new(salt, device.encode(), hashlib.sha256).hexdigest()[:24]
                arm = partition(device)
                labels[device] = (arm, key)
                arms[arm].add(key)
            routers.update(ap for _, _, ap in intervals)
        for arm in arms:
            rows = ([labels[d][1], sorted(ivs)] for d, ivs in sessions.items() if labels[d][0] == arm)
            dump_rows(root / f'{arm}-{week}-sessions.jsonl.gz', rows)
    if arms['A'] & arms['B'] or len(labels) != sum(map(len, arms.values())):
        raise ValueError('Pseudonym collision or partition overlap')
    # Name-based only. No learned occupancy rules, no target-week behavioural features.
    rows = pm.refine(pm.propose(routers))
    pm.write(root / 'places.csv', rows)
    return dict(quality=dict(quality), raw_devices={arm: len(ids) for arm, ids in arms.items()},
                overlap=0, router_types=dict(Counter(r['place_type'] for r in rows)))


def raw_path():
    paths = list((PROJECT_ROOT / 'data').glob('*SabanciWifiLogs.csv'))
    if len(paths) != 1:
        raise ValueError('Expected a unique original Sabanci CSV')
    return paths[0]


def prepare_raw(root, weeks, csv):
    root.mkdir(parents=True, exist_ok=True)
    summary = split_raw(csv, root, weeks)
    summary.update(source_sha256=digest(csv), weeks=weeks, place_sha256=digest(root/'places.csv'))
    summary['staged'] = {p.name: digest(p) for p in root.glob('*-sessions.jsonl.gz')}
    save(root / 'source.json', summary)
    log(f"Staged {summary['raw_devices']}, overlap=0")
    return summary


def days(states, names, places):
    """Split at missing bins and day boundaries. Merge adjacent APs for the same room."""
    n = ep.DAY_BINS
    for device, state in states.items():
        for d in range(7):
            spans, current = [], []
            start = 0
            for ap, run_bins in groupby(state[d * n:(d + 1) * n]):
                end = start + sum(1 for _ in run_bins)
                if ap < 0:
                    current = []
                else:
                    place, kind, _ = places[ap]
                    if not current:
                        spans.append(current)
                    if current and current[-1][0] == place:
                        current[-1][3] = end
                    else:
                        current.append([place, kind, start, end])
                start = end
            if spans:
                yield dict(id=names[device], day=d, spans=spans)


def direct_episodes(states, masks, places, index, names, stats):
    """Stream exact pairs. v4-direct never uses recurrence or rejected pairs in tracking."""
    crowd = ep.occupancy(states)
    for u, v in ep.exact_pairs(states, ep.cell_index(states)):
        stats['candidate_pairs'] += 1
        for item in ep.pair_episodes(u, v, states, masks, crowd):
            stats['episodes'] += 1
            score = gr.coordination(item, crowd)
            if score < gr.COORD_MIN:
                continue
            item['direct'] = score
            item['cohort_event'] = gr.in_cohort_event(
                item, (names[u], names[v]), places[item['aps'][0]][0], index)
            yield item


def extract_week(raw, start, ranks, events, place_info, table, levels, root, arm, week):
    stats = Counter()
    # Stable ranks within the arm keep prior attendees consistent across cohort windows.
    sessions, aps = wt.encode(raw, ranks)
    states, masks, _ = bg.make_states(sessions, stats)
    names = {rank: key for key, rank in ranks.items()}
    places = co.place_of(aps, table)
    place_info.update({pid: (kind, label) for pid, kind, label in places.values()})
    events[start] = co.week_events(states, places)
    if len(events) > CONFIG['cohort_window']:
        del events[min(events)]
    anchors, _ = co.link_anchors(events, place_info)
    for anchor in anchors:
        anchor['cohort'] = [names[x] for x in anchor['cohort']]
    index = gr.cohort_events(anchors, start)
    stats['anchors'] = len(anchors)
    day_path = root / f'{arm}-{week}-days.jsonl.gz'
    group_path = root / f'{arm}-{week}-groups.jsonl.gz'
    dump_rows(day_path, days(states, names, places))
    base = dict(episodes=direct_episodes(states, masks, places, index, names, stats),
                names=names, place=places, ap_ids=aps)
    result = gr.evaluate(base, CONFIG['detector'], stats)
    records = sg.segment_tracks(result, index, levels, CONFIG['segment_level'])
    for record in records:
        record['week'] = week
        record['_keys'] = record.pop('_members')  # already salted at staging
    dump_rows(group_path, records)
    return dict(arm=arm, week=week, groups=len(records), **stats,
                days_sha256=digest(day_path), groups_sha256=digest(group_path))


def extract_arm(root, arm, weeks):
    ranks, events, place_info = {}, {}, {}
    table = pm.read(root/'places.csv')
    levels = pm.read_levels(root/'places.csv')
    summaries = []
    for week in weeks:
        start = origin(week)
        with gzip.open(root/f'{arm}-{week}-sessions.jsonl.gz', 'rt', encoding='utf-8') as f:
            raw = {key: {tuple(x) for x in ivs} for key, ivs in map(json.loads, f)}
        kept, excluded = pm.drop_excluded({start: raw}, table)
        del raw
        counts = extract_week(kept[start], start, ranks, events, place_info,
                              table, levels, root, arm, week)
        counts['excluded'] = excluded
        summaries.append(counts)
        log(f"{arm} {week}: {counts['devices_with_known_bins']} devices, {counts['groups']} groups")
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--use-staged', action='store_true', help='Verify and reuse the current local session files')
    parser.add_argument('--workers', type=int, choices=[1, 2], default=2)
    args = parser.parse_args()
    with run('T-002', 'Corrected states and group histories', 'v4-direct, zone', sources()) as entry:
        csv, weeks = raw_path(), CONFIG['weeks']
        validate_calendar(weeks)
        if args.use_staged:
            summary = json.loads((ROOT/'source.json').read_text())
            if (summary['source_sha256'] != digest(csv) or summary['weeks'] != weeks
                    or summary['place_sha256'] != digest(ROOT/'places.csv')
                    or len(summary['staged']) != len(weeks) * 2
                    or any(digest(ROOT/name) != h for name, h in summary['staged'].items())):
                raise ValueError('Local staged sessions changed, rebuild from CSV')
        else:
            summary = prepare_raw(ROOT, weeks, csv)
        entry['dataset_sha256'] = summary['source_sha256']
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            jobs = [pool.submit(extract_arm, ROOT, a, weeks) for a in CONFIG['arms']]
            counts = [row for job in jobs for row in job.result()]
        summary.update(counts=counts, extraction_sha256=code_hash(sources()))
        save(ROOT/'extraction.json', summary)
        entry['metrics'] = dict(weeks=len(weeks), groups=sum(x['groups'] for x in counts),
                                overlap=summary['overlap'])
        entry['artifacts'] = ['output/e2/extraction.json']


if __name__ == '__main__':
    main()
