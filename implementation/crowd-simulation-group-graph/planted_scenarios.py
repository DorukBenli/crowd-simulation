"""Harder planted scenarios for the group benchmark: cohorts, friends inside cohorts,
flexible meetings and independent cafe regulars.

Every scenario reduces to a schedule: for each member and each week of the
recurrence horizon, a list of (start, end, AP) intervals in week-relative
minutes. Injection cuts the member's own sessions in those intervals and
inserts the planted presence, chunked and noised like the other plants.

Scenarios and what a group detector should report:

  lecture_cohort     NEGATIVE  ~40 devices attend the same classroom slot every
                               week (85% attendance), arriving and leaving
                               independently around the slot start/end.
  friends_in_cohort  POSITIVE  3 members of each cohort arrive and leave
                               together, meet at a cafe before and go to the
                               library together after.
  flexible_friends   POSITIVE  2-3 devices meet at the same cafe once a week, on
                               a different weekday and time each week.
  cafe_regulars      NEGATIVE  ~10 devices visit the same cafe 3-5 times over the
                               horizon, independently, mostly around lunch.
                               Pairs are split by whether their planted visits
                               overlap >= 15 min in the target week (chance
                               co-presence) or not.

Cohort membership is also recorded as truth for a future cohort detector.
"""
import random
import sys
from collections import defaultdict
from itertools import combinations

import build_graph as bg

sys.path.insert(0, str(bg.ROOT / 'implementation' / 'social-behavior-library'))
try:
    from social_behaviors.campus_places import parse_ap_name
finally:
    sys.path.pop(0)

DAY = 1440
SPAN = bg.WINDOW * bg.BIN
SLOT_STARTS = (8 * 60 + 40, 10 * 60 + 40, 12 * 60 + 40, 14 * 60 + 40, 16 * 60 + 40)
CHUNK = 15
ATTENDANCE = 0.85


def ap_catalog(week):
    """Planting places from the target week's AP inventory, most used first."""
    usage = defaultdict(int)
    for intervals in week.values():
        for a, b, ap in intervals:
            usage[ap] += b - a
    by_type = defaultdict(list)
    for ap in sorted(usage, key=usage.get, reverse=True):
        by_type[parse_ap_name(ap)['place_type']].append(ap)
    building = defaultdict(list)
    for ap in usage:
        building[ap.rsplit('@', 1)[-1]].append(ap)
    teaching = by_type['classroom'] + by_type['lecture_theatre']
    return {'teaching': teaching[:20], 'cafe': by_type['cafe'][:5], 'library': by_type['library'][:5],
            'building': building}


def neighbours(catalog, ap):
    """Same-building APs, used as the nearby-AP proxy for association noise."""
    return sorted(catalog['building'][ap.rsplit('@', 1)[-1]])


def arrival_offset(rng):
    return rng.randint(5, 20) if rng.random() < 0.1 else max(-15, min(10, round(rng.gauss(-3, 4))))


def departure_offset(rng):
    return rng.randint(-30, -5) if rng.random() < 0.1 else max(-10, min(10, round(rng.gauss(0, 3))))


def lecture_cohort(rng, members, catalog, weeks):
    ap = rng.choice(catalog['teaching'])
    cafe, library = rng.choice(catalog['cafe']), rng.choice(catalog['library'])
    day, start = rng.randrange(5), rng.choice(SLOT_STARTS)
    length = rng.choice((50, 110, 110))
    lo, hi = day * DAY + start, day * DAY + start + length
    friends = members[:3]
    schedule = {m: defaultdict(list) for m in members}
    for w in weeks:
        friends_attend = rng.random() < ATTENDANCE
        leader_a, leader_d = arrival_offset(rng), departure_offset(rng)
        for m in members:
            if m in friends:
                if not friends_attend:
                    continue
                a = lo + leader_a + rng.randint(-1, 1)
                d = hi + leader_d + rng.randint(-1, 1)
                schedule[m][w] += [(a - 45, a - 5, cafe), (a, d, ap), (d + 5, d + 35, library)]
            elif rng.random() < ATTENDANCE:
                schedule[m][w].append((lo + arrival_offset(rng), hi + departure_offset(rng), ap))
    return {'scenario': 'lecture_cohort', 'members': members, 'schedule': schedule,
            'cohort': {'ap': ap, 'weekday': day, 'start_minute': start, 'length_min': length},
            'positive_groups': [friends], 'positive_scenario': 'friends_in_cohort',
            'negative_pairs': [p for p in combinations(members, 2) if not set(p) <= set(friends)]}


