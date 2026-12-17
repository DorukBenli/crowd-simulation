"""Run the revised rolling comparison without replacing the published E2 tables."""
from experiments.e2.runner import run_matched
from experiments.e2.tracking import CONFIG, EXP
from .tracking import REPEATS, RESULTS, replay


def main():
    config = dict(split="two prior weeks to next week, A/B swapped", weeks=CONFIG["weeks"],
                  draws=CONFIG["bootstrap_draws"], device_seed=CONFIG["seed"], repeats=REPEATS,
                  inner_repeats=8, historical_fraction=0.9)
    originals = [EXP / "results" / name for name in ("e2.json", "e2.csv")]
    with replay("e2", "T-002", "Rolling same-direction controls with fixed motif categories",
                config, originals) as entry:
        result = run_matched(RESULTS)
        entry["metrics"] = {k: result[k] for k in ("folds", "rows")}
        print(entry["metrics"])


if __name__ == "__main__":
    main()
