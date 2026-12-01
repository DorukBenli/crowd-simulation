"""Four distances used by the E1 validation pilot. Undefined distances return None."""

from collections import defaultdict
from collections.abc import Mapping
from math import fsum, isclose, isfinite, log2
from numbers import Real


def _nonnegative(value, name):
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative number")
    return float(value)


def _counts(table):
    if not isinstance(table, Mapping):
        raise ValueError("Counts must be a mapping of category to count")
    return {key: _nonnegative(value, "count") for key, value in table.items()}


def motif_shape_jsd(left_counts, right_counts, *, support=None, smoothing=1e-6):
    """Base-2 Jensen–Shannon divergence of two motif-shape frequency distributions.

    Supply the same frozen support across pilot methods. By default, use the
    union of keys for this pair. Missing categories on that support have zero
    count. Normalize each positive-mass sample, add smoothing per category,
    then renormalize. A zero-total sample has no distribution to compare.
    """
    smoothing = _nonnegative(smoothing, "smoothing")
    left, right = _counts(left_counts), _counts(right_counts)
    observed = left.keys() | right.keys()
    if support is None:
        support = observed
    else:
        support = tuple(support)
        if len(set(support)) != len(support) or not observed.issubset(support):
            raise ValueError("Support must contain every observed category and have no duplicates")
    left_mass, right_mass = fsum(left.values()), fsum(right.values())
    if not left_mass or not right_mass:
        return None
    normalizer = 1 + len(support) * smoothing
    if not isfinite(normalizer):
        raise ValueError("Smoothing is too large for the support")

    terms = []
    for key in support:
        p = (left.get(key, 0.0) / left_mass + smoothing) / normalizer
        q = (right.get(key, 0.0) / right_mass + smoothing) / normalizer
        midpoint = (p + q) / 2
        if p > 0:
            terms.append(p * log2(p / midpoint))
        if q > 0:
            terms.append(q * log2(q / midpoint))
    return max(0.0, min(1.0, 0.5 * fsum(terms)))


def od_distance(left_flows, right_flows):
    """One minus Common Part of Commuters on raw counts by (origin, destination).

    Volume differences count. Two empty flow totals are undefined. One empty
    total opposite nonzero flow has distance one. Unlisted pairs have no flow.
    """
    left, right = _counts(left_flows), _counts(right_flows)
    keys = left.keys() | right.keys()
    if any(not isinstance(key, tuple) or len(key) != 2 for key in keys):
        raise ValueError("Flow keys must be (origin, destination) pairs")
    total = fsum(left.values()) + fsum(right.values())
    if not total:
        return None
    # Equivalent to 1 - 2 * sum(min(left, right)) / total without cancellation.
    differences = (abs(left.get(key, 0.0) - right.get(key, 0.0)) for key in keys)
    return fsum(differences) / total


def occupancy_w1(minutes, left_counts, right_counts):
    """W1 in minutes between normalized occupancy profiles on a common regular clock.

    Each count weights its minute of day. Use identical binning and coverage
    for all methods. The day is linear (no midnight wrap). Empty profiles or
    either zero daily total give an undefined distance. Missing counts require
    an explicit upstream coverage policy.
    """
    minutes = [_nonnegative(value, "minute of day") for value in minutes]
    left = [_nonnegative(value, "occupancy") for value in left_counts]
    right = [_nonnegative(value, "occupancy") for value in right_counts]
    if len(left) != len(minutes) or len(right) != len(minutes):
        raise ValueError("Both profiles must include every minute on the common grid")
    deltas = [b - a for a, b in zip(minutes, minutes[1:])]
    if any(t >= 1440 for t in minutes) or any(
        d <= 0 or not isclose(d, deltas[0], rel_tol=1e-10) for d in deltas
    ):
        raise ValueError("Use a strictly increasing, regular minute-of-day grid within [0, 1440)")
    left_mass, right_mass = fsum(left), fsum(right)
    if not left_mass or not right_mass:
        return None
    # On the interval [t_i, t_(i+1)), both empirical CDFs are constant.
    left_cdf = right_cdf = 0.0
    areas = []
    for a, b, delta in zip(left, right, deltas):
        left_cdf += a / left_mass
        right_cdf += b / right_mass
        areas.append(delta * abs(left_cdf - right_cdf))
    return fsum(areas)


def _km_steps(sample, horizon_min):
    counts = defaultdict(lambda: [0, 0])  # [departures, observed stays] by time
    at_risk = 0
    for duration, event_observed in sample:
        duration = _nonnegative(duration, "observed duration")
        if not isinstance(event_observed, bool):
            raise ValueError("event_observed must be True for a departure or False for right censoring")
        counts[duration][0] += event_observed
        counts[duration][1] += 1
        at_risk += 1
    if not at_risk:
        return None
    survival = 1.0
    steps = {0.0: survival}
    for t in sorted(counts):
        if t >= horizon_min:
            return steps
        departures, observed = counts[t]
        # All subjects censored at t still count in the risk set for events at t.
        if departures:
            survival *= (at_risk - departures) / at_risk
            steps[t] = survival
        at_risk -= observed
    # A positive last survival would require extrapolating past follow-up.
    return steps if survival == 0 else None


def restricted_dwell_w1(left, right, *, horizon_min):
    """Integral |S_left(t) - S_right(t)| dt in minutes up to the supplied horizon.

    Each sample contains (observed_minutes, event_observed) pairs for one place
    type. Include known starts and observed or right-censored ends. Handle
    left-censored starts upstream. The Kaplan–Meier interpretation assumes
    noninformative right censoring. Set and report the same positive horizon
    for all methods being compared. Return None if either sample is empty or
    its follow-up ends before the horizon with positive remaining survival.
    """
    horizon_min = _nonnegative(horizon_min, "horizon_min")
    if not horizon_min:
        raise ValueError("horizon_min must be positive")
    left_steps, right_steps = _km_steps(left, horizon_min), _km_steps(right, horizon_min)
    if left_steps is None or right_steps is None:
        return None
    knots = sorted(left_steps.keys() | right_steps.keys() | {horizon_min})
    left_survival = right_survival = 1.0
    areas = []
    for start, end in zip(knots, knots[1:]):
        left_survival = left_steps.get(start, left_survival)
        right_survival = right_steps.get(start, right_survival)
        areas.append(abs(left_survival - right_survival) * (end - start))
    return fsum(areas)
