"""Planted-group benchmark: how well do the detectors recover groups whose truth we know?

The detectors are NOT changed. Only the test data is: inside real weeks we plant
groups whose membership and timing we control, then score what the unchanged
detectors report about the planted devices.

Plants (all members are real devices; outside the plant they keep their real week):

* one-week positive: on 1-4 weekdays of the target week, during 1-4 h "together"
  windows, each follower's own sessions are replaced by a noisy copy of the
  leader's sessions.
* weekly positive: the same windows also recur at the same weekday and clock
  time in the recurrence history weeks (a weekly meeting).
* negative: a follower copies the leader's route LAG_MINUTES later. Plants are
  kept only if the leader is not itself at those APs at the lagged time, so a
  negative pair is never truly co-present.

Noise mimics Wi-Fi observation: dropped sessions, shifted endpoints, and
association to another AP the leader also uses (a nearby-AP proxy).

Results are split where a detector cannot succeed by definition:
* movement needs >= 2 matched AP handoffs on a day, so positives are split by
  whether the leader makes >= 2 stable handoffs inside a together window that day;
* recurrence needs co-presence on >= 3 distinct days anywhere in its 3-week
  horizon (e.g. Mon/Tue/Fri of one week, or every Tuesday for 3 weeks), so
  positives are split by whether their together days can reach that gate.
  Passing the gate is necessary, not sufficient: the mean of the spatial,
  temporal and social similarities must also reach the threshold.

Metrics, per detector and noise level (only planted devices are scored):
  pair recall      planted member pairs accepted as relationships
  window recall    truth windows with a snapshot matching the roster (Jaccard >= 0.5)
  exact roster     truth windows with a snapshot whose roster equals the planted group
  label agreement  matched windows labelled walking when the leader changed AP in that
                   half-hour, standing otherwise (unclassified counts as disagreement)
  negative FP      negative pairs accepted / placed together in a snapshot

    python3 implementation/crowd-simulation-group-graph/planted_groups.py \
        --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --week 2016-11-07
"""
import argparse
import json
import random
import tempfile
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import build_graph as bg
import planted_scenarios as ps
import week_trial as wt

DAY = 1440
SPAN = bg.WINDOW * bg.BIN  # 30-minute detector window
NOISE = {  # p_drop, jitter minutes, p_swap
    'clean': (0.0, 0, 0.0),
    'medium': (0.2, 3, 0.1),
    'heavy': (0.4, 5, 0.25),
}
LAG_MINUTES = 180
SIZE_WEIGHTS = {2: 0.6, 3: 0.25, 4: 0.15}


