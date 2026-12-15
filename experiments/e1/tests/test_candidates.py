"""Unit tests for M2 stratified candidate banks, subplaces, and label invariance (T-008)."""
from __future__ import annotations

import unittest

from experiments.e1.candidates import (
    build_candidate_bank,
    build_seed_ranks,
    union_and_deduplicate_banks,
)
from experiments.e1.sabanci_scene import build_static_scene


class TestCandidateBanks(unittest.TestCase):
    def test_all_three_classroom_buildings_survive_on_sabanci_scene(self) -> None:
        scene = build_static_scene(validate_snapshot=True)
        ranks = build_seed_ranks(scene, 17)
        visits = [
            {"zone_slot": "Z0", "place_slot": "P0", "type": "classroom", "start_min": 540, "end_min": 600, "handoff_bounds": None},
            {"zone_slot": "Z1", "place_slot": "P1", "type": "cafe", "start_min": 600, "end_min": 630, "handoff_bounds": [0, 5]},
            {"zone_slot": "Z0", "place_slot": "P0", "type": "classroom", "start_min": 630, "end_min": 690, "handoff_bounds": [0, 5]},
        ]
        bank, diag = build_candidate_bank(visits, scene, seed_ranks=ranks, width=50)
        self.assertEqual(diag["status"], "ok")
        self.assertGreater(len(bank), 0)
        self.assertLessEqual(len(bank), 50)
        # All three classroom buildings (FENS, FASS, FMAN) must appear in the bank!
        classroom_bldgs = {scene["zones"][c["mapping"]["Z0"]]["building"] for c in bank}
        self.assertEqual(classroom_bldgs, {"FENS", "FASS", "FMAN"})
        # Repeat slot Z0/P0 must stay bound to the same zone & place across visits 0 and 2
        for c in bank:
            self.assertEqual(c["stays"][0]["zone"], c["stays"][2]["zone"])
            self.assertEqual(c["stays"][0]["place_id"], c["stays"][2]["place_id"])
            self.assertNotEqual(c["stays"][0]["zone"], c["stays"][1]["zone"])

    def test_display_label_swap_invariance(self) -> None:
        scene = build_static_scene(validate_snapshot=True)
        # Create a relabeled scene where display names are reversed/renamed while keeping physical order!
        old_order = scene["zone_order"]
        rename = {zid: f"RENAMED_{len(old_order) - i:04d}" for i, zid in enumerate(old_order)}
        rev_rename = {v: k for k, v in rename.items()}
        new_order = [rename[z] for z in old_order]
        new_zones = {}
        for old_z, z in scene["zones"].items():
            nz = rename[old_z]
            new_zones[nz] = {
                **z,
                "zone_id": nz,
                "building": "B_" + z["building"][::-1],
                "place_ids": [f"P_{p}" for p in z["place_ids"]],
            }
        new_travel = {
            rename[z1]: {rename[z2]: t for z2, t in row.items()}
            for z1, row in scene["travel_minutes"].items()
        }
        scene2 = {
            **scene,
            "zone_order": new_order,
            "zones": new_zones,
            "travel_minutes": new_travel,
        }

        visits = [
            {"zone_slot": "Z0", "place_slot": "P0", "type": "classroom", "start_min": 540, "end_min": 600, "handoff_bounds": None},
            {"zone_slot": "Z1", "place_slot": "P1", "type": "circulation", "start_min": 600, "end_min": 615, "handoff_bounds": [0, 5]},
        ]
        bank1, _ = build_candidate_bank(visits, scene, seed_ranks=build_seed_ranks(scene, 43), width=50)
        bank2, _ = build_candidate_bank(visits, scene2, seed_ranks=build_seed_ranks(scene2, 43), width=50)

        phys1 = [(round(c["cost"], 9), c["mapping"]["Z0"], c["mapping"]["Z1"]) for c in bank1]
        phys2 = [(round(c["cost"], 9), rev_rename[c["mapping"]["Z0"]], rev_rename[c["mapping"]["Z1"]]) for c in bank2]
        self.assertEqual(phys1, phys2)

    def test_subplace_collision_and_pinned_anchors_and_refresh(self) -> None:
        # Mini scene: Z_SINGLE has 1 place_id, Z_MULTI has 2 place_ids
        scene = {
            "zone_order": ["Z_SINGLE", "Z_MULTI", "Z_FAR"],
            "zones": {
                "Z_SINGLE": {"zone_id": "Z_SINGLE", "building": "B1", "type": "office", "ap_ids": ["A1"], "place_ids": ["P1"], "capacity": [10] * 96},
                "Z_MULTI": {"zone_id": "Z_MULTI", "building": "B1", "type": "office", "ap_ids": ["A2", "A3"], "place_ids": ["P2", "P3"], "capacity": [10] * 96},
                "Z_FAR": {"zone_id": "Z_FAR", "building": "B2", "type": "cafe", "ap_ids": ["A4"], "place_ids": ["P4"], "capacity": [10] * 96},
            },
            "travel_minutes": {
                "Z_SINGLE": {"Z_SINGLE": 0.0, "Z_MULTI": 2.0, "Z_FAR": 25.0},
                "Z_MULTI": {"Z_SINGLE": 2.0, "Z_MULTI": 0.0, "Z_FAR": 25.0},
                "Z_FAR": {"Z_SINGLE": 25.0, "Z_MULTI": 25.0, "Z_FAR": 0.0},
            },
        }
        ranks = build_seed_ranks(scene, 7)
        # Two distinct place_slots (P0, P1) sharing the SAME zone_slot Z0 -> ONLY Z_MULTI is feasible!
        visits = [
            {"zone_slot": "Z0", "place_slot": "P0", "type": "office", "start_min": 600, "end_min": 630, "handoff_bounds": None},
            {"zone_slot": "Z0", "place_slot": "P1", "type": "office", "start_min": 630, "end_min": 660, "handoff_bounds": [0, 5]},
        ]
        bank, diag = build_candidate_bank(visits, scene, seed_ranks=ranks, width=50)
        self.assertEqual(len(bank), 1)
        self.assertEqual(bank[0]["mapping"]["Z0"], "Z_MULTI")
        self.assertNotEqual(bank[0]["stays"][0]["place_id"], bank[0]["stays"][1]["place_id"])

        # Pinned prev_anchor Z_FAR at end_min=595 -> travel=25 > avail=5 + slack=7.5 -> infeasible!
        bank_bad, diag_bad = build_candidate_bank(
            visits, scene, seed_ranks=ranks, prev_anchor=("Z_FAR", 595), width=50
        )
        self.assertEqual(bank_bad, [])
        self.assertEqual(diag_bad["status"], "infeasible")

        # Union & deduplicate keeps legal unique mappings
        merged = union_and_deduplicate_banks(bank, bank)
        self.assertEqual(len(merged), 1)


if __name__ == "__main__":
    unittest.main()
