"""Sparse whole-device individual metrics for the rolling-week experiment."""
from collections import Counter, defaultdict
import gzip
import json
import numpy as np
from scipy.sparse import csr_matrix
from scipy.stats import kendalltau
from crowd_simulation.retarget import motif_library
from experiments.measurements.sampling import jsd_rows, subsamples, positive_integer


def prepare(root, weeks):
    result = {}
    for arm in ("A", "B"):
        for week in weeks:
            people = defaultdict(Counter)
            with gzip.open(root / f"{arm}-{week}-days.jsonl.gz", "rt", encoding="utf-8") as stream:
                for line in stream:
                    day = json.loads(line)
                    features = people[day["id"]]
                    features[("days",)] += 1
                    places = set()
                    for span in day["spans"]:
                        stays = [(p, start, end) for p, kind, start, end in span]
                        types = {p: kind for p, kind, start, end in span}
                        for key, _, _ in motif_library.occurrences(stays, types):
                            features[("motif", key)] += 1
                        for i, (place, kind, start, end) in enumerate(span):
                            places.add(place)
                            features[("place", place)] += 1
                            for group in ("overall", kind):
                                features[("occupancy", group, start)] += 1
                                features[("occupancy", group, end)] -= 1
                            if i:
                                features[("dwell", kind, min(end - start, 6),
                                          i < len(span) - 1)] += 1
                                features[("dwell", "overall", min(end - start, 6),
                                          i < len(span) - 1)] += 1
                    features[("distinct", len(places))] += 1
            keys = list({key for counts in people.values() for key, value in counts.items() if value})
            columns = {key: i for i, key in enumerate(keys)}
            rows, cols, values = [], [], []
            for row, counts in enumerate(people.values()):
                for key, value in counts.items():
                    if value:
                        rows.append(row)
                        cols.append(columns[key])
                        values.append(value)
            matrix = csr_matrix((values, (rows, cols)), shape=(len(people), len(keys)))
            result[arm, week] = (list(people), keys, matrix)
    return result


def _matrix(data, selections, columns):
    # Align week-local sparse columns and coalesce rows for each arm/device.
    identities = {}
    blocks = []
    for pair in selections:
        people, keys, matrix = data[pair]
        row_map = np.fromiter((identities.setdefault((pair[0], person), len(identities))
                               for person in people), dtype=np.int64, count=len(people))
        col_map = np.fromiter((columns[key] for key in keys), dtype=np.int64, count=len(keys))
        block = matrix.tocoo()
        blocks.append((row_map[block.row], col_map[block.col], block.data))
    if blocks:
        rows, cols, values = (np.concatenate(items) for items in zip(*blocks))
    else:
        rows = cols = np.array([], dtype=np.int64)
        values = np.array([], dtype=float)
    matrix = csr_matrix((values, (rows, cols)), shape=(len(identities), len(columns)))
    matrix.eliminate_zeros()
    return matrix, list(identities)


def _js(x, y, *, fixed=False):
    if not fixed:
        keep = (x + y) > 0
        x, y = x[keep], y[keep]
    sx, sy = x.sum(), y.sum()
    if not sx or not sy:
        return None
    scale = 1 + len(x) * 1e-6
    p = (x / sx + 1e-6) / scale
    q = (y / sy + 1e-6) / scale
    mid = (p + q) / 2
    return float(np.clip(0.5 * np.sum(p * np.log2(p / mid) + q * np.log2(q / mid)), 0, 1))


def _km(counts):
    risk = counts.sum()
    if not risk:
        return None
    survival = 1.0
    curve = [1.0]
    for t in range(1, 6):
        events, censored = counts[t, 1], counts[t, 0]
        if risk:
            survival *= 1 - events / risk
        risk -= events + censored
        curve.append(survival)
    if risk <= 0 and survival > 1e-12:
        return None
    return np.asarray(curve)


def _calculate(a, b, keys, groups, kinds, *, fixed_motifs=False):
    def js(group):
        ids = groups.get(group, [])
        x, y = a[ids], b[ids]
        return _js(x, y, fixed=fixed_motifs and group == "motif")
    out = {"motif_shape_jsd": js("motif"), "distinct_places_jsd": js("distinct")}
    ids = groups.get("place", [])
    x, y = a[ids], b[ids]
    keep = (x + y) > 0
    x, y = x[keep], y[keep]
    out["rank_frequency_jsd"] = _js(np.sort(x)[::-1], np.sort(y)[::-1])
    out["kendall_tau_b"] = (float(kendalltau(x, y, variant="b").statistic)
                             if len(set(x)) > 1 and len(set(y)) > 1 else None)
    for kind in kinds:
        profiles = []
        for vector in (a, b):
            p = np.zeros(289)
            for idx in groups.get(("occupancy", kind), []):
                p[keys[idx][2]] = vector[idx]
            p = np.cumsum(p)[:288]
            profiles.append(p / p.sum() if p.sum() else None)
        out["occupancy_w1_min" if kind == "overall" else f"occupancy_w1_min:{kind}"] = (float(5 * np.abs(np.cumsum(profiles[0] - profiles[1])[:-1]).sum())
            if all(p is not None for p in profiles) else None)
        curves = []
        for vector in (a, b):
            counts = np.zeros((7, 2))
            for idx in groups.get(("dwell", kind), []):
                _, _, duration, event = keys[idx]
                counts[duration, int(event)] += vector[idx]
            curves.append(_km(counts))
        out["dwell_w1_min" if kind == "overall" else f"dwell_w1_min:{kind}"] = (float(5 * np.abs(curves[0] - curves[1]).sum())
            if all(c is not None for c in curves) else None)
    return out


