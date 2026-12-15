"""Static seven-type Sabanci scene construction, validation, and masked proxy capacity estimation."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
import math
from pathlib import Path
from typing import Any

import numpy as np

from .contracts import (
    CAPACITY_BINS,
    CAPACITY_BIN_MINUTES,
    ContractError,
    DAY_BINS,
    PLACE_TYPES,
    PLACE_TYPE_SET,
    load_config,
)
from .tracking import E2_OUT, digest_file, digest_json


def load_places_rows(places_csv: Path = E2_OUT / "places.csv") -> list[dict[str, str]]:
    with Path(places_csv).open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def build_static_scene(
    places_csv: Path = E2_OUT / "places.csv",
    cfg: dict[str, Any] | None = None,
    *,
    validate_snapshot: bool = True,
) -> dict[str, Any]:
    """Build the static E1 Sabanci scene from places.csv (name-based only, no behavioral features)."""
    cfg = cfg if cfg is not None else load_config()
    rows = load_places_rows(places_csv)
    excluded_rows = [r for r in rows if r.get("rule") == "off_campus" or r.get("place_type") == "excluded"]
    eligible_rows = [r for r in rows if not (r.get("rule") == "off_campus" or r.get("place_type") == "excluded")]

    zones_acc: dict[str, dict[str, Any]] = {}
    ap_to_place: dict[str, str] = {}
    ap_to_zone: dict[str, str] = {}
    ap_to_building: dict[str, str] = {}
    ap_to_type: dict[str, str] = {}
    place_to_zone: dict[str, str] = {}
    place_to_type: dict[str, str] = {}
    place_to_aps: dict[str, list[str]] = defaultdict(list)

    for r in eligible_rows:
        ap = r["ap_name"]
        pid = r["place_id"]
        ptype = r["place_type"] or "unknown"
        zone = r["zone"] or pid
        building = r["building"] or pid
        if ptype not in PLACE_TYPE_SET:
            raise ContractError(f"Unsupported place_type {ptype!r} for AP {ap!r}")

        ap_to_place[ap] = pid
        ap_to_zone[ap] = zone
        ap_to_building[ap] = building
        ap_to_type[ap] = ptype

        if pid in place_to_zone and place_to_zone[pid] != zone:
            raise ContractError(f"Place {pid!r} spans multiple zones: {place_to_zone[pid]} vs {zone}")
        if pid in place_to_type and place_to_type[pid] != ptype:
            raise ContractError(f"Place {pid!r} has conflicting types: {place_to_type[pid]} vs {ptype}")
        place_to_zone[pid] = zone
        place_to_type[pid] = ptype
        place_to_aps[pid].append(ap)

        zrec = zones_acc.get(zone)
        if zrec is None:
            zones_acc[zone] = {
                "zone_id": zone,
                "building": building,
                "type": ptype,
                "ap_ids": [ap],
                "place_ids": [pid],
                "capacity": [1] * CAPACITY_BINS,  # static placeholder before masked capacity fit
                "provenance": {
                    "type_source": r.get("type_source") or "name_or_unclassified",
                    "capacity_source": "placeholder_unit_before_masked_fit",
                    "travel_source": "proxy_building_tier",
                },
            }
        else:
            if zrec["building"] != building:
                raise ContractError(f"Zone {zone!r} has multiple buildings: {zrec['building']} vs {building}")
            if zrec["type"] != ptype:
                raise ContractError(f"Zone {zone!r} has multiple types: {zrec['type']} vs {ptype}")
            zrec["ap_ids"].append(ap)
            if pid not in zrec["place_ids"]:
                zrec["place_ids"].append(pid)

    for zrec in zones_acc.values():
        zrec["ap_ids"].sort()
        zrec["place_ids"].sort()

    for pid in place_to_aps:
        place_to_aps[pid].sort()

    # Check LC_* -> UM invariant from plan.md 3.2
    lc_bad = [r["ap_name"] for r in eligible_rows if r["ap_name"].startswith("LC_") and r["building"] != "UM"]
    if lc_bad:
        raise ContractError(f"LC_* APs not mapped to UM: {lc_bad[:5]}")

    ordered_zone_ids = sorted(zones_acc)
    zones = {zid: zones_acc[zid] for zid in ordered_zone_ids}

    travel_cfg = cfg["scene"]["proxy_travel_minutes"]
    t_same_zone = float(travel_cfg["same_zone"])
    t_same_bldg = float(travel_cfg["same_building_different_zone"])
    t_diff_bldg = float(travel_cfg["different_building"])

    travel_minutes: dict[str, dict[str, float]] = {}
    for z1 in ordered_zone_ids:
        b1 = zones[z1]["building"]
        row: dict[str, float] = {}
        for z2 in ordered_zone_ids:
            if z1 == z2:
                row[z2] = t_same_zone
            elif b1 == zones[z2]["building"]:
                row[z2] = t_same_bldg
            else:
                row[z2] = t_diff_bldg
        travel_minutes[z1] = row

    scene = {
        "schema_version": 1,
        "scene_kind": "e1_sabanci_static",
        "time_unit": "minute",
        "capacity_bin_minutes": CAPACITY_BIN_MINUTES,
        "capacity_bins_per_day": CAPACITY_BINS,
        "types": list(PLACE_TYPES),
        "timetable": list(cfg["scene"]["authored_timetable_minutes"]),
        "zone_order": ordered_zone_ids,
        "zones": zones,
        "travel_minutes": travel_minutes,
        "excluded_aps": sorted(r["ap_name"] for r in excluded_rows),
        "ap_to_place": ap_to_place,
        "ap_to_zone": ap_to_zone,
        "ap_to_building": ap_to_building,
        "ap_to_type": ap_to_type,
        "place_to_zone": place_to_zone,
        "place_to_type": place_to_type,
        "place_to_aps": dict(place_to_aps),
        "provenance": {
            "places_csv": str(places_csv.name),
            "places_sha256": digest_file(places_csv),
            "types": "name_based_only_no_usage_inference",
            "travel": {
                "kind": "proxy_assumption",
                "same_zone_min": t_same_zone,
                "same_building_different_zone_min": t_same_bldg,
                "different_building_min": t_diff_bldg,
            },
            "capacity": {
                "kind": "placeholder_before_masked_fit",
                "unit": cfg["scene"]["proxy_capacity"]["unit"],
            },
            "timetable": {
                "kind": "authored_assumption",
                "boundaries_min": list(cfg["scene"]["authored_timetable_minutes"]),
            },
        },
        "snapshot_counts": {
            "total_aps": len(rows),
            "excluded_aps": len(excluded_rows),
            "eligible_aps": len(eligible_rows),
            "eligible_places": len(place_to_zone),
            "eligible_zones": len(zones),
            "multi_ap_zones": sum(len(z["ap_ids"]) > 1 for z in zones.values()),
            "unknown_aps": sum(1 for r in eligible_rows if (r["place_type"] or "unknown") == "unknown"),
            "buildings": len({z["building"] for z in zones.values()}),
            "region_zone_counts": {
                reg: sum(1 for z in zones.values() if z["building"] == reg)
                for reg in ("FENS", "FASS", "UM", "CP")
            },
        },
    }

    validate_scene(scene)
    if validate_snapshot:
        expected = cfg.get("snapshot_checks") or {}
        actual = scene["snapshot_counts"]
        for key in ("total_aps", "excluded_aps", "eligible_aps", "eligible_zones", "multi_ap_zones", "unknown_aps"):
            if key in expected and actual[key] != expected[key]:
                raise ContractError(f"Scene snapshot check {key}: expected {expected[key]}, got {actual[key]}")
        if "region_zone_counts" in expected and actual["region_zone_counts"] != expected["region_zone_counts"]:
            raise ContractError(
                f"Region zone counts mismatch: expected {expected['region_zone_counts']}, got {actual['region_zone_counts']}"
            )
    scene["scene_sha256"] = scene_digest(scene)
    return scene


def scene_digest(scene: dict[str, Any]) -> str:
    payload = {
        "schema_version": scene["schema_version"],
        "types": scene["types"],
        "timetable": scene["timetable"],
        "zone_order": scene["zone_order"],
        "zones": {
            zid: {
                "building": z["building"],
                "type": z["type"],
                "ap_ids": z["ap_ids"],
                "place_ids": z["place_ids"],
                "capacity": z["capacity"],
            }
            for zid, z in scene["zones"].items()
        },
        "travel_minutes": scene["travel_minutes"],
        "excluded_aps": scene["excluded_aps"],
    }
    return digest_json(payload)


def validate_scene(scene: dict[str, Any]) -> None:
    """Validate E1 seven-type static or fitted scene without requiring metre coordinates."""
    if scene.get("schema_version") != 1 or scene.get("time_unit") != "minute":
        raise ContractError("Scene must be schema_version=1 in minute units")
    if tuple(scene.get("types", ())) != PLACE_TYPES:
        raise ContractError("Scene must declare the exact seven place types")
    tt = scene.get("timetable")
    if not tt or tt[0] != 0 or tt[-1] != 1440 or any(not a < b for a, b in zip(tt, tt[1:])):
        raise ContractError("Scene timetable must span [0, 1440] strictly increasing")
    zones = scene.get("zones")
    if not isinstance(zones, dict) or not zones:
        raise ContractError("Scene has no zones")
    travel = scene.get("travel_minutes")
    if not isinstance(travel, dict) or set(travel) != set(zones):
        raise ContractError("Travel matrix keys must match scene zones")
    zone_ids = set(zones)
    for zid, z in zones.items():
        if z.get("zone_id") != zid:
            raise ContractError(f"Zone key mismatch for {zid!r}")
        if z.get("type") not in PLACE_TYPE_SET:
            raise ContractError(f"Invalid zone type {z.get('type')!r} in {zid!r}")
        if not z.get("building"):
            raise ContractError(f"Missing building in {zid!r}")
        if not z.get("ap_ids"):
            raise ContractError(f"Zone {zid!r} has no APs")
        cap = z.get("capacity")
        if not isinstance(cap, list) or len(cap) != CAPACITY_BINS or any(type(c) is not int or c < 0 for c in cap):
            raise ContractError(f"Zone {zid!r} must have {CAPACITY_BINS} nonnegative int capacities")
        row = travel[zid]
        if set(row) != zone_ids:
            raise ContractError(f"Travel row for {zid!r} is incomplete")
        for other, mins in row.items():
            if not isinstance(mins, (int, float)) or not math.isfinite(mins) or mins < 0:
                raise ContractError(f"Invalid travel time {zid!r}->{other!r}: {mins}")
            if (zid == other) != (mins == 0):
                raise ContractError(
                    f"Self-travel invariant violated for ({zid!r}, {other!r}): {mins} min"
                )


def region_aps(scene: dict[str, Any], region: str) -> set[str]:
    aps = {ap for ap, b in scene["ap_to_building"].items() if b == region}
    if not aps:
        raise ContractError(f"Region {region!r} has no eligible APs in scene")
    return aps


def region_zones(scene: dict[str, Any], region: str) -> set[str]:
    zs = {zid for zid, z in scene["zones"].items() if z["building"] == region}
    if not zs:
        raise ContractError(f"Region {region!r} has no eligible zones in scene")
    return zs


def estimate_proxy_capacities(
    static_scene: dict[str, Any],
    masked_weeks_states: list[tuple[dict[int, Any], dict[int, str]]],
    *,
    masked_region: str,
    train_arm: str,
    density: float,
    quantile: float = 0.95,
    min_per_zone: int = 1,
) -> dict[str, Any]:
    """Fit masked source-only type-based per-AP capacity budgets and return a new scene copy.

    masked_weeks_states: list of (states_by_dev, ap_id_to_name) from masked training weeks only.
    Never reads any occupancy from masked_region (those bins are MASKED=-2 and absent from states).
    """
    ap_to_zone = static_scene["ap_to_zone"]
    zones = static_scene["zones"]
    hidden_zones = region_zones(static_scene, masked_region)

    per_type_rates: dict[str, list[float]] = defaultdict(list)
    all_rates: list[float] = []

    for states, ap_ids in masked_weeks_states:
        ap_code_to_zone = {code: ap_to_zone[name] for code, name in ap_ids.items() if name in ap_to_zone}
        # Map (day, qbin, zone) -> set of unique devices in that 15-min bin (3 consecutive 5-min bins)
        occ: dict[tuple[int, int, str], set[int]] = defaultdict(set)
        for dev, state in states.items():
            for t, ap in enumerate(state):
                if ap < 0:
                    continue
                zid = ap_code_to_zone.get(ap)
                if zid is None:
                    continue
                if zid in hidden_zones:
                    raise ContractError(
                        f"Leakage detected: hidden region {masked_region!r} zone {zid!r} present in masked states"
                    )
                day = t // DAY_BINS
                qbin = (t % DAY_BINS) // 3
                occ[(day, qbin, zid)].add(dev)
        for (_, _, zid), devs in occ.items():
            n = len(devs)
            if n <= 0:
                continue
            z = zones[zid]
            rate = n / len(z["ap_ids"])
            per_type_rates[z["type"]].append(rate)
            all_rates.append(rate)

    global_rate = float(np.quantile(all_rates, quantile)) if all_rates else 1.0
    type_rate: dict[str, float] = {}
    backed_off_types: list[str] = []
    for ptype in PLACE_TYPES:
        vals = per_type_rates.get(ptype)
        if vals:
            type_rate[ptype] = float(np.quantile(vals, quantile))
        else:
            type_rate[ptype] = global_rate
            backed_off_types.append(ptype)

    new_zones: dict[str, dict[str, Any]] = {}
    for zid, z in zones.items():
        budget = max(int(min_per_zone), int(math.ceil(type_rate[z["type"]] * len(z["ap_ids"]))))
        new_z = dict(z)
        new_z["capacity"] = [budget] * CAPACITY_BINS
        new_z["provenance"] = {
            **z["provenance"],
            "capacity_source": "masked_source_type_per_ap_quantile_proxy",
            "capacity_backed_off": z["type"] in backed_off_types,
            "capacity_budget": budget,
        }
        new_zones[zid] = new_z

    fitted = dict(static_scene)
    fitted["zones"] = new_zones
    fitted["provenance"] = {
        **static_scene["provenance"],
        "capacity": {
            "kind": "proxy_from_masked_source_only",
            "estimator": "p95_nonzero_unique_devices_per_ap_by_type_scaled_to_zone_ap_count",
            "quantile": float(quantile),
            "min_per_zone": int(min_per_zone),
            "train_arm": train_arm,
            "masked_region": masked_region,
            "density": float(density),
            "per_type_rate_per_ap": {k: round(v, 4) for k, v in type_rate.items()},
            "global_fallback_rate_per_ap": round(global_rate, 4),
            "backed_off_types": backed_off_types,
            "nonzero_cell_samples_by_type": {k: len(per_type_rates.get(k, ())) for k in PLACE_TYPES},
            "note": "Model binding budget only, not a physical building safety limit.",
        },
    }
    validate_scene(fitted)
    fitted["scene_sha256"] = scene_digest(fitted)
    return fitted


def scene_audit(scene: dict[str, Any]) -> dict[str, Any]:
    zones = scene["zones"]
    by_building = Counter(z["building"] for z in zones.values())
    by_type = Counter(z["type"] for z in zones.values())
    ap_by_type = Counter(scene["ap_to_type"].values())
    cap_values = [z["capacity"][0] for z in zones.values()]
    return {
        "scene_sha256": scene.get("scene_sha256") or scene_digest(scene),
        "snapshot_counts": dict(scene.get("snapshot_counts") or {}),
        "zones_by_building": dict(sorted(by_building.items())),
        "zones_by_type": dict(sorted(by_type.items())),
        "aps_by_type": dict(sorted(ap_by_type.items())),
        "capacity_summary": {
            "min": min(cap_values),
            "median": float(np.median(cap_values)),
            "max": max(cap_values),
            "total_zone_capacity_per_qbin": int(sum(cap_values)),
        },
        "provenance": scene["provenance"],
    }
