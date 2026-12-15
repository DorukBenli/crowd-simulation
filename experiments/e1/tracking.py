"""E1 local run metadata, storage paths, hashing, scoped graph imports, and append-only registry."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time
from types import SimpleNamespace
from typing import Any, Iterable

from crowd_simulation import PROJECT_ROOT

EXP = Path(__file__).resolve().parent
GRAPH_DIR = PROJECT_ROOT / "implementation" / "crowd-simulation-group-graph"
E2_OUT = PROJECT_ROOT / "output" / "e2"
E1_OUT = PROJECT_ROOT / "output" / "e1"
CACHE_DIR = E1_OUT / "cache"
RUNS_DIR = E1_OUT / "runs"
LOCKS_DIR = E1_OUT / "locks"
REGISTRY_PATH = EXP / "registry.jsonl"
RESULTS_DIR = EXP / "results"
CONFIGS_DIR = EXP / "configs"

_GRAPH_MODULES: SimpleNamespace | None = None


def import_graph_modules() -> SimpleNamespace:
    """Import sibling scripts from implementation/crowd-simulation-group-graph via one scoped adapter."""
    global _GRAPH_MODULES
    if _GRAPH_MODULES is not None:
        return _GRAPH_MODULES
    graph_str = str(GRAPH_DIR)
    sys.path.insert(0, graph_str)
    try:
        import build_graph as bg
        import cohorts as co
        import episodes as ep
        import groups as gr
        import motifs as mo
        import place_map as pm
        import segments as sg
        import validate as va
        import week_trial as wt
    finally:
        if graph_str in sys.path:
            sys.path.remove(graph_str)
    _GRAPH_MODULES = SimpleNamespace(
        bg=bg, co=co, ep=ep, gr=gr, mo=mo, pm=pm, sg=sg, va=va, wt=wt
    )
    return _GRAPH_MODULES


def digest_file(path: Path) -> str:
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_json(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def code_hash(files: Iterable[Path]) -> str:
    h = hashlib.sha256()
    for f in sorted(Path(p).resolve() for p in files):
        try:
            rel = f.relative_to(PROJECT_ROOT).as_posix()
        except ValueError:
            rel = f.name
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(digest_file(f).encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def e1_code_files() -> list[Path]:
    return sorted(
        p for p in EXP.glob("*.py")
        if p.is_file() and p.name != "__init__.py" or p.name == "__init__.py"
    )


def git_revision() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return "unknown"


def save_json(path: Path, payload: Any, *, indent: int | None = 2) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    text = json.dumps(payload, indent=indent, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return path


def load_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_jsonl_gz(path: Path, rows: Iterable[Any]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.part")
    try:
        with tmp.open("wb") as raw, gzip.GzipFile(
            filename="", mode="wb", fileobj=raw, compresslevel=3, mtime=0
        ) as gz:
            for row in rows:
                line = json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
                gz.write(line.encode("utf-8"))
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return path


def load_jsonl_gz(path: Path) -> list[Any]:
    out = []
    with gzip.open(Path(path), "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                out.append(json.loads(line))
    return out


def log(message: str) -> None:
    print(datetime.now(timezone.utc).strftime("%H:%M:%S UTC"), "[E1]", message, flush=True)


def peak_rss_mb() -> float | None:
    """Return peak process resident set size in MiB on Windows or POSIX."""
    try:
        if platform.system() == "Windows":
            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            counters = PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
            kernel32 = ctypes.windll.kernel32
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            handle = kernel32.GetCurrentProcess()
            k32_mem = getattr(kernel32, "K32GetProcessMemoryInfo", None)
            fn = k32_mem if k32_mem is not None else ctypes.windll.psapi.GetProcessMemoryInfo
            fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), ctypes.c_ulong]
            fn.restype = ctypes.c_int
            if fn(handle, ctypes.byref(counters), counters.cb):
                return round(counters.PeakWorkingSetSize / (1024.0 * 1024.0), 2)
        else:
            import resource
            usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            if platform.system() == "Darwin":
                return round(usage / (1024.0 * 1024.0), 2)
            return round(usage / 1024.0, 2)
    except Exception:
        return None
    return None


_HEX_KEY_RE = re.compile(r"\b[0-9a-f]{24}\b")


def sanitize_message(text: str, max_len: int = 300) -> str:
    """Strip any 24-hex device pseudonyms or local home prefixes from error messages."""
    cleaned = _HEX_KEY_RE.sub("<redacted-key>", str(text))
    cleaned = cleaned.replace(str(PROJECT_ROOT), "<repo>")
    return cleaned[:max_len]


def env_snapshot() -> dict[str, Any]:
    import numpy
    import scipy

    return {
        "system": platform.system(),
        "python": platform.python_version(),
        "numpy": numpy.__version__,
        "scipy": scipy.__version__,
        "cpus": os.cpu_count(),
    }


def append_registry(entry: dict[str, Any], registry_path: Path | None = None) -> None:
    target = Path(registry_path) if registry_path is not None else REGISTRY_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True, allow_nan=False) + "\n")


@contextmanager
def track_run(
    *,
    task_id: str,
    purpose: str,
    stage: str,
    parent: str | None = None,
    fold: str | None = None,
    seed: int | None = None,
    config_digest: str | None = None,
    input_digest: str | None = None,
    lock_digest: str | None = None,
    code_files: Iterable[Path] | None = None,
    registry_path: Path | None = None,
):
    ts = datetime.now(timezone.utc)
    run_id = ts.strftime("%Y%m%dT%H%M%S.%fZ") + "-" + task_id
    files = list(code_files) if code_files is not None else e1_code_files()
    entry: dict[str, Any] = {
        "run_id": run_id,
        "experiment": "E1",
        "task_id": task_id,
        "purpose": purpose,
        "stage": stage,
        "parent": parent,
        "fold": fold,
        "seed": seed,
        "code_revision": git_revision(),
        "code_sha256": code_hash(files) if files else None,
        "input_sha256": input_digest,
        "config_sha256": config_digest,
        "lock_sha256": lock_digest,
        "environment": env_snapshot(),
        "started_utc": ts.isoformat(),
        "timings": {},
        "peak_rss_mb": None,
        "solver_status": None,
        "output_digests": {},
        "metrics": {},
        "error": None,
        "status": "running",
    }
    t0 = time.perf_counter()
    try:
        yield entry
        if entry["status"] == "running":
            entry["status"] = "completed"
    except BaseException as exc:
        entry["status"] = "cancelled" if isinstance(exc, KeyboardInterrupt) else "failed"
        entry["error"] = f"{type(exc).__name__}: {sanitize_message(str(exc))}"
        raise
    finally:
        entry["timings"]["total_seconds"] = round(time.perf_counter() - t0, 3)
        entry["peak_rss_mb"] = peak_rss_mb()
        entry["finished_utc"] = datetime.now(timezone.utc).isoformat()
        append_registry(entry, registry_path=registry_path)
