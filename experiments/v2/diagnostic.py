"""Explain missing matched bootstrap draws using only per-device window totals."""
from collections import defaultdict
from pathlib import Path

import numpy as np
from experiments.e1.runner import _load_gz_json, _write_csv
from experiments.e1.tracking import digest_file, load_json, track_run
from .protocol import REGISTRY, RESULTS, verify
from .run import private


def main():
    cfg = verify()
    result = load_json(RESULTS / "bootstrap.json")
    n = result["window_count"]
    cache = private(cfg) / "cache" / "eval_features"
    rng = np.random.default_rng(result["seed"])
    totals = defaultdict(dict)
    with track_run(task_id="T-013", purpose="Diagnose missing motif draws using per-device totals",
                   stage="m5-v2", registry_path=REGISTRY, seed=result["seed"],
                   lock_digest=cfg["lock_sha256"], code_files=[Path(__file__)],
                   input_digest=digest_file(RESULTS / "bootstrap.json")) as entry:
        for fold in result["folds"]:
            arm, week, region = (fold[k] for k in ("eval_arm", "eval_week", "region"))
            path, = cache.glob(f"real_eval_v2_{arm}_{week}_{region}_d100_sNone_cw1_*.json.gz")
            raw = _load_gz_json(path)
            counts = {d: sum(int(v) for key, v in raw["per_device_indiv"].get(d, []) if key[0] == "motif")
                      for d in raw["devices"]}
            if sum(counts.values()) != raw["volume"]["primary_window_count"]:
                raise ValueError("Device totals differ from the original point")
            totals[arm][week, region] = counts, fold["contrasts"]["motif"]["valid_bootstrap_draws"]
        rows = []
        valid = np.ones(result["draws"], dtype=bool)
        for arm in sorted(totals):
            ids = sorted(set().union(*(set(v[0]) for v in totals[arm].values())))
            m = len(ids)
            weights = rng.multinomial(m, np.full(m, 1/m), size=result["draws"])
            for (week, region), (counts, expected) in totals[arm].items():
                size = weights @ np.array([counts.get(d, 0) for d in ids], dtype=np.int64)
                if (size >= n).sum() != expected:
                    raise ValueError("Sample size alone does not explain the missing draws")
                valid &= size >= n
                rows.append(dict(region=region, week=week, eval_arm=arm, observed=sum(counts.values()),
                                 n=n, minimum_draw=int(size.min()), sufficient=expected,
                                 below_budget=" ".join(map(str, sorted(size[size < n])))))
        if valid.sum() != result["pooled"]["motif"]["valid_bootstrap_draws"]:
            raise ValueError("Incomplete pooled accounting")
        out = RESULTS / "draw-support.csv"
        _write_csv(out, rows)
        entry["output_digests"] = {out.name: digest_file(out)}
        entry["metrics"] = dict(valid=int(valid.sum()), n=n)
        print([r for r in rows if r["below_budget"]])


if __name__ == "__main__":
    main()
