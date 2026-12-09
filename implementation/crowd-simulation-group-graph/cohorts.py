"""Stage 2 of the local group-behaviour pipeline: shared events, anchors, cohorts.

Places come from an AP -> place table (--place-map, see place_map.py), the
only venue-specific input here. APs sharing a place_id are one place (a lecture
hall with two APs); APs missing from the table, or every AP when no table is
given, are their own place. place_type is carried along as a feature only.

Rules (hand-set, fixed a priori; nothing is learned):

  stay        a device at one place for >= MIN_STAY_BINS bins, bridging unknown
              runs of at most GAP_BINS bins (as episodes do)
  event       one week, one place, one day: >= MIN_EVENT_SIZE stays that start
              within SYNC_BINS of each other and end within SYNC_BINS of each
              other. Their median start/end is the event interval. Synchrony
              only defines the event: every device present for at least
              ATTEND_SHARE of the interval is an attendee, late arrivals included.
  anchor      events at the same place on the same weekday in different weeks,
              starts within MATCH_START_BINS and attendee overlap coefficient
              |A & B| / min(|A|, |B|) >= MIN_MEMBER_OVERLAP, seen in >= 2 weeks
  merge       anchors at the same place and weekday are one anchor when the
              shorter lies inside the longer (>= NEST_SHARE of its interval)
              and their cohorts have overlap coefficient >= MERGE_OVERLAP: a
              two-hour lecture caught as its second hour in some weeks. Back-to-
              back lectures of one cohort overlap less and stay separate.
  label       anchors -> 'scheduled_event'; unmatched events -> 'non_recurring'.
              Whether a scheduled event is a lecture, a meeting or a club is not
              observable in Wi-Fi data and is left to the simulation side.
  cohort      devices attending one anchor's events in >= MIN_COHORT_WEEKS weeks

    python3 implementation/crowd-simulation-group-graph/cohorts.py \
        --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --week 2016-11-07
"""
import argparse
import bisect
import gzip
import json
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import build_graph as bg
import episodes as ep
import place_map as pm
import week_trial as wt

MIN_STAY_BINS = 6
GAP_BINS = ep.GAP_BINS
SYNC_BINS = 3
MIN_EVENT_SIZE = 8
ATTEND_SHARE = 0.5
MATCH_START_BINS = 3
MIN_MEMBER_OVERLAP = 0.3
MIN_COHORT_WEEKS = 2
DAY_BINS = ep.DAY_BINS
MERGE_OVERLAP = 0.5
NEST_SHARE = 0.8


def place_of(ap_ids, table=None, stats=None):
    """AP code -> (place id, place type, label), from the table or the AP itself."""
    table = table or {}
    out = {}
    for code, name in ap_ids.items():
        out[code] = table.get(name) or pm.own_place(name)
        if stats is not None and name not in table:
            stats['aps_not_in_place_map'] += 1
    return out


def stays(state, places, min_bins=MIN_STAY_BINS, gap_bins=GAP_BINS):
    """[(place, start, end)] for one device; end exclusive, short unknown runs bridged."""
    out, current, last, silent = [], None, None, 0
    for t, ap in enumerate(state):
        if ap < 0:
            silent += 1
            if current is not None and silent > gap_bins:
                out.append((current, start, last + 1))
                current = None
            continue
        silent = 0
        place = places[ap][0]
        if place != current:
            if current is not None:
                out.append((current, start, last + 1))
            current, start = place, t
        last = t
    if current is not None:
        out.append((current, start, last + 1))
    return [s for s in out if s[2] - s[1] >= min_bins]


def overlap(a, b, c, d):
    return max(0, min(b, d) - max(a, c))