def flexible_friends(rng, members, catalog, weeks):
    cafe = rng.choice(catalog['cafe'])
    schedule = {m: defaultdict(list) for m in members}
    for w in weeks:
        lo = rng.randrange(5) * DAY + rng.randrange(10 * 60, 19 * 60, 5)
        hi = lo + rng.randrange(60, 121, 15)
        for m in members:
            schedule[m][w].append((lo, hi, cafe))
    return {'scenario': 'flexible_friends', 'members': members, 'schedule': schedule,
            'positive_groups': [members], 'positive_scenario': 'flexible_friends', 'negative_pairs': []}


def cafe_regulars(rng, members, catalog, weeks):
    cafe = rng.choice(catalog['cafe'])
    schedule = {m: defaultdict(list) for m in members}
    slots = [(w, day) for w in weeks for day in range(5)]
    for m in members:
        for w, day in rng.sample(slots, rng.randint(3, 5)):
            lo = day * DAY + rng.randrange(11 * 60 + 30, 14 * 60, 5)
            schedule[m][w].append((lo, lo + rng.randrange(30, 91, 15), cafe))
    return {'scenario': 'cafe_regulars', 'members': members, 'schedule': schedule,
            'positive_groups': [], 'negative_pairs': list(combinations(members, 2))}


def plan_scenarios(by_week, target_start, weeks, exclude, args, seed):
    """Choose devices not used by the other plants and build every scenario schedule."""
    rng = random.Random(seed + 1000)
    catalog = ap_catalog(by_week[target_start])
    if not catalog['teaching'] or not catalog['cafe'] or not catalog['library']:
        raise SystemExit('Classroom, cafe and library APs are needed for the scenarios')
    pool = sorted(d for d, iv in by_week[target_start].items() if d not in exclude and iv)
    rng.shuffle(pool)
    pool = iter(pool)

    def take(n):
        try:
            return [next(pool) for _ in range(n)]
        except StopIteration:
            raise SystemExit('Not enough unused devices for the requested scenarios')
    plants = []
    for _ in range(args.cohorts):
        plants.append(lecture_cohort(rng, take(args.cohort_size), catalog, weeks))
    for _ in range(args.flexible):
        plants.append(flexible_friends(rng, take(rng.choice((2, 2, 3))), catalog, weeks))
    for _ in range(args.cafe_groups):
        plants.append(cafe_regulars(rng, take(args.cafe_size), catalog, weeks))
    for i, plant in enumerate(plants):
        plant['seed'] = rng.randrange(1 << 30)
        plant['swap_aps'] = {ap: neighbours(catalog, ap) for m in plant['schedule']
                             for ivs in plant['schedule'][m].values() for _, _, ap in ivs}
    return plants


def cut(intervals, lo, hi):
    out = set()
    for a, b, ap in intervals:
        if a < lo:
            out.add((a, min(b, lo), ap))
        if b > hi:
            out.add((max(a, hi), b, ap))
    return out


def noisy_presence(lo, hi, ap, noise, swap_aps, rng):
    """Planted presence in CHUNK-minute pieces, with the benchmark's noise model."""
    p_drop, jitter, p_swap = noise
    out = set()
    for a in range(lo, hi, CHUNK):
        b = min(hi, a + CHUNK)
        if rng.random() < p_drop:
            continue
        x, y = a, b
        if jitter:
            x += rng.randint(-jitter, jitter)
            y += rng.randint(-jitter, jitter)
        here = ap
        if p_swap and len(swap_aps) > 1 and rng.random() < p_swap:
            here = rng.choice([s for s in swap_aps if s != ap])
        x, y = max(x, 0), min(y, bg.WEEK_BINS * bg.BIN)
        if y - x >= 2:
            out.add((x, y, here))
    return out


