"""Build reproducible synthetic route-choice examples from the corrected walkmesh."""

import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np

from .scene_routes import OPTIONS, SceneGraph, event_features, pack_bank


def make_data(output, counts=(512, 64, 96), seed=317):
    scene = SceneGraph()
    rng = np.random.default_rng(seed)
    used = set()
    shapes, features, valid, splits, node_pairs, bank_ms = [], [], [], [], [], []
    for split, count in enumerate(counts):
        for _ in range(count):
            while True:
                a, b = rng.choice(scene.main_nodes, 2, replace=False)
                pair = tuple(sorted((int(a), int(b))))
                if pair not in used and np.linalg.norm(scene.xy[a] - scene.xy[b]) >= 40:
                    used.add(pair)
                    break
            t = perf_counter()
            paths = scene.bank(scene.xy[a], scene.xy[b], count=OPTIONS)
            bank_ms.append((perf_counter() - t) * 1000)
            for path in paths:
                nodes = [scene._node(p) for p in path]
                if nodes[0] != a or nodes[-1] != b or not np.all(scene.edges[nodes[:-1], nodes[1:]].A1 > 0):
                    raise ValueError("A generated path failed the mesh edge or endpoint check.")
            packed = pack_bank(paths)
            scenarios = []
            # Identical endpoints and options across ordinary and three congested conditions.
            for strength in (0., .5, 1., 1.):
                route = int(rng.integers(len(paths)))
                center = packed[route, rng.integers(4, 16)]
                attrs = event_features(paths, center, radius=rng.uniform(9, 28), strength=strength)
                scenarios.append(np.pad(attrs, ((0, OPTIONS-len(paths)), (0, 0)), mode="edge"))
            node_pairs.append((a, b))
            shapes.append(packed)
            features.append(scenarios)
            valid.append(np.arange(OPTIONS) < len(paths))
            splits.append(split)
        print(f"Prepared {count} pairs for split {split}", flush=True)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output, shapes=shapes, features=features, valid=valid, split=splits,
                        pairs=node_pairs, mesh_hash=scene.signature, bank_ms=bank_ms, seed=seed)
    print("Bank size distribution", dict(Counter(np.sum(valid, axis=1))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    make_data(parser.parse_args().output)
