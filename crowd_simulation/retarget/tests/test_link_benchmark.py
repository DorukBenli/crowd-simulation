"""WI-2 planted-pair benchmark. Run as a module for the multi-seed scorecard."""

from collections import Counter, defaultdict
from itertools import combinations
import json
from random import Random
import unittest

from crowd_simulation.retarget.link_evidence import build_evidence
from crowd_simulation.retarget.link_groups import group_devices


MONDAYS = ("2016-10-17", "2016-10-24", "2016-10-31")
SEEDS = (7, 19, 31, 43, 59, 71, 83, 97, 109, 127)


def weekly_row(device, segments):
    runs = []
    end = known = 0
    for start, stop, place in segments:
        if start > end:
            runs.append([end, start, None])
        if start == end and runs and runs[-1][2] == place:
            runs[-1][1] = stop
        else:
            runs.append([start, stop, place])
        known += stop - start
        end = stop
    if end < 2016:
        runs.append([end, 2016, None])
    return {"id": device, "runs": runs, "known_bins": known, "unknown_bins": 2016 - known}


def day_plan(owner, day, week, rng):
    start = day * 288 + 88 + rng.randint(0, 12)
    if owner < 10:
        # Two offices of five unrelated people; long overlap with no handoff.
        return [start, start + 90], [f"office-{owner % 2}"]
    if owner < 30:
        # Unrelated commuters share the same first two stops and first handoff.
        start = day * 288 + 90
        return [start, start + 12, start + 33 + rng.randrange(6),
                start + 65 + rng.randrange(6), start + 99], [
            "shared-gate", "shared-lobby", f"studio-{owner % 10}", f"seminar-{(owner + day) % 7}"]
    sites = [f"class-{owner % 13}", f"lunch-{(owner + day) % 5}",
             f"lab-{(owner + week) % 11}", f"class-{owner % 13}"]
    return [start, start + 26 + rng.randint(-4, 4), start + 47 + rng.randint(-3, 3),
            start + 70 + rng.randint(-4, 4), start + 96], sites


def challenge(seed, *, companions=False, secondary_clock_shift=0):
    """100 source devices; add a second device for 5 uniformly chosen owners."""
    rng = Random(seed)
    duplicated = set(rng.sample(range(100), 5))
    # Shuffle opaque inventory tags so identifiers do not encode a shared owner.
    tags = [f"fixture-{i:03d}" for i in range(107)]
    rng.shuffle(tags)
    primary = tags[:100]
    secondary = dict(zip(sorted(duplicated), tags[100:105]))
    owners = {tag: owner for owner, tag in enumerate(primary)}
    owners.update({tag: owner for owner, tag in secondary.items()})
    if companions:
        owners.update({tags[105]: 100, tags[106]: 101})
    weeks = []
    for week, monday in enumerate(MONDAYS):
        segments = defaultdict(list)
        for owner, tag in enumerate(primary):
            for day in range(5):
                boundaries, sites = day_plan(owner, day, week, rng)
                segments[tag].extend(zip(boundaries[:-1], boundaries[1:], sites))
                if owner not in duplicated or rng.random() < 0.12:
                    continue  # Secondary device may sleep the entire day.
                shifted = [b + secondary_clock_shift +
                           (rng.choice((-1, 1)) if rng.random() < 0.25 else 0)
                           for b in boundaries]
                skip = rng.randrange(len(sites)) if rng.random() < 0.20 else -1
                for i, stay in enumerate(zip(shifted[:-1], shifted[1:], sites)):
                    if i != skip:
                        segments[secondary[owner]].append(stay)
        if companions:
            # Two actual people who travel together, with identical observations.
            for day in range(5):
                start = day * 288 + 100
                for tag in tags[105:107]:
                    segments[tag].extend(((start, start + 50, "paired-a"),
                                          (start + 50, start + 90, "paired-b")))
        weeks.append((monday, [weekly_row(tag, segments[tag]) for tag in sorted(owners)]))
    return weeks, owners


def score_mapping(mapping, owners):
    if mapping.keys() != owners.keys():
        raise ValueError("Every planted device must be assigned exactly once")
    by_owner, by_group = defaultdict(list), defaultdict(list)
    for device, owner in owners.items():
        by_owner[owner].append(device)
        by_group[mapping[device]].append(device)
    truth = {p for members in by_owner.values() for p in combinations(sorted(members), 2)}
    found = {p for members in by_group.values() for p in combinations(sorted(members), 2)}
    correct, spurious, missed = truth & found, found - truth, truth - found
    return Counter({
        "true_positive": len(correct), "false_positive": len(spurious),
        "false_negative": len(missed),
        "stationary_duplicates": sum(owners[a] < 10 for a, _ in truth),
        "missed_stationary": sum(owners[a] < 10 for a, _ in missed),
        "stationary_coworker_false_pairs": sum(owners[a] < 10 and owners[b] < 10
                                                for a, b in spurious),
        "commuter_false_pairs": sum(10 <= owners[a] < 30 and 10 <= owners[b] < 30
                                    for a, b in spurious),
        "companion_false_pairs": sum({owners[a], owners[b]} == {100, 101} for a, b in spurious),
    })


