"""Replay a congestion event mid-trip, export XYZ paths and time the actual local prediction API."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from .campus_trajectories import resample
from .scene_flow import load_flow, predict
from .scene_routes import SceneGraph, event_features
from .train_scene_flow import timing


def replay(output):
    torch.set_num_threads(1)
    scene = SceneGraph()
    model, steps = load_flow(scene)
    origin, goal = (scene.anchors[k] for k in ("ENTRY Main Gate", "04 Engineering"))
    initial = np.asarray(predict(scene, model, steps, origin, goal)["trajectory_xyz"])
    start = resample(initial[:, :2], 5)[1].astype(float)
    bank = scene.world_bank(start, goal)
    center = resample(bank[0], 20)[9]
    radius = 16.

    def draw(strength, cached=True):
        return predict(scene, model, steps, start, goal, center=center, radius=radius,
                       strength=strength, bank=bank if cached else None)

    before, after = draw(0.), draw(1.)
    exposure = event_features(bank, center, radius)[:, 1] * (2 * radius)
    for prediction in (before, after):
        prediction["in_zone_m"] = float(exposure[prediction["route_index"]])
        prediction["length_m"] = float(np.linalg.norm(np.diff(prediction["trajectory_xyz"], axis=0), axis=1).sum())
    metrics = {name: timing(lambda _: draw(1., cached), torch.device("cpu"), repeats=100)
               for name, cached in (("cached_geometry", True), ("fresh_geometry", False))}
    distance = np.r_[0., np.linalg.norm(np.diff(initial, axis=0), axis=1).cumsum()]
    prefix = np.vstack((initial[distance < distance[-1] / 4], scene.xyz(start[None])))
    demo = {"trip": "Main Gate to Engineering", "units": "metres", "mesh_hash": scene.signature,
            "director_event": {"type": "congestion", "center_xy": center.tolist(), "radius_m": radius,
                               "strength": 1.}, "travelled_xyz": prefix.tolist(),
            "ordinary": before, "congested": after, "cpu_single_agent_end_to_end": metrics}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(demo, indent=2), encoding="utf8")
    print(json.dumps({"ordinary_m_in_zone": before["in_zone_m"], "congested_m_in_zone": after["in_zone_m"],
                      "cpu_latency": metrics}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    replay(parser.parse_args().output)