def weekday_minutes(intervals):
    per_day = Counter()
    for a, b, _ in intervals:
        for day in range(a // DAY, (b - 1) // DAY + 1):
            if day < 5:
                per_day[day] += min(b, (day + 1) * DAY) - max(a, day * DAY)
    return per_day


def coverage(intervals, lo, hi, aps=None):
    return sum(max(0, min(b, hi) - max(a, lo)) for a, b, ap in intervals if aps is None or ap in aps)


def cut(intervals, lo, hi):
    """Remove [lo, hi) from every interval."""
    out = set()
    for a, b, ap in intervals:
        if a < lo:
            out.add((a, min(b, lo), ap))
        if b > hi:
            out.add((max(a, hi), b, ap))
    return out


def noisy_copy(intervals, lo, hi, noise, aps, rng, shift=0):
    p_drop, jitter, p_swap = noise
    out = set()
    for a, b, ap in sorted(intervals):  # sorted: set order varies between runs
        a, b = max(a, lo), min(b, hi)
        if b <= a or rng.random() < p_drop:
            continue
        if jitter:
            a += rng.randint(-jitter, jitter)
            b += rng.randint(-jitter, jitter)
        if p_swap and len(aps) > 1 and rng.random() < p_swap:
            ap = rng.choice([x for x in aps if x != ap])
        a, b = a + shift, b + shift
        a, b = max(a, 0), min(b, bg.WEEK_BINS * bg.BIN)
        if b - a >= 2:
            out.add((a, b, ap))
    return out


def handoff_bins(intervals):
    """Bins of the device's stable AP handoffs, using the detector's own state rules."""
    codes = {}
    coded = {(a, b, codes.setdefault(ap, len(codes))) for a, b, ap in intervals}
    _, _, transitions = bg.make_states({0: coded}, Counter())
    return sorted(t for events in transitions.values() for t, _ in events)


def choose_windows(intervals, rng, n_days):
    """Together windows on n_days weekdays where the leader is observed for >= half the window."""
    active = sorted(d for d, m in weekday_minutes(intervals).items() if m >= 120)
    rng.shuffle(active)
    windows = []
    for day in active:
        for _ in range(30):
            length = rng.randrange(60, 241, 15)
            lo = day * DAY + rng.randrange(7 * 60, 22 * 60 - length, 5)
            if coverage(intervals, lo, lo + length) >= length / 2:
                windows.append((lo, lo + length))
                break
        if len(windows) == n_days:
            break
    return windows


def lag_is_apart(intervals, windows):
    """The leader is not at the copied APs during the lagged windows."""
    for lo, hi in windows:
        aps = {ap for a, b, ap in intervals if a < hi and b > lo}
        if coverage(intervals, lo + LAG_MINUTES, hi + LAG_MINUTES, aps):
            return False
    return True


def plan(by_device, n_groups, n_negatives, weekly_share, seed):
    """Pick leaders, followers and windows once; reused for every noise level."""
    rng = random.Random(seed)
    eligible = sorted(d for d, iv in by_device.items()
                      if sum(m >= 120 for m in weekday_minutes(iv).values()) >= 3)
    rng.shuffle(eligible)
    pool = iter(eligible)
    plants = []
    for kind, count in (('positive', n_groups), ('negative', n_negatives)):
        made = 0
        while made < count:
            try:
                leader = next(pool)
            except StopIteration:
                raise SystemExit('Not enough eligible devices for the requested plants')
            size = 2 if kind == 'negative' else rng.choices(list(SIZE_WEIGHTS), list(SIZE_WEIGHTS.values()))[0]
            windows = choose_windows(by_device[leader], rng, rng.randint(1, 4))
            if not windows or (kind == 'negative' and not lag_is_apart(by_device[leader], windows)):
                continue
            followers = [next(pool) for _ in range(size - 1)]
            plants.append({'kind': kind, 'weekly': kind == 'positive' and rng.random() < weekly_share,
                           'leader': leader, 'followers': followers, 'windows': windows,
                           'seed': rng.randrange(1 << 30)})
            made += 1
    return plants


def inject(by_week, target_start, plants, noise):
    """Return {week_start: {device: intervals}} with plants added; inputs are not modified."""
    out = {}
    leader_target = {p['leader']: by_week[target_start][p['leader']] for p in plants}
    for w, week in by_week.items():
        is_target = w == target_start
        active = [p for p in plants if is_target or p['weekly']]
        if not active:
            out[w] = week
            continue
        week = dict(week)
        for plant in active:
            rng = random.Random(plant['seed'] * 31 + (w - target_start) // wt.WEEK)
            source = leader_target[plant['leader']]
            aps = sorted({ap for _, _, ap in source})
            shift = LAG_MINUTES if plant['kind'] == 'negative' else 0
            if not is_target:  # history week: the leader also attends the weekly meeting
                sessions = set(week.get(plant['leader'], ()))
                for lo, hi in plant['windows']:
                    sessions = cut(sessions, lo, hi) | noisy_copy(source, lo, hi, NOISE['clean'], aps, rng)
                week[plant['leader']] = sessions
            for follower in plant['followers']:
                sessions = set(week.get(follower, ()))
                for lo, hi in plant['windows']:
                    sessions = cut(sessions, lo + shift, hi + shift)
                    sessions |= noisy_copy(source, lo, hi, noise, aps, rng, shift)
                week[follower] = sessions
        out[w] = week
    return out


def describe(plant, leader):
    """Per-plant facts that decide whether a detector can succeed by definition."""
    handoffs = handoff_bins(leader)
    span_bins = SPAN // bg.BIN
    truth, walking = set(), set()
    movement_days = 0
    for lo, hi in plant['windows']:
        inside = [t for t in handoffs if lo // bg.BIN <= t < hi // bg.BIN]
        movement_days += len(inside) >= 2
        for w in range(lo // SPAN, (hi - 1) // SPAN + 1):
            if coverage(leader, max(lo, w * SPAN), min(hi, (w + 1) * SPAN)) >= 15:
                truth.add(w)
                if any(w * span_bins <= t < (w + 1) * span_bins for t in inside):
                    walking.add(w)
    longest = max(hi - lo for lo, hi in plant['windows'])
    together_days = len(plant['windows']) * (3 if plant['weekly'] else 1)
    return {'truth_windows': truth, 'walking_windows': walking, 'movement_detectable': movement_days > 0,
            'recurrence_day_gate': together_days >= 3, 'length': '1-2h' if longest <= 120 else '2-4h'}


def score(plants, facts, found, ranks):
    result = {}
    for method in [m for m in found if m in ('movement', 'recurrence') or m.startswith('groups_')]:
        edges, nodes, _ = found[method]
        accepted = {frozenset((e['source'], e['target'])) for e in edges}
        by_window = defaultdict(list)
        for n in nodes:
            by_window[n['window']].append((set(n['members']), n['category']))
        rows = []
        for plant, fact in zip(plants, facts):
            members = {ranks[d] for d in [plant['leader'], *plant['followers']]}
            pairs = [frozenset(p) for p in combinations(sorted(members), 2)]
            row = {'kind': plant['kind'], 'weekly': plant['weekly'], 'size': len(members),
                   'days': len(plant['windows']), 'pairs': len(pairs), 'pairs_found': sum(p in accepted for p in pairs)}
            if plant['kind'] == 'positive':
                matched = exact = labelled = agree = 0
                for w in fact['truth_windows']:
                    candidates = [(len(r & members) / len(r | members), r, c) for r, c in by_window.get(w, [])]
                    best = max(candidates, key=lambda x: x[0], default=None)
                    if best and best[0] >= 0.5:
                        matched += 1
                        exact += best[1] == members
                        labelled += 1
                        expected = 'walking_gathering' if w in fact['walking_windows'] else 'standing_gathering'
                        agree += best[2] == expected
                row.update(windows=len(fact['truth_windows']), matched=matched, exact=exact,
                           labelled=labelled, label_agree=agree,
                           movement_detectable=fact['movement_detectable'],
                           recurrence_day_gate=fact['recurrence_day_gate'], length=fact['length'])
            else:
                row['together_in_snapshot'] = any(members <= r for rs in by_window.values() for r, _ in rs)
            rows.append(row)
        result[method] = aggregate(rows)
    return result


def ratio(num, den):
    return round(num / den, 3) if den else None


def summary(subset):
    return {'groups': len(subset),
            'pair_recall': ratio(sum(r['pairs_found'] for r in subset), sum(r['pairs'] for r in subset)),
            'window_recall': ratio(sum(r['matched'] for r in subset), sum(r['windows'] for r in subset)),
            'exact_roster_rate': ratio(sum(r['exact'] for r in subset), sum(r['windows'] for r in subset)),
            'label_agreement': ratio(sum(r['label_agree'] for r in subset), sum(r['labelled'] for r in subset))}


def aggregate(rows):
    pos = [r for r in rows if r['kind'] == 'positive']
    neg = [r for r in rows if r['kind'] == 'negative']

    def split(key):
        return {str(v): summary([r for r in pos if r[key] == v]) for v in sorted({r[key] for r in pos}, key=str)}
    return {
        'positive': summary(pos),
        'by_weekly': split('weekly'),
        'by_movement_detectable': split('movement_detectable'),
        'by_recurrence_day_gate': split('recurrence_day_gate'),
        'by_size': split('size'),
        'by_days': split('days'),
        'by_length': split('length'),
        'negative': {'pairs': len(neg),
                     'accepted_as_relationship': ratio(sum(r['pairs_found'] for r in neg), len(neg)),
                     'grouped_in_a_snapshot': ratio(sum(r['together_in_snapshot'] for r in neg), len(neg))},
    }


def run(args):
    started = time.perf_counter()
    start, starts = wt.week_starts(args)
    by_week = wt.read_weeks(args.input, starts, bg.parse_minute, args.max_session_hours, Counter())
    plants = plan(by_week[start], args.groups, args.negatives, args.weekly_share, args.seed)
    facts = [describe(p, by_week[start][p['leader']]) for p in plants]
    report = {'week': args.week, 'seed': args.seed, 'groups': args.groups, 'negatives': args.negatives,
              'weekly_share': args.weekly_share, 'lag_minutes': LAG_MINUTES,
              'noise_levels': {k: dict(zip(('p_drop', 'jitter_min', 'p_swap'), v)) for k, v in NOISE.items()},
              'plants': {'weekly': sum(p['weekly'] for p in plants if p['kind'] == 'positive'),
                         'one_week': sum(not p['weekly'] for p in plants if p['kind'] == 'positive'),
                         'movement_detectable': sum(f['movement_detectable'] for p, f in zip(plants, facts)
                                                    if p['kind'] == 'positive')},
              'results': {}, 'scenario_results': {}}
    scenarios = []
    if not args.no_scenarios:
        used = {d for p in plants for d in [p['leader'], *p['followers']]}
        scenarios = ps.plan_scenarios(by_week, start, starts, used, args, args.seed)
        report['scenario_truth'] = ps.describe_plants(scenarios, start)
    for level in args.levels:
        weeks = inject(by_week, start, plants, NOISE[level])
        if scenarios:
            weeks = ps.inject_scenarios(weeks, scenarios, NOISE[level])
        ranks, aliases = {}, {}
        with tempfile.TemporaryDirectory() as tmp:
            history = wt.write_history(weeks, starts[:-1], ranks, aliases, tmp)
            found = wt.detect_week(weeks[start], start, ranks, aliases, history, args)
        variants = args.variants or (['v0'] if args.with_v0 else [])
        diagnostics = {}
        if variants:
            import groups as gr
            import place_map as pm
            table = pm.read(args.place_map) if args.place_map else None
            recurrence, classify_inputs, flexible = gr.needs(variants)
            base = gr.prepare(pm.drop_excluded(weeks, table)[0], start, table, recurrence=recurrence,
                              classify_inputs=classify_inputs, flexible=flexible)
            for v in variants:
                evaluated = gr.evaluate(base, v)
                found[f'groups_{v}'] = gr.as_found(evaluated, ranks)
                if evaluated.get('labels'):
                    diagnostics[f'groups_{v}'] = {'episode_classes': dict(gr.Counter(evaluated['labels'])),
                                                  **evaluated['diagnostics']}
            del base
        report.setdefault('volume', {})[level] = {
            m: {'accepted_pairs': len(found[m][0]), 'snapshots': len(found[m][1])}
            for m in found if m in ('movement', 'recurrence') or m.startswith('groups_')}
        if diagnostics:
            report.setdefault('classification', {})[level] = diagnostics
        report['results'][level] = score(plants, facts, found, ranks)
        if scenarios:
            report['scenario_results'][level] = ps.score_scenarios(scenarios, start, found, ranks)
        print(f'{level}: done ({time.perf_counter() - started:.0f}s)', flush=True)
    report['elapsed_seconds'] = round(time.perf_counter() - started, 1)
    return report


def table(report):
    def cells(s):
        return ' '.join(f'{c:>7.3f}' if c is not None else f"{'—':>7s}" for c in
                        (s['pair_recall'], s['window_recall'], s['exact_roster_rate'], s['label_agreement']))
    head = f"{'level':7s} {'method':10s} {'subset':24s} {'n':>4s} {'pair':>7s} {'window':>7s} {'exact':>7s} {'label':>7s}"
    lines = [head]
    for level, methods in report['results'].items():
        for method, r in methods.items():
            rows = [('all positives', r['positive'])]
            if method == 'movement':
                rows += [('detectable (>=2 handoffs)', r['by_movement_detectable'].get('True')),
                         ('not detectable', r['by_movement_detectable'].get('False'))]
            else:
                rows += [('>=3 together days', r['by_recurrence_day_gate'].get('True')),
                         ('<3 together days', r['by_recurrence_day_gate'].get('False')),
                         ('weekly plants', r['by_weekly'].get('True')),
                         ('one-week plants', r['by_weekly'].get('False'))]
            for name, s in rows:
                if s:
                    lines.append(f"{level:7s} {method:10s} {name:24s} {s['groups']:>4d} {cells(s)}")
            n = r['negative']
            lines.append(f"{level:7s} {method:10s} {'negatives (FP)':24s} {n['pairs']:>4d} "
                         f"{n['accepted_as_relationship']:>7.3f} {n['grouped_in_a_snapshot']:>7.3f}")
    if report.get('scenario_results'):
        lines += ['', f"{'level':7s} {'method':10s} {'scenario':36s} {'n':>5s} {'recall':>7s} {'window':>7s} {'exact':>7s}"
                      f"   (negatives: accepted, grouped)"]
        for level, methods in report['scenario_results'].items():
            for method, rows in methods.items():
                for name, s in rows.items():
                    if s['polarity'] == 'positive':
                        vals = (s['pair_recall'], s['window_recall'], s['exact_roster_rate'])
                        n = s['groups']
                    else:
                        vals = (s['accepted_as_relationship'], s['grouped_in_a_snapshot'])
                        n = s['pairs']
                    tag = '+' if s['polarity'] == 'positive' else '-'
                    lines.append(f"{level:7s} {method:10s} {tag} {name:34s} {n:>5d} " + ' '.join(
                        f'{c:>7.3f}' if c is not None else f"{'—':>7s}" for c in vals))
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--input', type=lambda p: Path(p).expanduser(), required=True)
    parser.add_argument('--week', required=True, help='Monday of the target week, YYYY-MM-DD')
    parser.add_argument('--groups', type=int, default=200, help='Positive planted groups')
    parser.add_argument('--negatives', type=int, default=200, help='Lagged negative pairs')
    parser.add_argument('--weekly-share', type=float, default=0.5, help='Share of positives that recur weekly')
    parser.add_argument('--levels', nargs='+', default=list(NOISE), choices=list(NOISE))
    parser.add_argument('--seed', type=int, default=7)
    parser.add_argument('--no-scenarios', action='store_true',
                        help='Only the original plants (reproduces the first baseline run)')
    parser.add_argument('--cohorts', type=int, default=5, help='Lecture cohorts (each with a 3-friend group)')
    parser.add_argument('--cohort-size', type=int, default=40)
    parser.add_argument('--flexible', type=int, default=50, help='Flexible weekly cafe meetings')
    parser.add_argument('--cafe-groups', type=int, default=5, help='Sets of independent cafe regulars')
    parser.add_argument('--cafe-size', type=int, default=10)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--history-weeks', type=int, default=3)
    parser.add_argument('--with-v0', action='store_true', help='Also score the new group extractor (groups.py)')
    parser.add_argument('--variants', nargs='+', help='groups.py variants to score, e.g. v0 v0-A v1 v2 v3 v4 v4-direct v4.1 v4.2')
    parser.add_argument('--place-map', type=Path, help='AP -> place CSV for the new extractor')
    parser.add_argument('--max-session-hours', type=float, default=24)
    parser.add_argument('--min-shared-minutes', type=int, default=15)
    parser.add_argument('--score-threshold', type=float, default=0.5)
    parser.add_argument('--recurrence-days', type=int, default=3)
    parser.add_argument('--recurrence-minutes', type=int, default=45)
    parser.add_argument('--recurrence-threshold', type=float, default=0.5)
    args = parser.parse_args()
    report = run(args)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
    print(table(report))


if __name__ == '__main__':
    main()
