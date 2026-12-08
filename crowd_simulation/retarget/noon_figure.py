"""Plot measured queues and paired sweep outcomes from the saved synthetic run files."""

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def plot(paired, sweep, path):
    colors = {"graph": "#195374", "flow": "#bd512a", "ddim-128": "#4b8061", "ddim-192": "#805e9d"}
    names = {"graph": "Graph", "flow": "Scene flow", "ddim-128": "DDIM 128", "ddim-192": "DDIM 192"}
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2), layout="constrained")
    for method, run in paired["conditions"].items():
        points = [[43200, 0], *run["queue_length"]["10 University Centre"]]
        t, q = np.array(points).T
        axes[0].step((t - 43200) / 60, q, where="post", label=names[method], color=colors[method], lw=1.8)
    axes[0].set(
        title=f"University Centre entrance · seed {paired['seed']}",
        xlabel="Minutes after noon",
        ylabel="People waiting",
    )
    axes[0].legend(frameon=False)
    for ax, metric, title, label in zip(
        axes[1:],
        ("mean_lunch_lateness_s", "retained_group_dwell_fraction"),
        ("Lunch arrival", "Time shared by lunch pairs"),
        ("Mean lateness (seconds)", "Planned group dwell retained (%)"),
    ):
        for method in colors:
            rows = [r for r in sweep["scheduled_medians"] if r["method"] == method]
            if rows:
                ax.plot(
                    [r["population"] for r in rows],
                    [r[metric] * (100 if metric.endswith("fraction") else 1) for r in rows],
                    marker="o",
                    markersize=4,
                    lw=1.5,
                    color=colors[method],
                    label=names[method],
                )
        ax.set(title=title, xlabel="Agents released", ylabel=label, xticks=[12, 24, 48, 96])
    axes[1].legend(frameon=False, fontsize=8)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.2)
    fig.suptitle("Synthetic noon release on the corrected campus", fontsize=15)
    fig.text(
        0.5,
        -0.035,
        "Queue trace for 24 agents. Population curves show the median of five matched seeds using scheduled departures.",
        ha="center",
        fontsize=9,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=175, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("paired", "sweep", "output"):
        ap.add_argument(name, type=Path)
    args = ap.parse_args()
    plot(json.loads(args.paired.read_text()), json.loads(args.sweep.read_text()), args.output)
