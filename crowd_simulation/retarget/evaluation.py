"""Secondary WI-8 metrics and paired uncertainty on observable sampling units."""

from collections import Counter
from itertools import combinations
from math import isfinite
from random import Random

import numpy as np
from scipy.stats import kendalltau, wasserstein_distance

from .pilot_metrics import _counts, motif_shape_jsd, occupancy_w1


def distribution_w1(left, right):
    """Empirical W1 for per-day distinct places, group sizes or lifetimes (native units)."""
    left, right = (np.asarray(list(values), dtype=float) for values in (left, right))
    if any(x.ndim != 1 or not np.isfinite(x).all() or (x < 0).any() for x in (left, right)):
        raise ValueError("Expected finite nonnegative scalar observations")
    return float(wasserstein_distance(left, right)) if len(left) and len(right) else None


def sequence_metrics(left_days, right_days, *, place_support):
    """One ordered sequence per observed identity-day. Empty days count as zero distinct places."""
    left, right = [list(map(tuple, days)) for days in (left_days, right_days)]
    a, b = [Counter(place for day in days for place in day) for days in (left, right)]
    return dict(
        distinct_places_w1=distribution_w1([len(set(d)) for d in left], [len(set(d)) for d in right]),
        **popularity(a, b, place_support),
    )


def popularity(left, right, support):
    support = tuple(support)
    left, right = _counts(left), _counts(right)
    if len(set(support)) != len(support) or not (left.keys() | right.keys()) <= set(support):
        raise ValueError("Need a shared support containing all places")
    a, b = [[side.get(k, 0.0) for k in support] for side in (left, right)]
    tau = None
    if len(set(a)) > 1 and len(set(b)) > 1:
        tau = float(kendalltau(a, b, variant="b").statistic)
    # Rank-frequency shape ignores labels. Tau-b compares matched named places.
    rank = [dict(enumerate(sorted(x, reverse=True))) for x in (a, b)]
    return dict(kendall_tau_b=tau, rank_frequency_jsd=motif_shape_jsd(*rank, support=range(len(support))))


def group_metrics(left, right):
    """One (positive integral roster size, nonnegative duration in minutes) per event."""
    left, right = list(left), list(right)
    if any(type(n) is not int or n < 1 for n, _ in left + right):
        raise ValueError("Group size must be a positive integer")
    return dict(
        size_w1_people=distribution_w1([n for n, _ in left], [n for n, _ in right]),
        lifetime_w1_min=distribution_w1([t for _, t in left], [t for _, t in right]),
    )


def occupancy_metrics(minutes, observed, simulated):
    """NRMSE divided by observed mean. Peak uses a centered 15-minute box and earliest tie.

    Each regular observation represents the interval around its centre. Truncate the
    kernel at the profile boundaries and divide by covered time. Use a linear day.
    """
    minutes, observed, simulated = (list(v) for v in (minutes, observed, simulated))
    w1 = occupancy_w1(minutes, observed, simulated)
    result = dict(occupancy_w1_min=w1, nrmse=None, peak_error_min=None)
    if not minutes:
        return result
    a, b = np.asarray(observed, float), np.asarray(simulated, float)
    if a.mean() > 0:
        result["nrmse"] = float(np.sqrt(np.mean((a - b) ** 2)) / a.mean())
    if w1 is None:
        return result
    grid = np.asarray(minutes)
    step = grid[1] - grid[0] if len(grid) > 1 else 15.0
    # Equal-width observation cells. A shifted cell contributes only its intersection.
    offsets = (
        np.arange(
            -min(len(grid) - 1, int(np.ceil(7.5 / step + 0.5))),
            min(len(grid) - 1, int(np.ceil(7.5 / step + 0.5))) + 1,
        )
        * step
    )
    kernel = np.maximum(0, np.minimum(7.5, offsets + step / 2) - np.maximum(-7.5, offsets - step / 2))

    def smooth(values):
        full = np.convolve(values, kernel)
        mid = len(kernel) // 2
        return (
            full[mid : mid + len(values)]
            / np.convolve(np.ones(len(values)), kernel)[mid : mid + len(values)]
        )

    result["peak_error_min"] = float(abs(grid[np.argmax(smooth(a))] - grid[np.argmax(smooth(b))]))
    return result


def week_noise(weeks, distance):
    """All pairwise real-week distances for one metric, region and optional motif stratum."""
    pairs = [
        {"weeks": [a, b], "distance": distance(weeks[a], weeks[b])}
        for a, b in combinations(sorted(weeks), 2)
    ]
    defined = [r["distance"] for r in pairs if r["distance"] is not None]
    return dict(pairs=pairs, defined=len(defined), median=float(np.median(defined)) if defined else None)


def cluster_interval(units, statistic, *, seed, draws=1000):
    """Resample whole labelled histories (or whole teaching weeks for aggregate targets).

    statistic receives a list including duplicate units when selected more than once.
    Each unit must carry all compared conditions for paired estimates.
    """
    if not units or type(draws) is not int or draws < 1:
        raise ValueError("Expected at least one sampling unit and replicate")
    values = [units[k] for k in sorted(units)]
    rng = Random(seed)
    defined = []
    for _ in range(draws):
        val = statistic(rng.choices(values, k=len(values)))
        if val is not None:
            if not isfinite(val):
                raise ValueError("Undefined statistics must be returned as None")
            defined.append(val)
    return dict(
        point=statistic(values),
        units=len(values),
        draws=draws,
        undefined=draws - len(defined),
        interval95=np.percentile(defined, [2.5, 97.5]).tolist() if defined else None,
        seed=seed,
    )
