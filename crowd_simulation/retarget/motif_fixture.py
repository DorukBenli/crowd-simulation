"""Deterministic synthetic campus for exercising the WI-2 to WI-3 file interface."""

import gzip
import hashlib
import json

from .identity import StateDataset, fit_split, partition, save_map, week_split


def _records(path, records):
    data = "".join(json.dumps(r, sort_keys=True) + "\n" for r in records).encode()
    path.parent.mkdir(exist_ok=True, parents=True)
    packed = gzip.compress(data, mtime=0)
    path.write_bytes(packed)
    return dict(rows=len(records), sha256=hashlib.sha256(packed).hexdigest(), bytes=len(packed))


def synthetic_extraction(root, config, *, include_validation=False):
    extraction = root / "synthetic"
    weeks, validation = week_split(config)
    if include_validation:
        weeks = [*weeks, validation]
    names = {"a": "FASS_1001", "alias": "FASS_1001_AP2", "b": "FASS_Cafe",
             "c": "FENS_2001", "d": "FENS_Amfi", "e": "FENS_Merdiven"}
    people = []
    for arm in ("A", "B"):
        ids = (f"fixture-person-{i}" for i in range(1000))
        members = [p for p in ids if partition(p) == arm][:8]
        people.extend(members)
    for i in range(len(people)):
        names[f"u{i}"] = f"MIX_Annex_{i}"
    catalog = _records(extraction / "access_points.jsonl.gz",
                       [dict(id=k, name=v) for k, v in sorted(names.items())])
    meta = []
    for week in weeks:
        rows = []
        for i, person in enumerate(people):
            runs = []
            for day in range(7):
                t = day * 288
                start = 72 + 12 * (i // 2) + day % 3 + (2 if week == validation else 0)
                dwell = 5 + day % 3
                # An AP alias within a stay, two returns, a masked excursion,
                # one unknown bin and a long personal stationary observation.
                lengths = [(start, None), (3, "a"), (3, "alias"), (dwell, "b"), (dwell + 1, "a"),
                           (6, "c"), (dwell, "d"), (dwell + 1, "e"), (6, "c"), (6, "b"),
                           (1, None), (6, "a"), (20, f"u{i}")]
                for duration, ap in lengths:
                    runs.append([t, t + duration, ap])
                    t += duration
                runs.append([t, (day + 1) * 288, None])
            compressed = []
            for a, b, ap in runs:
                if compressed and compressed[-1][2] == ap:
                    compressed[-1][1] = b
                else:
                    compressed.append([a, b, ap])
            known = sum(b - a for a, b, ap in compressed if ap is not None)
            rows.append(dict(id=person, runs=compressed, known_bins=known, unknown_bins=2016 - known))
        rows.append({**rows[0], "id": "zz-fixture-duplicate"})
        info = _records(extraction / "weeks" / week / "states.jsonl.gz", rows)
        meta.append(dict(week=week, complete=True, files={"states.jsonl.gz": info}))
    manifest = dict(schema_version=1, complete=True, weeks=meta, source_kind="synthetic",
                    staging={"catalogs": {"access_points.jsonl.gz": catalog}})
    (extraction / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    artifact, _ = fit_split(StateDataset(extraction), config)
    identity_map = root / "synthetic-identity.json"
    save_map(identity_map, artifact)
    return extraction, identity_map
