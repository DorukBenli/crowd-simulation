"""Offline Wi-Fi device-group graph. Python standard library; no installs.

Shared detector functions used by export_dataset.py; the pilot CLI is retired.
The outputs are candidate behavior proxies, not social or physical ground truth.
"""
import csv
import json
from array import array
from collections import Counter, defaultdict
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
from profile_sessions import parse_minute, format_minute

BIN, WINDOW, WEEK_BINS = 5, 6, 2016
TAXONOMY = json.loads((HERE / 'taxonomy.json').read_text(encoding='utf-8'))
SOURCE = TAXONOMY['source']


def choose_week():
    profile = ROOT / 'research/crowd-simulation-group-behavior/data-profile.json'
    counts = json.loads(profile.read_text(encoding='utf-8'))['session_starts_by_date']
    candidates = []
    for text in counts:
        start = date.fromisoformat(text)
        days = [(start + timedelta(days=i)).isoformat() for i in range(7)]
        if start.weekday() == 0 and all(d in counts for d in days):
            values = [counts[d] for d in days]
            candidates.append((min(values), sum(values), text, values))
    weakest, total, start, daily = max(candidates)
    return start, {'rule': 'Maximize minimum daily starts among complete Monday-Sunday weeks; total breaks ties',
                   'daily_session_starts': daily, 'total_session_starts': total, 'minimum_daily_starts': weakest}


def load_sessions(path, start, max_hours):
    """Retain only complete intervals intersecting the week; include boundary carry-in."""
    sessions, routers, stats = defaultdict(set), {}, Counter()
    stop = start + WEEK_BINS * BIN
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != ['router_name', 'connect_at', 'disconnect_at', 'kbps', 'os', 'device_id']:
            raise ValueError('Unexpected CSV schema')
        for row in reader:
            stats['source_rows'] += 1
            try:
                a = parse_minute(row['connect_at'])
            except (ValueError, TypeError):
                stats['invalid_start_all_file'] += 1
                continue
            in_week = start <= a < stop
            stats['starts_in_week'] += int(in_week)
            try:
                b = parse_minute(row['disconnect_at'])
            except (ValueError, TypeError):
                stats['missing_or_invalid_end_started_in_week'] += int(in_week)
                continue
            if b <= a:
                stats['nonpositive_interval_started_in_week'] += int(in_week)
                continue
            if b <= start or a >= stop:
                continue
            if b - a > max_hours * 60:
                stats['overlong_intersecting_intervals_excluded'] += 1
                continue
            ap, dev = row['router_name'].strip(), row['device_id'].strip()
            if not ap or not dev:
                stats['missing_identity_intersecting_intervals'] += 1
                continue
            ap_id = routers.setdefault(ap, len(routers))
            # Identical device/AP/interval observations are redundant, regardless of traffic/OS.
            interval = (max(a, start) - start, min(b, stop) - start, ap_id)
            stats['duplicate_association_intervals'] += int(interval in sessions[dev])
            sessions[dev].add(interval)
            stats['retained_rows_before_dedup'] += 1
    stats['devices_with_retained_intervals'] = len(sessions)
    return sessions, routers, stats


