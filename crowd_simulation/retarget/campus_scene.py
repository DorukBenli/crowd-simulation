"""Typed campus regions, local-day clocks and walking times for the binding solver."""

from math import ceil, isfinite

import numpy as np

from .motif_library import PLACE_TYPES


def validate(scene):
    """Check a complete region-to-region matrix. Unmapped travel is a scene error."""
    if (
        scene.get("version") != 1
        or scene.get("time_unit") != "minute"
        or scene.get("geometry_unit") != "metre"
    ):
        raise ValueError("Expected scene v1 in local minutes and metres")
    regions = scene["regions"]
    if not regions or not all(
        scene["sources"].get(k) for k in ("regions", "types", "geometry", "capacity", "travel", "timetable")
    ):
        raise ValueError("Every scene field needs provenance")
    slots = scene["timetable"]
    if slots[0] != 0 or slots[-1] != 1440 or any(not a < b for a, b in zip(slots, slots[1:])):
        raise ValueError("Timetable boundaries must span one local day in minutes")
    for name, region in regions.items():
        if (
            region["type"] not in PLACE_TYPES
            or not region["building"]
            or region["floor"] is None
            or len(region["xyz"]) != 3
            or not all(map(isfinite, region["xyz"]))
        ):
            raise ValueError(f"Invalid region {name}")
        capacities = region["capacity"]
        if len(capacities) != 96 or any(type(c) is not int or c < 0 for c in capacities):
            raise ValueError(f"{name} needs a capacity for every 15-minute interval")
        times = scene["travel_minutes"][name]
        if set(times) != set(regions) or any(
            not isfinite(t) or t < 0 or (name == other) != (t == 0) for other, t in times.items()
        ):
            raise ValueError(f"Missing or unusable travel time from {name}")
    if set(scene["travel_minutes"]) != set(regions):
        raise ValueError("Travel matrix and region IDs differ")


def outdoor_scene(graph, speed=1.35):
    """An authored two-class noon fixture on four reachable Blender markers."""
    if not isfinite(speed) or speed <= 0:
        raise ValueError("Walking speed must be positive")
    markers = {
        "04 Engineering": "classroom",
        "02 School of Languages": "classroom",
        "10 University Centre": "cafe",
        "07 Library": "cafe",
    }
    regions = {
        name: dict(
            type=kind,
            building=name,
            floor="outdoor",
            capacity=[32] * 96,
            xyz=[*map(float, graph.anchors[name]), graph.z],
        )
        for name, kind in markers.items()
    }
    travel = {name: {name: 0.0} for name in markers}
    banks = {}
    for i, a in enumerate(markers):
        for b in list(markers)[i + 1 :]:
            paths = graph.world_bank(graph.anchors[a], graph.anchors[b])
            banks[a, b] = paths
            banks[b, a] = [p[::-1] for p in paths]
            travel[a][b] = travel[b][a] = length(paths[0]) / speed / 60
    scene = dict(
        version=1,
        time_unit="minute",
        geometry_unit="metre",
        regions=regions,
        timetable=[0, 540, 720, 780, 1020, 1440],
        travel_minutes=travel,
        sources=dict(
            regions="Corrected Blender outdoor destination markers",
            types="Authored class exits and two temporary lunch stands",
            geometry=graph.signature,
            capacity="Synthetic 32 per region per quarter-hour",
            travel=f"Shortest outdoor edge walk at {speed} m/s",
            timetable="Authored local teaching-day boundaries",
        ),
    )
    validate(scene)
    return scene, banks


def length(path):
    return float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum())


def occupancy_bins(start, end):
    """Quarter-hour bins intersecting a positive half-open stay in local minutes."""
    if not 0 <= start <= end <= 1440:
        raise ValueError("Stay outside local day")
    return range(int(start // 15), ceil(end / 15)) if start < end else range(0)
