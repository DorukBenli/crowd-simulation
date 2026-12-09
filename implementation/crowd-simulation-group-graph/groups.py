"""Stages 3-4 (v0) of the local group pipeline: companion evidence, group assembly, group events.

Input: one target week (pair episodes, stage 1) and the anchors/cohorts of the
target week plus earlier weeks (stage 2). Output: tracked group events with
roster, time window, places, membership changes and censoring, plus size and
lifetime distributions. Labels stay Wi-Fi-observable (co_dwelling,
co_movement); nothing here claims a social relationship.

Rules (hand-set, fixed a priori; nothing is learned):

  evidence    per episode: crowd-weighted minutes, x COHORT_DISCOUNT when the
              episode lies inside an anchor event and both devices belong to
              that anchor's cohort (down-weighted, not removed),
              + MOVE_BONUS per joint AP change,
              + CONTEXT_BONUS each for arriving from / leaving to the same place
  companion   an episode with evidence >= EVIDENCE_MIN (about ten minutes alone
              together). Arrival/departure synchrony is not a gate.
  assembly    per 5-minute bin, connected components of companion episodes
              active at that bin (same AP by construction), pruned so every
              member is linked to at least DENSITY of the other members
  tracking    a group continues when its roster has Jaccard >= TRACK_JACCARD
              with a group seen at most GAP_BINS + 1 bins earlier; otherwise a
              new group starts. Members appearing / disappearing are joins /
              leaves; a new group carrying >= 2 members of a live group is a
              split, an ending group whose >= 2 members continue in another
              group is a merge. Groups shorter than MIN_GROUP_BINS are dropped.
  censoring   formation is observed when a founding pair episode starts with
              'apart'; dissolution is observed when a final pair episode ends
              with 'apart'. Lifetimes use Kaplan-Meier with unobserved
              dissolutions as censored.

    python3 implementation/crowd-simulation-group-graph/groups.py \
        --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --week 2016-11-07 \
        --place-map output/group-trial/place-map-sabanci.csv
"""
import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

import build_graph as bg
import cohorts as co
import episodes as ep
import place_map as pm
import week_trial as wt

EVIDENCE_MIN = 10.0
COHORT_DISCOUNT = 0.25
MOVE_BONUS = 10.0
CONTEXT_BONUS = 5.0
DENSITY = 0.5
TRACK_JACCARD = 0.5
GAP_BINS = ep.GAP_BINS
MIN_GROUP_BINS = 3
DAY_BINS = ep.DAY_BINS