def make_states(sessions, stats, *, contiguous_handoffs=False):
    """Union same-AP intervals; conflicting AP minutes make a whole bin unknown."""
    states, masks, transitions = {}, {}, defaultdict(list)
    for dev, intervals in sessions.items():
        changes = defaultdict(Counter)
        for a, b, ap in intervals:
            changes[a][ap] += 1
            changes[b][ap] -= 1
        coverage, conflict = defaultdict(Counter), set()
        active, previous = Counter(), 0
        for now in sorted(changes):
            if active and now > previous:
                for t in range(previous // BIN, (now - 1) // BIN + 1):
                    minutes = min(now, (t + 1) * BIN) - max(previous, t * BIN)
                    if len(active) > 1:
                        conflict.add(t)
                    else:
                        coverage[t][next(iter(active))] += minutes
            active.update(changes[now])
            active = +active
            previous = now
        state = array('h', [-1]) * WEEK_BINS
        for t, counts in coverage.items():
            ap, minutes = counts.most_common(1)[0]
            if t not in conflict and minutes >= 3:  # majority of a five-minute bin
                state[t] = ap
        stats['ambiguous_device_bins'] += len(conflict)
        # Suppress brief handoffs: only runs of at least two bins support movement.
        runs, a = [], 0
        for b in range(1, WEEK_BINS + 1):
            if b == WEEK_BINS or state[b] != state[a]:
                if state[a] >= 0:
                    if b - a >= 2:
                        runs.append((a, b, state[a]))
                    else:
                        state[a] = -1
                        stats['short_run_bins_suppressed'] += 1
                a = b
        known, per_ap = 0, defaultdict(int)
        for t, ap in enumerate(state):
            if ap >= 0:
                known |= 1 << t
                per_ap[ap] |= 1 << t
        if not known:
            continue
        states[dev], masks[dev] = state, (known, dict(per_ap))
        for left, right in zip(runs, runs[1:]):
            if contiguous_handoffs and (right[0] != left[1] or
                                        (left[1] - 1) // 288 != right[0] // 288):
                continue
            if left[2] != right[2] and right[0] - left[1] <= 2:
                transitions[left[2], right[2]].append((right[0], dev))
    stats['devices_with_known_bins'] = len(states)
    stats['known_device_bins'] = sum(m[0].bit_count() for m in masks.values())
    stats['stable_ap_transitions'] = sum(map(len, transitions.values()))
    return states, masks, transitions


def pair_evidence(transitions, masks, min_shared, threshold, stats):
    """Sparse candidates from matching directed handoffs, then daily evidence gates."""
    matched, totals = defaultdict(list), Counter()
    for route, events in transitions.items():
        events.sort()
        recent, last_used = [], {}
        for t, dev in events:
            totals[dev, t // 288] += 1
            recent = [(s, other) for s, other in recent if t - s <= 1]
            for s, other in recent:
                if other == dev or s // 288 != t // 288:
                    continue
                pair = tuple(sorted((dev, other)))
                # One-to-one matching for each pair and directed route.
                stamp = {dev: t, other: s}
                if any(last_used.get((pair, d)) == stamp[d] for d in pair):
                    continue
                for d in pair:
                    last_used[pair, d] = stamp[d]
                matched[pair].append(t)
            recent.append((t, dev))
    stats['candidate_pairs_with_matched_transition'] = len(matched)
    edges, activity = [], defaultdict(list)
    day_mask = (1 << 288) - 1
    for (u, v), times in sorted(matched.items()):
        daily_matches = Counter(t // 288 for t in times)
        if max(daily_matches.values()) < 2:
            continue
        ku, au = masks[u]
        kv, av = masks[v]
        shared = 0
        for ap in au.keys() & av.keys():
            shared |= au[ap] & av[ap]
        joint = ku & kv
        days, scores, shared_total, match_total = [], [], 0, 0
        for day, count in sorted(daily_matches.items()):
            local = day_mask << (day * 288)
            same, observed = (shared & local).bit_count(), (joint & local).bit_count()
            overlap = same / observed if observed else 0
            synchrony = 2 * count / (totals[u, day] + totals[v, day])
            score = 0.5 * overlap + 0.5 * synchrony
            if count < 2 or same * BIN < min_shared or overlap < 0.4 or score < threshold:
                continue
            days.append(day)
            scores.append(score)
            shared_total += same * BIN
            match_total += count
            move_bits = sum(1 << t for t in set(times) if t // 288 == day)
            for w in range(day * 48, (day + 1) * 48):
                window_mask = ((1 << WINDOW) - 1) << (w * WINDOW)
                if (shared & window_mask).bit_count() >= 3:
                    activity[w].append((u, v, score, bool(move_bits & window_mask)))
        if days:
            coverage_overlap = shared.bit_count() / max(1, (ku | kv).bit_count())
            edges.append({'source': u, 'target': v, 'score': round(sum(scores) / len(scores), 4),
                          'supported_days': len(days), 'day_indices': days,
                          'shared_minutes_on_supported_days': shared_total,
                          'matched_transitions_on_supported_days': match_total,
                          'ownership_or_companion_ambiguous': coverage_overlap >= 0.9,
                          'recurrence': 'recurrent' if len(days) >= 2 else 'single_day'})
    return edges, activity


def group_snapshots(activity, masks, states, start):
    snapshots, previous = [], []
    links, next_id = [], 0
    for w in range(WEEK_BINS // WINDOW):
        edges = activity.get(w, [])
        lookup = {frozenset((u, v)): (score, moving) for u, v, score, moving in edges}
        clusters = {d: {d} for u, v, _, _ in edges for d in (u, v)}
        for u, v, score, moving in sorted(edges, key=lambda e: (-e[2], e[0], e[1])):
            a, b = clusters[u], clusters[v]
            if a is b or not all(frozenset((i, j)) in lookup for i in a for j in b):
                continue
            merged = a | b
            for i in merged:
                clusters[i] = merged
        groups = sorted({tuple(sorted(g)) for g in clusters.values() if len(g) >= 2})
        current, claimed = [], set()
        window_mask = ((1 << WINDOW) - 1) << (w * WINDOW)
        for members in groups:
            member_set = set(members)
            predecessors = [p for p in previous if len(member_set & set(p['members'])) >= 2]
            ranked = sorted(predecessors, key=lambda p: (-len(member_set & set(p['members'])) /
                            len(member_set | set(p['members'])), p['group_id']))
            best = next((p for p in ranked if p['group_id'] not in claimed and
                         len(member_set & set(p['members'])) / len(member_set | set(p['members'])) >= 0.5), None)
            if best:
                gid = best['group_id']
            else:
                next_id += 1
                gid = f'g{next_id:05d}'
            claimed.add(gid)
            # All-pair matched handoffs support walking; a common AP supports standing.
            pair_values = [lookup[frozenset(p)] for p in combinations(members, 2)]
            ap_sets = [set(masks[d][1]) for d in members]
            common = set.intersection(*ap_sets)
            common_bins = {}
            for ap in common:
                bits = window_mask
                for d in members:
                    bits &= masks[d][1][ap]
                common_bins[ap] = bits.bit_count()
            ap = max(common_bins, key=common_bins.get) if common_bins else -1
            if ap >= 0 and common_bins[ap] < 3:
                ap = -1
            stationary = ap >= 0 and all(
                set(x for x in states[d][w * WINDOW:(w + 1) * WINDOW] if x >= 0) == {ap}
                for d in members)
            category = ('walking_gathering' if all(m for _, m in pair_values) else
                        'standing_gathering' if stationary else 'unclassified')
            node = {'snapshot_id': f's{len(snapshots) + len(current):06d}', 'group_id': gid,
                    'window': w, 'start': format_minute(start + w * WINDOW * BIN),
                    'end': format_minute(start + (w + 1) * WINDOW * BIN),
                    'members': list(members), 'size': len(members), 'ap_id': ap,
                    'category': category, 'evidence_level': 'wifi_proxy',
                    'score': round(min(s for s, _ in pair_values), 4), 'source': SOURCE}
            current.append(node)
            for old in predecessors:
                old_members = set(old['members'])
                added, removed = member_set - old_members, old_members - member_set
                def observed_elsewhere(devices, window, other_ap):
                    if other_ap < 0 or not devices:
                        return False
                    return all(sum(x >= 0 and x != other_ap for x in
                               states[d][window * WINDOW:(window + 1) * WINDOW]) >= 3 for d in devices)
                kind = 'membership_change'
                if member_set == old_members:
                    kind = 'continuation'
                elif old_members < member_set and observed_elsewhere(added, w - 1, ap):
                    kind = 'merging'
                elif member_set < old_members and observed_elsewhere(removed, w, old['ap_id']):
                    kind = 'dispersing'
                links.append({'source': old['snapshot_id'], 'target': node['snapshot_id'],
                              'category': kind, 'evidence_level': 'wifi_proxy',
                              'added_members': sorted(added), 'removed_members': sorted(removed),
                              'source_paper': SOURCE if kind in ('merging', 'dispersing') else ''})
        snapshots.extend(current)
        previous = current
    return snapshots, links


if __name__ == '__main__':
    raise SystemExit(
        'The pilot exporter has been retired. Use export_dataset.py to extract data, '
        'or export_behavior_graph.py to export saved behavior results.')
