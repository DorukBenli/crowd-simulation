"""Replay matched scores from sealed histograms and pool independent seed pairs."""
from collections import defaultdict
import hashlib
import json
from statistics import mean

import numpy as np
from scipy.spatial.distance import jensenshannon
from scipy.stats import wasserstein_distance

from experiments.e1.metrics import fixed_support_jsd, _weighted_km_w1
from experiments.e1.runner import _load_gz_json, _real_feature_cache_path, _restore_feature_from_storage
from experiments.e1.sources import audit_arm_disjointness
from experiments.e1.tracking import digest_file, digest_json, load_json, RESULTS_DIR
from .protocol import bundle_path
from .decision import PAIRS, INDIVIDUAL


def sample(counts, support, n, labels):
    # Independent direct indexing, fixed stream recipe and OOV bucket.
    hist = [int(counts.get(k, 0)) for k in support]
    hist.append(int(sum(counts.values())) - sum(hist))
    key = json.dumps([701, *labels], separators=(",", ":")).encode()
    seed = int.from_bytes(hashlib.sha256(key).digest()[:16], "little")
    if sum(hist) == n:
        return np.tile(hist, (200, 1))
    return np.random.default_rng(seed).multivariate_hypergeometric(hist, n, size=200)


def divergence(a, b, support, n, labels, seed, group=False):
    if not n:
        return None
    prefix, eps = ("group_", 0.) if group else ("", 1e-6)
    p = sample(a, support, n, (*labels, prefix + "sim", seed)) / n + eps
    q = sample(b, support, n, (*labels, prefix + "observed")) / n + eps
    return float(np.mean(jensenshannon(p, q, base=2, axis=1) ** 2))


def check(diffs, actual, expected):
    if actual is None and expected is None:
        return
    if actual is None or expected is None or not abs(actual - expected) <= 1e-8:
        raise ValueError(f"Independent replay mismatch {actual} vs {expected}")
    diffs.append(abs(actual - expected))


def seals(cfg, runs, cells):
    manifest = cfg["lock_manifest"]
    totals = defaultdict(int)
    digests = {}
    config_sha = digest_json(cfg)
    for c in cells:
        folder = runs / "m5" / c.cell_id
        done = load_json(folder / "done.json")
        key = manifest["fold_bundles"][f"{c.fold.region}__{c.fold.train_arm}"]["bundle_key"]
        expected = dict(schema_version=cfg["schema_version"], cell_id=c.cell_id, bundle_key=key,
                        config_sha256=config_sha, code_sha256=manifest["code_sha256"],
                        lock_sha256=cfg["lock_sha256"])
        digests[c.cell_id] = digest_file(folder / "region_features.json.gz")
        if (done["cell"] != c.to_dict() or done["cache_key"] != expected
                or done["status"] != "completed" or done["prediction_sha256"] != digests[c.cell_id]):
            raise ValueError(f"Invalid seal for {c.cell_id}")
        for k in ("overlap_violations", "incorrect_colocation", "overflow_person_bins"):
            totals[k] += int(done["verification"][k])
        if c.method == "Ours-Shuffled":
            if not done["extra_meta"]["timing_control_audit"]["immutable_bindings_verified"]:
                raise ValueError("Shuffled binding changed")
            totals["paired_hashes"] += 1
    if totals["overlap_violations"] or totals["incorrect_colocation"]:
        raise ValueError("Invalid binding")
    return dict(totals, verified=len(digests), predictions_sha256=digest_json(digests))