def cohort_events(anchors, target_week):
    """(place, day) -> [(start_bin, end_bin, cohort names)] for the target week's anchor events."""
    out = defaultdict(list)
    for a in anchors:
        cohort = set(a['cohort'])
        for e in a['events']:
            if e['week'] == target_week:
                out[a['place'], e['start_bin'] // DAY_BINS].append((e['start_bin'], e['end_bin'], cohort))
    return out


def in_cohort_event(e, names, place, index):
    """Is most of the episode inside an anchor event whose cohort holds both devices?"""
    length = e['end_bin'] - e['start_bin']
    for a, b, cohort in index.get((place, e['start_bin'] // DAY_BINS), ()):
        inside = min(b, e['end_bin']) - max(a, e['start_bin'])
        if inside >= 0.5 * length and names[0] in cohort and names[1] in cohort:
            return True
    return False


def evidence(e, cohort_hit):
    return (e['weighted_minutes'] * (COHORT_DISCOUNT if cohort_hit else 1)
            + MOVE_BONUS * e['moves_together']
            + CONTEXT_BONUS * (e['came_from_same_place'] + e['left_to_same_place']))


def prune(members, links, density=DENSITY):
    """Drop members linked to fewer than density * (k - 1) others, until stable."""
    members = set(members)
    while len(members) > 2:
        need = density * (len(members) - 1)
        weak = {m for m in members if len(links[m] & members) < need}
        if not weak:
            break
        members -= weak
    return members


def assemble(companions):
    """bin -> [(frozenset members, ap)] from companion episodes."""
    active = defaultdict(list)
    for e in companions:
        changes = dict(zip(e['ap_change_bins'], e['aps'][1:]))
        skip = set(e['bridged_bins'])
        ap = e['aps'][0]
        for t in range(e['start_bin'], e['end_bin']):
            ap = changes.get(t, ap)
            if t not in skip:
                active[t].append((e['u'], e['v'], ap))
    groups = {}
    for t, edges in active.items():
        parent, links, where = {}, defaultdict(set), {}

        def root(x):
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for u, v, ap in edges:
            parent[root(u)] = root(v)
            links[u].add(v)
            links[v].add(u)
            where[u] = where[v] = ap
        comps = defaultdict(set)
        for x in list(parent):
            comps[root(x)].add(x)
        out = []
        for comp in comps.values():
            kept = prune(comp, links)
            if len(kept) >= 2:
                out.append((frozenset(kept), where[min(kept)]))
        groups[t] = sorted(out, key=lambda g: sorted(g[0]))
    return groups


def track(groups, gap_bins=GAP_BINS, jaccard=TRACK_JACCARD):
    """Follow rosters over time. Returns a list of tracks with per-bin rosters and events."""
    tracks, live = [], []   # live: indices of tracks seen within the gap
    for t in sorted(groups):
        live = [k for k in live if tracks[k]['last'] >= t - 1 - gap_bins]
        current_members = {k: tracks[k]['rosters'][-1][1] for k in live}
        used = set()
        for roster, ap in groups[t]:
            best, best_j = None, 0.0
            for k, members in current_members.items():
                if k in used:
                    continue
                j = len(roster & members) / len(roster | members)
                if j > best_j:
                    best, best_j = k, j
            if best is not None and best_j >= jaccard:
                tr = tracks[best]
                prev = tr['rosters'][-1][1]
                tr['joins'] += len(roster - prev)
                tr['leaves'] += len(prev - roster)
                if ap != tr['aps'][-1]:
                    tr['aps'].append(ap)
                tr['rosters'].append((t, roster, ap))
                tr['last'] = t
                used.add(best)
            else:
                origin = [k for k, members in current_members.items() if len(roster & members) >= 2]
                tracks.append({'first': t, 'last': t, 'rosters': [(t, roster, ap)], 'aps': [ap], 'joins': 0,
                               'leaves': 0, 'split_from': origin[0] if origin else None, 'merged_into': None})
                k = len(tracks) - 1
                live.append(k)
                used.add(k)
        # A live track that was not continued at t but whose members sit in one continued group: merge.
        for k in live:
            tr = tracks[k]
            if tr['last'] == t - 1 and k not in used and tr['merged_into'] is None:
                for other in used:
                    if other != k and len(tracks[other]['rosters'][-1][1] & tr['rosters'][-1][1]) >= 2:
                        tr['merged_into'] = other
                        break
    return tracks


def censoring(tr, reasons):
    """(formation observed, dissolution observed) from the pair episodes at the track's edges."""
    first, last = tr['rosters'][0][1], tr['rosters'][-1][1]
    starts = [r for (u, v), r in reasons['start'].get(tr['first'], {}).items() if u in first and v in first]
    ends = [r for (u, v), r in reasons['end'].get(tr['last'] + 1, {}).items() if u in last and v in last]
    return 'apart' in starts, 'apart' in ends


def kaplan_meier_median(durations):
    """durations: [(minutes, observed)]. Median survival time, or None if never reached."""
    by_time = defaultdict(lambda: [0, 0])
    for minutes, observed in durations:
        by_time[minutes][0] += bool(observed)
        by_time[minutes][1] += 1
    at_risk, survival = len(durations), 1.0
    for minutes in sorted(by_time):
        deaths, total = by_time[minutes]
        if deaths:
            survival *= 1 - deaths / at_risk
            if survival <= 0.5:
                return minutes
        at_risk -= total
    return None


def detect(by_week, start, table=None, stats=None):
    """{week_start: {device: {(a, b, ap)}}} -> dict with companions, tracks, names, ap_ids, place info."""
    stats = Counter() if stats is None else stats
    episodes, ap_ids, ranks, _ = ep.extract(by_week[start], start, stats)
    names = {r: d for d, r in ranks.items()}
    anchors, _, _, co_ranks, _, _ = co.detect(by_week, table)
    co_names = {r: d for d, r in co_ranks.items()}
    for a in anchors:
        a['cohort'] = [co_names[r] for r in a['cohort']]
    place = {code: (table.get(name) if table else None) or pm.own_place(name) for code, name in ap_ids.items()}
    index = cohort_events(anchors, start)
    companions, reasons = [], {'start': defaultdict(dict), 'end': defaultdict(dict)}
    for e in episodes:
        pair = (names[e['u']], names[e['v']])
        hit = in_cohort_event(e, pair, place[e['aps'][0]][0], index)
        e['cohort_event'] = hit
        e['evidence'] = round(evidence(e, hit), 3)
        stats['episodes_in_cohort_events'] += hit
        if e['evidence'] >= EVIDENCE_MIN:
            companions.append(e)
            reasons['start'][e['start_bin']][e['u'], e['v']] = e['start_reason']
            reasons['end'][e['end_bin']][e['u'], e['v']] = e['end_reason']
    stats['companion_episodes'] = len(companions)
    tracks = [tr for tr in track(assemble(companions)) if tr['last'] - tr['first'] + 1 >= MIN_GROUP_BINS]
    for tr in tracks:
        tr['formation_observed'], tr['dissolution_observed'] = censoring(tr, reasons)
    stats['anchors'] = len(anchors)
    return {'companions': companions, 'tracks': tracks, 'names': names, 'ap_ids': ap_ids, 'place': place,
            'anchors': anchors}


def as_found(result, ranks):
    """Benchmark view: accepted pairs and 30-minute group snapshots, in the benchmark's ranks."""
    names = result['names']
    edges = [{'source': ranks[names[e['u']]], 'target': ranks[names[e['v']]]} for e in result['companions']
             if names[e['u']] in ranks and names[e['v']] in ranks]
    nodes = []
    for tr in result['tracks']:
        by_window = defaultdict(list)
        for t, roster, _ in tr['rosters']:
            by_window[t // bg.WINDOW].append(roster)
        aps_by_window = defaultdict(set)
        for t, _, ap in tr['rosters']:
            aps_by_window[t // bg.WINDOW].add(ap)
        for w, rosters in by_window.items():
            if len(rosters) < 2:
                continue
            count = Counter(m for r in rosters for m in r)
            members = [ranks[names[m]] for m, c in count.items() if c >= len(rosters) / 2 and names[m] in ranks]
            if len(members) >= 2:
                nodes.append({'window': w, 'members': sorted(members),
                              'category': 'walking_gathering' if len(aps_by_window[w]) > 1
                              else 'standing_gathering'})
    return edges, nodes, []


def summarize(result):
    tracks, place = result['tracks'], result['place']
    lifetimes = [((tr['last'] - tr['first'] + 1) * bg.BIN, tr['dissolution_observed']) for tr in tracks]
    sizes = [max(len(r) for _, r, _ in tr['rosters']) for tr in tracks]
    moving = [len(tr['aps']) > 1 for tr in tracks]
    return {
        'companion_episodes': len(result['companions']),
        'companion_pairs': len({(e['u'], e['v']) for e in result['companions']}),
        'groups': len(tracks),
        'max_size': dict(sorted(Counter(min(s, 6) for s in sizes).items())),
        'lifetime_minutes': ep.quantiles([m for m, _ in lifetimes]),
        'lifetime_km_median_minutes': kaplan_meier_median(lifetimes),
        'formation_observed_share': ep.share(tracks, lambda tr: tr['formation_observed']),
        'dissolution_observed_share': ep.share(tracks, lambda tr: tr['dissolution_observed']),
        'co_movement_share': round(sum(moving) / max(1, len(tracks)), 3),
        'with_joins': sum(tr['joins'] > 0 for tr in tracks),
        'with_leaves': sum(tr['leaves'] > 0 for tr in tracks),
        'splits': sum(tr['split_from'] is not None for tr in tracks),
        'merges': sum(tr['merged_into'] is not None for tr in tracks),
        'start_hour': dict(sorted(Counter((tr['first'] % DAY_BINS) * bg.BIN // 60 for tr in tracks).items())),
        'by_place_type': dict(Counter(place[tr['aps'][0]][1] for tr in tracks).most_common()),
        'weekday_groups': sum(tr['first'] // DAY_BINS < 5 for tr in tracks),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--input', type=lambda p: Path(p).expanduser(), required=True)
    parser.add_argument('--week', required=True)
    parser.add_argument('--weeks', type=int, default=3, help='Target week plus earlier weeks for anchors')
    parser.add_argument('--place-map', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--max-session-hours', type=float, default=24)
    args = parser.parse_args()
    started = time.perf_counter()
    start, starts = wt.week_starts(SimpleNamespace(week=args.week, history_weeks=args.weeks))
    by_week = wt.read_weeks(args.input, starts, bg.parse_minute, args.max_session_hours, Counter())
    table = pm.read(args.place_map) if args.place_map else None
    by_week, excluded = pm.drop_excluded(by_week, table)
    stats = Counter()
    result = detect(by_week, start, table, stats)
    report = {'week': args.week, 'rules': {'evidence_min': EVIDENCE_MIN, 'cohort_discount': COHORT_DISCOUNT,
                                           'move_bonus': MOVE_BONUS, 'context_bonus': CONTEXT_BONUS,
                                           'density': DENSITY, 'track_jaccard': TRACK_JACCARD,
                                           'min_group_bins': MIN_GROUP_BINS},
              'excluded_sessions': excluded,
              'stats': {k: stats[k] for k in ('episodes', 'episodes_in_cohort_events', 'companion_episodes', 'anchors')},
              'summary': summarize(result), 'elapsed_seconds': round(time.perf_counter() - started, 1)}
    text = json.dumps(report, indent=1)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + '\n', encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
