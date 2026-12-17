"""Make reporting tables solely from scored rows and the locked comparison output."""
import csv
from collections import defaultdict
from statistics import mean

from experiments.e1.runner import _write_csv
from experiments.e1.tracking import load_json
from .decision import INDIVIDUAL, PAIRS, RATIOS
from .protocol import RESULTS, LOCK


def average(rows, key):
    vals = [float(r[key]) for r in rows if r[key] not in (None, "")]
    return mean(vals) if vals else None


def summarize(rows, bootstrap):
    """Use equal fold weights and equal building weights, even in the presence of missing values."""
    methods, primary, groups = [], [], []
    fields = ["matched_jsd", "dwell_min", "occupancy_min", *RATIOS,
              "matched_reference", "matched_ratio", "sim_active_in_r_device_days",
              "real_active_in_r_device_days", "sim_detected_group_count", "real_detected_group_count",
              "group_full_jsd", "group_sim_oov", "group_real_oov", "group_size_w1",
              "group_lifetime_min", "timing_min", "timing_excluded_mass"]
    by_fold = defaultdict(list)
    for row in rows:
        if row["eligible"] in ("True", True):
            by_fold[row["region"], row["eval_week"], row["train_arm"], row["method"]].append(row)
    buildings = defaultdict(list)
    for (region, week, arm, method), records in by_fold.items():
        buildings[region, method].append({key: average(records, key) for key in fields})
    for (region, method), records in buildings.items():
        methods.append(dict(region=region, method=method, folds=len(records),
                            **{key: average(records, key) for key in fields}))
    for method in sorted({r["method"] for r in methods}):
        records = [r for r in methods if r["method"] == method]
        methods.append(dict(region="pooled", method=method, folds=sum(r["folds"] for r in records),
                            **{key: average(records, key) for key in fields}))
    index = {(r["region"], r["method"]): r for r in methods}
    for region, result in [*bootstrap["buildings"].items(), ("pooled", bootstrap["pooled"])]:
        for name, (baseline, key) in PAIRS.items():
            interval = result[name]["ci_95"] or [None, None]
            primary.append(dict(region=region, metric=name, baseline=baseline,
                baseline_mean=index[region, baseline][key], individual_mean=index[region, INDIVIDUAL][key],
                delta=result[name]["pooled_mean_delta" if region == "pooled" else "mean_delta"],
                lower=interval[0], upper=interval[1], valid_draws=result[name]["valid_bootstrap_draws"],
                **{k: index[region, INDIVIDUAL][k] for k in RATIOS}))
    for (region, week, arm, method), records in by_fold.items():
        if method != "Ours-Group":
            continue
        paired = {m: {int(r["seed"]): r for r in by_fold[region, week, arm, m]}
                  for m in (INDIVIDUAL, method, "Ours-Shuffled")}
        for seed, r in paired[method].items():
            indiv = paired[INDIVIDUAL][seed]
            ctrl = paired["Ours-Shuffled"][seed]
            jsd = r["group_matched_jsd"]
            timing = r["timing_min"]
            gv = (float(indiv["group_matched_jsd"]) - float(jsd)) if jsd != "" else None
            tv = (float(ctrl["timing_min"]) - float(timing)) if timing != "" and ctrl["timing_min"] != "" else None
            groups.append(dict(region=region, eval_week=week, train_arm=arm, seed=seed,
                               n=r["group_n"], individual_minus_group_jsd=gv,
                               shuffled_minus_group_timing_min=tv, timing_keys=r["timing_keys"],
                               missing_timing_reason=r["timing_reason"] or ctrl["timing_reason"],
                               observed_tracks=r["real_detected_group_count"],
                               individual_tracks=indiv["sim_detected_group_count"], group_tracks=r["sim_detected_group_count"]))
    return methods, primary, groups


def main():
    cfg = load_json(LOCK)
    with (RESULTS / "cells.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != cfg["lock_manifest"]["planned_m5_cell_count"]:
        raise ValueError("Incomplete result matrix")
    tables = summarize(rows, load_json(RESULTS / "bootstrap.json"))
    for name, table in zip(("methods", "primary", "coordination"), tables):
        _write_csv(RESULTS / (name + ".csv"), table)
    print("Table sizes", [len(t) for t in tables])


if __name__ == "__main__":
    main()
