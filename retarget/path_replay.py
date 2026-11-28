"""Sample two digitised outdoor routes with an authored role prior and synthetic cue."""

import argparse
from collections import Counter
from itertools import pairwise
import json
from math import dist
from pathlib import Path
import random
from time import perf_counter


# 2022 Tuzla campus plan, page 1, PDF points measured from the top-left corner.
# The endpoints are outdoor junctions beside buildings 7 and 4.
START = (282.25, 405.0)
END = (324.875, 399.25)
ROUTES = {
    "lawn": (START, (273.875, 375.625), (314.5, 363.625), END),
    "art_studios": (START, (292.0, 438.25), (333.0, 426.0), END),
}
LENGTHS = {key: tuple(dist(a, b) for a, b in pairwise(route)) for key, route in ROUTES.items()}
# The role and visit agenda belong to a fictional agent. They are user controls.
PRIORS = {"unscheduled": 0.5, "visitor_on_art_tour": 0.8}


def branch_probability(prior_art, cue, reliability=0.9):
    """Return P(Art Studios route | cue) for a symmetric binary observation model."""
    if not (0 < prior_art < 1 and 0 < reliability < 1):
        raise ValueError("prior and reliability must be strictly between zero and one")
    if cue is None:
        return prior_art
    if cue not in ROUTES:
        raise ValueError("unrecognised branch cue")
    likelihood = reliability if cue == "art_studios" else 1 - reliability
    return prior_art * likelihood / (prior_art * likelihood + (1 - prior_art) * (1 - likelihood))


def position(route, progress):
    """Interpolate by arc length in PDF points at a fraction of the authored trip time."""
    if not 0 <= progress <= 1:
        raise ValueError("progress must be a fraction from zero through one")
    points, lengths = ROUTES[route], LENGTHS[route]
    remaining = sum(lengths) * progress
    for (a, b), length in zip(pairwise(points), lengths):
        if remaining <= length:
            return tuple(x + (y - x) * remaining / length for x, y in zip(a, b))
        remaining -= length
    return points[-1]


def synthetic_track(role, seed, from_second=0, cue=None):
    """Sample a future path from the two current hypotheses using only the available cue."""
    if not 0 <= from_second <= 120:
        raise ValueError("the playback tick must be between 0 and 120 seconds")
    if cue is not None and from_second in (0, 120):
        raise ValueError("a shared endpoint supplies no branch cue")
    rng = random.Random(seed)
    probability = branch_probability(PRIORS[role], cue)
    route = "art_studios" if rng.random() < probability else "lawn"
    lengths = LENGTHS[route]
    times = set(range(0, 121, 5)) | {from_second}
    # A renderer joining successive samples must retain each turn exactly.
    for i in range(1, len(lengths)):
        times.add(120 * sum(lengths[:i]) / sum(lengths))
    hypotheses = {key: {"xy_pdf_points": position(key, from_second / 120), "probability": weight}
                  for key, weight in (("art_studios", probability), ("lawn", 1 - probability))}
    return {"assigned_scenario": role, "route": route, "synthetic_trip_seconds": 120,
            "as_of_second": from_second, "current_hypotheses": hypotheses,
            "samples": [{"t_s": t, "xy_pdf_points": position(route, t / 120)}
                        for t in sorted(times) if t >= from_second]}


def experiment(count, seed):
    if count < 1:
        raise ValueError("at least one draw is required")
    results = {}
    for role, prior in PRIORS.items():
        # Common random numbers isolate the effect of changing the authored prior.
        rng = random.Random(seed)
        counts = Counter()
        prior_brier = updated_brier = 0.0
        start = perf_counter()
        for _ in range(count):
            truth = rng.random() < prior
            missing = rng.random() < 0.35
            art_reading = truth if rng.random() < 0.9 else not truth
            cue = None if missing else ("art_studios" if art_reading else "lawn")
            prob = branch_probability(prior, cue)
            counts["art_studios_draws"] += int(truth)
            counts["missing_cues"] += int(missing)
            prior_brier += (prior - truth) ** 2
            updated_brier += (prob - truth) ** 2
        results[role] = dict(counts, draws=count, prior_art=prior,
                             art_given_art_cue=branch_probability(prior, "art_studios"),
                             brier_prior=prior_brier / count, brier_updated=updated_brier / count,
                             cpu_wall_seconds=perf_counter() - start)
    return {"seed": seed, "cue_model": {"correct_when_present": 0.9, "missing": 0.35},
            "route_lengths_pdf_points": {k: sum(v) for k, v in LENGTHS.items()},
            "scenarios": results}