def fold_replay(cfg, rows, runs, cache, *, stage="m5"):
    first = next(r for r in rows if r["eligible"])
    fields = ("region", "eval_week", "train_arm", "eval_arm")
    labels = tuple(first[k] for k in fields)
    region, week, arm, target = labels
    spec = cfg["lock_manifest"]["fold_bundles"][f"{region}__{arm}"]
    fit = _load_gz_json(bundle_path(region, arm, spec["bundle_key"]))
    vocab = fit["individual_support"]
    groups = fit["group_model"]["structural_support"]
    del fit
    path = _real_feature_cache_path(cache, target, week, region, 1., None, 1, groups)
    real = _restore_feature_from_storage(_load_gz_json(path))
    diffs = []
    selected = [r for r in rows if tuple(r[k] for k in fields) == labels]
    if len(selected) != 30:
        raise ValueError("Incomplete verification fold")
    for row in selected:
        sim = _restore_feature_from_storage(_load_gz_json(runs / stage / row["cell_id"] / "region_features.json.gz"))
        for side, x in (("sim", sim), ("real", real)):
            check(diffs, row[side + "_primary_window_count"], sum(x["motifs_all"].values()))
            check(diffs, row[side + "_in_r_device_minutes"], 5 * sum(x["occupancy_all"]))
            for k in ("active_in_r_device_days", "primary_window_all_in_r",
                      "primary_window_crossing", "detected_group_count"):
                check(diffs, row[side + "_" + k], x["volume"][k])
        check(diffs, row["matched_jsd"], divergence(sim["motifs_all"], real["motifs_all"],
              vocab, row["n"], labels, row["seed"]))
        check(diffs, row["group_matched_jsd"], divergence(sim["group_seq_all"], real["group_seq_all"],
              groups, row["group_n"], labels, row["seed"], True))
        check(diffs, row["full_jsd"], fixed_support_jsd(sim["motifs_all"], real["motifs_all"], vocab)["value"])
        check(diffs, row["dwell_min"], _weighted_km_w1(sim["dwell_overall"], real["dwell_overall"], 30)[0])
        grid = np.arange(288) * 5
        occ = (wasserstein_distance(grid, grid, sim["occupancy_all"], real["occupancy_all"])
               if sum(sim["occupancy_all"]) and sum(real["occupancy_all"]) else None)
        check(diffs, row["occupancy_min"], occ)
    return dict(labels=labels, rows=len(selected), checks=len(diffs), max_abs_diff=max(diffs))


def pooled_replay(rows, bootstrap):
    by_seed = defaultdict(dict)
    diffs = []
    for r in rows:
        if not r["eligible"]:
            continue
        key = tuple(r[k] for k in ("region", "eval_week", "train_arm", "eval_arm", "seed"))
        if r["method"] in by_seed[key]:
            raise ValueError("Duplicate method")
        by_seed[key][r["method"]] = r
        for side in ("sim_", "real_"):
            check(diffs, r[side + "primary_window_count"],
                  r[side + "primary_window_all_in_r"] + r[side + "primary_window_crossing"])
        for k, ratio in (("in_r_device_minutes", "device_minutes"), ("primary_window_count", "primary_window_count")):
            check(diffs, r["vol_ratio_" + ratio], r["sim_" + k] / r["real_" + k] if r["real_" + k] else None)
    out = {}
    for metric, (base, field) in PAIRS.items():
        by_fold = defaultdict(list)
        for key, methods in sorted(by_seed.items()):
            a, b = methods[base][field], methods[INDIVIDUAL][field]
            by_fold[key[:-1]].append(a - b if a is not None and b is not None else None)
        buildings = defaultdict(list)
        for f in bootstrap["folds"]:
            key = tuple(f[k] for k in ("region", "eval_week", "train_arm", "eval_arm"))
            values = by_fold[key]
            ref = f["contrasts"][metric]
            for v, expected in zip(values, ref["seed_deltas"], strict=True):
                check(diffs, v, expected)
            valid = [v for v in values if v is not None]
            check(diffs, mean(valid) if valid else None, ref["point_delta"])
            if valid:
                buildings[key[0]].append(mean(valid))
        for region, vals in buildings.items():
            check(diffs, mean(vals), bootstrap["buildings"][region][metric]["mean_delta"])
        point = mean(map(mean, buildings.values())) if buildings else None
        check(diffs, point, bootstrap["pooled"][metric]["pooled_mean_delta"])
        out[metric] = point
    return dict(paired_seeds=len(by_seed), pooled=out, max_abs_diff=max(diffs, default=0))


def audit(cfg, rows, bootstrap, runs, cache, verified):
    split = audit_arm_disjointness(cfg=cfg)
    previous = {name: load_json(RESULTS_DIR / (name + "-audit.json"))["all_passed"]
                for name in ("parity", "leakage")}
    complete = (verified["verified"] == len(rows) == len({r["cell_id"] for r in rows}) == 480
                and verified["paired_hashes"] == 80 and all(previous.values())
                and digest_json({r["cell_id"]: r["prediction_sha256"] for r in rows}) == verified["predictions_sha256"])
    return dict(all_passed=complete, seals=verified, prior_checks=previous, arm_overlap=split["overlap"],
                fold=fold_replay(cfg, rows, runs, cache), pooled=pooled_replay(rows, bootstrap))
