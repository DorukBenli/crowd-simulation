"""Route between (x, y) pixel centres on a Boolean walkable-area mask."""

from heapq import heappop, heappush
from math import ceil, floor, inf, isfinite, sqrt

import numpy as np
from scipy.ndimage import label


DIAGONAL = sqrt(2.0)


def _mask(mask):
    mask = np.asarray(mask)
    if mask.ndim != 2 or mask.dtype != bool or not all(mask.shape):
        raise ValueError("expected a nonempty two-dimensional Boolean mask")
    return mask


def components(mask):
    """Return integer labels and their pixel counts. Zero is reserved for background."""
    # A permitted diagonal always has an equivalent two-step cardinal connection.
    labels, count = label(_mask(mask))
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    sizes[0] = 0
    return labels, sizes


def snap(mask, xy, radius):
    """Nearest walkable pixel within a Euclidean radius; ties prefer lower y then x."""
    mask = _mask(mask)
    x, y = xy
    if not all(isfinite(v) for v in (x, y, radius)) or radius < 0:
        raise ValueError("expected finite coordinates and a nonnegative finite radius")
    h, w = mask.shape
    left, right = max(0, ceil(x - radius)), min(w - 1, floor(x + radius))
    top, bottom = max(0, ceil(y - radius)), min(h - 1, floor(y + radius))
    if left > right or top > bottom:
        return None
    rows, cols = np.nonzero(mask[top:bottom + 1, left:right + 1])
    if not len(rows):
        return None
    squared = (rows + (top - y)) ** 2 + (cols + (left - x)) ** 2
    nearest = squared.argmin()
    if squared[nearest] > radius * radius:
        return None
    return int(cols[nearest] + left), int(rows[nearest] + top)


def route(mask, start_xy, end_xy, *, snap_radius=0):
    """Shortest valid eight-way path including snapped endpoints, or [] if unreachable.

    Travel costs are in drawing pixels. Both cardinal neighbours must be open
    before moving diagonally; two walkways touching only at a corner stay separate.
    """
    mask = _mask(mask)
    start = snap(mask, start_xy, snap_radius)
    end = snap(mask, end_xy, snap_radius)
    if start is None or end is None:
        return []
    if start == end:
        return [start]

    padded = np.zeros((mask.shape[0] + 2, mask.shape[1] + 2), dtype=bool)
    padded[1:-1, 1:-1] = mask
    grid = memoryview(padded).cast("B")
    stride = padded.shape[1]
    origin = (start[1] + 1) * stride + start[0] + 1
    goal = (end[1] + 1) * stride + end[0] + 1
    best = {origin: 0.0}
    parent = {}
    queue = [(0.0, 0.0, origin)]
    moves = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
    while queue:
        _, neg_cost, current = heappop(queue)
        if -neg_cost != best[current]:
            continue
        if current == goal:
            path = []
            while current != origin:
                y, x = divmod(current, stride)
                path.append((x - 1, y - 1))
                current = parent[current]
            path.append(start)
            return path[::-1]
        for dx, dy in moves:
            vertical = dy * stride
            nxt = current + dx + vertical
            if not grid[nxt]:
                continue
            if dx and dy and not (grid[current + dx] and grid[current + vertical]):
                continue
            distance = -neg_cost + (DIAGONAL if dx and dy else 1.0)
            if distance >= best.get(nxt, inf):
                continue
            best[nxt] = distance
            parent[nxt] = current
            y, x = divmod(nxt, stride)
            rx, ry = abs(x - 1 - end[0]), abs(y - 1 - end[1])
            remaining = max(rx, ry) + (DIAGONAL - 1) * min(rx, ry)
            heappush(queue, (distance + remaining, -distance, nxt))
    return []
