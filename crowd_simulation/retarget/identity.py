"""Fit and reuse a training-only device grouping for the Sabancı pilot."""

import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import sys
import tempfile

from crowd_simulation import PROJECT_ROOT

from .link_evidence import build_evidence
from .link_groups import group_devices, merge_week


_LIBRARY = str(PROJECT_ROOT / "implementation" / "social-behavior-library")
sys.path.insert(0, _LIBRARY)
try:
    from social_behaviors.evidence import read_json
    from social_behaviors.pattern_data import StateDataset
finally:
    sys.path.remove(_LIBRARY)


def week_split(config):
    """Only the three fitting Mondays and one validation Monday may be opened."""
    training, confirmatory = config["train_weeks"], config["test_weeks"]
    if len(training) != 4 or not confirmatory:
        raise ValueError("Expected three fitting weeks, one validation week and separate test weeks")
    weeks = [date.fromisoformat(w) for w in [*training, *confirmatory]]
    if (weeks != sorted(weeks) or len(set(weeks)) != len(weeks)
            or any(w.weekday() != 0 for w in weeks)):
        raise ValueError("Weeks must be unique Mondays in strictly chronological order")
    return training[:3], training[3]


def partition(device):
    """Stable device-level assignment, independent of dates and places."""
    bit = hashlib.sha256(b"wifi-timing-v1|" + device.encode("utf-8")).digest()[0] & 1
    return "B" if bit else "A"


DEFAULTS = dict(min_bins=200, min_days=5, min_colocation=0.95, max_apart=0.02)


def digest(value):
    packed = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(packed.encode("utf-8")).hexdigest()


def split_summary(mapping):
    sizes = Counter(mapping.values())
    histogram = Counter(sizes.values())
    crossing = {rep for device, rep in mapping.items() if partition(device) != partition(rep)}
    return {
        "devices": len(mapping), "pseudo_persons": len(sizes),
        "singletons": histogram[1], "pairs": histogram[2], "triples": histogram[3],
        "groups_crossing_old_device_split": len(crossing),
        "pseudo_persons_by_partition": dict(sorted(Counter(map(partition, sizes)).items())),
    }


def fit_split(dataset, config, *, sensitivity=False):
    weeks, _ = week_split(config)
    inputs = dataset.verify(weeks)
    devices, evidence = build_evidence((week, dataset.rows(week)) for week in weeks)
    supported = [p for p in evidence if p.joint_bins >= DEFAULTS["min_bins"] and p.days >= DEFAULTS["min_days"]]
    colocated = [p for p in supported if p.same_bins / p.joint_bins >= DEFAULTS["min_colocation"]
                 and p.apart_bins / p.joint_bins <= DEFAULTS["max_apart"]]
    gates = {"enough_joint_bins_and_dates": len(supported),
             "also_colocated": len(colocated), "also_handoff_consistent": sum(p.consistent for p in colocated)}
    del supported, colocated
    # The handoff-consistency and five-day gates are fixed across the grid.
    eligible = [pair for pair in evidence if pair.consistent and pair.days >= DEFAULTS["min_days"]]
    n_candidates = len(evidence)
    del evidence
    mapping = group_devices(devices, eligible, **DEFAULTS)
    files = [Path(__file__), Path(__file__).with_name("link_groups.py"),
             Path(__file__).with_name("link_evidence.py")]
    file_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    artifact = {
        "schema_version": 1, "fit_weeks": weeks, "state_inputs": inputs,
        "thresholds": DEFAULTS, "source_sha256": file_hashes,
        "device_to_group": mapping,
    }
    artifact["sha256"] = digest(artifact)
    summary = {"fit_weeks": weeks, "matched_handoff_candidates": n_candidates, "default_pair_gates": gates,
               "consistent_candidates_with_five_joint_days": len(eligible),
               "thresholds": DEFAULTS, **split_summary(mapping),
               "map_sha256": digest(mapping), "artifact_sha256": artifact["sha256"]}
    if sensitivity:
        grid = []
        for k in (100, 200, 400):
            for c in (0.90, 0.95, 0.98):
                for a in (0.01, 0.02, 0.05):
                    alternate = group_devices(devices, eligible, min_bins=k, min_colocation=c, max_apart=a)
                    sizes = Counter(Counter(alternate.values()).values())
                    grid.append({"min_bins": k, "min_colocation": c, "max_apart": a,
                                 "pairs": sizes[2], "triples": sizes[3],
                                 "reassigned_vs_default": sum(alternate[d] != mapping[d] for d in devices)})
        summary["sensitivity"] = grid
    return artifact, summary


def save_map(path, artifact):
    """Publish one complete local fit atomically, retaining the previous fit on failure."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    pending = Path(temp.name)
    try:
        with temp:
            json.dump(artifact, temp, sort_keys=True, separators=(",", ":"), allow_nan=False)
            temp.write("\n")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


class LinkedStateDataset(StateDataset):
    """Use a frozen training map for the same days() interface as the original miner."""

    def __init__(self, path, mapping_path, fitting_weeks):
        super().__init__(path)
        saved = read_json(mapping_path)
        checksum = saved.pop("sha256", None)
        if saved.get("schema_version") != 1 or checksum != digest(saved):
            raise ValueError("Unsupported or damaged identity map")
        if saved["fit_weeks"] != list(fitting_weeks) or saved["state_inputs"] != self.verify(fitting_weeks):
            raise ValueError("Identity map belongs to different fitting weeks or input states")
        self.mapping = saved["device_to_group"]
        sizes = Counter(self.mapping.values())
        if any(self.mapping.get(rep) != rep or sizes[rep] > 3 or rep > device
               for device, rep in self.mapping.items()):
            raise ValueError("Invalid fitted identity group")
        self.map_sha256 = digest(self.mapping)

    def rows(self, week):
        return merge_week(super().rows(week), self.mapping)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    pipeline = PROJECT_ROOT / "pipeline" / "behavior-library"
    parser.add_argument("--extraction", type=Path, default=pipeline / "output" / "extraction")
    parser.add_argument("--config", type=Path, default=pipeline / "config.json")
    parser.add_argument("--save-map", type=Path, help="Write the restricted fitted mapping locally")
    parser.add_argument("--sensitivity", action="store_true", help="Compare the 27 documented gate settings")
    args = parser.parse_args()
    artifact, summary = fit_split(StateDataset(args.extraction), read_json(args.config),
                                  sensitivity=args.sensitivity)
    if args.save_map is not None:
        save_map(args.save_map, artifact)
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