def compare(data, left, right, *, draws, seed, motif_vocabulary=None, matched_count=None):
    if type(draws) is not int or draws < 0:
        raise ValueError("draws must be a nonnegative integer")
    if len(set(left)) != len(left) or len(set(right)) != len(right):
        raise ValueError("duplicate arm-week selection")
    if matched_count is not None and not positive_integer(matched_count):
        raise ValueError("matched_count must be a positive integer")
    fixed = motif_vocabulary is not None
    if fixed:
        # _matrix coalesces duplicate columns, including all unseen motif keys.
        known = set(motif_vocabulary)
        if len(known) != len(motif_vocabulary) or "__OOV__" in known:
            raise ValueError("motif vocabulary must be unique and exclude __OOV__")
        other = ("motif", "__OOV__")
        projected = {}
        for pair in (*left, *right):
            ids, raw_keys, mat = data[pair]
            mapped = [other if k[0] == "motif" and k[1] not in known else k for k in raw_keys]
            projected[pair] = (ids, mapped, mat)
        data = projected
    observed = {key for selection in (left, right) for pair in selection for key in data[pair][1]}
    if fixed:
        observed.update(("motif", k) for k in known)
        observed.add(other)
    keys = sorted(observed, key=repr)
    columns = {key: i for i, key in enumerate(keys)}
    matrices, identities = zip(*(_matrix(data, selection, columns) for selection in (left, right)))
    groups = defaultdict(list)
    kinds = {"overall"}
    for i, key in enumerate(keys):
        groups[key[0]].append(i)
        if key[0] in ("dwell", "occupancy"):
            groups[key[:2]].append(i)
            kinds.add(key[1])
    kinds = sorted(kinds)
    totals = [np.asarray(matrix.sum(axis=0)).ravel() for matrix in matrices]
    metrics = _calculate(*totals, keys, groups, kinds, fixed_motifs=fixed)
    samples = defaultdict(list)
    rng = np.random.default_rng(seed)
    if matched_count:
        inner_rng = np.random.default_rng([seed, 1])
        matched = []
    strata = [[np.array([i for i, identity in enumerate(ids) if identity[0] == arm], dtype=int)
               for arm in ("A", "B")] for ids in identities]
    for offset in range(0, draws, 32):
        n = min(32, draws - offset)
        boot = []
        for matrix, side_strata in zip(matrices, strata):
            weights = np.zeros((n, matrix.shape[0]))
            for indices in side_strata:
                if len(indices):
                    picks = rng.integers(len(indices), size=(n, len(indices)))
                    for row in range(n):
                        weights[row, indices] = np.bincount(picks[row], minlength=len(indices))
            boot.append(np.asarray(weights @ matrix))
        for i in range(n):
            result = _calculate(boot[0][i], boot[1][i], keys, groups, kinds, fixed_motifs=fixed)
            if matched_count:
                vectors = [side[i, groups["motif"]] for side in boot]
                if min(v.sum() for v in vectors) >= matched_count:
                    x, y = (subsamples(v, matched_count, 8, inner_rng) for v in vectors)
                    matched.append(float(jsd_rows(x, y).mean()))
            for name, value in result.items():
                if value is not None and np.isfinite(value):
                    samples[name].append(value)
    intervals = {name: ([float(v) for v in np.percentile(samples[name], [2.5, 97.5])]
                        if samples[name] else None) for name in metrics}
    support = {"left_devices": len(identities[0]), "right_devices": len(identities[1]),
               "left_device_days": int(totals[0][columns[("days",)]]) if ("days",) in columns else 0,
               "right_device_days": int(totals[1][columns[("days",)]]) if ("days",) in columns else 0,
               "bootstrap_valid": {name: len(samples[name]) for name in metrics}, "bootstrap_draws": draws}
    if matched_count:
        support["matched_valid"] = len(matched)
        support["matched_interval"] = np.percentile(matched, [2.5, 97.5]).tolist() if matched else None
    return {"metrics": metrics, "intervals": intervals, "support": support}
