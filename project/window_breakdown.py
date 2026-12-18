"""Reproduce Section 7 of the project report from the published E1 v2 counts."""

import csv
from itertools import product
from pathlib import Path
from statistics import mean


SOURCE = Path(__file__).resolve().parents[1] / "experiments/v2/results/cells.csv"
BUILDINGS = ("FENS", "FASS", "UM", "CP")
WEEKS = ("2016-11-14", "2016-11-21")
SEEDS = (17, 43, 73, 101, 137)
INDIVIDUAL = "Ours-Individual"
PARTS = ("all_in_r", "crossing", "count")


def count(row, side, part):
    return int(row[f"{side}_primary_window_{part}"])


def coverage(rows, part):
    """Average case ratios, weighting each of the four folds equally."""
    return mean(count(r, "sim", part) / count(r, "real", part) for r in rows)


def deficit(rows, part):
    # The same observations are paired with each of the five seeds per fold.
    return sum(count(r, "real", part) - count(r, "sim", part) for r in rows)


def main():
    with SOURCE.open(newline="", encoding="utf-8-sig") as source:
        cells = list(csv.DictReader(source))

    expected = set(product(WEEKS, ("A", "B"), SEEDS))
    print("Method           Building    Inside   Crossing       All    Crossing share of deficit")
    for method, building in product((INDIVIDUAL, "B2"), BUILDINGS):
        rows = [r for r in cells if r["method"] == method and r["region"] == building]
        keys = {(r["eval_week"], r["train_arm"], int(r["seed"])) for r in rows}
        if keys != expected or len(rows) != len(expected):
            raise ValueError(f"Incomplete or repeated cases for {method} in {building}")
        for row in rows:
            if row["status"] != "completed" or row["eligible"] != "True":
                raise ValueError(f"Unavailable case: {row['cell_id']}")
            for side in ("real", "sim"):
                inside, crossing, total = (count(row, side, part) for part in PARTS)
                if inside + crossing != total:
                    raise ValueError(f"Inconsistent counts: {row['cell_id']} ({side})")

        ratios = "".join(f"{coverage(rows, part):10.1%}" for part in PARTS)
        missing = deficit(rows, "count")
        share = f"{deficit(rows, 'crossing') / missing:.1%}" if missing > 0 else "No deficit"
        print(f"{method:17}{building:8}{ratios}    {share}")
        if method == INDIVIDUAL and building == "CP":
            for week in WEEKS:
                subset = [r for r in rows if r["eval_week"] == week]
                print(f"    CP {week} all windows: {coverage(subset, 'count'):.1%}")


if __name__ == "__main__":
    main()