def plot_map(raster, destination=None, animation=None):
    """Overlay the exact samples on a full-page raster of the reference campus PDF."""
    import matplotlib.pyplot as plt
    from PIL import Image, ImageDraw

    source = Image.open(raster).convert("RGB")
    page_width, page_height = 841.89, 595.276
    if abs(source.width / source.height - page_width / page_height) > 0.002:
        raise ValueError("expected the uncropped landscape Tuzla site-plan page")
    extent = (249, 343, 441.5, 357.5)
    sx, sy = source.width / page_width, source.height / page_height
    left, top, right, bottom = (round(extent[0]*sx), round(extent[3]*sy),
                                round(extent[1]*sx), round(extent[2]*sy))
    crop = source.crop((left, top, right, bottom))
    fig, (ax, bars) = plt.subplots(1, 2, figsize=(10.7, 5.8), gridspec_kw={"width_ratios": [1.3, 1]})
    fig.subplots_adjust(left=.035, right=.96, top=.79, bottom=.18, wspace=.20)
    fig.suptitle("Two campus routes fit the same endpoints", fontsize=23, fontweight="bold",
                 x=.04, y=.97, ha="left")
    fig.text(.041, .862, "Sabancı University, Tuzla  ·  From the Information Center (7) to FENS (4), around FASS (5)",
             fontsize=11, color="#3c4752")
    ax.imshow(crop, extent=(left/sx, right/sx, bottom/sy, top/sy), alpha=.48)
    colors = {"lawn": "#00679a", "art_studios": "#a23b18"}
    for key, coords in ROUTES.items():
        x, y = zip(*coords)
        ax.plot(x, y, lw=5.7, color="white", solid_capstyle="round")
        ax.plot(x, y, lw=3.0, color=colors[key], solid_capstyle="round")
    for (x, y), label, off in [(START, "Start", (-9, 6)), (END, "End", (6, -3))]:
        ax.scatter(x, y, s=53, color="#16242c", edgecolors="white", zorder=5)
        ax.annotate(label, (x, y), xytext=off, textcoords="offset points",
                    ha="right" if off[0] < 0 else "left", fontsize=10, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=.17", facecolor="white", edgecolor="none", alpha=.9))
    ax.set(xlim=extent[:2], ylim=extent[2:])
    ax.set_axis_off()
    ax.text(.02, -.07, "Blue   Open lawn", transform=ax.transAxes, color=colors["lawn"], fontsize=10)
    ax.text(.47, -.07, "Rust   Art Studios (6)", transform=ax.transAxes, color=colors["art_studios"], fontsize=10)
    bars.set_xlim(0, 1.15)
    bars.set_ylim(-.8, 4.6)
    bars.set_axis_off()
    bars.text(0, 4.4, "Probability of the Art Studios route", fontsize=13, fontweight="bold")
    for y, label, key in [(3.58, "Unscheduled agent", "unscheduled"),
                          (1.14, "Visitor assigned an art tour", "visitor_on_art_tour")]:
        p = PRIORS[key]
        bars.text(0, y, label, fontsize=11.5, fontweight="bold")
        for off, value, caption, color in [(.56, p, "Before cue", "#aeb7bb"),
                (1.22, branch_probability(p, "art_studios"), "After cue", colors["art_studios"])]:
            bars.barh(y-off, value*.69, left=.30, height=.19, color=color)
            bars.text(0, y-off, caption, va="center", fontsize=9)
            bars.text(.32+value*.69, y-off, f"{value:.0%}", va="center", fontsize=10)
    fig.text(.04, .073, "Both updates use a simulated Art Studios reading with 90% reliability. The role priors and 120-second trip are authored.",
             fontsize=10, color="#394552")
    fig.text(.04, .034, "Source  ·  Sabancı University Tuzla Campus Map (2022), detail. Distances are in drawing units.",
             fontsize=9, color="#52606a")
    if destination:
        fig.savefig(destination, dpi=165, facecolor="white")
    if animation:
        # Draw the two seeded alternative trips on one fixed background and palette.
        fig.canvas.draw()
        base = Image.frombuffer("RGBA", fig.canvas.get_width_height(), fig.canvas.buffer_rgba(),
                                "raw", "RGBA", 0, 1).convert("RGB")
        palette = base.quantize(256)
        tracks = [synthetic_track("unscheduled", seed) for seed in (0, 1)]
        frames = []
        for t in range(0, 121, 4):
            frame = base.copy()
            draw = ImageDraw.Draw(frame)
            for track in tracks:
                x, y = ax.transData.transform(position(track["route"], t/120))
                y = base.height-y
                draw.ellipse((x-6, y-6, x+6, y+6), fill="white", outline="#16242c", width=2)
            frames.append(frame.quantize(palette=palette, dither=Image.Dither.NONE))
        frames[0].save(animation, save_all=True, append_images=frames[1:], loop=0,
                       duration=[450] + [115]*(len(frames)-2) + [650])
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=73)
    parser.add_argument("--draws", type=int, default=10_000, help="synthetic trips per scenario")
    parser.add_argument("--track", choices=PRIORS, help="also emit one simulated trip with 2D coordinates")
    parser.add_argument("--from-second", type=float, default=0, help="emit only the remaining trip from this tick")
    parser.add_argument("--cue", choices=ROUTES, help="synthetic branch reading available at the current tick")
    parser.add_argument("--map-png", type=Path, help="uncropped raster of the reference campus PDF")
    parser.add_argument("--figure", type=Path, help="figure output path (requires --map-png)")
    parser.add_argument("--animation", type=Path, help="animated GIF path (requires --map-png)")
    args = parser.parse_args()
    if bool(args.map_png) != bool(args.figure or args.animation):
        parser.error("supply --map-png with --figure or --animation")
    if (args.cue or args.from_second != 0) and not args.track:
        parser.error("--from-second and --cue require --track")
    result = experiment(args.draws, args.seed)
    if args.track:
        result["track"] = synthetic_track(args.track, args.seed, args.from_second, args.cue)
    if args.map_png:
        plot_map(args.map_png, args.figure, args.animation)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
