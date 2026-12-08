"""Production-constrained gravity and neural gravity baselines, scored on directed OD flows."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp
import torch
from torch import nn

from .campus_scene import validate
from .identity import digest
from .motif_library import PLACE_TYPES
from .pilot_metrics import od_distance


def features(scene):
    validate(scene)
    regions = sorted(scene["regions"])
    if len(regions) < 2:
        raise ValueError("Gravity transfer needs two or more regions")
    mass = np.array([np.mean(scene["regions"][r]["capacity"]) for r in regions])
    dist = np.log1p([[scene["travel_minutes"][i][j] for j in regions] for i in regions])
    types = sorted(PLACE_TYPES)
    kind = np.eye(len(types))[[types.index(scene["regions"][r]["type"]) for r in regions]]
    attr = np.column_stack((np.log1p(mass), kind))
    n = len(regions)
    deep = np.concatenate(
        [
            np.broadcast_to(attr[:, None], (n, n, attr.shape[1])),
            np.broadcast_to(attr, (n, n, attr.shape[1])),
            dist[:, :, None],
        ],
        axis=2,
    )
    classic = np.stack([np.broadcast_to(np.log1p(mass), (n, n)), -dist], axis=2)
    return regions, classic, deep


def matrix(rows, regions):
    ix = {r: i for i, r in enumerate(regions)}
    counts = np.zeros((len(ix), len(ix)))
    for r in rows:
        a, b, n = r["origin"], r["destination"], r["count"]
        if (
            a not in ix
            or b not in ix
            or a == b
            or type(n) not in (int, float)
            or not np.isfinite(n)
            or n < 0
        ):
            raise ValueError("Expected nonnegative directed, inter-region OD counts")
        counts[ix[a], ix[b]] += n
    return counts


def predict(source_scene, source_flows, target_scene, productions, *, method, seed, epochs=150):
    src, classic, deep = features(source_scene)
    dst, target_classic, target_deep = features(target_scene)
    y = matrix(source_flows, src)
    if (
        y.sum() == 0
        or set(productions) != set(dst)
        or any(type(n) not in (int, float) or not np.isfinite(n) or n < 0 for n in productions.values())
    ):
        raise ValueError(
            "Need positive source flow and a permitted production total for each target origin"
        )
    y /= y.sum()
    if method == "gravity":

        def loss(parameters):
            scores = classic @ parameters
            np.fill_diagonal(scores, -np.inf)
            log_p = scores - logsumexp(scores, axis=1, keepdims=True)
            residual = y.sum(1, keepdims=True) * np.exp(log_p) - y
            valid = y > 0
            return -np.sum(y[valid] * log_p[valid]), np.einsum("ij,ijk->k", residual, classic)

        fit = minimize(loss, [1.0, 1.0], jac=True, bounds=[(0, 20), (0, 20)], method="L-BFGS-B")
        if not fit.success:
            raise RuntimeError(f"Gravity calibration failed: {fit.message}")
        target_scores = target_classic @ fit.x
        parameters = {"mass_exponent": float(fit.x[0]), "travel_impedance": float(fit.x[1])}
    elif method == "deep-gravity":
        if epochs < 1:
            raise ValueError("Expected positive training epochs")
        x = torch.tensor(deep, dtype=torch.float32)
        counts = torch.tensor(y, dtype=torch.float32)
        valid = counts > 0
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(seed)
            net = nn.Sequential(
                nn.Linear(x.shape[-1], 32), nn.ReLU(), nn.Linear(32, 16), nn.ReLU(), nn.Linear(16, 1)
            )
        optimizer = torch.optim.AdamW(net.parameters(), lr=0.01)
        for _ in range(epochs):
            scores = net(x).squeeze(-1).masked_fill(torch.eye(len(src), dtype=torch.bool), -torch.inf)
            loss = -(counts[valid] * scores.log_softmax(1)[valid]).sum()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        with torch.no_grad():
            target_scores = net(torch.tensor(target_deep, dtype=x.dtype)).squeeze(-1).numpy()
        parameters = dict(epochs=epochs, hidden=[32, 16], final_source_loss=float(loss.detach()))
    else:
        raise ValueError("Unknown gravity model")
    np.fill_diagonal(target_scores, -np.inf)
    probs = np.exp(target_scores - logsumexp(target_scores, axis=1, keepdims=True))
    flows = [
        dict(origin=a, destination=b, count=float(probs[i, j]) * productions[a])
        for i, a in enumerate(dst)
        for j, b in enumerate(dst)
        if a != b
    ]
    return dict(
        method=method,
        seed=seed,
        eligible_metrics=["od_distance"],
        parameters=parameters,
        flows=flows,
        source_sha256=digest([source_scene, source_flows]),
        target_sha256=digest([target_scene, productions]),
    )


def score(result, observed):
    def counts(rows):
        from collections import Counter

        total = Counter()
        for r in rows:
            total[r["origin"], r["destination"]] += r["count"]
        return total

    return od_distance(counts(result["flows"]), counts(observed))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "request",
        type=Path,
        help="JSON with source_scene, source_flows, target_scene, productions and seed",
    )
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    request = json.loads(args.request.read_text(encoding="utf8"))
    torch.set_num_threads(1)
    observed = request.pop("observed_flows", None)
    result = {}
    for method in ("gravity", "deep-gravity"):
        model = predict(**request, method=method)
        if observed is not None:
            model["od_distance"] = score(model, observed)
        result[method] = model
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")
