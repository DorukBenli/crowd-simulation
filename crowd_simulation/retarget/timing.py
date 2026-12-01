"""Empirical timing distances for complete dwell vectors from one motif, in minutes."""

from math import fsum, hypot, isclose, isfinite
from numbers import Real
from operator import mul
from random import Random


def _matrix(rows, name, *, durations=True):
    result = []
    for row in rows:
        try:
            values = tuple(row)
        except TypeError as exc:
            raise ValueError(f"{name} must contain vectors") from exc
        if not values or (result and len(values) != len(result[0])):
            raise ValueError(f"{name} must contain nonempty vectors of equal dimension")
        for value in values:
            if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value):
                raise ValueError(f"{name} must contain finite numbers")
            if durations and value < 0:
                raise ValueError(f"{name} must contain nonnegative dwell times")
        result.append(tuple(map(float, values)))
    if not result:
        raise ValueError(f"{name} must contain at least one vector")
    return result


def _samples(left, right):
    left = _matrix(left, "left sample")
    right = _matrix(right, "right sample")
    if len(left[0]) != len(right[0]):
        raise ValueError("The two samples must have the same dimension")
    return left, right


def _empirical_w1(left, right):
    """Integrate the difference of equally weighted empirical quantile functions."""
    left = sorted(left)
    right = sorted(right)
    n, m = len(left), len(right)
    if n == m:
        return fsum(abs(a - b) for a, b in zip(left, right)) / n

    # Each left observation has mass m/(n*m), each right observation n/(n*m).
    # Walk the quantile breakpoints using integer masses so ties align exactly.
    i = j = previous = 0
    total = 0.0
    while i < n and j < m:
        left_end = (i + 1) * m
        right_end = (j + 1) * n
        end = min(left_end, right_end)
        total += (end - previous) * abs(left[i] - right[j])
        if end == left_end:
            i += 1
        if end == right_end:
            j += 1
        previous = end
    return total / (n * m)


def marginal_w1(left, right):
    """Return exact empirical W1 (minutes) for each aligned stop independently."""
    left, right = _samples(left, right)
    return tuple(_empirical_w1(x, y) for x, y in zip(zip(*left), zip(*right)))


def unit_directions(dimension, *, count=500, seed=0):
    """Sample uniform unit-sphere directions once for all comparisons of this dimension."""
    for value, name in ((dimension, "dimension"), (count, "count")):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")
    rng = Random(seed)
    directions = []
    while len(directions) < count:
        vector = tuple(rng.gauss(0, 1) for _ in range(dimension))
        norm = hypot(*vector)
        if norm > 0:
            directions.append(tuple(value / norm for value in vector))
    return tuple(directions)


def sliced_w1(left, right, directions):
    """Mean projected W1 in minutes, using the same unit directions for both samples."""
    left, right = _samples(left, right)
    directions = _matrix(directions, "directions", durations=False)
    if len(directions[0]) != len(left[0]):
        raise ValueError("Directions must match the sample dimension")
    distances = []
    for direction in directions:
        if not isclose(hypot(*direction), 1.0, rel_tol=1e-10):
            raise ValueError("Directions must have unit norm")
        x = (sum(map(mul, row, direction)) for row in left)
        y = (sum(map(mul, row, direction)) for row in right)
        distances.append(_empirical_w1(x, y))
    return fsum(distances) / len(directions)


def shuffle_stop(rows, stop, *, seed):
    """Permute one zero-based stop within this stratum. Return new complete dwell vectors.

    The caller groups by motif and any other conditioning variables before calling.
    Each stop retains its marginal distribution. Ties and fixed points are allowed.
    """
    rows = _matrix(rows, "sample")
    if isinstance(stop, bool) or not isinstance(stop, int) or not 0 <= stop < len(rows[0]):
        raise ValueError("stop must be a zero-based index within the dwell vector")
    shuffled = [row[stop] for row in rows]
    Random(seed).shuffle(shuffled)
    return [
        row[:stop] + (value,) + row[stop + 1:]
        for row, value in zip(rows, shuffled)
    ]
