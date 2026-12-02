"""Check raw and executed geometry on the mesh under the first full-strength held-out event."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from .campus_trajectories import resample
from .scene_flow import load_flow, nearest
from .scene_routes import ASSETS, SceneGraph
from .train_scene_flow import ddim_draw
from .trajectory_diffusion import CampusBridgeDiffusion


@torch.inference_mode()
def audit(filename, benchmark):
    torch.set_num_threads(1)
    scene = SceneGraph()
    flow, steps = load_flow(scene)
    report = json.loads(benchmark.read_text(encoding="utf8"))
    old = torch.load(ASSETS / "campus-walkways.pt", weights_only=True)
    ddim = CampusBridgeDiffusion(old["window"]).eval()
    ddim.load_state_dict(old["model_state_dict"])
    records = {"flow": [], "existing_ddim": []}
    with np.load(filename) as data:
        for n, row in enumerate(np.flatnonzero(data["split"] == 2)):
            shapes, attrs, valid = [torch.from_numpy(v[None]) for v in
                                    (data["shapes"][row], data["features"][row, 2], data["valid"][row])]
            a, b = data["pairs"][row]
            bank = scene.bank(scene.xy[a], scene.xy[b])
            seed = 2003 + 4*n
            draws = dict(flow=flow.draw(shapes, attrs, valid, draws=1, steps=steps, seed=seed),
                         existing_ddim=ddim_draw(ddim, shapes, report["baseline_pixels_per_m"], 1, seed))
            for name, raw in draws.items():
                idx = nearest(raw, shapes, valid).indices.item()
                fractions = []
                for path in (raw[0, 0].numpy(), bank[idx]):
                    points = resample(path, 64)
                    fractions.append(np.mean([bool(len(scene.containing_faces(p))) for p in points]))
                records[name].append(fractions)
    return {name: dict(zip(("raw_on_mesh_fraction", "executed_on_mesh_fraction"),
                            np.mean(values, axis=0).tolist())) for name, values in records.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("benchmark", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.data, args.benchmark), indent=2))
