"""Pre-lock development check of the actual scoring and independent audit paths."""
from experiments.e1.tracking import CACHE_DIR, RUNS_DIR, track_run, load_json, digest_file, save_json
from .audit import fold_replay, pooled_replay, check
from .protocol import REGISTRY, ROOT, RESULTS, V1, HERE, files
from .scoring import score
from .volume import read


def main():
    ref = HERE.parent / "measurements" / "results" / "e1-cells.csv"
    cfg = load_json(V1)
    with track_run(task_id="T-011", purpose="Pre-registration check against M4 corrected points, 20 draws",
                   stage="m4", seed=701, registry_path=REGISTRY, code_files=files(),
                   config_digest=digest_file(V1), input_digest=digest_file(ref)) as entry:
        rows, bootstrap = score(cfg, RUNS_DIR, CACHE_DIR, ROOT / "pilot", stage="m4")
        prior = {r["cell_id"]: r for r in read(ref)}
        diffs = []
        for r in rows:
            for name in ("matched_jsd", "matched_reference", "dwell_min", "occupancy_min"):
                check(diffs, r[name], float(prior[r["cell_id"]][name]))
        metrics = dict(prior_points=len(diffs), max_abs_diff=max(diffs),
                       fold=fold_replay(cfg, rows, RUNS_DIR, CACHE_DIR, stage="m4"),
                       pooled=pooled_replay(rows, bootstrap))
        save_json(RESULTS / "pilot-check.json", metrics)
        entry["metrics"] = metrics
        print(metrics)


if __name__ == "__main__":
    main()
