"""Tests for E1 static seven-type scene and masked proxy capacities (T-002)."""
from __future__ import annotations

from array import array
import unittest

from experiments.e1.contracts import ContractError, MASKED, PLACE_TYPES, UNKNOWN, WEEK_BINS
from experiments.e1.sabanci_scene import (
    build_static_scene,
    estimate_proxy_capacities,
    region_aps,
    region_zones,
    scene_audit,
    validate_scene,
)


class TestSabanciScene(unittest.TestCase):
    def test_snapshot_counts_and_hierarchy(self) -> None:
        scene = build_static_scene(validate_snapshot=True)
        counts = scene["snapshot_counts"]
        self.assertEqual(counts["total_aps"], 609)
        self.assertEqual(counts["excluded_aps"], 13)
        self.assertEqual(counts["eligible_aps"], 596)
        self.assertEqual(counts["eligible_zones"], 194)
        self.assertEqual(counts["multi_ap_zones"], 105)
        self.assertEqual(counts["unknown_aps"], 127)
        self.assertEqual(counts["region_zone_counts"], {"FENS": 39, "FASS": 24, "UM": 8, "CP": 4})
        self.assertEqual(tuple(scene["types"]), PLACE_TYPES)
        # All LC_* APs map to UM
        lc_aps = [ap for ap in scene["ap_to_building"] if ap.startswith("LC_")]
        self.assertTrue(lc_aps)
        for ap in lc_aps:
            self.assertEqual(scene["ap_to_building"][ap], "UM")
        # Three classroom buildings exist (FENS, FASS, FMAN)
        classroom_buildings = {z["building"] for z in scene["zones"].values() if z["type"] == "classroom"}
        self.assertEqual(classroom_buildings, {"FENS", "FASS", "FMAN"})

    def test_travel_matrix_self_zero_and_all_reachable(self) -> None:
        scene = build_static_scene(validate_snapshot=True)
        zones = scene["zones"]
        travel = scene["travel_minutes"]
        for z1 in zones:
            for z2 in zones:
                t = travel[z1][z2]
                if z1 == z2:
                    self.assertEqual(t, 0.0)
                elif zones[z1]["building"] == zones[z2]["building"]:
                    self.assertEqual(t, 2.0)
                else:
                    self.assertEqual(t, 8.0)

        # Equal type alone never implies zero travel
        classrooms = [zid for zid, z in zones.items() if z["type"] == "classroom"]
        self.assertGreater(len(classrooms), 1)
        self.assertGreater(travel[classrooms[0]][classrooms[1]], 0.0)

    def test_proxy_capacity_uses_only_masked_source_and_scales_once(self) -> None:
        scene = build_static_scene(validate_snapshot=True)
        # Pick one FASS classroom AP (outside FENS) and put 6 devices there during one quarter-hour
        fass_class_zone = next(
            zid for zid, z in scene["zones"].items()
            if z["building"] == "FASS" and z["type"] == "classroom"
        )
        fass_ap = scene["zones"][fass_class_zone]["ap_ids"][0]
        ap_ids = {0: fass_ap}
        states = {}
        for d in range(6):
            st = array("h", [UNKNOWN]) * WEEK_BINS
            st[10] = 0
            st[11] = 0
            states[d] = st
        fitted = estimate_proxy_capacities(
            scene,
            [(states, ap_ids)],
            masked_region="FENS",
            train_arm="A",
            density=1.0,
        )
        validate_scene(fitted)
        # Every FENS classroom zone should get capacity scaled purely from its static AP count
        rate = 6.0 / len(scene["zones"][fass_class_zone]["ap_ids"])
        for zid in region_zones(scene, "FENS"):
            z = fitted["zones"][zid]
            self.assertEqual(len(set(z["capacity"])), 1)  # constant across all 96 quarter-hours
            if z["type"] == "classroom":
                import math
                self.assertEqual(z["capacity"][0], max(1, math.ceil(rate * len(z["ap_ids"]))))
        audit = scene_audit(fitted)
        self.assertEqual(audit["provenance"]["capacity"]["masked_region"], "FENS")

    def test_proxy_capacity_rejects_leaked_hidden_zone(self) -> None:
        scene = build_static_scene(validate_snapshot=True)
        fens_ap = next(iter(region_aps(scene, "FENS")))
        st = array("h", [UNKNOWN]) * WEEK_BINS
        st[10] = 0
        st[11] = 0
        with self.assertRaises(ContractError):
            estimate_proxy_capacities(
                scene,
                [({0: st}, {0: fens_ap})],
                masked_region="FENS",
                train_arm="A",
                density=1.0,
            )


if __name__ == "__main__":
    unittest.main()
