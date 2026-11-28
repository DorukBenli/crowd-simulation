"""Measured XY windows from the open 2009 HERMES pedestrian experiments.

Credit: Forschungszentrum Jülich Pedestrian Dynamics Data Archive, HERMES
(BMBF 13N9952–13N9960). The archives report 16 Hz and centimetres. Preserve
recording boundaries, convert to metres and resample contiguous frames at 2.5 Hz.
Dataset DOIs are recorded below; train and test use different layouts.
"""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np


BASE_URL = "https://ped.fz-juelich.de/experiments/2009.05.12_Duesseldorf_Messe_Hermes/data/zip/"
SOURCES = (
    ("train", "2009corner_open", "10.34735/ped.2009.8",
     "86d66e5f6db67da51f6761d551182eee8b6ae0d34d8ff6611a773074f91e32f6"),
    ("train", "2009unidirectional_open", "10.34735/ped.2009.14",
     "dd57948f026440d1c0f0aa947e7ec474861c6a549d235d394fa1a6d8deb05a31"),
    ("holdout", "2009tjunction", "10.34735/ped.2009.7",
     "182ef75f3c0fc71497bcccf7ec5b139a02b629071ed71a022aa1aee7bd7d3827"),
)
FPS, PERIOD = 16, 0.4


def _cached_archive(directory, name, expected, download):
    dest = directory / (name + "_trajectories_txt.zip")
    if dest.exists():
        if sha256(dest.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Checksum mismatch for {dest}")
        return dest
    if not download:
        raise FileNotFoundError(dest)
    directory.mkdir(parents=True, exist_ok=True)
    with closing(urlopen(BASE_URL + dest.name, timeout=90)) as response:
        data = response.read()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Download checksum mismatch for {name}")
    with NamedTemporaryFile(dir=directory, delete=False) as temp:
        pending = Path(temp.name)
    try:
        pending.write_bytes(data)
        pending.replace(dest)
    finally:
        pending.unlink(missing_ok=True)
    return dest


def trajectory_windows(rows, steps):
    """Separate recording-local track IDs and break on a missing or repeated frame."""
    if steps < 3:
        raise ValueError("A trajectory needs at least three points")
    if rows.ndim != 2 or rows.shape[1] != 4 or not np.isfinite(rows).all():
        raise ValueError("Expected finite ID, frame, x_cm and y_cm")
    rows = rows[np.lexsort((rows[:, 1], rows[:, 0]))]
    boundaries = (np.diff(rows[:, 0]) != 0) | (np.diff(rows[:, 1]) != 1)
    offsets = np.arange(steps) * (PERIOD * FPS)
    span = int(np.ceil(offsets[-1])) + 1
    windows = []
    for track in np.split(rows, np.flatnonzero(boundaries) + 1):
        for start in range(0, len(track) - span + 1, span):
            block = track[start:start + span]
            frames = block[:, 1] - block[0, 1]
            xy = np.column_stack([np.interp(offsets, frames, block[:, k]) for k in (2, 3)]) / 100
            # Remove stops and near-loops: the endpoint-oriented study needs a direction.
            if np.linalg.norm(xy[-1] - xy[0]) >= 0.5:
                windows.append(xy.astype(np.float32))
    return windows


def load_tracks(directory, steps=20, *, download=True):
    """Return train, holdout and aggregate provenance; no individual identifiers leave the loader."""
    windows = {"train": [], "holdout": []}
    summary = {}
    for split, name, doi, checksum in SOURCES:
        archive = _cached_archive(Path(directory), name, checksum, download)
        count = 0
        with ZipFile(archive) as source:
            recordings = sorted(m for m in source.namelist() if m.lower().endswith(".txt"))
            for member in recordings:
                with source.open(member) as handle:
                    rows = np.loadtxt(handle, usecols=(0, 1, 2, 3), ndmin=2)
                kept = trajectory_windows(rows, steps)
                windows[split].extend(kept)
                count += len(kept)
        summary[name] = {"split": split, "doi": doi, "sha256": checksum,
                         "recordings": len(recordings), "windows": count}
    if not all(windows.values()):
        raise ValueError("No eligible windows in one of the two splits")
    return np.stack(windows["train"]), np.stack(windows["holdout"]), summary