def find_events(day_stays, sync=SYNC_BINS, min_size=MIN_EVENT_SIZE, attend=ATTEND_SHARE):
    """Events among [(device, start, end)] of one place and day."""
    remaining = sorted(day_stays, key=lambda s: (s[1], s[2], s[0]))
    events = []
    while len(remaining) >= min_size:
        starts = [s[1] for s in remaining]
        best, best_core = None, []
        for i, (dev, a, b) in enumerate(remaining):
            lo, hi = bisect.bisect_left(starts, a - sync), bisect.bisect_right(starts, a + sync)
            core = {d for d, c, e in remaining[lo:hi] if abs(e - b) <= sync}
            if len(core) > len(best_core):
                best, best_core = i, core
        if len(best_core) < min_size:
            break
        a0, b0 = remaining[best][1], remaining[best][2]
        core_stays = [s for s in remaining if s[0] in best_core and abs(s[1] - a0) <= sync and abs(s[2] - b0) <= sync]
        start = sorted(s[1] for s in core_stays)[len(core_stays) // 2]
        end = sorted(s[2] for s in core_stays)[len(core_stays) // 2]
        present = Counter()
        for dev, a, b in day_stays:
            present[dev] += overlap(a, b, start, end)
        attendees = {d for d, n in present.items() if n >= attend * (end - start)}
        events.append({'start_bin': start, 'end_bin': end, 'core': best_core, 'attendees': attendees})
        # Stays mostly inside this event cannot seed another one.
        remaining = [s for s in remaining if overlap(s[1], s[2], start, end) < attend * (s[2] - s[1])]
    return events


def week_events(states, places):
    """All events of one week: [{place, day, start_bin, end_bin, core, attendees}]."""
    by_place_day = defaultdict(list)
    for dev in sorted(states):
        for place, a, b in stays(states[dev], places):
            by_place_day[place, a // DAY_BINS].append((dev, a, b))
    out = []
    for (place, day), items in sorted(by_place_day.items()):
        for e in find_events(items):
            out.append({'place': place, 'day': day, **e})
    return out


def union_groups(n, linked):
    """Connected components of range(n) under the (i, j) pairs in linked."""
    parent = list(range(n))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in linked:
        parent[root(i)] = root(j)
    groups = defaultdict(list)
    for i in range(n):
        groups[root(i)].append(i)
    return list(groups.values())


def overlap_coefficient(a, b):
    return len(a & b) / max(1, min(len(a), len(b)))


def cohort_of(items, cohort_weeks=MIN_COHORT_WEEKS):
    weeks = sorted({w for w, _ in items})
    attended = Counter(d for w in weeks for d in set().union(*(e['attendees'] for x, e in items if x == w)))
    return {d for d, n in attended.items() if n >= cohort_weeks}


def median_interval(items):
    starts = sorted(e['start_bin'] for _, e in items)
    ends = sorted(e['end_bin'] for _, e in items)
    return starts[len(starts) // 2], ends[len(ends) // 2]


def nested(a, b, share=NEST_SHARE):
    """Does the shorter of intervals a, b lie (mostly) inside the longer?"""
    inside = min(a[1], b[1]) - max(a[0], b[0])
    return inside > 0 and inside >= share * min(a[1] - a[0], b[1] - b[0])


def link_anchors(events_by_week, place_info, match=MATCH_START_BINS, min_overlap=MIN_MEMBER_OVERLAP,
                 cohort_weeks=MIN_COHORT_WEEKS, merge_overlap=MERGE_OVERLAP):
    """Group events of different weeks into anchors. Returns (anchors, non_recurring events)."""
    flat = [(w, e) for w in sorted(events_by_week) for e in events_by_week[w]]
    slots = defaultdict(list)
    for i, (w, e) in enumerate(flat):
        slots[e['place'], e['day']].append(i)
    linked = []
    for members in slots.values():
        for x, i in enumerate(members):
            wi, ei = flat[i]
            for j in members[x + 1:]:
                wj, ej = flat[j]
                if wi != wj and abs(ei['start_bin'] - ej['start_bin']) <= match \
                        and overlap_coefficient(ei['attendees'], ej['attendees']) >= min_overlap:
                    linked.append((i, j))
    recurring, single = [], []
    for group in union_groups(len(flat), linked):
        items = [flat[i] for i in group]
        (recurring if len({w for w, _ in items}) >= 2 else single).append(items)
    single = [item for items in single for item in items]

    # Second pass: one event caught as two overlapping anchors with the same cohort.
    info = [(items[0][1]['place'], items[0][1]['day'], median_interval(items), cohort_of(items, cohort_weeks))
            for items in recurring]
    linked = [(i, j) for i in range(len(info)) for j in range(i + 1, len(info))
              if info[i][:2] == info[j][:2]
              and nested(info[i][2], info[j][2])
              and overlap_coefficient(info[i][3], info[j][3]) >= merge_overlap]
    anchors = []
    for group in union_groups(len(recurring), linked):
        items = [item for i in group for item in recurring[i]]
        start = min(info[i][2][0] for i in group)
        end = max(info[i][2][1] for i in group)
        e0 = items[0][1]
        place_type, label = place_info[e0['place']]
        start_minute, end_minute = start % DAY_BINS * bg.BIN, end % DAY_BINS * bg.BIN
        anchors.append({
            'place': e0['place'], 'place_label': label, 'place_type': place_type,
            'label': 'scheduled_event',
            'weekday': e0['day'], 'start_minute': start_minute, 'end_minute': end_minute,
            'weeks': sorted({w for w, _ in items}), 'merged_from': len(group),
            'events': [{'week': w, 'start_bin': e['start_bin'], 'end_bin': e['end_bin'],
                        'attendees': sorted(e['attendees'])}
                       for w, e in sorted(items, key=lambda x: (x[0], x[1]['start_bin']))],
            'cohort': sorted(cohort_of(items, cohort_weeks)),
        })
    anchors.sort(key=lambda a: (a['weekday'], a['start_minute'], a['place']))
    for k, a in enumerate(anchors):
        a['id'] = k
    return anchors, single


def detect(by_week, table=None):
    """{week_start: {device: {(a, b, ap_name)}}} -> (anchors, non_recurring, stats)."""
    ranks, events_by_week, place_info, stats = {}, {}, {}, Counter()
    for w in sorted(by_week):
        sessions, ap_ids = wt.encode(by_week[w], ranks)
        states, _, _ = bg.make_states(sessions, Counter())
        places = place_of(ap_ids, table, stats)
        place_info.update({p: (t, label) for p, t, label in places.values()})
        events_by_week[w] = week_events(states, places)
        stats[f'events_{w}'] = len(events_by_week[w])
    anchors, single = link_anchors(events_by_week, place_info)
    return anchors, single, events_by_week, ranks, place_info, stats


def hhmm(minute):
    return f'{minute // 60:02d}:{minute % 60:02d}'


def summarize(anchors, single, events_by_week, place_info, week_names):
    sizes = [len(e['attendees']) for events in events_by_week.values() for e in events]
    return {
        'events_per_week': {week_names[w]: len(es) for w, es in events_by_week.items()},
        'event_attendees': ep.quantiles(sizes),
        'event_minutes': ep.quantiles([(e['end_bin'] - e['start_bin']) * bg.BIN
                                       for es in events_by_week.values() for e in es]),
        'events_by_place_type': dict(Counter(place_info[e['place']][0]
                                             for es in events_by_week.values() for e in es).most_common()),
        'non_recurring_events': len(single),
        'non_recurring_by_place_type': dict(Counter(place_info[e['place']][0] for _, e in single).most_common()),
        'anchors': len(anchors),
        'anchors_by_label': dict(Counter(a['label'] for a in anchors)),
        'anchors_merged_from_several': sum(a['merged_from'] > 1 for a in anchors),
        'overlapping_anchor_pairs_left': sum(
            1 for i, a in enumerate(anchors) for b in anchors[i + 1:]
            if (a['place'], a['weekday']) == (b['place'], b['weekday'])
            and min(a['end_minute'], b['end_minute']) > max(a['start_minute'], b['start_minute'])),
        'anchors_by_place_type': dict(Counter(a['place_type'] for a in anchors).most_common()),
        'anchors_by_weeks_seen': dict(Counter(len(a['weeks']) for a in anchors)),
        'anchor_cohort_size': ep.quantiles([len(a['cohort']) for a in anchors]),
        'anchor_minutes': ep.quantiles([a['end_minute'] - a['start_minute'] for a in anchors]),
        'anchor_start_hour': dict(sorted(Counter(a['start_minute'] // 60 for a in anchors).items())),
        'anchors_by_weekday': dict(sorted(Counter(a['weekday'] for a in anchors).items())),
        'devices_in_any_cohort': len({d for a in anchors for d in a['cohort']}),
        'largest_anchors': [{'place': a['place_label'], 'type': a['place_type'], 'weekday': a['weekday'],
                             'time': f"{hhmm(a['start_minute'])}-{hhmm(a['end_minute'])}",
                             'weeks': len(a['weeks']), 'cohort': len(a['cohort'])}
                            for a in sorted(anchors, key=lambda a: -len(a['cohort']))[:15]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--input', type=lambda p: Path(p).expanduser(), required=True)
    parser.add_argument('--week', required=True, help='Monday of the target week, YYYY-MM-DD')
    parser.add_argument('--weeks', type=int, default=3, help='Target week plus earlier weeks')
    parser.add_argument('--output', type=Path, help='Summary JSON (no device ids)')
    parser.add_argument('--anchors-out', type=Path, help='Anchors with member ranks, gzipped JSON (local only)')
    parser.add_argument('--place-map', type=Path, help='AP -> place CSV (place_map.py); default: every AP its own place')
    parser.add_argument('--max-session-hours', type=float, default=24)
    args = parser.parse_args()
    started = time.perf_counter()
    args.history_weeks = args.weeks
    _, starts = wt.week_starts(args)
    by_week = wt.read_weeks(args.input, starts, bg.parse_minute, args.max_session_hours, Counter())
    table = pm.read(args.place_map) if args.place_map else None
    by_week, excluded_sessions = pm.drop_excluded(by_week, table)
    anchors, single, events_by_week, _, place_info, stats = detect(by_week, table)
    names = {w: date.fromordinal(w // 1440).isoformat() for w in starts}
    for a in anchors:
        a['weeks'] = [names[w] for w in a['weeks']]
        for e in a['events']:
            e['week'] = names[e['week']]
    report = {'week': args.week, 'weeks': [names[w] for w in starts], 'place_map': str(args.place_map) if args.place_map else None,
              'aps_not_in_place_map_week_rows': stats['aps_not_in_place_map'],
              'excluded_sessions': excluded_sessions,
              'rules': {'min_stay_bins': MIN_STAY_BINS, 'sync_bins': SYNC_BINS, 'min_event_size': MIN_EVENT_SIZE,
                        'attend_share': ATTEND_SHARE, 'match_start_bins': MATCH_START_BINS,
                        'min_member_overlap': MIN_MEMBER_OVERLAP, 'min_cohort_weeks': MIN_COHORT_WEEKS,
                        'merge_overlap': MERGE_OVERLAP, 'nest_share': NEST_SHARE},
              'summary': summarize(anchors, single, events_by_week, place_info, names),
              'elapsed_seconds': round(time.perf_counter() - started, 1)}
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + '\n', encoding='utf-8')
    if args.anchors_out:
        args.anchors_out.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(args.anchors_out, 'wt', encoding='utf-8') as handle:
            json.dump(anchors, handle)
    print(text)


if __name__ == '__main__':
    main()
