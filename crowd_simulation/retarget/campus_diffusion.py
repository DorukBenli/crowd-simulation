"""Fit and run map-conditioned WI-7 diffusion on the approved Sabancı walkway mask."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import torch

from crowd_simulation import PROJECT_ROOT

from .campus_trajectories import CampusGraph, is_walkable_path, project, resample, turns
from .trajectory_diffusion import BridgeDiffusion, CampusBridgeDiffusion, fit_campus, sample, sample_campus


VIEWER = PROJECT_ROOT / "reports/campus-walkways.html"
CHECKPOINT = Path(__file__).with_name("models") / "campus-walkways.pt"
PUBLIC = PROJECT_ROOT / "pipeline/behavior-library/output/retarget/wi7-l4/wi7-l4-17.pt"
# Pixel centres on the approved 4 px/point cropped viewer, also reserved for display.
LANDMARKS = {
    "Main Gate to student dormitories": ((521, 1389), (1509, 993)),
    "Sports centre to FASS": ((477, 733), (1006, 1285)),
    "North of the lake to SUNUM": ((990, 366), (1297, 1503)),
}


def mask_signature(mask):
    return {"size": list(mask.shape), "sha256": sha256(np.packbits(mask).tobytes()).hexdigest()}


def load_public(path):
    saved = torch.load(path, map_location="cpu", weights_only=True)
    prior = BridgeDiffusion(saved["window"], hidden=saved["model_state_dict"]["denoiser.0.weight"].shape[0])
    prior.load_state_dict(saved["model_state_dict"])
    return prior.eval()


def prepare(mask, window, *, train_pairs=192, test_pairs=32, bank_size=4, seed=17):
    if min(train_pairs, test_pairs, bank_size) < 1:
        raise ValueError("Training pairs, held-out pairs and bank size must be positive")
    graph = CampusGraph(mask)
    reserved = list(LANDMARKS.values())
    held = graph.sample_pairs(test_pairs, seed=seed+1, exclude=reserved)
    train = graph.sample_pairs(train_pairs, seed=seed, exclude=reserved+held)
    paths, guides, counts = [], [], []
    for start, end in train:
        bank = graph.bank(start, end, count=bank_size, seed=seed)
        guide = resample(bank[0], window)
        for path in bank:
            paths.append(resample(path, window))
            guides.append(guide)
        counts.append(len(bank))
    meta = {"mask": mask_signature(mask), "train_pairs": train, "test_pairs": held,
            "bank_size": bank_size, "seed": seed, "train_bank_counts": counts}
    return np.stack(paths), np.stack(guides), meta


def tune(paths, guides, meta, public_path, *, device="cpu", epochs=80):
    prior = load_public(public_path)
    # Reverse directions only after splitting unordered endpoint pairs.
    targets = np.concatenate([paths, paths[:, ::-1]])
    references = np.concatenate([guides, guides[:, ::-1]])
    model, stats = fit_campus(targets, references, prior, epochs=epochs, seed=meta["seed"],
                              batch_size=64, device=device)
    return {"format": 1, "window": model.window, "model_state_dict": model.cpu().state_dict(),
            "map_training": meta, "training": stats, "training_device": str(device),
            "public_sha256": sha256(Path(public_path).read_bytes()).hexdigest()}


def load_model(path, mask):
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    if checkpoint["format"] != 1 or checkpoint["map_training"]["mask"] != mask_signature(mask):
        raise ValueError("Checkpoint and walkway map differ. Use the map on which this model was fitted.")
    model = CampusBridgeDiffusion(checkpoint["window"],
                                 hidden=checkpoint["model_state_dict"]["denoiser.0.weight"].shape[0])
    model.load_state_dict(checkpoint["model_state_dict"])
    return model.eval(), checkpoint


def draw_routes(model, bank, *, draws=8, steps=16, seed=73):
    options = np.stack([resample(path, model.window) for path in bank])[None]
    guide = options[:, 0]
    raw = sample_campus(model, guide, route_options=options, draws=draws, steps=steps,
                        seed=seed)[0].cpu().numpy()
    indices, errors = project(raw, bank)
    return raw, indices, errors


def _on_paving(mask, curve):
    """Fraction of samples on paving, along the raw polyline at most half a pixel apart."""
    delta = np.diff(curve, axis=0)
    count = np.maximum(1, np.ceil(np.linalg.norm(delta, axis=1) * 2).astype(int))
    starts = np.repeat(curve[:-1], count, axis=0)
    index = np.arange(len(starts)) - np.repeat(np.cumsum(count)-count, count)
    points = starts + np.repeat(delta/count[:, None], count, axis=0)*index[:, None]
    xy = np.floor(np.vstack((points, curve[-1]))+.5).astype(int)
    x, y = xy.T
    within = (x >= 0) & (y >= 0) & (x < mask.shape[1]) & (y < mask.shape[0])
    return mask[y[within], x[within]].sum() / len(xy)


def evaluate(mask, model, checkpoint, prior, *, draws=16, steps=16, fresh_pairs=False):
    meta = checkpoint["map_training"]
    if meta["mask"] != mask_signature(mask):
        raise ValueError("Evaluation mask differs from the training map")
    pairs = meta["test_pairs"]
    graph = CampusGraph(mask)
    if fresh_pairs:
        # Reserve a second set for checking changes made after the initial diagnostics.
        pairs = graph.sample_pairs(len(pairs), seed=meta["seed"] + 2,
                                   exclude=[*meta["train_pairs"], *pairs, *LANDMARKS.values()])
    raw_ground, unguided_ground, prior_ground, guide_ground = [], [], [], []
    displacement, diverse, choices = [], [], []
    graph_times, sampling_times = [], []
    counts = []
    legal = 0
    examples = []
    for index, (start, end) in enumerate([*pairs, *LANDMARKS.values()]):
        started = perf_counter()
        bank = graph.bank(start, end, count=meta["bank_size"], seed=meta["seed"])
        graph_elapsed = perf_counter() - started
        if any(not is_walkable_path(mask, p) or not np.array_equal(p[0], start)
               or not np.array_equal(p[-1], end) for p in bank):
            raise ValueError("Route bank failed map or endpoint validation")
        seed = 107 + index
        started = perf_counter()
        raw, selected, errors = draw_routes(model, bank, draws=draws, steps=steps, seed=seed)
        sampling_elapsed = perf_counter() - started
        if index >= len(pairs):
            label = list(LANDMARKS)[index-len(pairs)]
            # Show distinct routes in the order in which the model first selected them.
            distinct = dict.fromkeys(selected.tolist())
            examples.append({"label": label, "paths": [turns(bank[i]).tolist() for i in distinct]})
            continue
        public_raw = sample(prior, [start], [end], draws=draws, steps=steps, seed=seed,
                            conditioning_distance=prior.log_distance_mean.exp())[0].cpu().numpy()
        sparse_guide = resample(bank[0], model.window)
        no_options = sample_campus(model, sparse_guide[None], draws=draws, steps=steps,
                                   seed=seed)[0].cpu().numpy()
        graph_times.append(graph_elapsed)
        sampling_times.append(sampling_elapsed)
        raw_ground.extend(_on_paving(mask, p) for p in raw)
        unguided_ground.extend(_on_paving(mask, p) for p in no_options)
        prior_ground.extend(_on_paving(mask, p) for p in public_raw)
        guide_ground.append(_on_paving(mask, sparse_guide))
        displacement.extend(errors.tolist())
        counts.append(len(bank))
        diverse.append(len(set(selected.tolist())))
        choices.extend(selected.tolist())
        legal += len(selected)  # Every full bank path and both endpoints were verified above.
    return {"held_out_pairs": len(pairs), "partition": "fresh" if fresh_pairs else "initial",
            "draws_per_pair": draws, "ddim_steps": steps,
            "guided_campus_fraction_on_paving": float(np.mean(raw_ground)),
            "unguided_campus_fraction_on_paving": float(np.mean(unguided_ground)),
            "raw_public_fraction_on_paving": float(np.mean(prior_ground)),
            "guide_only_fraction_on_paving": float(np.mean(guide_ground)),
            "mean_projection_distance_px": float(np.mean(displacement)),
            "legal_projected_draws": legal, "pairs_with_multiple_selected_routes": sum(n>1 for n in diverse),
            "pairs_with_multiple_bank_routes": sum(n>1 for n in counts),
            "alternative_route_draws": sum(i>0 for i in choices),
            "median_bank_ms": round(float(np.median(graph_times))*1000, 2),
            "median_sampling_and_selection_ms": round(float(np.median(sampling_times))*1000, 2),
            "unique_routes_per_landmark": {e["label"]: len(e["paths"]) for e in examples}}, examples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--viewer", type=Path, default=VIEWER)
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    sub = parser.add_subparsers(dest="command", required=True)
    train = sub.add_parser("train")
    train.add_argument("--public", type=Path, default=PUBLIC)
    train.add_argument("--epochs", type=int, default=80)
    train.add_argument("--device", default="cpu")
    train.add_argument("--train-pairs", type=int, default=192)
    train.add_argument("--test-pairs", type=int, default=32)
    score = sub.add_parser("evaluate")
    score.add_argument("--public", type=Path, default=PUBLIC)
    score.add_argument("--fresh-pairs", action="store_true",
                       help="Use a second endpoint set disjoint from fitting and initial diagnostics")
    score.add_argument("--model-examples", type=Path, help="Write distinct landmark samples for the viewer")
    generate = sub.add_parser("sample")
    generate.add_argument("--start", type=int, nargs=2, required=True, metavar=("X","Y"))
    generate.add_argument("--end", type=int, nargs=2, required=True, metavar=("X","Y"))
    generate.add_argument("--draws", type=int, default=4)
    generate.add_argument("--seed", type=int, default=73)
    args = parser.parse_args()
    from .campus_walkways import load_viewer_mask
    torch.set_num_threads(1)
    mask = load_viewer_mask(args.viewer)
    if args.command == "train":
        paths, guides, meta = prepare(mask, load_public(args.public).window,
                                      train_pairs=args.train_pairs, test_pairs=args.test_pairs)
        saved = tune(paths, guides, meta, args.public, device=args.device, epochs=args.epochs)
        args.checkpoint.parent.mkdir(parents=True, exist_ok=True)
        torch.save(saved, args.checkpoint)
        print(json.dumps({"checkpoint": str(args.checkpoint), "training_windows": len(paths)*2}))
        return
    model, saved = load_model(args.checkpoint, mask)
    if args.command == "evaluate":
        if sha256(args.public.read_bytes()).hexdigest() != saved["public_sha256"]:
            parser.error("For comparison, supply the public checkpoint used in this fit")
        scores, examples = evaluate(mask, model, saved, load_public(args.public), fresh_pairs=args.fresh_pairs)
        if args.model_examples:
            args.model_examples.write_text(json.dumps(examples, separators=(",", ":")), encoding="utf-8")
        print(json.dumps(scores, indent=2))
        return
    graph = CampusGraph(mask)
    meta = saved["map_training"]
    try:
        bank = graph.bank(args.start, args.end, count=meta["bank_size"], seed=meta["seed"])
    except ValueError as error:
        parser.error(str(error))
    _, ids, _ = draw_routes(model, bank, draws=args.draws, seed=args.seed)
    paths = [turns(bank[i]).tolist() for i in ids]
    if not all(is_walkable_path(mask, p) for p in paths):
        raise ValueError("Generated route failed map validation")
    print(json.dumps({"coordinates": "cropped viewer pixel centres", "start": args.start,
                      "end": args.end, "paths": paths}, separators=(",", ":")))


if __name__ == "__main__":
    main()
