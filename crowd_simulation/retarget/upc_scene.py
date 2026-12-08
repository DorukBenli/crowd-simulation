"""Convert UPC v1 floor rasters to local metric polygons and preserve the AP observation clocks."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from functools import lru_cache
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

import numpy as np


def polygons(raster, floor):
    from shapely import box, union_all
    from shapely.geometry import mapping

    if raster.ndim != 2 or raster.dtype.kind not in "iu" or (raster < 0).any():
        raise ValueError("Expected a rectangular integer AP raster, with zero for uncovered cells")
    rectangles = defaultdict(list)
    areas = Counter()
    for row, values in enumerate(raster):
        cuts = np.r_[0, np.flatnonzero(values[1:] != values[:-1]) + 1, len(values)]
        for a, b in zip(cuts, cuts[1:]):
            unit = int(values[a])
            if unit:
                rectangles[unit].append(box(row, int(a), row + 1, int(b)))
                areas[unit] += int(b - a)
    result = []
    for unit, pieces in sorted(rectangles.items()):
        shape = union_all(pieces)
        if not shape.is_valid or shape.area != areas[unit]:
            raise ValueError(f"Invalid coverage polygon on floor {floor}, AP {unit}")
        result.append(
            dict(
                unit_id=str(unit),
                floor=floor,
                source_cells=areas[unit],
                area_m2=shape.area,
                geometry=mapping(shape),
            )
        )
    return result


@lru_cache(maxsize=8192)
def _timestamp(value, day, epoch):
    weekday, month, dom, clock, zone, year = value.split()
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    stamped = date(int(year), months.index(month) + 1, int(dom))
    if (
        stamped != day
        or zone != "CEST"
        or weekday != ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[day.weekday()]
    ):
        raise ValueError("Timestamp disagrees with UPC local file date or timezone")
    hour, minute, sec = (int(x) for x in clock.split(":"))
    if not (0 <= hour < 24 and 0 <= minute < 60 and 0 <= sec < 60):
        raise ValueError("Invalid UPC clock")
    return (day - epoch).days * 86400 + hour * 3600 + minute * 60 + sec


def convert(archive, output):
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    with ZipFile(archive) as src:
        floor_regions = []
        for level in (0, 1, 2):
            with src.open(f"regions_map_floor_{level}.csv") as data:
                raster = np.loadtxt(data, delimiter=",", dtype=np.int64)
            if raster.shape != (335, 125):
                raise ValueError("Unexpected UPC v1 floor dimensions")
            floor_regions.extend(polygons(raster, level))
        files = sorted(n for n in src.namelist() if re.fullmatch(r"campus_users_\d{8}\.csv", n))
        if not files:
            raise ValueError("Missing UPC measurement clocks")

        def file_date(name):
            return date.fromisoformat(name[-12:-4])

        first = file_date(files[0])
        epoch = first - timedelta(days=first.weekday())
        clocks = defaultdict(list)
        rows = 0
        for filename in files:
            day = file_date(filename)
            with src.open(filename) as stream:
                reader = csv.DictReader(TextIOWrapper(stream, encoding="utf8", newline=""))
                for row in reader:
                    clocks[row["AP_id"]].append(_timestamp(row["Time"], day, epoch))
                    rows += 1
        duplicates = sum(len(v) - len(set(v)) for v in clocks.values())
        for times in clocks.values():
            times.sort()
        if sum(map(len, clocks.values())) != rows:
            raise ValueError("Lost observation timestamps")
    meta = dict(
        dataset="Space Time User Distribution Dataset v1",
        doi="10.5281/zenodo.17815293",
        licence="CC BY 4.0",
        authors="Olga Ruiz, Juan Sánchez-González, Jordi Pérez-Romero, Oriol Sallent, Irene Vilà",
        archive_sha256=checksum,
        axes="Local grid metres (x = row, y = column), origin at cell [0,0] corner",
        epoch_local=epoch.isoformat(),
        timezone="CEST",
        source_files=len(files),
        rows=rows,
        duplicates=duplicates,
        floor_ap_polygons=len(floor_regions),
        area_m2=sum(r["area_m2"] for r in floor_regions),
        mapped_aps=len({r["unit_id"] for r in floor_regions}),
        clock_aps=len(clocks),
    )
    output.mkdir(parents=True, exist_ok=True)
    for name, payload in (
        ("coverage.json", floor_regions),
        ("observation-clocks.json", clocks),
        ("manifest.json", meta),
    ):
        (output / name).write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
        )
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    print(json.dumps(convert(args.archive, args.output), indent=2))
