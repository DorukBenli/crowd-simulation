"""Versioned manifest and outcome-free enumeration for the E1 v2 evaluation."""
from datetime import datetime, timezone
from pathlib import Path

from experiments.e1.contracts import enumerate_stage_cells, load_config, ContractError
from experiments.e1.freeze import scientific_code_files
from experiments.e1.sources import check_sources
from experiments.e1.sabanci_scene import build_static_scene
from experiments.e1.train import bundle_cache_key
from experiments.e1.tracking import (PROJECT_ROOT, CACHE_DIR, CONFIGS_DIR, GRAPH_DIR, code_hash,
    digest_json, digest_file, env_snapshot, git_revision, load_json, save_json)
from .decision import PAIRS, INDIVIDUAL

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
ROOT = PROJECT_ROOT / "output" / "v2"
REGISTRY = HERE / "registry.jsonl"
NAME = "prereg-e1-v2"
LOCK = HERE / "configs" / (NAME + ".json")
V1 = CONFIGS_DIR / "prereg-e1-v1.json"


def files():
    deps = [p for folder in (GRAPH_DIR, PROJECT_ROOT / "crowd_simulation" / "retarget")
            for p in folder.glob("*.py") if not p.name.startswith("test")]
    deps.extend(HERE.parent / "measurements" / p for p in ("sampling.py", "pilot.py", "tracking.py"))
    return sorted([*scientific_code_files(), *deps,
                   *(HERE / p for p in ("__init__.py", "scoring.py", "decision.py", "protocol.py",
                                        "run.py", "audit.py", "tables.py"))])


def bundle_path(region, arm, key):
    return CACHE_DIR / f"{region}_{arm}_d100_{key}" / "bundle.json.gz"


def planned(cfg):
    ids = [cell.cell_id for cell in enumerate_stage_cells(cfg, "m5")]
    if len(ids) != 480 or len(set(ids)) != 480:
        raise ContractError("Expected 480 unique cases")
    return ids


def manifest(cfg, *, dry=False):
    # The dry run touches training files and metadata only. The freeze and execution
    # additionally validate compressed input digests without decoding future sessions.
    preflight = check_sources(stage="fit", cfg=cfg, verify_all_digests=not dry)
    v1 = load_json(V1)
    original = v1["lock_manifest"]
    inputs = {k: preflight[k] for k in ("source_sha256", "place_sha256", "staged_digests_sha256")}
    inputs["static_scene_sha256"] = build_static_scene(cfg=cfg)["scene_sha256"]
    if any(original[k] != value for k, value in inputs.items()):
        raise ContractError("Changed source or scene since v1")
    bundles = {}
    for name, spec in original["fold_bundles"].items():
        region, arm = name.split("__")
        names = [f"{arm}-{week}-sessions.jsonl.gz" for week in cfg["calendar"]["train_weeks"]]
        source = digest_json(dict(place_sha256=preflight["place_sha256"],
                                  train_staged={key: preflight["staged"][key] for key in names}))
        expected = bundle_cache_key(train_arm=arm, region=region, density=1., sampling_seed=None,
                                    cfg=cfg, source_fingerprint=source,
                                    scene_sha256=inputs["static_scene_sha256"])
        if expected != spec["bundle_key"]:
            raise ContractError(f"Fit key no longer matches masked October inputs for {name}")
        path = bundle_path(region, arm, spec["bundle_key"])
        fit = load_json(path.with_name("manifest.json"))
        if any(fit[k] != v for k, v in spec.items()) or fit["status"] != "completed":
            raise ContractError(f"Stale fit metadata {name}")
        bundles[name] = dict(spec, file_sha256=digest_file(path))
    ids = planned(cfg)
    if len(bundles) != 8 or digest_json(ids) != original["planned_m5_cells_sha256"]:
        raise ContractError("Changed matrix")
    sources = files()
    return dict(**inputs, fold_bundles=bundles, environment=env_snapshot(),
                code_files={p.relative_to(PROJECT_ROOT).as_posix(): digest_file(p) for p in sources},
                code_sha256=code_hash(sources), decisions_md_sha256=digest_file(HERE / "decisions.md"),
                v1_sha256=digest_file(V1), v1_registry_sha256=digest_file(V1.parents[1] / "registry.jsonl"),
                planned_m5_cell_count=len(ids), planned_m5_cells_sha256=digest_json(ids),
                reference_recipe=original["reference_recipe"], random_stream_recipe=original["random_stream_recipe"])


def freeze():
    if LOCK.exists():
        raise ContractError("Refusing to overwrite v2 registration")
    cfg = load_config()
    cfg.update(lock_name=NAME, locked=True, state="locked_preregistration",
               base_revision=git_revision(), locked_utc=datetime.now(timezone.utc).isoformat())
    cfg["stages"]["m5"]["required_lock"] = NAME
    cfg["scoring"]["primary"] = list(PAIRS)
    cfg["scoring"]["reference"] = "median of all six unequal October week pairs, both cross-arm directions, masked support"
    cfg["scoring"]["contrasts"].pop("shape")
    cfg["scoring"]["contrasts"].update({k: [base, INDIVIDUAL] for k, (base, _) in PAIRS.items()})
    cfg["scoring"]["matched"] = dict(repeats=200, inner_repeats=8, seed=701,
        budget="global minimum over primary eligible cells, observations and historical controls",
        group_budget="per seed minimum of observed, Individual, Group and Shuffled tracks")
    cfg["decision_rule"] = cfg.pop("proposed_shape_rule")
    cfg["decision_rule"].update(method=INDIVIDUAL, require_all_draws=True,
                                require_all_primary_endpoints=True, require_all_16_folds=True)
    cfg["lock_manifest"] = manifest(cfg)
    cfg["lock_sha256"] = digest_json(cfg)
    save_json(LOCK, cfg)
    return cfg


def verify(*, dry=False):
    cfg = load_config(LOCK)
    if not cfg.get("locked") or cfg.get("lock_name") != NAME or (
            cfg.get("lock_sha256") != digest_json({k: v for k, v in cfg.items() if k != "lock_sha256"})):
        raise ContractError("Invalid v2 registration")
    if cfg["lock_manifest"] != manifest(cfg, dry=dry):
        raise ContractError("Changed inputs, environment, rules or scientific code")
    return cfg


def enumeration(cfg):
    ids = planned(cfg)
    return dict(lock_sha256=cfg["lock_sha256"], count=len(ids), ids=ids, unique=len(set(ids)))
