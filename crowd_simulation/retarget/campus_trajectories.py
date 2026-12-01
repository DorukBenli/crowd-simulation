"""Legal route alternatives and diffusion-curve projection on a campus pixel mask."""

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from .walkway_graph import DIAGONAL, components


def turns(path):
    """Keep endpoints and changes of direction in an eight-way pixel polyline."""
    path = np.asarray(path)
    if len(path) < 3:
        return path
    direction = np.sign(np.diff(path, axis=0))
    keep = np.any(direction[1:] != direction[:-1], axis=1)
    return path[np.r_[True, keep, True]]


def resample(path, steps=20):
    """Equal-arclength XY samples for model input. Keep the full polyline for execution."""
    path = np.asarray(path, dtype=np.float64)
    if steps < 2 or path.ndim != 2 or path.shape[1] != 2 or not len(path) or not np.isfinite(path).all():
        raise ValueError("expected a finite nonempty XY path and at least two output samples")
    distance = np.r_[0., np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    if distance[-1] == 0:
        return np.repeat(path[:1], steps, axis=0).astype(np.float32)
    query = np.linspace(0., distance[-1], steps)
    return np.column_stack([np.interp(query, distance, axis) for axis in path.T]).astype(np.float32)


def project(draws, bank):
    """Nearest bank route for each draw by mean Euclidean distance at equal path fractions."""
    draws = np.asarray(draws)
    if draws.ndim < 2 or draws.shape[-1] != 2 or not np.isfinite(draws).all() or not len(bank):
        raise ValueError("expected finite XY draws and at least one bank route")
    options = np.stack([resample(path, draws.shape[-2]) for path in bank])
    errors = np.linalg.norm(draws[..., None, :, :] - options, axis=-1).mean(axis=-1)
    return errors.argmin(axis=-1), errors.min(axis=-1)


def is_walkable_path(mask, path):
    """Check every covered pixel and diagonal corner of a dense or turn-compressed path."""
    mask = np.asarray(mask)
    path = np.asarray(path)
    if (path.ndim != 2 or path.shape[1] != 2 or not len(path) or
            not np.issubdtype(path.dtype, np.integer) or mask.ndim != 2 or mask.dtype != bool):
        return False
    if (path < 0).any() or (path >= mask.shape[::-1]).any():
        return False
    path = path.astype(np.int64, copy=False)
    if not mask[path[:, 1], path[:, 0]].all():
        return False
    delta = np.diff(path, axis=0)
    steps = np.abs(delta).max(axis=1)
    diagonal = (delta != 0).all(axis=1)
    if (np.abs(delta[diagonal, 0]) != np.abs(delta[diagonal, 1])).any():
        return False
    if (steps > 1).any():
        # Expand straight eight-way runs so a display simplification cannot jump a gap.
        starts = np.repeat(path[:-1], steps, axis=0)
        offsets = np.arange(len(starts)) - np.repeat(np.cumsum(steps) - steps, steps)
        path = np.vstack((starts + offsets[:, None] * np.repeat(np.sign(delta), steps, axis=0), path[-1]))
        if not mask[path[:, 1], path[:, 0]].all():
            return False
        diagonal = (np.diff(path, axis=0) != 0).all(axis=1)
    a, b = path[:-1][diagonal], path[1:][diagonal]
    return bool(mask[a[:, 1], b[:, 0]].all() and mask[b[:, 1], a[:, 0]].all())


def _branch(parents, source, via):
    nodes = [via]
    while nodes[-1] != source:
        nodes.append(int(parents[nodes[-1]]))
    return nodes


class CampusGraph:
    """Eight-way pixel graph. Edge costs are geometric lengths in map pixels."""

    def __init__(self, mask):
        mask = np.asarray(mask)
        labels, sizes = components(mask)
        if not mask.any():
            raise ValueError("campus mask has no walkable pixels")
        yy, xx = np.nonzero(mask)
        self.xy = np.column_stack((xx, yy)).astype(np.int32)
        self.main_nodes = np.flatnonzero(labels[yy, xx] == sizes.argmax())
        ids = np.full(mask.shape, -1, dtype=np.int32)
        ids[yy, xx] = np.arange(len(xx), dtype=np.int32)
        self.ids = ids
        a, b, c, d = ids[:-1, :-1], ids[:-1, 1:], ids[1:, :-1], ids[1:, 1:]
        rows, cols, lengths = [], [], []
        for start, end, clearance, cost in [
            (ids[:, :-1], ids[:, 1:], True, 1.),
            (ids[:-1], ids[1:], True, 1.),
            (a, d, (b >= 0) & (c >= 0), DIAGONAL),
            (b, c, (a >= 0) & (d >= 0), DIAGONAL),
        ]:
            usable = (start >= 0) & (end >= 0) & clearance
            rows.append(start[usable])
            cols.append(end[usable])
            lengths.append(np.full(len(rows[-1]), cost))
        half = csr_matrix((np.concatenate(lengths), (np.concatenate(rows), np.concatenate(cols))),
                          shape=(len(xx), len(xx)))
        self.edges = half + half.T

    def sample_pairs(self, count, *, seed, exclude=(), min_chord=60):
        """Sample uniformly from largest-component pixels; enforce unique unordered ODs."""
        if count < 0 or not np.isfinite(min_chord) or min_chord < 0:
            raise ValueError("pair count and minimum chord must be nonnegative")
        used = {tuple(sorted((tuple(a), tuple(b)))) for a, b in exclude}
        rng = np.random.default_rng(seed)
        pairs = []
        for _ in range(max(1000, 100 * count)):
            if len(pairs) == count:
                return pairs
            a, b = self.xy[rng.choice(self.main_nodes, 2)]
            if np.array_equal(a, b) or np.linalg.norm(a - b) < min_chord:
                continue
            key = tuple(sorted((tuple(map(int, a)), tuple(map(int, b)))))
            if key not in used:
                used.add(key)
                pairs.append(key)
        raise ValueError("could not sample enough distinct connected pairs at this minimum chord")

    def _node(self, point):
        xy = np.asarray(point)
        if (xy.shape != (2,) or not np.issubdtype(xy.dtype, np.integer) or
                (xy < 0).any() or (xy >= self.ids.shape[::-1]).any()):
            raise ValueError("expected an integer pixel coordinate inside the mask")
        node = int(self.ids[xy[1], xy[0]])
        if node < 0:
            raise ValueError("endpoint is outside the walkable mask")
        return node

    def bank(self, start, end, *, count=4, seed=17):
        """Shortest path followed by up to count-1 separated, legal waypoint alternatives.

        Sample feasible intermediate pixels from a 1.5x shortest-distance budget.
        Use two shortest-path trees to join the legs, then discard loops and nearly
        identical proposals. A single corridor can legitimately yield one route.
        """
        if count < 1:
            raise ValueError("route count must be positive")
        a, b = self._node(start), self._node(end)
        if a == b:
            raise ValueError("route endpoints must be distinct")
        source, target = sorted((a, b))
        distance, parents = dijkstra(self.edges, indices=[source, target], return_predecessors=True)
        shortest = distance[0, target]
        if not np.isfinite(shortest):
            raise ValueError("endpoints are on disconnected walkable regions")
        direct = self.xy[_branch(parents[0], source, target)[::-1]]
        paths = [direct]
        if count > 1:
            rng = np.random.default_rng([seed, source, target])
            inside = ((distance[0] > .15 * shortest) & (distance[1] > .15 * shortest) &
                      (distance[0] + distance[1] <= 1.5 * shortest))
            eligible = np.flatnonzero(inside)
            selected = rng.choice(eligible, min(len(eligible), max(32, count * 8)), replace=False)
            options, shapes = [], []
            for via in selected:
                left = _branch(parents[0], source, int(via))[::-1]
                right = _branch(parents[1], target, int(via))[1:]
                # Remove an out-and-back to a cul-de-sac or other shared branch.
                overlap, li, ri = np.intersect1d(left, right, assume_unique=True, return_indices=True)
                if len(overlap):
                    k = li.argmin()
                    left, right = left[:li[k]+1], right[ri[k]+1:]
                path = self.xy[left + right]
                options.append(path)
                shapes.append(resample(path, 32))
            if shapes:
                shapes = np.stack(shapes)
                separation = np.linalg.norm(shapes - resample(direct, 32), axis=-1).mean(axis=1)
                while len(paths) < count:
                    index = int(separation.argmax())
                    if separation[index] < max(1., .018 * shortest):
                        break
                    paths.append(options[index])
                    separation = np.minimum(separation,
                                            np.linalg.norm(shapes - shapes[index], axis=-1).mean(axis=1))
        return paths if a == source else [path[::-1] for path in paths]
