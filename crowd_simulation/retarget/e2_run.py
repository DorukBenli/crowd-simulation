"""Shared local E2 run metadata and append-only experiment history."""
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from crowd_simulation import PROJECT_ROOT

STUDY = PROJECT_ROOT / 'research/e2-rolling-stability'
GRAPH = PROJECT_ROOT / 'implementation/crowd-simulation-group-graph'
ROOT = PROJECT_ROOT / 'output/e2'
EXP = STUDY / 'experiments'
CONFIG = json.loads((EXP / 'configs/e2.json').read_text(encoding='utf-8'))


def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')
    tmp.replace(path)


def code_hash(files):
    h = hashlib.sha256()
    for f in sorted(files):
        h.update(f.relative_to(PROJECT_ROOT).as_posix().encode())
        h.update(digest(f).encode())
    return h.hexdigest()


def log(message):
    print(datetime.now(timezone.utc).strftime('%H:%M:%S UTC'), message, flush=True)


@contextmanager
def run(task, purpose, method, files):
    import numpy
    import scipy
    ts = datetime.now(timezone.utc)
    run_id = ts.strftime('%Y%m%dT%H%M%S.%fZ') + '-' + task
    entry = dict(run_id=run_id, task_id=task, experiment='E2', purpose=purpose,
                 method=method, model='fixed rules', dataset='Sabanci Wi-Fi 2016',
                 split='device partition A/B, chronological 3/4/5 -> next week, swapped',
                 code_revision=subprocess.check_output(['git', 'rev-parse', 'HEAD'],
                                                        cwd=PROJECT_ROOT, text=True).strip(),
                 code_sha256=code_hash(files), config=CONFIG, seed=CONFIG['seed'],
                 environment=dict(system=platform.system(), python=platform.python_version(),
                                  numpy=numpy.__version__, scipy=scipy.__version__, cpus=os.cpu_count()),
                 status='running', metrics={}, artifacts=[], started_utc=ts.isoformat())
    start = time.perf_counter()
    try:
        yield entry
        entry['status'] = 'completed'
    except BaseException as exc:
        entry['status'] = 'cancelled' if isinstance(exc, KeyboardInterrupt) else 'failed'
        entry['error'] = type(exc).__name__ + ': ' + str(exc)[:300]
        raise
    finally:
        entry['elapsed_seconds'] = round(time.perf_counter() - start, 3)
        with (EXP / 'registry.jsonl').open('a', encoding='utf-8') as out:
            out.write(json.dumps(entry, allow_nan=False) + '\n')
