"""Plot the registered differences and each fold's volume coverage from aggregate files."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from experiments.e1.tracking import load_json

RESULTS = Path(__file__).resolve().parent / "results"


def main():
    with (RESULTS / "primary.csv").open(encoding="utf-8") as f:
        rows = {(r["region"], r["metric"]): r for r in csv.DictReader(f)}
    volumes = load_json(RESULTS / "decision.json")["volume"]
    regions = ["FENS", "FASS", "UM", "CP", "pooled"]
    ink, positive, negative = "#18334b", "#097873", "#ae472d"
    plt.rcParams.update({"font.size": 10, "text.color": ink, "axes.labelcolor": ink,
                         "xtick.color": ink, "ytick.color": ink, "axes.spines.top": False,
                         "axes.spines.left": False, "axes.spines.right": False,
                         "axes.spines.bottom": False})
    fig, axes = plt.subplots(1, 5, figsize=(13.8, 4.5), sharey=True)
    fig.subplots_adjust(left=.084, right=.985, bottom=.22, top=.72, wspace=.26)
    fig.text(.025, .92, "Individual retargeting across four held-out buildings", size=18, weight="bold")
    fig.text(.025, .845, "Baseline minus Individual   /   Positive differences favor Individual", size=11)
    fig.text(.65, .845, "Simulated activity as a share of observed", size=11)
    for j, ax in enumerate(axes):
        ax.tick_params(length=0, pad=7)
        ax.set_ylim(4.5, -.5)
        ax.set_yticks(range(5), ["FENS", "FASS", "UM", "CP", "Pooled"])
        ax.axhspan(3.52, 4.48, color="#edf2f5", zorder=-1)
        if j < 3:
            metric, title, ticks = [
                ("motif", "Motif JSD · bits", [0,.02,.04,.06,.08]),
                ("dwell", "Dwell W1 · min", [0,1,2]),
                ("occupancy", "Occupancy W1 · min", [-20,0,20,40])][j]
            ax.set_xticks(ticks)
            ax.axvline(0, color="#899da9", ls="--", lw=1)
            for i, region in enumerate(regions):
                r = rows[region, metric]
                lo, d, hi = [float(r[k]) for k in ("lower","delta","upper")]
                color = positive if d > 0 else negative
                ax.hlines(i, lo, hi, lw=2.5, color=color)
                ax.plot(d, i, marker="D" if i == 4 else "o", color=color, ms=6)
        else:
            metric, title = [("device_minutes", "Device-minutes"), ("primary_window_count", "Motif windows")][j-3]
            field = "vol_ratio_" + metric
            ax.set_xlim(-.03, 2.05)
            ax.set_xticks([0, .5, 1, 1.5, 2])
            ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
            ax.axvspan(.5, 2, color="#d6ece7", alpha=.5, zorder=-2)
            for x in (.5, 2):
                ax.axvline(x, color="#799791", ls="--", lw=1)
            for i, region in enumerate(regions):
                vals = [r[field] for r in volumes if r["region"] == region]
                for k, val in enumerate(vals):
                    ax.plot(val, i + (k-1.5)*.145, marker="o", color=negative if val < .5 else positive, ms=4)
            ax.plot(float(rows["pooled","motif"][field]), 4, marker="D", color=ink, ms=6)
        ax.set_title(title, fontsize=11, loc="left", weight="bold", color=ink, pad=10)
    fig.text(.025,.078,"Bars show paired 95% intervals. Motif intervals for CP and the pooled result use 996 of 1,000 draws.", size=9)
    fig.text(.025,.026,"Each volume dot averages five seeds for one week and direction. Every dot must fall in the shaded 50–200% range. Diamonds show pooled means.", size=9)
    fig.savefig(RESULTS / "comparison.png", dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    main()
