"""Compare sampled pedestrian bridges and graph routes on a scheduled, two-agent fork."""

import argparse
from collections import defaultdict
from itertools import product
import json
from pathlib import Path
from random import Random
from time import perf_counter

from .path_replay import ROUTES, START, END, LENGTHS


BRANCHES = tuple(ROUTES)
PATH_LENGTH = tuple(sum(LENGTHS[name]) for name in BRANCHES)
DWELL = 30.0


def project_paths(paths):
    """Select the branch nearest to the raw interior points using point-to-segment distance."""
    import numpy as np
    interior = np.asarray(paths)[..., 1:-1, :]
    distances = []
    for name in BRANCHES:
        vertices = np.asarray(ROUTES[name])
        edges = np.diff(vertices, axis=0)
        delta = interior[..., None, :] - vertices[:-1]
        along = np.clip((delta * edges).sum(axis=-1) / (edges ** 2).sum(axis=1), 0, 1)
        to_edges = np.linalg.norm(delta - along[..., None] * edges, axis=-1)
        distances.append(to_edges.min(axis=-1).mean(axis=-1))
    errors = np.stack(distances, axis=-1)
    return errors.argmin(axis=-1), errors.min(axis=-1)


def scenarios(count, seed):
    """Generate shared inputs. Queue residuals are revealed only at execution."""
    rng = Random(seed)
    for i in range(count):
        busy = bool(i % 2)
        deadline = (118.0, 140.0)[(i // 2) % 2]
        # Two distinct prior activities finish at slightly different times at the shared fork.
        starts = (rng.uniform(0, 6), rng.uniform(3, 12))
        speeds = (rng.uniform(.90, 1.06), rng.uniform(.90, 1.06))  # drawing units / second
        long_queue = rng.randrange(2)
        predicted = [rng.uniform(40, 56), rng.uniform(40, 56)]
        predicted[long_queue] += rng.uniform(25, 45) if busy else rng.uniform(0, 6)
        sigma = 6 if busy else 2
        observed = tuple(max(0, t + rng.gauss(0, sigma)) for t in predicted)
        yield starts, speeds, deadline, busy, tuple(predicted), observed


def execute(routes, starts, speeds, deadline, busy, gate_free):
    """One FIFO bottleneck halfway along each route. Appointment ends at a fixed time."""
    half = [PATH_LENGTH[r] / (2 * v) for r, v in zip(routes, speeds)]
    ready = [start + leg for start, leg in zip(starts, half)]
    free = list(gate_free)
    arrivals, waits = [0., 0.], [0., 0.]
    headway = 8 if busy else 3
    for i in sorted(range(2), key=lambda j: (ready[j], j)):
        route = routes[i]
        admitted = max(ready[i], free[route])
        free[route] = admitted + headway
        arrivals[i] = admitted + half[i]
        waits[i] = admitted - ready[i]
    late = max(0., max(arrivals) - deadline)
    lost = min(DWELL, late)
    return {"on_time": float(late == 0), "no_overlap": float(lost == DWELL),
            "dwell_lost_s": lost, "late_s": late, "mean_gate_wait_s": sum(waits) / 2,
            "mean_distance_pdf_pts": sum(PATH_LENGTH[r] for r in routes) / 2}


def choose(candidates, scenario):
    starts, speeds, deadline, busy, expected, _ = scenario
    def loss(pair):
        result = execute(pair, starts, speeds, deadline, busy, expected)
        return (result["late_s"], result["mean_distance_pdf_pts"], tuple(pair))
    return min(product(*candidates), key=loss)


def compare_candidates(assignments, scenario_seed):
    import numpy as np
    n = len(assignments)
    rng = Random(scenario_seed + 1)
    values = defaultdict(list)
    strata = defaultdict(list)
    selection_seconds = defaultdict(float)
    shortest = min(range(2), key=PATH_LENGTH.__getitem__)
    for draws, case in zip(assignments, scenarios(n, scenario_seed)):
        options = [sorted(set(row.tolist())) for row in draws]
        starts, speeds, deadline, busy, _, observed = case
        policies = {"graph_shortest": (shortest, shortest), "graph_uniform": (rng.randrange(2), rng.randrange(2)),
                    "diffusion_destination": tuple(int(row[0]) for row in draws)}
        for label, candidates in (("diffusion_meeting", options), ("graph_meeting", ((0, 1), (0, 1)))):
            start = perf_counter()
            policies[label] = choose(candidates, case)
            selection_seconds[label] += perf_counter() - start
        for label, pair in policies.items():
            result = execute(pair, starts, speeds, deadline, busy, observed)
            values[label].append(result)
            strata[(label, busy, deadline)].append(result["on_time"])
    stats = {label: {k: sum(row[k] for row in rows) / n for k in rows[0]}
             for label, rows in values.items()}
    for label in stats:
        stats[label]["on_time_by_condition"] = {
            f"{'busy' if busy else 'quiet'}_{int(deadline)}s": sum(rows) / len(rows)
            for (method, busy, deadline), rows in strata.items() if method == label}
    bootstrap = np.random.default_rng(scenario_seed + 2)
    comparisons = {}
    for other in ("diffusion_destination", "graph_meeting"):
        diff = np.array([a["on_time"] - b["on_time"]
                         for a, b in zip(values["diffusion_meeting"], values[other])])
        draws = bootstrap.choice(diff, size=(2000, n)).mean(axis=1)
        comparisons["diffusion_meeting_minus_" + other] = {
            "on_time_difference": float(diff.mean()),
            "paired_episode_bootstrap_95": np.quantile(draws, [.025, .975]).tolist()}
    return stats, comparisons, {k: v / n for k, v in selection_seconds.items()}


def public_bridge_scores(model, holdout, draws, steps, seed):
    import numpy as np
    from .trajectory_diffusion import sample
    rng = np.random.default_rng(seed)
    # Apply the same movement floor as model fitting; a stationary bridge has no heading.
    eligible = np.linalg.norm(holdout[:, -1] - holdout[:, 0], axis=1) >= .25
    holdout = holdout[eligible]
    count = min(256, len(holdout))
    if not count:
        raise ValueError("Held-out public trials need at least one complete moving window")
    truth = holdout[rng.choice(len(holdout), size=count, replace=False)]
    sampled = sample(model, truth[:, 0], truth[:, -1], draws=draws, steps=steps,
                     seed=seed).detach().cpu().numpy()
    t = np.linspace(0, 1, truth.shape[1])[None, :, None]
    straight = truth[:, :1] * (1 - t) + truth[:, -1:] * t
    # The endpoints are supplied to all methods; score the unknown interior.
    truth, straight, sampled = truth[:, 1:-1], straight[:, 1:-1], sampled[:, :, 1:-1]
    dist = lambda a, b: np.linalg.norm(a - b, axis=-1).mean(axis=-1)
    errors = dist(sampled, truth[:, None])
    pairwise = sum(dist(sampled[:, i], sampled[:, j]).mean()
                   for i in range(draws) for j in range(i)) / (draws * (draws - 1) / 2)
    return {"windows": count, "eligible_windows": len(holdout), "excluded_short_chord": int((~eligible).sum()),
            "straight_mean_ade_m": float(dist(straight, truth).mean()),
            "diffusion_mean_sample_ade_m": float(errors.mean()),
            "diffusion_best_of_k_ade_m": float(errors.min(axis=1).mean()),
            "diffusion_energy_score_m": float(errors.mean() - .5 * pairwise)}


def evaluate(model, reference_chord, *, count=192, draws=16, steps=16, seed=107):
    import numpy as np
    from .trajectory_diffusion import sample
    if count < 4 or draws < 2 or reference_chord <= 0:
        raise ValueError("Use at least four episodes, two draws and a positive reference chord")
    # The public model sees an ordinary measured chord length. Only its dimensionless shape
    # is transferred to this unscaled drawing; no scale or walking speed is inferred.
    a = np.zeros((count * 2, 2), dtype=np.float32)
    b = a.copy()
    b[:, 0] = reference_chord
    started = perf_counter()
    xy = sample(model, a, b, draws=draws, steps=steps, seed=seed).detach().cpu().numpy()
    sample_seconds = perf_counter() - started
    chord = np.asarray(END) - START
    frame = np.array([chord, [-chord[1], chord[0]]])
    started = perf_counter()
    map_paths = np.asarray(START) + (xy / reference_chord) @ frame
    assignment, errors = project_paths(map_paths)
    assignment = assignment.reshape(count, 2, draws)
    stats, contrast, selection_cost = compare_candidates(assignment, seed)
    return {"episodes": count, "seed": seed, "candidates_per_agent": draws, "ddim_steps": steps,
            "public_chord_m": reference_chord, "map_chord_pdf_pts": float(np.linalg.norm(chord)),
            "mean_raw_to_nearest_branch_pdf_pts": float(errors.mean()),
            "raw_within_5pct_chord_mean_distance_fraction": float((errors <= .05 * np.linalg.norm(chord)).mean()),
            "raw_branch_counts": {name: int((assignment == i).sum()) for i, name in enumerate(BRANCHES)},
            "agent_banks_covering_both_branches": float((assignment.max(axis=-1) != assignment.min(axis=-1)).mean()),
            "policies": stats, "paired_contrasts": contrast, "batch_sampling_s": sample_seconds,
            "mean_schedule_selection_s_per_episode": selection_cost,
            "projection_and_all_policy_scoring_s": perf_counter() - started}


def run(args):
    import numpy as np
    import torch
    from .pedestrian_tracks import load_tracks
    from .trajectory_diffusion import fit
    if args.device == "cpu":
        torch.set_num_threads(1)
    train, holdout, info = load_tracks(args.data_dir, steps=20)
    started = perf_counter()
    model, training = fit(train, epochs=args.epochs, seed=args.seed, device=args.device,
                          hidden=getattr(args, "hidden", 128))
    training["elapsed_s"] = perf_counter() - started
    checkpoint = getattr(args, "save_checkpoint", None)
    if checkpoint is not None:
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"window": model.window, "model_state_dict": model.state_dict(),
                    "epochs": args.epochs, "seed": args.seed}, checkpoint)
    lengths = np.linalg.norm(train[:, -1] - train[:, 0], axis=1)
    chord = float(np.median(lengths[lengths >= training["min_chord"]]))
    return {"public_data": info, "training": training, "device": str(next(model.parameters()).device),
            "public_bridges": public_bridge_scores(model, holdout, args.draws, args.steps, 719),
            "campus": evaluate(model, chord, count=args.scenarios, draws=args.draws, steps=args.steps)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--epochs", default=30, type=int)
    parser.add_argument("--hidden", default=128, type=int, help="Hidden width in both denoiser layers")
    parser.add_argument("--seed", default=17, type=int)
    parser.add_argument("--draws", default=16, type=int)
    parser.add_argument("--steps", default=16, type=int)
    parser.add_argument("--scenarios", default=192, type=int)
    parser.add_argument("--save-checkpoint", type=Path, help="Save the public-walk prior for campus fine-tuning")
    args = parser.parse_args()
    if min(args.epochs, args.steps) < 1 or args.draws < 2 or args.scenarios < 4:
        parser.error("Positive epochs and steps, at least two draws and at least four scenarios required")
    print(json.dumps(run(args), indent=2, allow_nan=False))
