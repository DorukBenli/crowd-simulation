"""The joint Individual verdict. Secondary endpoints never enter this rule."""
from collections import defaultdict
from math import isfinite
from statistics import mean

from experiments.e1.contracts import enumerate_stage_cells

INDIVIDUAL = "Ours-Individual"
PAIRS = {"motif": ("B2", "matched_jsd"), "dwell": ("B2", "dwell_min"),
         "occupancy": ("B4", "occupancy_min")}
RATIOS = ("vol_ratio_device_minutes", "vol_ratio_primary_window_count")


def finite(x):
    return isinstance(x, (int, float)) and isfinite(x) and not isinstance(x, bool)


def verdict(cfg, cells, bootstrap, *, audits_passed):
    failures = []
    missing = []
    if not audits_passed:
        missing.append("audit")
    planned = enumerate_stage_cells(cfg, "m5")
    index = {row["cell_id"]: row for row in cells}
    if len(index) != len(cells) or set(index) != {c.cell_id for c in planned}:
        missing.append("matrix")
    folds = defaultdict(list)
    for c in planned:
        f = c.fold
        row = index.get(c.cell_id, {})
        if c.method == INDIVIDUAL:
            folds[f.region, f.eval_week, f.train_arm, f.eval_arm].append(row)
        if c.method not in (INDIVIDUAL, "B2", "B4"):
            continue
        for metric, (baseline, column) in PAIRS.items():
            if c.method in (INDIVIDUAL, baseline) and (
                    row.get("status") != "completed" or row.get("eligible") is not True
                    or not finite(row.get(column))):
                missing.append(f"{metric}:{c.cell_id}")
    volume = []
    for key, rows in folds.items():
        record = dict(zip(("region", "eval_week", "train_arm", "eval_arm"), key))
        for ratio in RATIOS:
            vals = [r.get(ratio) for r in rows]
            value = mean(vals) if len(vals) == 5 and all(map(finite, vals)) else None
            record[ratio] = value
            label = ratio + ":" + "/".join(key)
            if value is None:
                missing.append(label)
            elif not .5 <= value <= 2:
                failures.append(label)
        volume.append(record)
    for metric in PAIRS:
        result = bootstrap.get("pooled", {}).get(metric, {})
        ci = result.get("ci_95")
        if (result.get("buildings_represented") != 4 or result.get("folds_defined") != 16
                or not finite(result.get("pooled_mean_delta"))
                or not ci or len(ci) != 2 or not all(map(finite, ci)) or ci[0] > ci[1]
                or result.get("valid_bootstrap_draws", 0) != cfg["uncertainty"]["draws"]):
            missing.append(metric + ":incomplete")
            continue
        if result["pooled_mean_delta"] <= 0:
            failures.append(metric + ":mean")
        if ci[0] <= 0:
            failures.append(metric + ":interval")
        if result.get("buildings_positive", 0) < 3:
            failures.append(metric + ":building signs")
    return {"verdict": "inconclusive" if missing else "not_supported" if failures else "supported",
            "failed_conditions": failures, "missing_or_invalid": missing, "volume": volume}
