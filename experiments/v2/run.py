"""Run from the repository root. Preserve v1, resume sealed v2 predictions only."""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import os
from time import perf_counter

from experiments.e1.contracts import enumerate_stage_cells
from experiments.e1.runner import _predict_fold_task, _write_csv
from experiments.e1.tracking import digest_file, digest_json, load_json, log, save_json, track_run
from .audit import audit, seals
from .decision import verdict
from .protocol import (ROOT, REGISTRY, RESULTS, LOCK, bundle_path, enumeration,
                       files, freeze, verify)
from .scoring import score


def private(cfg):
    return ROOT / cfg["lock_sha256"][:24]


def tasks(cfg, cells):
    groups = defaultdict(list)
    for cell in cells:
        groups[cell.fold.fold_id].append(cell)
    manifest = cfg["lock_manifest"]
    runs = private(cfg) / "runs"
    for group in groups.values():
        f = group[0].fold
        key = manifest["fold_bundles"][f"{f.region}__{f.train_arm}"]["bundle_key"]
        path = bundle_path(f.region, f.train_arm, key)
        if all((runs / "m5" / c.cell_id / "done.json").is_file() for c in group):
            seals(cfg, runs, group)
            continue
        yield (group, str(path), cfg, str(runs), cfg["lock_sha256"], manifest["code_sha256"],
               digest_json(cfg), True, str(REGISTRY))


def predict(cfg, cells, workers):
    # The E1 worker releases the bundle after each six-method block.
    remaining = list(tasks(cfg, cells))
    log(f"Predicting {len(remaining)} remaining seed blocks on {workers} worker(s)")
    failures = []
    if remaining:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_predict_fold_task, t): t[0][0].fold.fold_id for t in remaining}
            for i, future in enumerate(as_completed(futures), 1):
                try:
                    future.result()
                except Exception as e:
                    failures.append(dict(fold=futures[future], error=type(e).__name__))
                    log(f"Prediction failed for {futures[future]} ({type(e).__name__})")
                else:
                    log(f"Sealed {futures[future]} ({i}/{len(remaining)})")
    runs = private(cfg) / "runs"
    if failures:
        save_json(RESULTS / "failed-attempts.json", failures)
        _write_csv(RESULTS / "interrupted.csv", [
            dict(cell_id=c.cell_id, marker_present=(runs / "m5" / c.cell_id / "done.json").is_file())
            for c in cells])
        raise RuntimeError("Incomplete prediction matrix. Resolve failed attempts and resume before scoring")
    return seals(cfg, runs, cells)


def execute(cfg, workers, entry):
    if load_json(RESULTS / "dry-run.json") != enumeration(cfg):
        raise ValueError("Run the locked dry enumeration first")
    cells = enumerate_stage_cells(cfg, "m5")
    t0 = perf_counter()
    verified = predict(cfg, cells, workers)
    entry["timings"]["predict_s"] = perf_counter() - t0
    verify()
    save_json(RESULTS / "seals.json", verified)
    root = private(cfg)
    runs, cache = root / "runs", root / "cache"
    log("Verified all 480 seals. Starting score-only stage")
    t0 = perf_counter()
    rows, bootstrap = score(cfg, runs, cache, RESULTS)
    entry["timings"]["score_s"] = perf_counter() - t0
    log("Checking independent fold and pooled comparisons")
    report = audit(cfg, rows, bootstrap, runs, cache, verified)
    decision = verdict(cfg, rows, bootstrap, audits_passed=report["all_passed"])
    save_json(RESULTS / "audit.json", report)
    save_json(RESULTS / "decision.json", decision)
    entry["metrics"] = dict(predictions=len(rows), verdict=decision["verdict"],
                            audit=report["all_passed"], pooled=report["pooled"]["pooled"],
                            workers=workers, scratch_bytes=sum(p.stat().st_size for p in root.rglob("*") if p.is_file()))
    entry["output_digests"] = {name: digest_file(RESULTS / name) for name in
        ("eligibility.csv", "cells.csv", "controls.csv", "bootstrap.json", "audit.json", "decision.json", "seals.json")}
    log(str(entry["metrics"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "dry", "execute"))
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 5))
    args = parser.parse_args()
    for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
        os.environ[name] = "1"
    with track_run(task_id="T-012" if args.action == "execute" else "T-011",
                   purpose="E1 v2 " + args.action, stage="m5-v2", registry_path=REGISTRY,
                   code_files=files(), seed=701) as entry:
        cfg = freeze() if args.action == "freeze" else verify(dry=args.action == "dry")
        entry.update(lock_sha256=cfg["lock_sha256"], config_sha256=digest_json(cfg),
                     input_sha256=cfg["lock_manifest"]["staged_digests_sha256"])
        if args.action == "execute":
            execute(cfg, args.workers, entry)
        else:
            matrix = enumeration(cfg)
            path = LOCK if args.action == "freeze" else save_json(RESULTS / "dry-run.json", matrix)
            entry["output_digests"] = {path.name: digest_file(path)}
            entry["metrics"] = dict(planned=matrix["count"], unique=matrix["unique"])
            log(f"{args.action} {cfg['lock_sha256']} {entry['metrics']}")


if __name__ == "__main__":
    main()
