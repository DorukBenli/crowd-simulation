import unittest
from collections import Counter
from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from crowd_simulation.retarget.freeze_motifs import file_hashes, folds, freeze
from crowd_simulation.retarget.identity import digest, partition, read_json
from crowd_simulation.retarget.motif_events import bg
from crowd_simulation.retarget.motif_fixture import synthetic_extraction
from crowd_simulation.retarget.motif_library import (
    MotifMiner, PLACE_TYPES, draw_joint, dwell_curve, handoff_interval, motif_id,
    occurrences, place_spans, shared_type, timing, validate_export,
)
from social_behaviors.pattern_data import file_hash, split_days
from social_behaviors.campus_places import parse_ap_name


CONFIG = {"train_weeks": ["2016-10-17", "2016-10-24", "2016-10-31", "2016-11-07"],
          "test_weeks": ["2016-11-14", "2016-11-21"], "seed": 7}


class MotifTests(unittest.TestCase):
    def test_aliases_unknown_midnight_and_mask(self):
        runs = [[0, 280, None], [280, 282, "a"], [282, 284, "alias"], [284, 286, "b"],
                [286, 290, "a"], [290, 291, "mask"], [291, 293, "b"],
                [293, 294, None], [294, 296, "a"], [296, 2016, None]]
        row = dict(id="one", runs=runs, known_bins=15, unknown_bins=2001)
        mapping = dict(a="a", alias="a", b="b", mask="held")
        days = [place_spans(spans, mapping, {"a", "b"}) for _, spans in split_days(row)]
        self.assertEqual(days, [[[("a", 280, 284), ("b", 284, 286), ("a", 286, 288)]],
                                [[("a", 0, 2)], [("b", 3, 5)], [("a", 6, 8)]]])
        sample = timing(days[0][0], 0, 3, 0)
        self.assertEqual(sample["left_censored"], [True, False, False])
        self.assertEqual(sample["right_censored"], [False, False, True])
        self.assertEqual(sample["gap_intervals_minutes"], [[0, 5], [0, 5]])
        self.assertEqual(handoff_interval(2, 3), [0, 10])
        with self.assertRaises(ValueError):
            handoff_interval(5, 3)
        self.assertEqual(sum(len(list(occurrences(span, mapping))) for span in days[1]), 0)
        # The detector normally tolerates two missing bins. Fold-local handoffs
        # cannot bridge those bins or treat midnight as a same-day transition.
        sessions = {"p": [(0, 10, 0), (15, 25, 1), (1430, 1440, 0), (1440, 1450, 1)]}
        self.assertFalse(bg.make_states(sessions, Counter(), contiguous_handoffs=True)[2])
        self.assertTrue(bg.make_states(sessions, Counter())[2])

    def test_survival_tie_and_unobserved_tail(self):
        curve = dwell_curve(Counter({(5, False): 2, (5, True): 1, (10, True): 1}))
        self.assertEqual([p["survival"] for p in curve], [0.5, 0.5])
        self.assertEqual([p["at_risk"] for p in curve], [4, 1])
        self.assertEqual(dwell_curve({}), [])

    def test_mining_support_and_no_per_length_cap(self):
        kinds = sorted(PLACE_TYPES)
        spans = [[(a, 1, 3), (b, 3, 5)] for a in kinds for b in kinds if a != b][:35]
        def mine(people, dates):
            miner = MotifMiner({k: k for k in kinds}, 73)
            for p in range(people):
                for d in range(dates):
                    miner.add_day(str(p), f"2020-01-{d + 1:02d}", spans * 2)
            return miner.finish()[0]
        for people, dates in [(5, 3), (4, 5), (10, 2)]:
            self.assertEqual(mine(people, dates)["motifs"], [])
        library = mine(5, 4)
        self.assertEqual(len(library["motifs"]), 35)
        self.assertEqual({m["identity_days"] for m in library["motifs"]}, {20})
        validate_export(library)

    def test_unknown_and_ambiguous_types(self):
        for kind in ("room", "unknown", "unsupported"):
            self.assertEqual(shared_type({"place_type": kind}), "other")
        self.assertEqual(shared_type({"place_type": "classroom", "encoding_warning": True}), "other")
        self.assertEqual(shared_type({"place_type": "cafe"}), "cafe")
        ambiguous = parse_ap_name("FENS_Cafe_Koridor", ambiguous_as_unknown=True)
        self.assertEqual(shared_type(ambiguous), "other")
        self.assertEqual(ambiguous["type_source"], "conflicting_router_name_tokens")


class FreezeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.output = cls.root / "run-one"
        cls.extraction, cls.identity_map = synthetic_extraction(cls.root, CONFIG)
        cls.report = freeze(cls.extraction, cls.identity_map, CONFIG, cls.output, ["FENS"])

    def bundle(self, name):
        return self.output / name / self.report[name]["manifest_sha256"]

    def test_every_artifact_rebuilds_and_records_provenance(self):
        other = self.root / "independent"
        extraction, identity_map = synthetic_extraction(other, CONFIG)
        second = freeze(extraction, identity_map, CONFIG, other / "result", ["FENS"])
        self.assertEqual(second, self.report)
        self.assertEqual(file_hashes(self.output), file_hashes(other / "result"))
        for name in self.report:
            folder = self.bundle(name)
            manifest = read_json(folder / "manifest.json")
            self.assertEqual(file_hash(folder / "manifest.json"), folder.name)
            for key in ("code", "config"):
                self.assertEqual(manifest[key + "_sha256"], digest(manifest[key]))
            self.assertEqual(manifest["input_sha256"], digest(manifest["inputs"]))
            self.assertEqual(manifest["inputs"]["source_kind"], "synthetic")
            for path, sha in manifest["files"].items():
                self.assertEqual(file_hash(folder / path), sha)
        # Rebuilding just one published fold verifies the existing copy.
        only = "A-outside-FENS"
        self.assertEqual(freeze(extraction, identity_map, CONFIG, self.output, ["FENS"], only=only),
                         {only: second[only]})

    def test_population_dates_region_support_and_event_references(self):
        self.assertEqual(set(self.report), {"A-inside-FENS", "A-outside-FENS", "B-inside-FENS",
                                            "B-outside-FENS", "E3-full"})
        self.assertLess(len(set(read_json(self.identity_map)["device_to_group"].values())),
                        len(read_json(self.identity_map)["device_to_group"]))
        for name in self.report:
            folder = self.bundle(name)
            internal = folder / "internal"
            types = {p: r["place_type"] for p, r in read_json(internal / "place-types.json").items()}
            estimates = read_json(internal / "timing-estimates.json")
            library = read_json(folder / "aggregate" / "motifs.json")
            validate_export(library)
            votes = Counter()
            for week in CONFIG["train_weeks"][:3]:
                days = {}
                for line in (internal / f"days-{week}.jsonl").read_text().splitlines():
                    day = json.loads(line)
                    person = day["identity"]
                    if name != "E3-full":
                        self.assertEqual(partition(person), name[0])
                    self.assertNotEqual(person, "zz-fixture-duplicate")
                    self.assertLessEqual(week, day["date"])
                    self.assertLess(day["date"], (date.fromisoformat(week) + timedelta(days=7)).isoformat())
                    days[person, day["date"]] = day["spans"]
                    keys = set()
                    for span in day["spans"]:
                        for place, _, _ in span:
                            if name != "E3-full":
                                self.assertEqual(place.startswith("fens-"), "-inside-" in name)
                        keys.update(motif_id(k) for k, _, _ in occurrences(span, types))
                    votes.update(keys)
                seen_methods, linked = set(), 0
                for line in (internal / f"events-{week}.jsonl").read_text().splitlines():
                    event = json.loads(line)
                    seen_methods.add(event["detector"])
                    self.assertTrue(event["anchor_place"] is None or event["anchor_place"] in types)
                    self.assertEqual(event["evidence"], "wifi_proxy")
                    for prefix in ("", "previous_") if event["previous_snapshot"] else ("",):
                        refs = event[prefix + "member_motifs"]
                        self.assertEqual(set(refs), set(event[prefix + "roster"]))
                        for member, records in refs.items():
                            spans = days[member, event[prefix + "date"]]
                            for ref in records:
                                self.assertIn(ref["motif"], estimates)
                                first = ref["first_stay"]
                                segment = spans[ref["span"]][first:first + len(ref["motif"].split(">"))]
                                key = list(occurrences(segment, types))
                                self.assertIn((ref["motif"], 0, len(segment)),
                                              [(motif_id(k), a, b) for k, a, b in key])
                                start = event[prefix + "start_minute"]
                                self.assertLess(segment[0][1] * 5, start + 30)
                                self.assertGreater(segment[-1][2] * 5, start)
                                linked += 1
                self.assertEqual(seen_methods, {"movement", "recurrence"})
                self.assertGreater(linked, 0)
            for motif in library["motifs"]:
                key = motif_id(zip(motif["slots"], motif["place_types"]))
                self.assertEqual(votes[key], motif["identity_days"])
                self.assertEqual(len(motif["samples"]), 128)
                self.assertIn(draw_joint(motif, Random(7)), motif["samples"])
            self.assertEqual(set(votes), set(estimates))

    def test_release_rejects_nested_ids_templates_bad_floors_and_sub_bin_times(self):
        source = read_json(self.bundle("E3-full") / "aggregate" / "motifs.json")["motifs"][0]
        for path, key, value in [
            ("root", "templates", []), ("motif", "device_id", "private"),
            ("sample", "access_point_id", "ap"), ("sample", "date", "2016-10-17"),
            ("motif", "identity_days", 19), ("motif", "identities", 4), ("motif", "dates", 2),
            ("sample", "start_minute", 11), ("sample", "weekday", False),
            ("sample", "gap_intervals_minutes", [[0, 2]]),
            ("motif", "slots", ["L0", "private"]), ("motif", "place_types", ["cafe", "ap"]),
        ]:
            with self.subTest(key=key):
                row = deepcopy(source)
                data = {"schema_version": 2, "motifs": [row]}
                target = {"root": data, "motif": row, "sample": row["samples"][0]}[path]
                target[key] = value
                with self.assertRaises(ValueError):
                    validate_export(data)

    def test_weekday_starts_known_arrivals_and_correlated_resampling(self):
        folder = self.bundle("A-inside-FENS")
        library = read_json(folder / "aggregate" / "motifs.json")
        estimates = read_json(folder / "internal" / "timing-estimates.json")
        row = next(m for m in library["motifs"] if m["place_types"] == ["lecture_theatre", "stairs"])
        estimate = estimates[motif_id(zip(row["slots"], row["place_types"]))]
        starts = estimate["known_starts_by_weekday_minute"]
        self.assertEqual(set(starts), set(map(str, range(7))))
        self.assertEqual({sum(hist.values()) for hist in starts.values()}, {24})
        for curve in estimate["dwell_by_position"]:
            self.assertEqual(curve[0]["at_risk"], row["identity_days"])
            self.assertEqual(curve[-1]["survival"], 0)
        rng = Random(42)
        for _ in range(40):
            sample = draw_joint(row, rng)
            left, right = sample["durations_minutes"]
            self.assertEqual(left, (5 + sample["weekday"] % 3) * 5)
            self.assertEqual(right, left + 5)
        entire = next(m for m in library["motifs"] if len(m["slots"]) == 4)
        estimate = estimates[motif_id(zip(entire["slots"], entire["place_types"]))]
        self.assertFalse(estimate["known_starts_by_weekday_minute"])
        self.assertEqual(estimate["dwell_by_position"][0], [])
        self.assertEqual(estimate["dwell_by_position"][-1][0]["survival"], 1)

    def test_explicit_region_membership(self):
        registry = {"places": {"floor1": {"building": "school"}, "floor2": {"building": "school"}}}
        plans = folds(registry, [], {"upstairs": ["floor2"]})
        self.assertEqual(plans["A-outside-upstairs"]["region_places"], ["floor2"])
        with self.assertRaises(ValueError):
            folds(registry, [], {"upstairs": ["missing"]})


if __name__ == "__main__":
    unittest.main()
