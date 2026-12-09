"""Stage 1 of the local group-behaviour pipeline: pair co-presence episodes.

An episode is a time-bounded stretch in which two devices are observed at the
same AP. It is the evidence unit for later stages (group assembly, lifecycle,
pattern estimation); nothing here decides whether a pair is a group.

Per 5-minute bin, a pair is
  together   both known, same AP
  apart      both known, different APs
  unknown    at least one device unobserved (bin is unknown in the state history)

An episode starts on a `together` bin and continues through `together` bins,
including bins where both devices moved to another AP together, and across
runs of at most GAP_BINS `unknown` bins. Any `apart` bin, or a longer unknown
run, ends it. Episodes need at least MIN_TOGETHER_BINS together bins.

Each together bin carries a crowd weight 1 / (n - 1), where n is the number of
devices at that AP in that bin: five minutes shared by two people count fully,
five minutes inside a 41-device lecture count 1/40.

Censoring and context (stages 1.3 and 1.4). For each episode:
  start_reason / end_reason   'apart'      both devices seen at different APs within
                                           GAP_BINS + 1 bins of the edge: observed
                                           formation / dissolution
                              'unobserved' signal lost first: censored
                              'week_edge'  the episode touches the week boundary
  per device (u_*, v_*)       arrival and leaving bin at the first / last AP,
                              whether that edge was observed, and the AP seen just
                              before arrival / after leaving (within LOOK_BINS)
  arrival_lag_minutes,        |difference| of the two devices' arrivals / departures,
  departure_lag_minutes       only when both edges were observed (else None)
  came_from_same_place,       previous / next APs known and equal
  left_to_same_place
  gap_to_next_minutes         minutes until the same pair's next episode (None if
                              none this week). A joint AP change whose hand-offs
                              land in different bins shows up as an 'apart' end,
                              left_to_same_place, and a short gap to the next one.
  kind                        'co_movement' if the pair changed AP together inside
                              the episode, else 'co_dwelling'

Candidates (--candidates). 'exact' (default) takes every pair seen at the same
AP in the same bin at least MIN_TOGETHER_BINS times in the week, so no episode
can be missed. 'prefilter' reuses the recurring co-presence detector's filter
(>= 3 shared bins at one AP inside one 30-minute window), which misses episodes
that straddle a window boundary or change AP; --audit-candidates N measures the
gap for N sampled devices.

Crowd profiles are not stored per episode. The week's occupancy table (devices
per AP and bin, no device ids) is written once with --occupancy-out, and each
episode carries ap_change_bins and bridged_bins, so crowd_profile() can rebuild
the per-bin crowd of any episode and later stages can choose their own penalty.

    python3 implementation/crowd-simulation-group-graph/episodes.py \
        --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --week 2016-11-07
"""
import argparse
import gzip
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import build_graph as bg
import recurrence_graph as rg
import week_trial as wt

GAP_BINS = 2
MIN_TOGETHER_BINS = 3
LOOK_BINS = 6
DAY_BINS = 24 * 60 // bg.BIN


def bits(value):
    """Indices of set bits, ascending."""
    while value:
        low = value & -value
        yield low.bit_length() - 1
        value ^= low


def occupancy(states):
    """Devices per (AP, bin)."""
    counts = defaultdict(Counter)
    for state in states.values():
        for t, ap in enumerate(state):
            if ap >= 0:
                counts[ap][t] += 1
    return counts


def presence_edge(state, t, ap, step, gap_bins=GAP_BINS, look=LOOK_BINS):
    """Walk from bin t in direction step while the device stays at ap.

    Unknown runs of at most gap_bins are bridged, like inside an episode.
    Returns (edge bin at ap, how the stay ended, the AP seen beyond the edge or None):
    'observed' (seen at another AP after at most gap_bins silent bins),
    'unobserved' (longer silence; the AP is the first one seen within look bins),
    'week_edge'.
    """
    n = len(state)
    edge, i, silent = t, t + step, 0
    while 0 <= i < n:
        here = state[i]
        if here == ap:
            edge, silent = i, 0
        elif here >= 0:
            return edge, 'observed', here
        else:
            silent += 1
            if silent > gap_bins:
                break
        i += step
    else:
        return edge, 'week_edge', None      # still there (or briefly silent) when the week ends
    for k in range(1, look + 1):
        j = edge + step * k
        if not 0 <= j < n:
            break
        if state[j] >= 0:
            return edge, 'unobserved', state[j]
    return edge, 'unobserved', None


