"""Build the standalone campus destination viewer with the trained denoiser embedded."""

import argparse
import json
from pathlib import Path
import re

import numpy as np
import torch

from .campus_diffusion import CHECKPOINT, LANDMARKS, VIEWER, load_model
from .campus_trajectories import CampusGraph, is_walkable_path, resample, turns
from .campus_walkways import load_viewer_mask
from .trajectory_diffusion import _frame, _residuals


def prepare_trip(model, bank):
    options = torch.tensor(np.stack([resample(p, model.window) for p in bank]))
    guide = options[:1]
    shape, distance = _residuals(guide)
    _, direction, normal = _frame(guide[:, 0], guide[:, -1])
    delta = (options[:, 1:-1] - guide[:, 1:-1]) / distance
    offsets = torch.stack(((delta * direction).sum(-1), (delta * normal).sum(-1)), dim=-1)
    return {
        "guide": guide[0].tolist(), "shape": shape.flatten().tolist(),
        "distanceFeature": ((distance.log() - model.log_distance_mean) / model.log_distance_scale).clamp(-4, 4).item(),
        "options": ((offsets - model.residual_mean) / model.residual_scale).flatten(1).tolist(),
        "paths": [turns(p).tolist() for p in bank],
    }


def sampler_parameters(model):
    ticks = torch.linspace(model.diffusion_steps, 0, 17).round().long()
    steps = []
    for t, prev in zip(ticks, ticks[1:]):
        angles = t / model.diffusion_steps * model.frequencies
        steps.append(dict(time=torch.cat([angles.sin(), angles.cos()]).tolist(),
                          alpha=model.alpha_bar[t].item(), next=model.alpha_bar[prev].item(),
                          guided=bool(prev < model.diffusion_steps / 2)))
    return dict(steps=steps, mean=model.residual_mean.flatten().tolist(),
                scale=model.residual_scale.flatten().tolist(),
                layers=[dict(w=layer.weight.detach().tolist(), b=layer.bias.detach().tolist())
                        for layer in model.denoiser if isinstance(layer, torch.nn.Linear)])


def build(output):
    mask = load_viewer_mask(VIEWER)
    model, saved = load_model(CHECKPOINT, mask)
    graph = CampusGraph(mask)
    meta = saved["map_training"]
    landmarks = list(LANDMARKS.items())
    destinations = [dict(name=label.split(" to ")[1], xy=end) for label, (_, end) in landmarks]
    origins = []
    for index, (label, (start, _)) in enumerate(landmarks):
        trips = []
        for dest_index, dest in enumerate(destinations):
            bank = graph.bank(start, dest["xy"], count=meta["bank_size"], seed=meta["seed"])
            if not all(is_walkable_path(mask, p) for p in bank):
                raise ValueError("Invalid route geometry in destination viewer")
            trips.append(prepare_trip(model, bank))
            if index == dest_index:
                observation = bank[0][len(bank[0]) // 3].tolist()
        origins.append(dict(name=label.split(" to ")[0], xy=start, observation=observation, trips=trips))
    payload = dict(model=sampler_parameters(model), origins=origins, destinations=destinations,
                   size=list(mask.shape[::-1]))
    base = re.search(r'<img id="base"[^>]* src="(data:image/[^"]+)"', VIEWER.read_text(encoding="utf-8"))
    if base is None:
        raise ValueError("Missing campus base map")
    template = Path(__file__).with_name("destination_viewer.html").read_text(encoding="utf-8")
    sampler = Path(__file__).with_name("destination_sampler.js").read_text(encoding="utf-8")
    html = template.replace("__SAMPLER__", sampler).replace("__BASEMAP__", base[1]).replace(
        "__PAYLOAD__", json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=VIEWER.with_name("campus-destination-inference.html"))
    args = parser.parse_args()
    build(args.output)
    print(args.output)
