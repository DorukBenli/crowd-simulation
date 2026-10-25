"""AP-level recurring co-presence; inspired by W4-Groups, not a reproduction.

Uses the current calendar week and preceding weeks, retrospectively. No labels
are learned. Scores are uncalibrated similarity measures, not probabilities.
"""
from collections import Counter, defaultdict
from itertools import combinations

import build_graph as bg
from graph_files import records

SOURCE = 'https://arxiv.org/html/2312.15041v2'


def co_presence(masks, ap_ids, stats):
    """Enumerate only pairs sharing >=3 known bins at one AP in one window.

No occupancy cap or sampling. The sparse AP/window index avoids a campus-wide
all-pairs scan. Dense locations can still take quadratic work; expose that count.
"""
    buckets = defaultdict(list)
    for dev in sorted(masks):
        for ap, bits in masks[dev][1].items():
            while bits:
                window = ((bits & -bits).bit_length() - 1) // bg.WINDOW
                local = (bits >> (window * bg.WINDOW)) & 63
                bits &= ~(63 << (window * bg.WINDOW))
                if local.bit_count() >= 3:
                    buckets[window, ap].append((dev, local))
    pairs = {}
    stats['largest_candidate_ap_window'] = max(map(len, buckets.values()), default=0)
    for (window, ap), members in buckets.items():
        stats['candidate_pair_window_checks'] += len(members) * (len(members) - 1) // 2
        for (u, left), (v, right) in combinations(members, 2):
            same = left & right
            if same.bit_count() < 3:
                continue
            entry = pairs.setdefault((u, v), [0, set(), 0])
            entry[0] |= same << (window * bg.WINDOW)
            entry[1].add(ap_ids[ap])
            entry[2] |= 1 << window
    stats['co_presence_pairs'] = len(pairs)
    return pairs


def presence_records(pairs, aliases):
    for (u, v), (bits, aps, windows) in sorted(pairs.items()):
        days = [d for d in range(7) if bits & (((1 << 288) - 1) << (d * 288))]
        yield {'source': aliases[u], 'target': aliases[v], 'shared_bins_hex': hex(bits),
               'shared_minutes': bits.bit_count() * bg.BIN, 'day_indices': days,
               'shared_aps': sorted(aps), 'windows_hex': hex(windows)}


def detect(pairs, masks, ap_ids, aliases, history_paths, movement_activity, args):
    """Three similarities plus explicit repeat-day/duration gates.

History files include qualifying co-presence even if it did not become a group.
All known observations, including observations alone, enter the denominators.
"""
    inverse = {v: k for k, v in aliases.items()}
    known = Counter({d: m[0].bit_count() for d, m in masks.items()})
    visited = {d: {ap_ids[a] for a in m[1]} for d, m in masks.items()}
    neighbors = defaultdict(set)
    features = {}
    for pair, (bits, aps, windows) in pairs.items():
        u, v = pair
        neighbors[u].add(v); neighbors[v].add(u)
        day_count = sum(bool(bits & (((1 << 288) - 1) << (d * 288))) for d in range(7))
        features[pair] = [bits.bit_count(), day_count, set(aps)]
    for directory in history_paths:
        for row in records(directory / 'states.jsonl.gz'):
            d = inverse.get(row['id'])
            if d in masks:
                known[d] += row['known_bins']
                visited[d].update(row['visited_aps'])
        for row in records(directory / 'co_presence.jsonl.gz'):
            u, v = inverse[row['source']], inverse[row['target']]
            if u in masks:
                neighbors[u].add(v)
            if v in masks:
                neighbors[v].add(u)
            key = (u, v)
            if key in features:
                f = features[key]
                f[0] += row['shared_minutes'] // bg.BIN
                f[1] += len(row['day_indices'])
                f[2].update(row['shared_aps'])
    moving = {w: {frozenset((u, v)) for u, v, _, move in es if move}
              for w, es in movement_activity.items()}
    edges, activity = [], defaultdict(list)
    for (u, v), (same, days, aps) in sorted(features.items()):
        if days < args.recurrence_days or same * bg.BIN < args.recurrence_minutes:
            continue
        spatial = len(aps) / max(1, len(visited[u] | visited[v]))
        temporal = same / max(1, known[u] + known[v] - same)
        # Social Jaccard cannot exceed one. Skip expensive partner-set operations
        # only when acceptance is mathematically impossible (with FP slack).
        if (spatial + temporal + 1) / 3 + 1e-12 < args.recurrence_threshold:
            continue
        # Exclude the pair itself so a common third party is actual extra evidence.
        left, right = neighbors[u] - {v}, neighbors[v] - {u}
        social = len(left & right) / max(1, len(left | right))
        score = (spatial + temporal + social) / 3
        if score < args.recurrence_threshold:
            continue
        bits, _, windows = pairs[u, v]
        edge = {'source': u, 'target': v, 'score': round(score, 6),
                'spatial_similarity': round(spatial, 6), 'temporal_similarity': round(temporal, 6),
                'social_similarity': round(social, 6), 'supported_days': days,
                'shared_minutes_in_history': same * bg.BIN,
                'current_shared_minutes': bits.bit_count() * bg.BIN,
                'history_weeks_available': len(history_paths) + 1,
                'ownership_or_companion_ambiguous': temporal >= 0.9,
                'source_paper': SOURCE, 'evidence_level': 'wifi_proxy'}
        edges.append(edge)
        for w in range(bg.WEEK_BINS // bg.WINDOW):
            if windows & (1 << w):
                activity[w].append((u, v, score, frozenset((u, v)) in moving.get(w, set())))
    return edges, activity
