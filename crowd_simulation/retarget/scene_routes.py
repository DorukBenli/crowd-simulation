"""World-space routes on the triangulated outdoor surface in the corrected Sabancı campus."""

from hashlib import sha256
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

from .campus_trajectories import CampusGraph, resample


ASSETS = Path(__file__).with_name("models")
MESH = ASSETS / "corrected-walkmesh.npz"
WINDOW = 20
OPTIONS = 4


class SceneGraph(CampusGraph):
    """Reuse the existing two-tree route bank on actual triangle edges in metres."""

    def __init__(self, filename=MESH):
        with np.load(filename, allow_pickle=False) as mesh:
            xyz, faces = mesh["xyz"], mesh["faces"]
            self.anchors = dict(zip(mesh["names"].tolist(), mesh["anchors"][:, :2]))
        if np.ptp(xyz[:, 2]) > 1e-5:
            raise ValueError("This outdoor model requires a single planar walkmesh.")
        self.z = float(xyz[0, 2])
        self.signature = sha256(xyz.tobytes() + faces.tobytes()).hexdigest()
        self.xy, inverse = np.unique(xyz[:, :2], axis=0, return_inverse=True)
        self.faces = inverse[faces]
        self.ids = {tuple(p): i for i, p in enumerate(self.xy)}
        tri = self.xy[self.faces].astype(np.float64)
        a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        area = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
        self.faces = self.faces[np.abs(area) > 1e-10]
        sides = np.concatenate([self.faces[:, [0, 1]], self.faces[:, [1, 2]], self.faces[:, [2, 0]]])
        edges = np.unique(np.sort(sides, axis=1), axis=0)
        lengths = np.linalg.norm(self.xy[edges[:, 1]] - self.xy[edges[:, 0]], axis=1)
        half = csr_matrix((lengths, edges.T), shape=(len(self.xy),) * 2)
        self.edges = half + half.T
        _, self.labels = connected_components(self.edges, directed=False)
        self.main_nodes = np.flatnonzero(self.labels == np.bincount(self.labels).argmax())
        # Index triangle bounding boxes once for arbitrary starts and raw-curve validation.
        self.bins = {}
        tri = self.xy[self.faces].astype(np.float64)
        self.tri = tri
        for i, (low, high) in enumerate(zip(np.floor(tri.min(1) / 16).astype(int),
                                             np.floor(tri.max(1) / 16).astype(int))):
            for x in range(low[0], high[0] + 1):
                for y in range(low[1], high[1] + 1):
                    self.bins.setdefault((x, y), []).append(i)
        self.bins = {k: np.array(v) for k, v in self.bins.items()}

    def _node(self, point):
        return self.ids[tuple(point)]

    def containing_faces(self, point):
        point = np.asarray(point, dtype=float)
        if point.shape != (2,) or not np.isfinite(point).all():
            raise ValueError("Expected two finite world coordinates in metres.")
        ids = self.bins.get(tuple(np.floor(point / 16).astype(int)))
        if ids is None:
            return np.empty(0, dtype=int)
        tri = self.tri[ids]
        sides = np.roll(tri, -1, axis=1) - tri
        delta = point - tri
        cross = sides[:, :, 0] * delta[:, :, 1] - sides[:, :, 1] * delta[:, :, 0]
        inside = (cross.min(1) >= 0) | (cross.max(1) <= 0)
        # Blender and the sampled model waypoints use float32. A point on a
        # boundary can round a few micrometres to the other side of its edge.
        along = np.clip((delta * sides).sum(2) / (sides * sides).sum(2), 0, 1)
        distance_sq = ((delta - sides * along[:, :, None]) ** 2).sum(2).min(1)
        return ids[inside | (distance_sq <= (5e-5) ** 2)]

    def anchor_node(self, point, containing):
        if not len(containing):
            raise ValueError(f"Point {point} lies outside the corrected outdoor walkmesh.")
        vertices = np.unique(self.faces[containing])
        main = vertices[np.isin(vertices, self.main_nodes)]
        vertices = main if len(main) else vertices
        return vertices[np.linalg.norm(self.xy[vertices] - point, axis=1).argmin()]

    def world_bank(self, start, goal, seed=17):
        start, goal = [np.asarray(p, dtype=float) for p in (start, goal)]
        if np.array_equal(start, goal):
            raise ValueError("Choose distinct start and goal coordinates.")
        source_faces, goal_faces = (self.containing_faces(p) for p in (start, goal))
        if np.intersect1d(source_faces, goal_faces).size:
            return [np.vstack([start, goal])]
        a, b = self.anchor_node(start, source_faces), self.anchor_node(goal, goal_faces)
        if a == b:
            paths = [self.xy[[a]]]
        else:
            paths = self.bank(self.xy[a], self.xy[b], count=OPTIONS, seed=seed)
        result = []
        for path in paths:
            line = np.vstack([start, path, goal])
            result.append(line[np.r_[True, (np.diff(line, axis=0) != 0).any(axis=1)]])
        return result

    def xyz(self, path):
        return np.column_stack([path, np.full(len(path), self.z)])


def event_features(paths, center, radius=16., strength=1.):
    """Route detour and fraction of arclength inside a circular congestion event."""
    center = np.asarray(center, dtype=float)
    if center.shape != (2,) or not np.isfinite(center).all() or not np.isfinite([radius, strength]).all():
        raise ValueError("Expected finite event geometry and strength.")
    if radius <= 0 or not 0 <= strength <= 1:
        raise ValueError("Event radius must be positive and strength must lie in [0, 1].")
    lengths, exposure = [], []
    for path in paths:
        start, delta = path[:-1] - center, np.diff(path, axis=0)
        segment = np.linalg.norm(delta, axis=1)
        good = segment > 0
        direction = delta[good] / segment[good, None]
        start, segment = start[good], segment[good]
        along = -(start * direction).sum(1)
        perpendicular_sq = np.maximum(0., (start ** 2).sum(1) - along ** 2)
        half = np.sqrt(np.maximum(0., radius ** 2 - perpendicular_sq))
        inside = np.maximum(0., np.minimum(segment, along + half) - np.maximum(0., along - half))
        lengths.append(segment.sum())
        exposure.append(inside.sum())
    lengths = np.array(lengths)
    return np.column_stack([lengths / lengths.min() - 1, np.asarray(exposure) / (2 * radius),
                            np.full(len(paths), strength)]).astype(np.float32)


def pack_bank(paths):
    shapes = np.stack([resample(p, WINDOW) for p in paths])
    return np.pad(shapes, ((0, OPTIONS-len(paths)), (0, 0), (0, 0)), mode="edge")
