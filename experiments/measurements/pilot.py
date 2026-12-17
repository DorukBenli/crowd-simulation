"""Score sealed November 7 FENS predictions. Never fit, simulate or open M5."""
import csv
from itertools import combinations
from statistics import mean, median

import numpy as np
from scipy.spatial.distance import jensenshannon

from experiments.e1.contracts import enumerate_stage_cells, load_config
from experiments.e1.references import distance_ratio
from experiments.e1.runner import (
    _load_gz_json, _load_or_extract_real_week_features, _real_feature_cache_path,
    _restore_feature_from_storage, _write_csv,
)
from experiments.e1.sabanci_scene import build_static_scene
from experiments.e1.tracking import (
    CACHE_DIR, RESULTS_DIR, RUNS_DIR, digest_file, digest_json, load_json, log, save_json,
)
from experiments.e1.uncertainty import compute_primary_contrasts_with_bootstrap
from experiments.e1.verify import _indep_km_w1, _indep_occ_w1, _indep_smoothed_jsd
from .sampling import count_vector, jsd_rows, point_samples
from .tracking import REPEATS, RESULTS, SEED, replay

FIELDS = ("motifs_all", "dwell_overall", "occupancy_all", "volume")
PRIMARY = ("Ours-Individual", "B2")
GROUP = ("Ours-Group", "Ours-Shuffled")
SMOOTHING = 1e-6


def _check(actual, expected):
    np.testing.assert_allclose(actual, expected, atol=1e-10, rtol=0)


def _full(left, right, support):
    """Independent scalar implementations used for the original audit."""
    return (_indep_smoothed_jsd(left["motifs_all"], right["motifs_all"], support, SMOOTHING),
            _indep_km_w1(left["dwell_overall"], right["dwell_overall"], 30),
            _indep_occ_w1(left["occupancy_all"], right["occupancy_all"]))


def _measured(x, y):
    scores = jsd_rows(x, y, SMOOTHING)
    # Cross-check the sampled estimator with an independent distance implementation.
    p, q = (v / v.sum(axis=1, keepdims=True) + SMOOTHING for v in (x, y))
    _check(scores, jensenshannon(p, q, base=2, axis=1) ** 2)
    return float(scores.mean())


def _checked_real_features(arm, week, region, group_keys, scene, cfg, *, cache_root=CACHE_DIR):
    """Re-extract from detector records and compare to the persisted features, even on a warm run."""
    cohort = int(cfg["extraction"]["scoring_cohort_window_weeks"])
    path = _real_feature_cache_path(cache_root, arm, week, region, 1.0, None, cohort, group_keys)
    # A cold run creates the cache. On a warm run keep the original for the check.
    fresh = _load_or_extract_real_week_features(
        arm, week, region, 1.0, None, group_keys, scene, cfg,
        stage="m4", cache_root=cache_root, fresh=path.exists())
    cached = _restore_feature_from_storage(_load_gz_json(path))
    for name in (*FIELDS, "devices", "per_device_indiv"):
        if fresh[name] != cached[name]:
            raise ValueError(f"Cache mismatch in {name}")
    if fresh["per_device_occ"].keys() != cached["per_device_occ"].keys():
        raise ValueError("Cache mismatch in occupancy device set")
    for profile in ("all", "weekday", "weekend"):
        for dev, profiles in fresh["per_device_occ"].items():
            np.testing.assert_array_equal(profiles[profile], cached["per_device_occ"][dev][profile])
        _check(sum(d[profile] for d in cached["per_device_occ"].values()), cached["occupancy_" + profile])
    return cached


