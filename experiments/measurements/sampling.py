"""Count-based sampling of motif windows, independent of the device bootstrap."""
import hashlib
import json

import numpy as np
from scipy.special import rel_entr


def _integer_counts(counts):
    x = np.asarray(counts)
    if x.ndim != 1 or not np.isfinite(x).all() or (x < 0).any():
        raise ValueError("expected a vector of finite nonnegative counts")
    rounded = np.rint(x)
    if np.any(np.abs(x - rounded) > 1e-8):
        raise ValueError("fractional weights are not window counts")
    return rounded.astype(np.int64)


def count_vector(counts, support):
    """Map to the frozen vocabulary, retaining a final column for all unseen keys."""
    index = {key: i for i, key in enumerate(support)}
    if len(index) != len(support) or "__OOV__" in index:
        raise ValueError("expected unique categories without the reserved OOV key")
    out = np.zeros(len(index) + 1, dtype=np.int64)
    for key, value in zip(counts, _integer_counts(list(counts.values()))):
        out[index.get(key, len(index))] += value
    return out


def positive_integer(value):
    """Accept Python and NumPy sample sizes, excluding boolean flags."""
    return (isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))
            and int(value) > 0)


def subsamples(counts, n, repeats, rng):
    """Each row draws n windows without replacement from the original histogram."""
    if not positive_integer(n) or not positive_integer(repeats):
        raise ValueError("n and repeats must be positive integers")
    n, repeats = int(n), int(repeats)
    counts = _integer_counts(counts)
    total = counts.sum()
    if total < n:
        raise ValueError("insufficient windows for the specified comparison")
    if total == n:
        return np.broadcast_to(counts, (repeats, counts.size))
    return rng.multivariate_hypergeometric(counts, n, size=repeats)


def _stream_label(value):
    if isinstance(value, np.integer):
        return int(value)
    raise TypeError(f"Unsupported stream label of type {type(value).__name__}")


def point_samples(counts, n, repeats, seed, *labels):
    """Stable, order-independent stream for a distribution in one comparison."""
    key = json.dumps([seed, *labels], separators=(",", ":"), default=_stream_label).encode()
    stream = int.from_bytes(hashlib.sha256(key).digest()[:16], "little")
    return subsamples(counts, n, repeats, np.random.default_rng(stream))


def jsd_rows(left, right, smoothing=1e-6):
    """Base-2 JSD per row, preserving even jointly empty support columns."""
    x, y = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    if (x.ndim != 2 or x.shape != y.shape or not np.isfinite(smoothing) or smoothing < 0
            or not np.isfinite(x).all() or not np.isfinite(y).all() or (x < 0).any() or (y < 0).any()):
        raise ValueError("expected aligned nonnegative sample matrices and smoothing")
    sx, sy = x.sum(axis=1, keepdims=True), y.sum(axis=1, keepdims=True)
    if (sx <= 0).any() or (sy <= 0).any():
        raise ValueError("empty distribution")
    p, q = x / sx + smoothing, y / sy + smoothing
    mid = (p + q) * 0.5
    divergence = (rel_entr(p, mid) + rel_entr(q, mid)).sum(axis=1)
    return np.clip(divergence / (2 * np.log(2) * (1 + x.shape[1] * smoothing)), 0, 1)
