"""Conservative device grouping and weekly consensus histories for WI-2."""

from collections import defaultdict

from .link_evidence import WEEK_BINS, validated_runs


def group_devices(devices, evidence, *, min_bins=200, min_days=5,
                  min_colocation=0.95, max_apart=0.02):
    """Return a device-to-representative map fitted on the supplied evidence.

    Each group contains at most three devices. Every pair must independently
    pass all gates, including a positive matched handoff. Ties in edge score
    are resolved by device IDs. The representative is the smallest member ID.
    """
    if type(min_bins) is not int or min_bins < 1 or type(min_days) is not int or min_days < 1:
        raise ValueError("Minimum bin and day counts must be positive integers")
    if not (0 <= min_colocation <= 1 and 0 <= max_apart <= 1):
        raise ValueError("Co-location and apart thresholds must lie between zero and one")

    representative = {device: device for device in sorted(devices)}
    scores = {}
    for pair in evidence:
        left, right = sorted((pair.left, pair.right))
        if left == right or left not in representative or right not in representative:
            raise ValueError("Pair evidence must refer to two different fitting devices")
        if (not pair.consistent or pair.matched_handoffs < 1 or
                pair.joint_bins < min_bins or pair.days < min_days):
            continue
        shared = pair.same_bins / pair.joint_bins
        apart = (pair.joint_bins - pair.same_bins) / pair.joint_bins
        if shared >= min_colocation and apart <= max_apart:
            scores[left, right] = shared * (1 - apart) * min(1, pair.days / 10)

    groups = {}
    for left, right in sorted(scores, key=lambda edge: (-scores[edge], edge)):
        a, b = sorted((representative[left], representative[right]))
        if a == b:
            continue
        first, second = groups.get(a, (a,)), groups.get(b, (b,))
        if len(first) + len(second) > 3:
            continue
        if not all(tuple(sorted((u, v))) in scores for u in first for v in second):
            continue
        groups[a] = (*first, *second)
        groups.pop(b, None)
        for device in second:
            representative[device] = a
    return representative


def _consensus_runs(histories):
    """Sweep the compressed run boundaries. Only agreeing known states contribute."""
    streams = [iter(history) for history in histories]
    current = [next(stream) for stream in streams]
    result = []
    start = 0
    while current:
        end = min(run[1] for run in current)
        observed = {ap for _, _, ap in current if ap is not None}
        ap = observed.pop() if len(observed) == 1 else None
        if result and result[-1][2] == ap:
            result[-1][1] = end
        else:
            result.append([start, end, ap])
        if end == WEEK_BINS:
            break
        for i, run in enumerate(current):
            if run[1] == end:
                current[i] = next(streams[i])
        start = end
    return result


def merge_week(rows, mapping):
    """Yield one canonical state row per observed representative in sorted order.

    The map is frozen on training weeks. An unseen device remains a singleton.
    A known AP from any member can fill otherwise unknown bins. Conflicting
    observed APs yield unknown, even when two of three devices agree. Newly
    clipped runs retain their length. Later fit or split calls can hash the
    resulting representative ID even if that member was absent this week.
    """
    members = defaultdict(list)
    seen = set()
    for row in rows:
        runs = validated_runs(row)
        device = row["id"]
        if device in seen:
            raise ValueError("Duplicate device row within a week")
        seen.add(device)
        rep = mapping.get(device, device)
        if mapping.get(rep, rep) != rep:
            raise ValueError("Expected a direct device-to-representative mapping")
        members[rep].append(runs)
        if len(members[rep]) > 3:
            raise ValueError("A group may contain at most three devices")
    for rep in sorted(members):
        histories = members.pop(rep)
        if len(histories) == 1:
            runs = [run if isinstance(run, list) else list(run) for run in histories[0]]
        else:
            runs = _consensus_runs(histories)
        known = sum(end - start for start, end, ap in runs if ap is not None)
        yield {"id": rep, "runs": runs, "known_bins": known, "unknown_bins": WEEK_BINS - known}
