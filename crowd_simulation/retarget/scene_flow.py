"""Conditional flow matching for 20-waypoint outdoor paths on the corrected campus."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .scene_routes import ASSETS, SceneGraph, event_features, pack_bank


CHECKPOINT = ASSETS / "corrected-campus-flow.pt"


class SceneFlow(nn.Module):
    """Velocity field for a Gaussian-to-route flow with learned scenario-dependent mode weights."""

    def __init__(self):
        super().__init__()
        self.scorer = nn.Sequential(nn.Linear(3, 48), nn.SiLU(), nn.Linear(48, 48),
                                    nn.SiLU(), nn.Linear(48, 1))

    def log_weights(self, features, valid):
        detour, exposure, strength = features.unbind(-1)
        attrs = torch.stack([detour, exposure * strength, strength], dim=-1)
        return self.scorer(attrs).squeeze(-1).masked_fill(~valid, -torch.inf)

    @staticmethod
    def coordinates(shapes, valid):
        # Interior waypoint offsets from the first route. Use one isotropic scale per OD
        # so the Gaussian bridge is independent of world origin, unit and orientation.
        delta = (shapes[:, :, 1:-1] - shapes[:, :1, 1:-1]).flatten(2)
        scale = (delta.norm(dim=-1).masked_fill(~valid, 0).amax(1) / 4).clamp_min(.01)
        return delta / scale[:, None, None], scale

    @staticmethod
    def velocity(x, t, options, logits):
        # For x(t)=(1-t)*noise+t*route, Bayes' rule gives the conditional mean
        # target. Its difference from x divided by (1-t) is the marginal velocity.
        variance = (1 - t).square()
        error = (x[:, None] - t[:, :, None] * options).square().sum(-1)
        weights = (logits - .5 * error / variance).softmax(1)
        endpoint = (weights[:, :, None] * options).sum(1)
        return (endpoint - x) / (1 - t)

    @torch.inference_mode()
    def draw(self, shapes, features, valid, *, draws, steps, seed):
        if steps < 1 or draws < 1:
            raise ValueError("steps and draws must be positive")
        options, scale = self.coordinates(shapes, valid)
        logits = self.log_weights(features, valid).repeat_interleave(draws, 0)
        options = options.repeat_interleave(draws, 0)
        gen = torch.Generator(device=shapes.device).manual_seed(seed)
        x = torch.randn((len(options), options.shape[-1]), device=shapes.device, generator=gen)
        for step in range(steps):
            t = x.new_full((len(x), 1), step / steps)
            x = x + self.velocity(x, t, options, logits) / steps
        raw = shapes[:, :1].expand(-1, draws, -1, -1).clone()
        raw[:, :, 1:-1] += x.reshape_as(raw[:, :, 1:-1]) * scale[:, None, None, None]
        return raw


def nearest(raw, shapes, valid):
    error = (raw[:, :, None] - shapes[:, None]).norm(dim=-1).mean(-1)
    return error.masked_fill(~valid[:, None], torch.inf).min(-1)


def load_flow(scene, checkpoint=CHECKPOINT, device="cpu"):
    saved = torch.load(checkpoint, map_location=device, weights_only=True)
    if saved["format"] != 1 or scene.signature != saved["mesh_hash"]:
        raise ValueError("Checkpoint requires its matching corrected campus walkmesh.")
    model = SceneFlow().to(device)
    model.load_state_dict(saved["state_dict"])
    return model.eval(), saved["steps"]


def predict(scene, model, steps, start, goal, *, center=(0., 0.), radius=16., strength=0., seed=73,
            bank=None):
    """Use bank only for the same endpoints and static geometry, e.g. after a congestion update."""
    bank = scene.world_bank(start, goal) if bank is None else bank
    if any(not np.array_equal(p[0], start) or not np.array_equal(p[-1], goal) for p in bank):
        raise ValueError("Cached bank endpoints differ from this request.")
    shapes = pack_bank(bank)
    features = event_features(bank, center, radius, strength)
    features = np.pad(features, ((0, len(shapes)-len(bank)), (0, 0)), mode="edge")
    device = next(model.parameters()).device
    options, attrs, valid = [torch.as_tensor(v, device=device)[None] for v in
                             (shapes, features, np.arange(len(shapes)) < len(bank))]
    raw = model.draw(options, attrs, valid, draws=1, steps=steps, seed=seed)
    index = int(nearest(raw, options, valid).indices.item())
    return {"units": "metres", "seed": seed, "route_index": index, "options": len(bank),
            "raw_xyz": scene.xyz(raw[0, 0].cpu().numpy()).tolist(),
            "trajectory_xyz": scene.xyz(bank[index]).tolist()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", nargs=2, type=float, required=True)
    parser.add_argument("--goal", nargs=2, type=float, required=True)
    parser.add_argument("--center", nargs=2, type=float, default=[0., 0.])
    parser.add_argument("--strength", type=float, default=0.)
    parser.add_argument("--radius", type=float, default=16.)
    parser.add_argument("--seed", type=int, default=73)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    scene = SceneGraph()
    model, steps = load_flow(scene)
    result = predict(scene, model, steps, args.start, args.goal, center=args.center,
                     radius=args.radius, strength=args.strength, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result), encoding="utf8")


if __name__ == "__main__":
    main()