def run(seed, *, companions=False, secondary_clock_shift=0):
    weeks, owners = challenge(seed, companions=companions, secondary_clock_shift=secondary_clock_shift)
    devices, evidence = build_evidence(weeks)
    return score_mapping(group_devices(devices, evidence), owners)


def score_seeds(seeds, *, companions=False, secondary_clock_shift=0):
    totals = Counter()
    for seed in seeds:
        totals.update(run(seed, companions=companions, secondary_clock_shift=secondary_clock_shift))
    tp, fp, fn = (totals[k] for k in ("true_positive", "false_positive", "false_negative"))
    moving_truth = tp + fn - totals["stationary_duplicates"]
    moving_misses = fn - totals["missed_stationary"]
    return {**totals, "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "mobile_duplicate_pairs": moving_truth,
            "mobile_duplicate_recall": (moving_truth - moving_misses) / moving_truth
            if moving_truth else None}


def benchmark(seeds=SEEDS):
    regular = score_seeds(seeds)
    stress = score_seeds(seeds, companions=True)
    shift_metrics = ("true_positive", "false_positive", "false_negative", "precision", "recall",
                     "mobile_duplicate_pairs", "mobile_duplicate_recall")
    shifts = {}
    for offset in (0, 1, 2):
        # All other draws (ownership, surviving days, deleted stops, jitter) are identical.
        counts = score_seeds(seeds, secondary_clock_shift=offset) if offset else regular
        shifts[offset] = {key: counts[key] for key in shift_metrics}
    return {"seeds": list(seeds), "base_devices_per_seed": 100, "duplicates_per_seed": 5,
            "weeks": list(MONDAYS), "results": {"regular": regular, "with_travelling_companions": stress},
            "secondary_clock_offset_bins": shifts}


class PlantedDuplicateTests(unittest.TestCase):
    def test_all_pairs_in_inferred_triple_count_towards_precision(self):
        truth = {"a": 1, "b": 1, "c": 2, "d": 2}
        found = {"a": "a", "b": "a", "c": "a", "d": "d"}
        score = score_mapping(found, truth)
        self.assertEqual([score[k] for k in ("true_positive", "false_positive", "false_negative")],
                         [1, 2, 1])

    def test_shared_roster_and_jittered_duplicates(self):
        regular = run(7)
        self.assertEqual(regular["true_positive"] + regular["false_negative"], 5)
        self.assertGreater(regular["true_positive"], 0)
        self.assertEqual(regular["stationary_coworker_false_pairs"], 0)
        self.assertEqual(regular["commuter_false_pairs"], 0)
        self.assertEqual(regular["missed_stationary"], regular["stationary_duplicates"])
        stress = run(7, companions=True)
        self.assertEqual(stress["companion_false_pairs"], 1)
        self.assertEqual(stress["true_positive"], regular["true_positive"])
        self.assertEqual(stress["false_positive"], regular["false_positive"] + 1)

    def test_clock_stress_moves_only_observed_secondary_segments(self):
        reference, owners = challenge(19)
        shifted, shifted_owners = challenge(19, secondary_clock_shift=2)
        self.assertEqual(owners, shifted_owners)
        changed_devices = set()
        for (date_a, a), (date_b, b) in zip(reference, shifted):
            self.assertEqual(date_a, date_b)
            for before, after in zip(a, b):
                self.assertEqual(before["id"], after["id"])
                if before == after:
                    continue
                changed_devices.add(before["id"])
                self.assertEqual(before["known_bins"], after["known_bins"])
                known = [[lo + 2, hi + 2, ap] for lo, hi, ap in before["runs"] if ap is not None]
                self.assertEqual(known, [run for run in after["runs"] if run[2] is not None])
        self.assertEqual(len(changed_devices), 5)
        multiplicity = Counter(owners.values())
        self.assertTrue(all(multiplicity[owners[d]] == 2 for d in changed_devices))

    def test_default_rules_on_the_multiseed_population(self):
        summary = benchmark()
        report = summary["results"]
        baseline = report["regular"]
        self.assertEqual(baseline["true_positive"] + baseline["false_negative"], 5 * len(SEEDS))
        self.assertEqual(baseline["precision"], 1.0)
        self.assertGreaterEqual(baseline["mobile_duplicate_recall"], 0.95)
        self.assertGreater(baseline["stationary_duplicates"], 0)
        self.assertEqual(baseline["missed_stationary"], baseline["stationary_duplicates"])
        self.assertEqual(report["with_travelling_companions"]["companion_false_pairs"], len(SEEDS))
        shifts = summary["secondary_clock_offset_bins"]
        for score in shifts.values():
            self.assertEqual(score["true_positive"] + score["false_negative"], 5 * len(SEEDS))
            self.assertEqual(score["mobile_duplicate_pairs"], baseline["mobile_duplicate_pairs"])
        self.assertLess(shifts[2]["mobile_duplicate_recall"], shifts[0]["mobile_duplicate_recall"])


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
