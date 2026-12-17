"""Separate run history for measurement replays. Originals are read only."""
from contextlib import contextmanager
from pathlib import Path

from crowd_simulation import PROJECT_ROOT
from experiments.e1.tracking import E2_OUT, digest_file, digest_json, load_json, track_run

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
SEED = 701
REPEATS = 200


@contextmanager
def replay(study, task, purpose, config, inputs):
    files = [HERE / ("pilot.py" if study == "e1" else "e2.py"), HERE / "sampling.py",
             HERE / "tracking.py", *(HERE.parent / study).glob("*.py"),
             PROJECT_ROOT / "crowd_simulation/retarget/pilot_metrics.py",
             PROJECT_ROOT / "crowd_simulation/retarget/motif_library.py"]
    if study == "e2":
        files.extend([HERE.parent / "e1/tracking.py", HERE.parent / "e2/configs/e2.json"])
    original = {p.name: digest_file(p) for p in inputs}
    with track_run(task_id=task, purpose=purpose, stage="development" if study == "e1" else "descriptive",
                   seed=SEED, config_digest=digest_json(config), input_digest=digest_json(original),
                   code_files=files, registry_path=HERE / "registry.jsonl") as entry:
        entry.update(experiment=study.upper(), dataset="Sabancı Wi-Fi 2016",
                     source_sha256=load_json(E2_OUT / "extraction.json")["source_sha256"],
                     model="sealed M4 predictions" if study == "e1" else "observed histories",
                     method=purpose, split=config["split"], config=config, inputs=original)
        RESULTS.mkdir(parents=True, exist_ok=True)
        yield entry
        if any(digest_file(p) != original[p.name] for p in inputs):
            raise ValueError("An original artifact changed during replay")
        entry["output_digests"] = {
            p.relative_to(PROJECT_ROOT).as_posix(): digest_file(p)
            for p in sorted(RESULTS.glob(f"{study}-*"))
        }
