"""Trained flow inference and checked outdoor polylines. See assets.py for the bank."""
import base64, io, json, zlib, math, hashlib
from pathlib import Path
from functools import lru_cache
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

WINDOW, OPTIONS = 20, 4
# Original SceneFlow implementation, embedded for an offline Colab runtime.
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

class Routes18:
    def __init__(self, payload=None):
        if payload is None:
            payload = Path(__file__).with_name("routes.b64").read_text().strip()
        with np.load(io.BytesIO(zlib.decompress(base64.b64decode(payload))),allow_pickle=False) as raw:
            data = json.loads(raw["meta"].tobytes())
            self.net = SceneFlow()
            self.net.load_state_dict({k:torch.from_numpy(raw[k]) for k in self.net.state_dict()})
        self.net.eval().requires_grad_(False)
        self.names,self.steps,self.z = data["names"],data["steps"],data["z"]
        self.digest,self.mesh = data["sha256"],data["mesh"]
        self.vertices = np.array(data["vertices"])
        self.banks = {}
        for key, lines in data["legs"].items():
            i,j = key.split("-")
            bank = [self.vertices[v] for v in lines]
            self.banks[i,j] = bank
            self.banks[j,i] = [p[::-1].copy() for p in bank]
        self.xy = {i:p[0][0] for (i,j),p in self.banks.items()}
        assert len(self.banks)==132

    @lru_cache(maxsize=2048)
    def leg(self,a,b,seed=73,pressure=0.,center=(90.,-118.),radius=35.):
        if (a,b) not in self.banks:
            raise ValueError("No checked leg for these anchors")
        bank=self.banks[a,b]
        shapes = pack_bank(bank)
        attrs = event_features(bank,center,radius,float(pressure))
        features = np.pad(attrs,((0,OPTIONS-len(bank)),(0,0)),mode='edge')
        x = torch.from_numpy(shapes)[None]
        ok = torch.arange(OPTIONS)[None]<len(bank)
        y = self.net.draw(x,torch.from_numpy(features)[None],ok,draws=1,steps=self.steps,seed=seed)
        j = int(nearest(y,x,ok).indices.item())
        p = bank[j]
        xyz = np.column_stack([p,np.full(len(p),self.z)])
        xyz.setflags(write=False)
        return xyz

    def walk(self,a,b,**cfg):
        return float(np.linalg.norm(np.diff(self.leg(a,b,**cfg),axis=0),axis=1).sum()/75.)

    def matrix(self):
        return np.array([[0 if a==b else self.walk(a,b) for b in self.names] for a in self.names])