def pair_edge(su, sv, t, step, gap_bins=GAP_BINS):
    """Why a pair episode starts (step -1 from its first bin) or ends (step +1 from its last)."""
    n = len(su)
    for k in range(1, gap_bins + 2):
        i = t + step * k
        if not 0 <= i < n:
            return 'week_edge'
        if su[i] >= 0 and sv[i] >= 0:
            return 'apart'
    return 'unobserved'


def context(e, su, sv):
    """Censoring, arrival/departure and before/after evidence for one episode."""
    first, last = e['start_bin'], e['end_bin'] - 1
    ap_in, ap_out = e['aps'][0], e['aps'][-1]
    out = {'start_reason': pair_edge(su, sv, first, -1), 'end_reason': pair_edge(su, sv, last, 1)}
    sides = {}
    for name, state in (('u', su), ('v', sv)):
        arrive, arrived, before = presence_edge(state, first, ap_in, -1)
        leave, left, after = presence_edge(state, last, ap_out, 1)
        sides[name] = (arrive, arrived, before, leave, left, after)
        out.update({f'{name}_arrive_bin': arrive, f'{name}_arrival': arrived, f'{name}_before_ap': before,
                    f'{name}_leave_bin': leave, f'{name}_departure': left, f'{name}_after_ap': after})
    (au, wu, bu, lu, xu, fu), (av, wv, bv, lv, xv, fv) = sides['u'], sides['v']
    out['arrival_lag_minutes'] = abs(au - av) * bg.BIN if wu == wv == 'observed' else None
    out['departure_lag_minutes'] = abs(lu - lv) * bg.BIN if xu == xv == 'observed' else None
    out['came_from_same_place'] = bu is not None and bu == bv
    out['left_to_same_place'] = fu is not None and fu == fv
    out['kind'] = 'co_movement' if e['moves_together'] else 'co_dwelling'
    return out


def cell_index(states):
    """Devices per (AP, bin), in device order."""
    at = defaultdict(list)
    for dev in sorted(states):
        for t, ap in enumerate(states[dev]):
            if ap >= 0:
                at[ap, t].append(dev)
    return at


def partners(u, states, at, min_bins=MIN_TOGETHER_BINS):
    """Devices v > u sharing at least min_bins (AP, bin) cells with u, ascending."""
    shared = Counter()
    for t, ap in enumerate(states[u]):
        if ap >= 0:
            shared.update(v for v in at[ap, t] if v > u)
    return sorted(v for v, n in shared.items() if n >= min_bins)


def exact_pairs(states, at, min_bins=MIN_TOGETHER_BINS):
    for u in sorted(states):
        for v in partners(u, states, at, min_bins):
            yield u, v


def crowd_profile(e, occupancy):
    """Devices at the pair's AP in each together bin of an episode.

    occupancy maps AP -> {bin: devices}; AP keys must match e['aps'] (codes in
    memory, names when read back from the files)."""
    changes = dict(zip(e['ap_change_bins'], e['aps'][1:]))
    skip = set(e['bridged_bins'])
    ap, out = e['aps'][0], []
    for t in range(e['start_bin'], e['end_bin']):
        ap = changes.get(t, ap)
        if t not in skip:
            out.append(occupancy[ap].get(t, 0))
    return out