def inject_scenarios(weeks, plants, noise):
    """Return a copy of {week_start: {device: intervals}} with every scenario schedule planted."""
    out = {w: dict(week) for w, week in weeks.items()}
    for plant in plants:
        rng = random.Random(plant['seed'])
        for member, per_week in plant['schedule'].items():
            for w, intervals in sorted(per_week.items()):
                sessions = set(out[w].get(member, ()))
                for lo, hi, ap in intervals:
                    sessions = cut(sessions, lo, hi)
                for lo, hi, ap in intervals:
                    sessions |= noisy_presence(lo, hi, ap, noise, plant['swap_aps'][ap], rng)
                out[w][member] = sessions
    return out


def target_windows(intervals):
    """30-minute windows of the target week with >= 15 planted minutes."""
    out = set()
    for lo, hi, _ in intervals:
        for w in range(lo // SPAN, (hi - 1) // SPAN + 1):
            if min(hi, (w + 1) * SPAN) - max(lo, w * SPAN) >= 15:
                out.add(w)
    return out


def overlap_minutes(left, right):
    return sum(max(0, min(b, d) - max(a, c)) for a, b, x in left for c, d, y in right if x == y)


def score_scenarios(plants, target_start, found, ranks):
    """Per detector and scenario: positive recall, negative acceptance and co-grouping."""
    result = {}
    for method in [m for m in found if m in ('movement', 'recurrence') or m.startswith('groups_')]:
        edges, nodes, _ = found[method]
        accepted = {frozenset((e['source'], e['target'])) for e in edges}
        by_window = defaultdict(list)
        rosters_of = defaultdict(list)
        for n in nodes:
            roster = frozenset(n['members'])
            by_window[n['window']].append(roster)
            for d in roster:
                rosters_of[d].append(roster)
        stats = defaultdict(lambda: defaultdict(int))
        for plant in plants:
            for group in plant['positive_groups']:
                s = stats[plant['positive_scenario']]
                members = {ranks[d] for d in group}
                together = set.intersection(*(target_windows(plant['schedule'][d].get(target_start, []))
                                              for d in group))
                s['groups'] += 1
                for p in combinations(sorted(members), 2):
                    s['pairs'] += 1
                    s['pairs_found'] += frozenset(p) in accepted
                for w in together:
                    best = max((len(r & members) / len(r | members), r) for r in by_window.get(w, [])) \
                        if by_window.get(w) else (0, None)
                    s['windows'] += 1
                    s['matched'] += best[0] >= 0.5
                    s['exact'] += best[1] == members
            if plant['negative_pairs']:
                for u, v in plant['negative_pairs']:
                    key = plant['scenario']
                    if plant['scenario'] == 'cafe_regulars':
                        overlap = overlap_minutes(plant['schedule'][u].get(target_start, []),
                                                  plant['schedule'][v].get(target_start, []))
                        key += ' (overlap >= 15 min)' if overlap >= 15 else ' (no overlap)'
                    s = stats[key]
                    a, b = ranks[u], ranks[v]
                    s['pairs'] += 1
                    s['accepted'] += frozenset((a, b)) in accepted
                    s['grouped'] += any(b in r for r in rosters_of.get(a, ()))
        result[method] = {}
        for name, s in sorted(stats.items()):
            if 'windows' in s or 'groups' in s:
                result[method][name] = {
                    'polarity': 'positive', 'groups': s['groups'],
                    'pair_recall': ratio(s['pairs_found'], s['pairs']),
                    'window_recall': ratio(s['matched'], s['windows']),
                    'exact_roster_rate': ratio(s['exact'], s['windows'])}
            else:
                result[method][name] = {
                    'polarity': 'negative', 'pairs': s['pairs'],
                    'accepted_as_relationship': ratio(s['accepted'], s['pairs']),
                    'grouped_in_a_snapshot': ratio(s['grouped'], s['pairs'])}
    return result


def ratio(num, den):
    return round(num / den, 3) if den else None


def describe_plants(plants, target_start):
    """Truth summary saved with the report (no device identifiers)."""
    cohorts = [dict(p['cohort'], members=len(p['members']),
                    attending_target_week=sum(bool(p['schedule'][m].get(target_start)) for m in p['members']))
               for p in plants if p['scenario'] == 'lecture_cohort']
    counts = defaultdict(int)
    for p in plants:
        counts[p['scenario']] += 1
    return {'scenario_plants': dict(counts), 'cohorts': cohorts}
