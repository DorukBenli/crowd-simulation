"""Verify M4 with only the current real cache and compare the six pre-audit outputs."""
import csv
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from crowd_simulation import PROJECT_ROOT
from experiments.e1.tracking import (
    CACHE_DIR, E1_OUT, E2_OUT, RESULTS_DIR, RUNS_DIR, digest_file, digest_json, e1_code_files,
    load_json, track_run,
)
from experiments.e1.verify import verify_stage
from .tracking import HERE

# Last completed E1 and E2 replays before the 16 December bug report.
BASELINES = ("20261215T220034.180222Z-T-005", "20261215T220045.715242Z-T-002")


def verify_v2_only():
    """Exclude legacy files without moving or changing the user's caches or M4 audit."""
    with TemporaryDirectory(dir=E1_OUT) as tmp:
        root = Path(tmp)
        for name in ("cells.csv", "metrics.csv", "contrasts.csv", "summary.json"):
            copyfile(RESULTS_DIR / f"m4-{name}", root / f"m4-{name}")
        with (root / "m4-cells.csv").open(newline="", encoding="utf-8") as handle:
            row = next(r for r in csv.DictReader(handle) if r["eligible"] == "True")
        done = load_json(RUNS_DIR / "m4" / row["cell_id"] / "done.json")
        bundle = f"{row['region']}_{row['train_arm']}_d100_{done['cache_key']['bundle_key']}"
        (root / bundle).mkdir()
        copyfile(CACHE_DIR / bundle / "bundle.json.gz", root / bundle / "bundle.json.gz")
        (root / "eval_features").mkdir()
        pattern = f"real_eval_v2_{row['eval_arm']}_{row['eval_week']}_{row['region']}_d100_*.json.gz"
        for path in (CACHE_DIR / "eval_features").glob(pattern):
            copyfile(path, root / "eval_features" / path.name)
        return verify_stage("m4", independent=True, cache_root=root, results_dir=root)


def main():
    registry = HERE / "registry.jsonl"
    records = [json.loads(line) for line in registry.read_text(encoding="utf-8").splitlines()]
    baseline = {path: sha for r in records if r["run_id"] in BASELINES and r["status"] == "completed"
                for path, sha in r["output_digests"].items()}
    with track_run(task_id="T-009", purpose="Audit the M4 verifier and published measurement hashes",
                   stage="development", code_files=[Path(__file__), *e1_code_files()],
                   registry_path=registry, input_digest=digest_json(baseline),
                   config_digest=digest_file(RESULTS_DIR / "m4-summary.json")) as entry:
        entry.update(experiment="measurements", dataset="Sabancı Wi-Fi 2016",
                     source_sha256=load_json(E2_OUT / "extraction.json")["source_sha256"],
                     model="sealed M4 predictions", split="FENS 2016-11-07, E2 rolling weeks",
                     method="Independent scalar replay and SHA-256 comparison", config=dict(baselines=BASELINES))
        if len(baseline) != 6:
            raise ValueError("Missing pre-audit output hashes")
        actual = {path: digest_file(PROJECT_ROOT / path) for path in baseline}
        changed = [path for path in baseline if actual[path] != baseline[path]]
        if changed:
            raise ValueError(f"Changed measurement outputs: {changed}")
        audit = verify_v2_only()
        entry["metrics"] = dict(verified_outputs=len(actual), verified_predictions=audit["digests_verified"],
                                **audit["independent_replay"])
        entry["output_digests"] = actual
        print(entry["metrics"])


if __name__ == "__main__":
    main()
