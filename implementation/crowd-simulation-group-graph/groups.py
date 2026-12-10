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
  classes     (v4 only) every episode is labelled coordinated, scheduled or
              passive. Coordination signals (joint AP change, arriving from /
              leaving to the same place, arriving / leaving within one logging
              period) are each weighted by crowd_factor = min(1, CROWD_REF /
              (others present)), so a shared move inside a 50-device flow counts
              about a tenth of the same move by two people alone. Earlier weeks
              add RECUR_BONUS per week in which the pair met somewhere else, or
              at the same place outside the episode's time of day (+-
              RECUR_MARGIN_BINS); roommates and office mates repeating the same
              place and hours get nothing. coordination >= COORD_MIN ->
              coordinated; otherwise scheduled if inside a cohort event, else
              passive. Only coordinated episodes become companions.
              The v4 family differs only in how earlier weeks count:
                v4-direct  none (direct signals only)
                v4         weeks with >= RECUR_MIN_BINS shared bins elsewhere or
                           at another time of day
                v4.1       as v4, but a week counts only when those bins carry
                           >= RECUR_CROWD_MIN crowd-weighted minutes (1/(n-1)
                           per 5 minutes, from that week's occupancy)
                v4.2       at the episode's own place only: co-visit days
                           outside the time window x their share of the two
                           devices' visit days there (co^2 / union); a pair
                           that only ever comes together scores its co-visit
                           days, regulars who often come alone score little
  censoring   formation is observed when a founding pair episode starts with
              'apart'; dissolution is observed when a final pair episode ends
              with 'apart'. Lifetimes use Kaplan-Meier with unobserved
              dissolutions as censored.

    python3 implementation/crowd-simulation-group-graph/groups.py \
        --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --week 2016-11-07 \
        --place-map output/group-trial/place-map-sabanci.csv
"""
import argparse
import gzip
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

import build_graph as bg
import cohorts as co
import episodes as ep
import place_map as pm
import segments as sg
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
SYNC_MINUTES = 10          # one logging period: arrivals/departures this close count as together
RECUR_MIN_BINS = ep.MIN_TOGETHER_BINS
# v4 classification (hand-set, a priori)
COORD_MIN = 10.0
CROWD_REF = 5              # a signal counts in full when at most this many others could have produced it
SYNC_BONUS = 5.0
RECUR_BONUS = 5.0
RECUR_MARGIN_BINS = 12     # one hour either side of the episode's time of day
RECUR_CROWD_MIN = 5.0      # v4.1: crowd-weighted minutes an earlier week needs (90 min among ~13 devices = 7.5)
CLASSES = ('coordinated', 'scheduled', 'passive')

# Variants change only the evidence rule. v0 is the reference and must not change.
VARIANTS = {
    'v0': dict(cohort_discount=COHORT_DISCOUNT, crowd='inverse', sync_bonus=0.0, recur_bonus=0.0),
    'v0-A': dict(cohort_discount=1.0, crowd='inverse', sync_bonus=0.0, recur_bonus=0.0),     # no cohort discount
    'v1': dict(cohort_discount=COHORT_DISCOUNT, crowd='inverse', sync_bonus=5.0, recur_bonus=0.0),  # synchrony
    'v2': dict(cohort_discount=COHORT_DISCOUNT, crowd='inverse', sync_bonus=0.0, recur_bonus=5.0),  # recurrence
    'v3': dict(cohort_discount=COHORT_DISCOUNT, crowd='sqrt', sync_bonus=0.0, recur_bonus=0.0),     # softer crowd
    # v4 family: coordinated / scheduled / passive; only coordinated episodes are companions.
    'v4': dict(cohort_discount=COHORT_DISCOUNT, crowd='inverse', sync_bonus=0.0, recur_bonus=0.0,
               classify=True, recur='flexible'),
    'v4-direct': dict(cohort_discount=COHORT_DISCOUNT, crowd='inverse', sync_bonus=0.0, recur_bonus=0.0,
                      classify=True, recur=None),
    'v4.1': dict(cohort_discount=COHORT_DISCOUNT, crowd='inverse', sync_bonus=0.0, recur_bonus=0.0,
                 classify=True, recur='crowd'),
    'v4.2': dict(cohort_discount=COHORT_DISCOUNT, crowd='inverse', sync_bonus=0.0, recur_bonus=0.0,
                 classify=True, recur='local'),
}

# Descriptive names for the version ids above (the ids stay, for reproducibility). These are detector
# versions of this module; motifs.py key modes ('detailed', 'structural') are a separate choice.
DETECTOR_NAMES = {
    'v0': 'crowd_weighted_presence',
    'v0-A': 'no_cohort_discount',
    'v1': 'synchronisation_enhanced',
    'v2': 'historical_recurrence',
    'v3': 'relaxed_crowd_penalty',
    'v4': 'contextual_classification',
    'v4-direct': 'direct_coordination',
    'v4.1': 'crowd_adjusted_recurrence',
    'v4.2': 'visit_normalised_recurrence',
}


def needs(variants):
    """What prepare must compute: (pair recurrence for v2, classification inputs, earlier-week history)."""
    cfgs = [VARIANTS[v] for v in variants]
    return (any(c['recur_bonus'] > 0 for c in cfgs), any(c.get('classify') for c in cfgs),
            any(c.get('classify') and c.get('recur') for c in cfgs))


def crowd_factor(devices):
    """Weight of a coordination signal seen while `devices` (the pair included) share the AP."""
    return min(1.0, CROWD_REF / max(1, devices - 1))


def coordination(e, occupancy, flexible_weeks=0):
    """Crowd-weighted coordination evidence of one episode (v4)."""
    at = lambda ap, t: occupancy[ap].get(t, 0)
    first, last = e['aps'][0], e['aps'][-1]
    arrive, leave = crowd_factor(at(first, e['start_bin'])), crowd_factor(at(last, e['end_bin'] - 1))
    score = 0.0
    for t, origin in zip(e['ap_change_bins'], e['aps']):
        score += MOVE_BONUS * crowd_factor(at(origin, t - 1))
    score += CONTEXT_BONUS * (e['came_from_same_place'] * arrive + e['left_to_same_place'] * leave)
    sync = lambda lag: lag is not None and lag <= SYNC_MINUTES
    score += SYNC_BONUS * (sync(e['arrival_lag_minutes']) * arrive + sync(e['departure_lag_minutes']) * leave)
    return score + RECUR_BONUS * flexible_weeks


def classify(score, cohort_hit):
    if score >= COORD_MIN:
        return 'coordinated'
    return 'scheduled' if cohort_hit else 'passive'


def time_window_mask(e, margin=RECUR_MARGIN_BINS):
    """Week bit mask of the episode's time of day (+- margin) on every day of the week."""
    length = e['end_bin'] - e['start_bin'] + 2 * margin
    if length >= DAY_BINS:
        return (1 << (7 * DAY_BINS)) - 1
    first, week = (e['start_bin'] - margin) % DAY_BINS, 7 * DAY_BINS
    run, mask = (1 << length) - 1, 0
    for day in range(7):
        mask |= run << (day * DAY_BINS + first)
    return (mask & ((1 << week) - 1)) | (mask >> week)      # wrap past the end of the week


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


def evidence(e, cohort_hit, cfg=None, recurring_weeks=0):
    """Companion evidence of one episode under a variant (default v0)."""
    cfg = cfg or VARIANTS['v0']
    discount = cfg['cohort_discount'] if cohort_hit else 1.0
    crowd = e['weighted_minutes'] if cfg['crowd'] == 'inverse' else e['sqrt_weighted_minutes']
    sync = sum(lag is not None and lag <= SYNC_MINUTES
               for lag in (e['arrival_lag_minutes'], e['departure_lag_minutes']))
    return (discount * (crowd + cfg['sync_bonus'] * sync + cfg['recur_bonus'] * recurring_weeks)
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


def history_recurrence(by_week, start, pairs):
    """{(name, name): number of earlier weeks in which the pair shared >= RECUR_MIN_BINS AP-bins}."""
    counts = Counter()
    for w in sorted(by_week):
        if w == start:
            continue
        ranks = {}
        sessions, _ = wt.encode(by_week[w], ranks)
        _, masks, _ = bg.make_states(sessions, Counter())
        for a, b in pairs:
            if a not in ranks or b not in ranks or ranks[a] not in masks or ranks[b] not in masks:
                continue
            au, av = masks[ranks[a]][1], masks[ranks[b]][1]
            if len(au) > len(av):
                au, av = av, au
            shared = sum((bits & av.get(ap, 0)).bit_count() for ap, bits in au.items())
            counts[a, b] += shared >= RECUR_MIN_BINS
    return counts


DAY_MASK = (1 << DAY_BINS) - 1


def bins_of(bits):
    while bits:
        low = bits & -bits
        yield low.bit_length() - 1
        bits ^= low


def day_counts(bits):
    """{day: bins set} of a week bit mask."""
    return {d: n for d in range(7) if (n := ((bits >> (d * DAY_BINS)) & DAY_MASK).bit_count())}


def history(by_week, start, episodes, names, place_of_episode, place_of_name):
    """Per episode, e['recur'] = {'flexible': weeks (v4), 'crowd': weeks (v4.1), 'local': score (v4.2)}."""
    by_pair = defaultdict(list)
    for e in episodes:
        e['recur'], e['_local'] = {'flexible': 0, 'crowd': 0, 'local': 0.0}, [0, 0, 0]
        by_pair[names[e['u']], names[e['v']]].append(e)
    windows = {}
    for w in sorted(by_week):
        if w == start:
            continue
        ranks = {}
        sessions, routers = wt.encode(by_week[w], ranks)
        states, masks, _ = bg.make_states(sessions, Counter())
        crowd = ep.occupancy(states)
        pid = {code: place_of_name(name) for code, name in routers.items()}
        cache = {}

        def visits(rank, place):
            if (rank, place) not in cache:
                per_day = Counter()
                for ap, bits in masks[rank][1].items():
                    if pid[ap] == place:
                        per_day.update(day_counts(bits))
                cache[rank, place] = sum(n >= RECUR_MIN_BINS for n in per_day.values())
            return cache[rank, place]

        for (a, b), eps in by_pair.items():
            if a not in ranks or b not in ranks or ranks[a] not in masks or ranks[b] not in masks:
                continue
            ra, rb = ranks[a], ranks[b]
            au, av = masks[ra][1], masks[rb][1]
            small, large = (au, av) if len(au) <= len(av) else (av, au)
            shared = {ap: bits & large.get(ap, 0) for ap, bits in small.items()}
            shared = {ap: bits for ap, bits in shared.items() if bits}
            for e in eps:
                here = place_of_episode(e)
                for p in here:
                    e['_local'][1] += visits(ra, p)
                    e['_local'][2] += visits(rb, p)
                if not shared:
                    continue
                if id(e) not in windows:
                    windows[id(e)] = time_window_mask(e)
                outside = ~windows[id(e)]
                qual = {ap: bits if pid[ap] not in here else bits & outside for ap, bits in shared.items()}
                qual = {ap: bits for ap, bits in qual.items() if bits}
                if sum(bits.bit_count() for bits in qual.values()) >= RECUR_MIN_BINS:
                    e['recur']['flexible'] += 1
                    weighted = sum(bg.BIN / max(1, crowd[ap].get(t, 0) - 1)
                                   for ap, bits in qual.items() for t in bins_of(bits))
                    e['recur']['crowd'] += weighted >= RECUR_CROWD_MIN
                co = Counter()
                for ap, bits in qual.items():
                    if pid[ap] in here:
                        co.update(day_counts(bits))
                e['_local'][0] += sum(n >= RECUR_MIN_BINS for n in co.values())
    for e in episodes:
        co, vu, vv = e.pop('_local')
        union = vu + vv - co
        e['recur']['local'] = round(co * co / union, 3) if union > 0 else 0.0
        e['flexible_weeks'] = e['recur']['flexible']


def recurrence_of(e, cfg):
    return e['recur'][cfg['recur']] if cfg.get('recur') else 0


def prepare(by_week, start, table=None, stats=None, recurrence=False, classify_inputs=False, flexible=False):
    """Everything the variants share: episodes, cohorts, cohort flags, crowd profiles, recurrence."""
    stats = Counter() if stats is None else stats
    episodes, ap_ids, ranks, _ = ep.extract(by_week[start], start, stats)
    names = {r: d for d, r in ranks.items()}
    anchors, _, _, co_ranks, _, _ = co.detect(by_week, table)
    co_names = {r: d for d, r in co_ranks.items()}
    for a in anchors:
        a['cohort'] = [co_names[r] for r in a['cohort']]
    place = {code: (table.get(name) if table else None) or pm.own_place(name) for code, name in ap_ids.items()}
    index = cohort_events(anchors, start)
    occupancy = stats['occupancy']
    for e in episodes:
        pair = (names[e['u']], names[e['v']])
        e['cohort_event'] = in_cohort_event(e, pair, place[e['aps'][0]][0], index)
        e['sqrt_weighted_minutes'] = sum(bg.BIN / max(1, n - 1) ** 0.5 for n in ep.crowd_profile(e, occupancy))
        stats['episodes_in_cohort_events'] += e['cohort_event']
    recur = history_recurrence(by_week, start, {(names[e['u']], names[e['v']]) for e in episodes}) \
        if recurrence else Counter()
    if flexible:
        place_of_name = lambda name: ((table.get(name) if table else None) or pm.own_place(name))[0]
        history(by_week, start, episodes, names, lambda e: {place[ap][0] for ap in e['aps']}, place_of_name)
    if classify_inputs or flexible:
        for e in episodes:
            e.setdefault('recur', {'flexible': 0, 'crowd': 0, 'local': 0.0})
            e.setdefault('flexible_weeks', 0)
            e['direct'] = coordination(e, occupancy)
            e['coordination'] = e['direct'] + RECUR_BONUS * e['flexible_weeks']
            e['label'] = classify(e['coordination'], e['cohort_event'])      # the v4 reading
    stats['anchors'] = len(anchors)
    return {'episodes': episodes, 'names': names, 'ap_ids': ap_ids, 'place': place, 'anchors': anchors,
            'recurrence': recur, 'start': start, 'occupancy': occupancy}


def exposure(occupancy, place):
    """Device-hours present by place type, day type and hour of day (stage F denominator).

    Occupancy holds only observed devices, so unobserved time is already excluded. The first
    GAP_BINS + 1 bins of the week are dropped: a formation there cannot be observed."""
    out = defaultdict(lambda: defaultdict(lambda: [0.0] * 24))
    for ap, bins in occupancy.items():
        ptype = place[ap][1]
        for t, n in bins.items():
            if t <= GAP_BINS:
                continue
            day_type = 'weekday' if t // DAY_BINS < 5 else 'weekend'
            out[ptype][day_type][(t % DAY_BINS) * bg.BIN // 60] += n * bg.BIN / 60
    return {p: {d: [round(h, 2) for h in hours] for d, hours in days.items()} for p, days in out.items()}


def evaluate(base, variant='v0', stats=None):
    """Companions, assembly and tracking under one variant of the evidence rule."""
    cfg = VARIANTS[variant]
    names = base['names']
    companions, reasons = [], {'start': defaultdict(dict), 'end': defaultdict(dict)}
    labels, diag = [], Counter()
    for e in base['episodes']:
        if cfg.get('classify'):
            label = classify(e['direct'] + RECUR_BONUS * recurrence_of(e, cfg), e['cohort_event'])
            labels.append(label)
            accepted = label == 'coordinated'
            if accepted and e['direct'] < COORD_MIN:
                diag['recurrence_only'] += 1
                diag['recurrence_only_in_cohort_event'] += e['cohort_event']
                diag['recurrence_only_at_' + base['place'][e['aps'][0]][1]] += 1
        else:
            weeks = base['recurrence'].get((names[e['u']], names[e['v']]), 0)
            accepted = evidence(e, e['cohort_event'], cfg, weeks) >= EVIDENCE_MIN
        if accepted:
            companions.append(e)
            reasons['start'][e['start_bin']][e['u'], e['v']] = e['start_reason']
            reasons['end'][e['end_bin']][e['u'], e['v']] = e['end_reason']
    tracks = [tr for tr in track(assemble(companions)) if tr['last'] - tr['first'] + 1 >= MIN_GROUP_BINS]
    for tr in tracks:
        tr['formation_observed'], tr['dissolution_observed'] = censoring(tr, reasons)
    if stats is not None:
        stats['companion_episodes'] = len(companions)
    return {**base, 'variant': variant, 'companions': companions, 'tracks': tracks,
            'labels': labels or None, 'diagnostics': dict(diag) if cfg.get('classify') else None}


def detect(by_week, start, table=None, stats=None, variant='v0'):
    """{week_start: {device: {(a, b, ap)}}} -> companions, tracks, names, ap_ids, place info."""
    stats = Counter() if stats is None else stats
    recurrence, classify_inputs, flexible = needs([variant])
    return evaluate(prepare(by_week, start, table, stats, recurrence, classify_inputs, flexible), variant, stats)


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
    labels = Counter(result['labels']) if result.get('labels') else None
    return {
        'variant': result.get('variant', 'v0'),
        'episode_classes': {c: labels[c] for c in CLASSES} if labels else None,
        'classification_diagnostics': result.get('diagnostics'),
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
    parser.add_argument('--variant', choices=list(VARIANTS), default='v0')
    parser.add_argument('--max-session-hours', type=float, default=24)
    parser.add_argument('--instances', type=Path,
                        help='Write segmented group instances (.jsonl.gz). Local only: holds place ids, never commit')
    parser.add_argument('--segment-level', choices=pm.LEVELS, default='place',
                        help='Segment groups by place, zone or building (zone/building need a table with levels)')
    parser.add_argument('--exposure', type=Path,
                        help='Write device-hours by place type, day type and hour (stage F denominator; no ids)')
    parser.add_argument('--salt', type=Path, default=Path('output/group-trial/.member-salt'),
                        help='Local key for member pseudonyms in --instances (created if missing; never commit)')
    args = parser.parse_args()
    started = time.perf_counter()
    start, starts = wt.week_starts(SimpleNamespace(week=args.week, history_weeks=args.weeks))
    by_week = wt.read_weeks(args.input, starts, bg.parse_minute, args.max_session_hours, Counter())
    table = pm.read(args.place_map) if args.place_map else None
    by_week, excluded = pm.drop_excluded(by_week, table)
    stats = Counter()
    result = detect(by_week, start, table, stats, args.variant)
    report = {'week': args.week, 'variant': args.variant, 'detector_name': DETECTOR_NAMES[args.variant], 'rules': {'evidence_min': EVIDENCE_MIN, 'cohort_discount': COHORT_DISCOUNT,
                                           'move_bonus': MOVE_BONUS, 'context_bonus': CONTEXT_BONUS,
                                           'density': DENSITY, 'track_jaccard': TRACK_JACCARD,
                                           'min_group_bins': MIN_GROUP_BINS},
              'excluded_sessions': excluded,
              'stats': {k: stats[k] for k in ('episodes', 'episodes_in_cohort_events', 'companion_episodes', 'anchors')},
              'v4_rules': {'coord_min': COORD_MIN, 'crowd_ref': CROWD_REF, 'sync_bonus': SYNC_BONUS,
                           'recur_bonus': RECUR_BONUS, 'recur_margin_bins': RECUR_MARGIN_BINS,
                           'recur_crowd_min': RECUR_CROWD_MIN},
              'summary': summarize(result), 'elapsed_seconds': round(time.perf_counter() - started, 1)}
    if args.instances:
        levels = pm.read_levels(args.place_map) if args.place_map else None
        instances = sg.segment_tracks(result, cohort_events(result['anchors'], start), levels, args.segment_level)
        instances = sg.pseudonymize(instances, sg.load_salt(args.salt), args.week)
        args.instances.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(args.instances, 'wt', encoding='utf-8') as f:
            for record in instances:
                f.write(json.dumps(record, separators=(',', ':')) + '\n')
        report['instances'] = sg.summarize(instances)
    if args.exposure:
        args.exposure.parent.mkdir(parents=True, exist_ok=True)
        args.exposure.write_text(json.dumps({'week': args.week, 'units': 'device-hours present',
                                             'exposure': exposure(result['occupancy'], result['place'])}) + '\n')
    text = json.dumps(report, indent=1)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + '\n', encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
