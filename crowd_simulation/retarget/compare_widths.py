"""Paired 128/192 HERMES pretraining and site-plan fine-tuning on identical splits."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from .campus_diffusion import (
    VIEWER,
    evaluate,
    load_model,
    mask_signature,
    prepare,
    tune,
)
from .campus_walkways import load_viewer_mask
from .diffusion_trial import public_bridge_scores
from .pedestrian_tracks import load_tracks
from .trajectory_diffusion import fit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--public-tracks", type=Path, required=True)
    parser.add_argument("--map-training", type=Path, help="Existing campus_diffusion training.npz")
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()
    torch.set_num_threads(1)
    train, held, sources = load_tracks(args.public_tracks)
    mask = load_viewer_mask(VIEWER)
    if args.map_training:
        with np.load(args.map_training, allow_pickle=False) as cached:
            paths, guides, meta = cached["paths"], cached["guides"], json.loads(cached["meta"].item())
        if meta["mask"] != mask_signature(mask) or meta["seed"] != args.seed:
            raise ValueError("Cached training mask or seed differs")
    else:
        paths, guides, meta = prepare(mask, 20, seed=args.seed)
    args.output.mkdir(parents=True, exist_ok=True)
    results = dict(seed=args.seed, sources=sources, public_epochs=30, campus_epochs=80, results={})
    for width in (128, 192):
        prior, _ = fit(train, hidden=width, epochs=30, seed=args.seed)
        public = args.output / f"public-{width}.pt"
        torch.save(dict(window=prior.window, model_state_dict=prior.state_dict()), public)
        checkpoint = tune(paths, guides, meta, public, epochs=80)
        target = args.output / f"campus-{width}.pt"
        torch.save(checkpoint, target)
        model, saved = load_model(target, mask)
        metrics, _ = evaluate(mask, model, saved, prior, fresh_pairs=True)
        results["results"][width] = dict(
            parameters=sum(p.numel() for p in model.parameters()),
            public=public_bridge_scores(prior, held, 16, 16, 719),
            campus=metrics,
        )
        print(f"Evaluated width {width}", flush=True)
    (args.output / "comparison.json").write_text(
        json.dumps(results, indent=2, allow_nan=False), encoding="utf8"
    )


if __name__ == "__main__":
    main()