def _load_inputs(cfg, originals, summary):
    cells = enumerate_stage_cells(cfg, "m4")
    if len(originals) != 60 or set(originals) != {c.cell_id for c in cells}:
        raise ValueError("Original development table does not match the 60 planned cells")
    if digest_json(cfg) != summary["config_sha256"]:
        raise ValueError("M4 configuration changed")
    folds = {}
    scene = build_static_scene(cfg=cfg)
    for cell in cells:
        f = cell.fold
        row = originals[cell.cell_id]
        folder = RUNS_DIR / "m4" / cell.cell_id
        done = load_json(folder / "done.json")
        path = folder / "region_features.json.gz"
        if (done["cell"] != cell.to_dict() or done["status"] != "completed" or row["eligible"] != "True"
                or done["cache_key"]["code_sha256"] != summary["code_sha256"]
                or done["cache_key"]["config_sha256"] != summary["config_sha256"]
                or done["prediction_sha256"] != row["prediction_sha256"]
                or digest_file(path) != row["prediction_sha256"]):
            raise ValueError(f"Invalid sealed prediction {cell.cell_id}")
        key = done["cache_key"]["bundle_key"]
        if f.train_arm not in folds:
            log(f"Checking frozen support and device cache for {f.train_arm} to {f.eval_arm}")
            bundle_dir = CACHE_DIR / f"FENS_{f.train_arm}_d100_{key}"
            fit = _load_gz_json(bundle_dir / "bundle.json.gz")
            manifest = load_json(bundle_dir / "manifest.json")
            support = fit["individual_support"]
            if (fit["train_weeks"] != list(f.train_weeks) or fit["train_arm"] != f.train_arm
                    or fit["region"] != f.region or fit["bundle_key"] != key
                    or digest_json(support) != manifest["individual_support_sha256"]):
                raise ValueError("Wrong M4 vocabulary")
            group_keys = set(fit["group_model"]["structural_support"])
            del fit
            cached = _checked_real_features(f.eval_arm, f.eval_week, f.region, group_keys, scene, cfg)
            folds[f.train_arm] = dict(region=f.region, eval_week=f.eval_week, train_arm=f.train_arm,
                                      eval_arm=f.eval_arm, individual_support=support, bundle_key=key,
                                      real_feat=cached, seeds={})
        fold = folds[f.train_arm]
        if key != fold["bundle_key"]:
            raise ValueError("Mixed M4 fits")
        sim = _restore_feature_from_storage(_load_gz_json(path))
        fold["seeds"].setdefault(f.seed, {})[cell.method] = {k: sim[k] for k in FIELDS}
        del sim

    # These three region metrics do not use a structural group vocabulary.
    history = {}
    ids = {f["eval_arm"]: set(f["real_feat"]["devices"]) for f in folds.values()}
    for week in cfg["calendar"]["train_weeks"]:
        for arm in ids:
            real = _load_or_extract_real_week_features(arm, week, "FENS", 1.0, None, set(),
                                                       scene, cfg, stage="audit")
            ids[arm].update(real["devices"])
            history[arm, week] = {k: real[k] for k in FIELDS}
            del real
    if ids["A"] & ids["B"]:
        raise ValueError("Overlapping evaluation arms")
    return list(folds.values()), history


def window_counts(folds, history):
    """A low-count secondary method cannot change the primary comparison."""
    observed = [*history.values(), *(f["real_feat"] for f in folds)]
    seeds = [methods for f in folds for methods in f["seeds"].values()]
    ceiling = min(sum(r["motifs_all"].values()) for r in observed)

    def budget(methods, limit):
        return min(limit, *(sum(s[m]["motifs_all"].values()) for s in seeds for m in methods))

    primary = budget(PRIMARY, ceiling)
    group = budget(GROUP, primary)
    return {**dict.fromkeys(PRIMARY, primary), **dict.fromkeys(GROUP, group),
            "B1": budget(["B1"], primary), "B4": budget(["B4"], primary)}


def _references(cfg, fold, history, original, n):
    a = fold["train_arm"]
    support = fold["individual_support"]
    samples = {key: point_samples(count_vector(v["motifs_all"], support), n, REPEATS, SEED,
                                  "FENS", a, "history", *key) for key, v in history.items()}
    rows = []
    for w1, w2 in combinations(cfg["calendar"]["train_weeks"], 2):
        for left, right in cfg["directions"]:
            keys = (left, w1), (right, w2)
            x, y = (history[key] for key in keys)
            full = _full(x, y, support)
            for name, value in zip(("primary_shape_jsd", "dwell_w1_overall", "occupancy_w1_overall"), full):
                _check(value, original[name]["pair_values"][len(rows)])
            rows.append(dict(train_arm=a, left_arm=left, left_week=w1, right_arm=right, right_week=w2,
                             left_windows=sum(x["motifs_all"].values()), right_windows=sum(y["motifs_all"].values()),
                             n=n, full_jsd=full[0], matched_jsd=_measured(*(samples[k] for k in keys)),
                             dwell_min=full[1], occupancy_min=full[2]))
    return rows


def score_cells(cfg, folds, history, originals, summary, budgets):
    rows, references = [], []
    for fold in folds:
        a, b = fold["train_arm"], fold["eval_arm"]
        support = fold["individual_support"]
        real = fold["real_feat"]
        labels = (fold["region"], fold["eval_week"], a, b)
        old = summary["references"][f"FENS__{a}"]["summary"]
        for n in sorted(set(budgets.values())):
            pairs = _references(cfg, fold, history, old, n)
            references.extend(pairs)
            floor = median(p["matched_jsd"] for p in pairs)
            observed = point_samples(count_vector(real["motifs_all"], support), n, REPEATS, SEED,
                                     *labels, "observed")
            for cell in enumerate_stage_cells(cfg, "m4"):
                if cell.fold.train_arm != a or budgets[cell.method] != n:
                    continue
                seed = cell.fold.seed
                sim = fold["seeds"][seed][cell.method]
                before = originals[cell.cell_id]
                full = _full(sim, real, support)
                _check(full, [float(before[k]) for k in ("primary_shape_jsd", "dwell_w1_min", "occupancy_w1_min")])
                _check(median(p["full_jsd"] for p in pairs), float(before["primary_shape_d_real"]))
                draws = point_samples(count_vector(sim["motifs_all"], support), n, REPEATS,
                                      SEED, *labels, "sim", seed)
                matched = _measured(draws, observed)
                ratio, reason = distance_ratio(matched, floor)
                rows.append(dict(cell_id=cell.cell_id, train_arm=a, eval_arm=b, seed=seed, method=cell.method,
                                 sim_windows=sum(sim["motifs_all"].values()), real_windows=sum(real["motifs_all"].values()),
                                 n=n, full_jsd=full[0], full_reference=float(before["primary_shape_d_real"]),
                                 full_ratio=float(before["primary_shape_ratio"]), matched_jsd=matched,
                                 matched_reference=floor, matched_ratio=ratio, ratio_reason=reason,
                                 dwell_min=full[1], dwell_reference=old["dwell_w1_overall"]["d_real"],
                                 occupancy_min=full[2], occupancy_reference=old["occupancy_w1_overall"]["d_real"]))
    return rows, references


