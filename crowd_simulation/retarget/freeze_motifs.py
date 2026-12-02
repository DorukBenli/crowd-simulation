"""Freeze WI-3 training libraries, including A/B swaps, E1 oracles and E3."""

import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from crowd_simulation import PROJECT_ROOT
from .identity import LinkedStateDataset, digest, partition, read_json, week_split
from .motif_events import attach_member_motifs, detect_week
from .motif_library import (MAX_SAMPLES, MIN_DATES, MIN_DAYS, MIN_PEOPLE, PLACE_TYPES,
                            MotifMiner, place_spans, shared_type, validate_export)
from social_behaviors.campus_places import resolve_places
from social_behaviors.pattern_data import file_hash, split_days


PIPELINE = PROJECT_ROOT / "pipeline" / "behavior-library"
SOCIAL = PROJECT_ROOT / "implementation" / "social-behavior-library" / "social_behaviors"
GRAPH = PROJECT_ROOT / "implementation" / "crowd-simulation-group-graph"


def write_line(handle, value):
    json.dump(value, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    handle.write("\n")


def write_json(path, value):
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        write_line(handle, value)


def file_hashes(folder):
    return {p.relative_to(folder).as_posix(): file_hash(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def code_hashes():
    paths = [Path(__file__).with_name(f) for f in (
        "freeze_motifs.py", "identity.py", "link_groups.py", "link_evidence.py",
        "motif_events.py", "motif_library.py", "detector_check.py")]
    paths.extend(SOCIAL / f for f in ("campus_places.py", "pattern_data.py", "pattern_assets.py",
                                      "evidence.py", "catalog.json"))
    paths.extend(GRAPH / f for f in ("graph_files.py", "export_dataset.py", "build_graph.py",
                                    "recurrence_graph.py", "taxonomy.json", "profile_sessions.py"))
    return {p.relative_to(PROJECT_ROOT).as_posix(): file_hash(p) for p in paths}


def folds(registry, buildings, regions):
    places = registry["places"]
    regions = dict(regions)
    for building in buildings:
        if building in regions:
            raise ValueError("Duplicate region: " + building)
        regions[building] = [p for p, row in places.items() if row["building"] == building]
    result = {}
    for region, members in sorted(regions.items()):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", region):
            raise ValueError("Use alphanumeric region names with hyphens or underscores")
        if not isinstance(members, list) or not members or not set(members) <= places.keys():
            raise ValueError("Region needs a nonempty list of known places: " + region)
        for arm in ("A", "B"):
            for side in ("outside", "inside"):
                result[f"{arm}-{side}-{region}"] = dict(partition=arm, side=side, region=region,
                                                        region_places=sorted(set(members)))
    result["E3-full"] = dict(partition="all", side="full", region=None, region_places=[])
    return result


def materialize(folder, dataset, registry, config, fold, inputs, source, history_dir):
    weeks, _ = week_split(config)
    types = {p: shared_type(place) for p, place in registry["places"].items()}
    members = set(fold["region_places"])
    allowed = set(types)
    if fold["side"] == "inside":
        allowed = members
    elif fold["side"] == "outside":
        allowed -= members
    allowed_aps = sorted(ap for ap, p in registry["ap_map"].items() if p in allowed)
    codes = {ap: i for i, ap in enumerate(allowed_aps)}
    miner = MotifMiner(types, config["seed"])
    internal = folder / "internal"
    internal.mkdir()
    aggregate = folder / "aggregate"
    aggregate.mkdir()
    rules = defaultdict(list)
    for operation in read_json(SOCIAL / "catalog.json")["behaviors"]:
        proxy = operation["proxy"]
        if proxy:
            rules[proxy["kind"], proxy["category"]].append(operation["id"])

    def selected_rows(week):
        return (r for r in dataset.rows(week) if fold["partition"] == "all"
                or partition(r["id"]) == fold["partition"])

    for week in weeks:
        monday = date.fromisoformat(week)
        with (internal / f"days-{week}.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
            for row in selected_rows(week):
                for offset, ap_spans in split_days(row):
                    spans = place_spans(ap_spans, registry["ap_map"], allowed)
                    if spans:
                        day = (monday + timedelta(days=offset)).isoformat()
                        miner.add_day(row["id"], day, spans)
                        write_line(handle, dict(identity=row["id"], date=day, spans=spans))
    library, estimates = miner.finish()
    validate_export(library)
    write_json(aggregate / "motifs.json", library)
    write_json(internal / "timing-estimates.json", estimates)

    counts = Counter()
    history = []
    for week in weeks:
        weekly = history_dir / week
        events, present = detect_week(selected_rows(week), codes, registry, week, history[-2:], weekly, rules)
        history.append((weekly, present))
        with (internal / f"days-{week}.jsonl").open(encoding="utf-8") as templates:
            attach_member_motifs(events, map(json.loads, templates), types, estimates)
        with (internal / f"events-{week}.jsonl").open("w", encoding="utf-8", newline="\n") as output:
            for event in events:
                write_line(output, event)
                counts[event["detector"]] += 1

    stays = sum(c["stays"] for c in miner.coverage.values())
    inventory = Counter(types[p] for p in allowed)
    retained = defaultdict(Counter)
    for motif in library["motifs"]:
        for sample in motif["samples"]:
            for kind, left, right in zip(motif["place_types"], sample["left_censored"], sample["right_censored"]):
                retained[kind]["positions"] += 1
                retained[kind]["fully_observed"] += not (left or right)
    summary = dict(identity_days=miner.days, observed_stays=stays, supported_motifs=len(estimates),
                   candidate_motifs=len(miner.pools), retained_vectors=sum(len(m["samples"]) for m in library["motifs"]),
                   allowed_places_by_type=inventory, observed_stays_by_type=dict(miner.coverage),
                   retained_timing_by_type=dict(retained),
                   other_place_share=inventory["other"] / len(allowed) if allowed else None,
                   other_stay_share=miner.coverage.get("other", {}).get("stays", 0) / stays if stays else None,
                   events={method: counts[method] for method in ("movement", "recurrence")})
    write_json(internal / "place-types.json", {
        p: {"place_type": types[p], "resolver_type": registry["places"][p]["place_type"],
            "type_source": registry["places"][p]["type_source"],
            "encoding_warning": registry["places"][p]["encoding_warning"]} for p in sorted(allowed)})
    settings = dict(schema_version=2, fit_weeks=weeks, seed=config["seed"], fold=fold,
                    place_types=sorted(PLACE_TYPES), reservoir=MAX_SAMPLES, bin_minutes=5,
                    support_floor=[MIN_DAYS, MIN_PEOPLE, MIN_DATES], motif_lengths=[2, 3, 4],
                    detector_history_weeks=3, contiguous_within_day=True)
    manifest = dict(inputs=inputs, input_sha256=digest(inputs), code=source, code_sha256=digest(source),
                    config=settings, config_sha256=digest(settings), files=file_hashes(folder), summary=summary)
    write_json(folder / "manifest.json", manifest)
    return manifest


def freeze(extraction, identity_map, config, output, buildings=(), regions=None, only=None):
    """Stage and verify each independent fold. Existing versions are immutable."""
    weeks, _ = week_split(config)
    dataset = LinkedStateDataset(extraction, identity_map, weeks)
    registry = resolve_places(dataset, ambiguous_as_unknown=True)
    plans = folds(registry, buildings, regions or {})
    if only is not None:
        if only not in plans:
            raise ValueError("Unknown fold: " + only)
        plans = {only: plans[only]}
    inputs = dict(source_kind=dataset.manifest.get("source_kind", "extraction"),
                  states=dataset.verify(weeks), registry=registry["provenance"],
                  identity_map_sha256=file_hash(identity_map))
    source = code_hashes()
    if inputs["source_kind"] == "synthetic":
        fixture = Path(__file__).with_name("motif_fixture.py")
        source[fixture.relative_to(PROJECT_ROOT).as_posix()] = file_hash(fixture)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    results = {}
    for name, plan in plans.items():
        with TemporaryDirectory(dir=output) as scratch:
            folder = Path(scratch) / "bundle"
            folder.mkdir()
            manifest = materialize(folder, dataset, registry, config, plan, inputs, source, Path(scratch) / "history")
            checksum = file_hash(folder / "manifest.json")
            destination = output / name / checksum
            destination.parent.mkdir(exist_ok=True)
            try:
                folder.rename(destination)
            except OSError:
                if not destination.is_dir() or file_hashes(folder) != file_hashes(destination):
                    raise
            results[name] = {"manifest_sha256": checksum, **manifest["summary"]}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", action="store_true", help="Build from a deterministic synthetic extraction")
    parser.add_argument("--config", type=Path, default=PIPELINE / "config.json")
    parser.add_argument("--extraction", type=Path, default=PIPELINE / "output" / "extraction")
    parser.add_argument("--identity-map", type=Path, default=PIPELINE / "output" / "retarget" / "wi2-identity.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--building", action="append", default=[], help="Create four E1 folds for this building")
    parser.add_argument("--regions", type=Path, help="JSON object mapping region names to lists of resolved place IDs")
    parser.add_argument("--fold", help="Build just this fold, e.g. A-outside-FENS or E3-full")
    args = parser.parse_args()
    config = read_json(args.config)
    regions = read_json(args.regions) if args.regions else {}
    if args.synthetic:
        from .motif_fixture import synthetic_extraction
        with TemporaryDirectory() as tmp:
            extraction, identity_map = synthetic_extraction(Path(tmp), config)
            result = freeze(extraction, identity_map, config, args.output, args.building or ["FENS"], regions, args.fold)
    else:
        result = freeze(args.extraction, args.identity_map, config, args.output, args.building, regions, args.fold)
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
