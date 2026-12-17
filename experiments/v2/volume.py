"""Reconcile full FENS pilot counts with the original per-cell ratios."""
import csv
from collections import defaultdict
from math import isclose
from pathlib import Path

from experiments.e1.contracts import enumerate_stage_cells, load_config
from experiments.e1.runner import _write_csv
from experiments.e1.tracking import RESULTS_DIR, digest_file, digest_json, track_run

HERE = Path(__file__).resolve().parent
OUT = HERE / "results" / "volume.csv"
COUNTS = {"device_minutes": "occupancy_w1_overall", "windows": "primary_shape_jsd",
          "internal": "primary_shape_jsd_all_in_r", "crossing": "primary_shape_jsd_crossing"}


def integer(value):
    n = float(value)
    if n < 0 or not n.is_integer():
        raise ValueError("Invalid activity count")
    return int(n)


def reconcile(cell, metrics):
    record = {key: cell[key] for key in ("cell_id", "train_arm", "eval_arm", "seed", "method")}
    for side in ("real", "sim"):
        record[side + "_device_days"] = integer(cell[f"vol_{side}_active_in_r_device_days"])
        for name, metric in COUNTS.items():
            if metrics[metric]["prediction_sha256"] != cell["prediction_sha256"]:
                raise ValueError("Mismatched prediction")
            record[side + "_" + name] = integer(metrics[metric][side + "_support"])
        if record[side + "_internal"] + record[side + "_crossing"] != record[side + "_windows"]:
            raise ValueError("Inconsistent window partition")
    for name, original in (("device_minutes", "device_minutes"), ("windows", "primary_window_count")):
        denominator = record["real_" + name]
        ratio = record["sim_" + name] / denominator if denominator else None
        old = cell["vol_ratio_" + original]
        if (ratio is None and old) or (ratio is not None and not isclose(float(old), ratio, abs_tol=1e-12)):
            raise ValueError("Inconsistent volume ratio")
        record[name + "_ratio"] = ratio
        record[name + "_flag"] = "undefined" if ratio is None else (
            "low" if ratio < .5 else "high" if ratio > 2 else "ok")
    return record


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    files = [RESULTS_DIR / f"m4-{name}.csv" for name in ("cells", "metrics")]
    cfg = load_config()
    with track_run(task_id="T-006", purpose="FENS November 7 full volume", stage="m4",
                   input_digest=digest_json([digest_file(p) for p in files]), config_digest=digest_json(cfg),
                   code_files=[Path(__file__)], registry_path=HERE / "registry.jsonl") as entry:
        cells, metrics = map(read, files)
        planned = {c.cell_id for c in enumerate_stage_cells(cfg, "m4")}
        if len(cells) != 60 or {c["cell_id"] for c in cells} != planned:
            raise ValueError("Pilot matrix mismatch")
        by_cell = defaultdict(dict)
        for row in metrics:
            group = by_cell[row["cell_id"]]
            if row["metric"] in group:
                raise ValueError("Duplicate metric")
            group[row["metric"]] = row
        rows = [reconcile(c, by_cell[c["cell_id"]]) for c in cells]
        for arm in ("A", "B"):
            if len({tuple(v for k,v in r.items() if k.startswith("real_"))
                    for r in rows if r["eval_arm"] == arm}) != 1:
                raise ValueError("Observed counts differ within arm")
        _write_csv(OUT, rows)
        entry["metrics"] = {"cells": len(rows), **{k: sum(r[k] != "ok" for r in rows)
                            for k in ("windows_flag", "device_minutes_flag")}}
        entry["output_digests"] = {OUT.name: digest_file(OUT)}
        print(entry["metrics"])


if __name__ == "__main__":
    main()