def _contrast_rows(results, cells, mode):
    rows = []
    for fold in results["folds"]:
        a = fold["train_arm"]
        for name, contrast in fold["contrasts"].items():
            column = mode + "_jsd" if name == "motif" else name + "_min"
            scores = {(r["seed"], r["method"]): r[column] for r in cells if r["train_arm"] == a}
            seeds = sorted({seed for seed, method in scores})
            for seed, actual in zip(seeds, contrast["seed_deltas"], strict=True):
                left = scores.get((seed, contrast["left_method"]))
                right = scores.get((seed, contrast["right_method"]))
                if left is None or right is None:
                    if actual is not None:
                        raise ValueError("A missing seed pair contributed to a contrast")
                else:
                    _check(actual, left - right)
            lower, upper = contrast["ci_95"] or (None, None)
            rows.append(dict(mode=mode, train_arm=a, metric=name, baseline=contrast["left_method"],
                             delta=contrast["point_delta"], lower=lower, upper=upper,
                             valid_draws=contrast["valid_bootstrap_draws"]))
    for name, pooled in results["pooled"].items():
        members = [r for r in rows if r["metric"] == name]
        defined = [r["delta"] for r in members if r["delta"] is not None]
        if defined:
            _check(pooled["pooled_mean_delta"], mean(defined))
        elif pooled["pooled_mean_delta"] is not None:
            raise ValueError("A pooled estimate requires a defined fold")
        lower, upper = pooled["ci_95"] or (None, None)
        rows.append(dict(mode=mode, train_arm="both", metric=name, baseline=members[0]["baseline"],
                         delta=pooled["pooled_mean_delta"], lower=lower, upper=upper,
                         valid_draws=pooled["valid_bootstrap_draws"]))
    return rows


def main():
    cfg = load_config()
    inputs = [RESULTS_DIR / f"m4-{name}" for name in ("cells.csv", "metrics.csv", "contrasts.csv", "summary.json")]
    settings = dict(split="FENS 2016-11-07 A/B swapped", training=cfg["calendar"]["train_weeks"],
                    seeds=cfg["stages"]["m4"]["seeds"], repeats=REPEATS, inner_repeats=8,
                    draws=cfg["uncertainty"]["draws"], confidence=cfg["uncertainty"]["confidence"])
    with replay("e1", "T-005", "Full and matched FENS distances and paired intervals", settings, inputs) as entry:
        with inputs[0].open(encoding="utf-8", newline="") as handle:
            original_rows = list(csv.DictReader(handle))
        if len(original_rows) != 60:
            raise ValueError("Expected 60 original M4 rows")
        originals = {row["cell_id"]: row for row in original_rows}
        summary = load_json(inputs[-1])
        folds, history = _load_inputs(cfg, originals, summary)
        budgets = window_counts(folds, history)
        if min(budgets.values()) < 1:
            raise ValueError("Empty distribution, cannot reproduce the complete M4 pilot")
        log(f"Verified predictions and real features. Counts {budgets}")
        cells, pairs = score_cells(cfg, folds, history, originals, summary, budgets)
        contrasts, details = [], {}
        for mode, n in (("full", None), ("matched", budgets["B2"])):
            log(f"Bootstrapping {mode} primary contrasts")
            details[mode] = compute_primary_contrasts_with_bootstrap(
                folds, window_count=n, draws=settings["draws"], seed=SEED, confidence=settings["confidence"],
                repeats=REPEATS, inner_repeats=settings["inner_repeats"])
            contrasts.extend(_contrast_rows(details[mode], cells, mode))
        for name, rows in (("cells", cells), ("controls", pairs), ("contrasts", contrasts)):
            _write_csv(RESULTS / f"e1-{name}.csv", rows)
        save_json(RESULTS / "e1-bootstrap.json", details)
        entry["metrics"] = dict(cells=len(cells), counts=budgets, pairs=len(pairs),
                                original_model_sha256=summary["code_sha256"],
                                matched={k: v["pooled_mean_delta"] for k, v in details["matched"]["pooled"].items()})
        log(str(entry["metrics"]))


if __name__ == "__main__":
    main()