def pair_episodes(u, v, states, masks, crowd, gap_bins=GAP_BINS, min_bins=MIN_TOGETHER_BINS):
    """Episodes of one pair, from their bitmasks and state arrays."""
    ku, au = masks[u]
    kv, av = masks[v]
    together = 0
    for ap in au.keys() & av.keys():
        together |= au[ap] & av[ap]
    if not together:
        return []
    apart = ku & kv & ~together
    su, sv = states[u], states[v]

    episodes, current = [], None
    for t in bits(together):
        if current is not None:
            gap = t - current['last'] - 1
            gap_mask = ((1 << gap) - 1) << (current['last'] + 1) if gap else 0
            if gap <= gap_bins and not (apart & gap_mask):
                current['unknown_bins'] += gap
                current['bridged'].extend(range(current['last'] + 1, t))
            else:
                episodes.append(current)
                current = None
        ap = su[t]
        n = crowd[ap][t]
        if current is None:
            current = {'start': t, 'last': t, 'together_bins': 0, 'unknown_bins': 0, 'aps': [],
                       'weighted_minutes': 0.0, 'crowd': [], 'changes': [], 'bridged': []}
        if not current['aps'] or current['aps'][-1] != ap:
            if current['aps']:
                current['changes'].append(t)
            current['aps'].append(ap)
        current['last'] = t
        current['together_bins'] += 1
        current['weighted_minutes'] += bg.BIN / max(1, n - 1)
        current['crowd'].append(n)
    if current is not None:
        episodes.append(current)

    out = []
    for e in episodes:
        if e['together_bins'] < min_bins:
            continue
        crowd_values = sorted(e['crowd'])
        out.append({
            'u': u, 'v': v, 'day': e['start'] // DAY_BINS,
            'start_bin': e['start'], 'end_bin': e['last'] + 1,
            'together_minutes': e['together_bins'] * bg.BIN,
            'unknown_minutes': e['unknown_bins'] * bg.BIN,
            'weighted_minutes': round(e['weighted_minutes'], 3),
            'median_crowd': crowd_values[len(crowd_values) // 2],
            'max_crowd': crowd_values[-1],
            'aps': e['aps'], 'moves_together': len(e['aps']) - 1,
            'ap_change_bins': e['changes'], 'bridged_bins': e['bridged'],
            'starts_at_week_edge': e['start'] == 0, 'ends_at_week_edge': e['last'] == bg.WEEK_BINS - 1,
        })
    for i, e in enumerate(out):
        e.update(context(e, su, sv))
        e['gap_to_next_minutes'] = (out[i + 1]['start_bin'] - e['end_bin']) * bg.BIN if i + 1 < len(out) else None
    return out


def audit_candidates(states, masks, ap_ids, at, crowd, sample=500, seed=7):
    """How many episodes the prefilter misses, measured exactly for a device sample.

    For each sampled device, every partner seen at the same AP in the same bin at
    least MIN_TOGETHER_BINS times in the week is enumerated directly (no window
    rule), its episodes are extracted, and those of pairs outside the prefilter
    count as missed.
    """
    import random
    pairs = rg.co_presence(masks, ap_ids, Counter())
    chosen = random.Random(seed).sample(sorted(states), min(sample, len(states)))
    exact = set()
    for u in chosen:
        partners = Counter(v for t, ap in enumerate(states[u]) if ap >= 0 for v in at[ap, t] if v != u)
        exact.update((min(u, v), max(u, v)) for v, n in partners.items() if n >= MIN_TOGETHER_BINS)
    kept, missed = [], []
    for pair in sorted(exact):
        found = pair_episodes(*pair, states, masks, crowd)
        (kept if pair in pairs else missed).extend(found)
    total = len(kept) + len(missed)
    return {
        'sampled_devices': len(chosen),
        'pairs_with_3plus_shared_bins': len(exact),
        'pairs_with_episodes_outside_prefilter': len({(e['u'], e['v']) for e in missed}),
        'episodes_exact': total,
        'episodes_missed': len(missed),
        'missed_share': round(len(missed) / max(1, total), 4),
        'missed_together_minutes': quantiles([e['together_minutes'] for e in missed]),
        'missed_kind': dict(Counter(e['kind'] for e in missed)),
        'missed_crowd_le_5': sum(e['median_crowd'] <= 5 for e in missed),
        'kept_crowd_le_5': sum(e['median_crowd'] <= 5 for e in kept),
        'missed_co_movement_crowd_le_20': sum(e['kind'] == 'co_movement' and e['median_crowd'] <= 20 for e in missed),
        'kept_co_movement_crowd_le_20': sum(e['kind'] == 'co_movement' and e['median_crowd'] <= 20 for e in kept),
    }


def extract(by_device, start, stats=None, audit=0, candidates='exact'):
    """All episodes of one week of {device: {(a, b, ap_name)}}.

    Returns (episodes, ap_ids, ranks, stats); stats['occupancy'] holds the
    AP -> {bin: devices} table."""
    stats = Counter() if stats is None else stats
    ranks = {}
    sessions, ap_ids = wt.encode(by_device, ranks)
    states, masks, _ = bg.make_states(sessions, stats)
    crowd = occupancy(states)
    at = cell_index(states)
    pairs = exact_pairs(states, at) if candidates == 'exact' else sorted(rg.co_presence(masks, ap_ids, stats))
    episodes, n_pairs = [], 0
    for u, v in pairs:
        n_pairs += 1
        episodes.extend(pair_episodes(u, v, states, masks, crowd))
    stats['candidates'] = candidates
    stats['candidate_pairs'] = n_pairs
    stats['episodes'] = len(episodes)
    stats['occupancy'] = crowd
    if audit:
        stats['candidate_audit'] = audit_candidates(states, masks, ap_ids, at, crowd, audit)
    return episodes, ap_ids, ranks, stats


def quantiles(values, qs=(0.1, 0.25, 0.5, 0.75, 0.9, 0.99)):
    values = sorted(values)
    if not values:
        return {}
    return {f'p{int(q * 100)}': values[min(len(values) - 1, int(q * len(values)))] for q in qs}


def share(episodes, test):
    return round(sum(1 for e in episodes if test(e)) / max(1, len(episodes)), 3)


def evidence(episodes):
    """Censoring and context statistics for one set of episodes."""
    arrival = [e['arrival_lag_minutes'] for e in episodes if e['arrival_lag_minutes'] is not None]
    departure = [e['departure_lag_minutes'] for e in episodes if e['departure_lag_minutes'] is not None]
    regap = [e['gap_to_next_minutes'] for e in episodes if e['gap_to_next_minutes'] is not None]
    return {
        'episodes': len(episodes),
        'kind': dict(Counter(e['kind'] for e in episodes)),
        'start_reason': dict(Counter(e['start_reason'] for e in episodes)),
        'end_reason': dict(Counter(e['end_reason'] for e in episodes)),
        'both_edges_observed': share(episodes, lambda e: e['start_reason'] == e['end_reason'] == 'apart'),
        'arrival_lag_observed': len(arrival),
        'arrival_lag_minutes': quantiles(arrival),
        'arrived_within_5_min': share(arrival, lambda x: x <= 5) if arrival else None,
        'departure_lag_observed': len(departure),
        'departure_lag_minutes': quantiles(departure),
        'left_within_5_min': share(departure, lambda x: x <= 5) if departure else None,
        'came_from_same_place': share(episodes, lambda e: e['came_from_same_place']),
        'left_to_same_place': share(episodes, lambda e: e['left_to_same_place']),
        'same_pair_again_within_15_min': share(regap, lambda x: x <= 15) if regap else None,
        'left_together_and_met_again_within_15_min': share(
            episodes, lambda e: e['left_to_same_place'] and (e['gap_to_next_minutes'] or 99) <= 15),
    }


def summarize(episodes, ap_ids, table=None):
    """table: {ap_name: (place_id, place_type, label)} from place_map.read; types default to 'unknown'."""
    table = table or {}
    place_type = {code: table[name][1] if name in table else 'unknown' for code, name in ap_ids.items()}
    pairs = Counter((e['u'], e['v']) for e in episodes)
    by_type = defaultdict(list)
    for e in episodes:
        by_type[place_type[e['aps'][0]]].append(e)
    crowd_bands = Counter('2' if e['median_crowd'] <= 2 else '3-5' if e['median_crowd'] <= 5 else
                          '6-20' if e['median_crowd'] <= 20 else '21+' for e in episodes)
    return {
        'episodes': len(episodes),
        'pairs_with_episodes': len(pairs),
        'episodes_per_pair': quantiles(list(pairs.values())),
        'together_minutes': quantiles([e['together_minutes'] for e in episodes]),
        'weighted_minutes': quantiles([e['weighted_minutes'] for e in episodes]),
        'median_crowd': quantiles([e['median_crowd'] for e in episodes]),
        'crowd_bands': dict(crowd_bands),
        'with_joint_moves': sum(e['moves_together'] > 0 for e in episodes),
        'joint_moves': dict(Counter(min(e['moves_together'], 3) for e in episodes)),
        'weekday_share': round(sum(e['day'] < 5 for e in episodes) / max(1, len(episodes)), 3),
        'start_hour': dict(sorted(Counter((e['start_bin'] % DAY_BINS) * bg.BIN // 60 for e in episodes).items())),
        'evidence_all': evidence(episodes),
        'evidence_crowd_le_5': evidence([e for e in episodes if e['median_crowd'] <= 5]),
        'evidence_crowd_6_20': evidence([e for e in episodes if 5 < e['median_crowd'] <= 20]),
        'evidence_co_movement_crowd_le_20': evidence(
            [e for e in episodes if e['kind'] == 'co_movement' and e['median_crowd'] <= 20]),
        'by_start_place_type': {t: {'episodes': len(es),
                                    'median_together_minutes': quantiles([e['together_minutes'] for e in es])['p50'],
                                    'median_crowd': quantiles([e['median_crowd'] for e in es])['p50']}
                                for t, es in sorted(by_type.items(), key=lambda x: -len(x[1]))},
    }


def write_occupancy(path, week, crowd, ap_ids):
    path.parent.mkdir(parents=True, exist_ok=True)
    table = {ap_ids[ap]: sorted(counts.items()) for ap, counts in sorted(crowd.items(), key=lambda x: ap_ids[x[0]])}
    with gzip.open(path, 'wt', encoding='utf-8') as handle:
        json.dump({'week': week, 'bin_minutes': bg.BIN, 'occupancy': table}, handle)


def read_occupancy(path):
    """AP name -> {bin: devices}, for crowd_profile() on episodes read back from file."""
    with gzip.open(path, 'rt', encoding='utf-8') as handle:
        return {ap: dict(map(tuple, rows)) for ap, rows in json.load(handle)['occupancy'].items()}


def read_place_map(path):
    if path is None:
        return None
    import place_map
    return place_map.read(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--input', type=lambda p: Path(p).expanduser(), required=True)
    parser.add_argument('--week', required=True, help='Monday of the target week, YYYY-MM-DD')
    parser.add_argument('--output', type=Path, help='Summary JSON')
    parser.add_argument('--episodes-out', type=Path, help='All episodes as gzipped JSON lines (local, git-ignored)')
    parser.add_argument('--max-session-hours', type=float, default=24)
    parser.add_argument('--candidates', choices=('exact', 'prefilter'), default='exact')
    parser.add_argument('--place-map', type=Path, help='AP -> place CSV (place_map.py), for place-type summaries')
    parser.add_argument('--occupancy-out', type=Path,
                        help='Devices per AP and bin as gzipped JSON (counts only, no device ids)')
    parser.add_argument('--audit-candidates', type=int, default=0, metavar='N',
                        help='Measure prefilter misses exactly for N sampled devices')
    args = parser.parse_args()
    started = time.perf_counter()
    args.history_weeks = 1
    start, starts = wt.week_starts(args)
    by_week = wt.read_weeks(args.input, starts, bg.parse_minute, args.max_session_hours, Counter())
    table = read_place_map(args.place_map)
    if table:
        import place_map
        by_week, excluded_sessions = place_map.drop_excluded(by_week, table)
    else:
        excluded_sessions = 0
    episodes, ap_ids, _, stats = extract(by_week[start], start, audit=args.audit_candidates,
                                         candidates=args.candidates)
    report = {'week': args.week, 'candidates': args.candidates, 'gap_bins': GAP_BINS, 'min_together_bins': MIN_TOGETHER_BINS,
              'look_bins': LOOK_BINS,
              'stats': {k: stats[k] for k in ('devices_with_known_bins', 'candidate_pairs', 'episodes',
                                               'largest_candidate_ap_window', 'candidate_pair_window_checks')},
              'candidate_audit': stats.get('candidate_audit'),
              'excluded_sessions': excluded_sessions,
              'summary': summarize(episodes, ap_ids, table),
              'elapsed_seconds': round(time.perf_counter() - started, 1)}
    text = json.dumps(report, indent=1)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + '\n', encoding='utf-8')
    if args.occupancy_out:
        write_occupancy(args.occupancy_out, args.week, stats['occupancy'], ap_ids)
    if args.episodes_out:
        args.episodes_out.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(args.episodes_out, 'wt', encoding='utf-8') as handle:
            for e in episodes:
                named = {k: ap_ids[x] if k.endswith('_ap') and x is not None else x for k, x in e.items()}
                handle.write(json.dumps({**named, 'aps': [ap_ids[a] for a in e['aps']]}) + '\n')
    print(text)


if __name__ == '__main__':
    main()
