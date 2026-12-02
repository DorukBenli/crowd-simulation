"""Train on synthetic scene routes, select integration steps on validation, compare on unseen ODs."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from torch.nn import functional as F

from .scene_flow import SceneFlow, nearest
from .scene_routes import ASSETS
from .trajectory_diffusion import CampusBridgeDiffusion, sample_campus


def policy(features, valid):
    detour, exposure, strength = features.unbind(-1)
    return (-5 * detour - 3.2 * exposure * strength).masked_fill(~valid, -torch.inf).softmax(-1)


def prepare(data, split, device):
    mask = data["split"] == split
    shapes, features, valid = [torch.as_tensor(data[k][mask], device=device)
                               for k in ("shapes", "features", "valid")]
    n = features.shape[1]
    return shapes.repeat_interleave(n, 0), features.flatten(0, 1), valid.repeat_interleave(n, 0)


def train(model, data, updates=1400):
    shapes, attrs, valid = data
    options, _ = model.coordinates(shapes, valid)
    probabilities = policy(attrs, valid)
    optimizer = torch.optim.AdamW(model.parameters(), lr=.003)
    for _ in range(updates):
        rows = torch.randint(len(shapes), (192,), device=shapes.device)
        centers, logits = options[rows], model.log_weights(attrs[rows], valid[rows])
        labels = probabilities[rows].multinomial(1)
        target = centers.gather(1, labels[:, :, None].expand(-1, -1, centers.shape[-1])).squeeze(1)
        noise = torch.randn_like(target)
        t = torch.rand_like(target[:, :1]) * .97
        x = torch.lerp(noise, target, t)
        velocity = model.velocity(x, t, centers, logits)
        loss = F.mse_loss(velocity, target - noise) + .15 * F.cross_entropy(logits, labels[:, 0])
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()


def ddim_draw(model, shapes, scale, draws, seed):
    # Adapt the old drawing's y-down pixel frame and distance conditioning to
    # the new metric scene. The single scale is fitted on training ODs only.
    orient = shapes.new_tensor([scale, -scale])
    origin = shapes[:, :1, :1]
    pixels = (shapes - origin) * orient
    raw = sample_campus(model, pixels[:, 0], route_options=pixels, draws=draws, steps=16, seed=seed)
    return raw / orient + origin


def summary(counts, truth, attrs, raw_gap=None):
    tv = (counts - truth).abs().sum(-1) / 2
    active = attrs[:, 0, 2] > 0
    changed = (counts.reshape(-1, 4, 4)[:, 1:] - counts.reshape(-1, 4, 4)[:, :1]).abs().sum(-1) / 2
    result = {"mean_TV": tv.mean().item(), "ordinary_TV": tv[~active].mean().item(),
              "congestion_TV": tv[active].mean().item(), "event_shift_TV": changed.mean().item(),
              "event_exposure_diameters": (counts[active] * attrs[active, :, 1]).sum(-1).mean().item()}
    if raw_gap is not None:
        result["mean_raw_to_executed_waypoints_m"] = raw_gap
    return result, tv.reshape(-1, 4).mean(1).cpu().numpy()


@torch.inference_mode()
def evaluate(draw_fn, data, draws, seed):
    shapes, attrs, valid = data
    counts, gaps = [], []
    for i in range(0, len(shapes), 4):
        # Common random numbers for the four scenarios on each OD, including DDIM.
        rows, distances = [], []
        for j in range(i, i+4):
            raw = draw_fn(shapes[j:j+1], attrs[j:j+1], valid[j:j+1], draws, seed+i)
            if not torch.isfinite(raw).all() or not torch.equal(raw[:, :, [0, -1]],
                    shapes[j:j+1, :1, [0, -1]].expand_as(raw[:, :, [0, -1]])):
                raise ValueError("Sampler returned nonfinite geometry or lost its endpoints.")
            gap, idx = nearest(raw, shapes[j:j+1], valid[j:j+1])
            rows.append(F.one_hot(idx, shapes.shape[1]).float().mean(1))
            distances.append(gap.mean())
        counts.extend(rows)
        gaps.extend(distances)
    return summary(torch.cat(counts), policy(attrs, valid), attrs, torch.stack(gaps).mean().item())


def timing(fn, device, repeats=100):
    elapsed = []
    for i in range(repeats+10):
        if device.type == "cuda":
            torch.cuda.synchronize(device)
        start = perf_counter()
        fn(i)
        if device.type == "cuda":
            torch.cuda.synchronize(device)
        if i >= 10:
            elapsed.append(1000*(perf_counter()-start))
    return dict(zip(("p50_ms", "p95_ms"), map(float, np.percentile(elapsed, [50, 95]))))


def run(data_path, output, device_name, updates=1400):
    device = torch.device(device_name)
    torch.manual_seed(317)
    torch.set_num_threads(1)
    with np.load(data_path, allow_pickle=False) as data:
        training, validation, test = [prepare(data, i, device) for i in range(3)]
        signature = str(data["mesh_hash"])
        splits = np.bincount(data["split"]).tolist()
        n_steps = data["features"].shape[1]
        bank_latency = np.percentile(data["bank_ms"][data["split"] == 2], [50, 95]).tolist()
    old = torch.load(ASSETS / "campus-walkways.pt", weights_only=True, map_location=device)
    ddim = CampusBridgeDiffusion(old["window"]).to(device).eval()
    ddim.load_state_dict(old["model_state_dict"])
    chord = (training[0][:, 0, -1] - training[0][:, 0, 0]).norm(dim=-1)
    scale = float((ddim.log_distance_mean - chord.log().mean()).exp().item())
    model = SceneFlow().to(device)
    train(model, training, updates)
    model.eval()
    print("Finished fitting on", device, flush=True)
    def flow_fn(steps):
        return lambda s, a, v, n, seed: model.draw(s, a, v, draws=n, steps=steps, seed=seed)
    def old_fn(s, a, v, n, seed):
        raw = ddim_draw(ddim, s, scale, n, seed)
        # Undoing the unit conversion can introduce roundoff at the goal.
        raw[:, :, [0, -1]] = s[:, :1, [0, -1]]
        return raw
    val_scores = {steps: evaluate(flow_fn(steps), validation, 64, 1007)[0]["mean_TV"]
                  for steps in (3, 5, 8)}
    steps = min(val_scores, key=val_scores.get)
    print("Validation TV", val_scores, "selected", steps, flush=True)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    torch.save({"format": 1, "mesh_hash": signature, "steps": steps, "state_dict": model.state_dict()},
               output / "corrected-campus-flow.pt")
    methods, per_pair = {}, {}
    for name, fn in (("flow", flow_fn(steps)), ("existing_ddim", old_fn)):
        methods[name], per_pair[name] = evaluate(fn, test, 64, 2003)
        def sample_one(i):
            k = i % len(test[0])
            s, a, v = (t[k:k+1] for t in test)
            nearest(fn(s, a, v, 1, i), s, v)
        methods[name]["cached_tensor_single_draw"] = timing(sample_one, device)
    _, attrs, valid = test
    truth = policy(attrs, valid)
    shortest = torch.zeros_like(truth)
    shortest[:, 0] = 1
    for name, counts in (("shortest", shortest), ("uniform", valid / valid.sum(-1, keepdim=True)),
                         ("analytic_policy", truth)):
        methods[name], _ = summary(counts, truth, attrs)
    delta = per_pair["existing_ddim"] - per_pair["flow"]
    rng = np.random.default_rng(317)
    ci = np.percentile(rng.choice(delta, (3000, len(delta))).mean(1), [2.5, 97.5])
    result = {"device": torch.cuda.get_device_name(device) if device.type == "cuda" else "CPU",
              "torch": str(torch.__version__), "seed": 317, "mesh_hash": signature,
              "pairs_train_val_test": splits, "scenarios_per_pair": n_steps, "test_draws_per_scenario": 64,
              "flow_parameters": sum(p.numel() for p in model.parameters()),
              "ddim_parameters": sum(p.numel() for p in ddim.parameters()), "updates": updates,
              "flow_steps": steps, "validation_TV": val_scores, "baseline_pixels_per_m": scale,
              "bootstrap_OD_mean_TV_improvement_95ci": ci.tolist(), "methods": methods,
              "host_precomputation_bank_ms_p50_p95": bank_latency}
    (output / "benchmark.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    print(json.dumps(run(args.data, args.output, args.device), indent=2))
