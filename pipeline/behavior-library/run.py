"""One local raw Wi-Fi CSV -> behavior evidence -> movement assets -> campus pipeline."""
import argparse
from contextlib import redirect_stdout
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXTRACTOR = ROOT / 'implementation/crowd-simulation-group-graph'
PACKAGE = ROOT / 'implementation/social-behavior-library'
sys.path.insert(0, str(PACKAGE))
sys.path.insert(0, str(EXTRACTOR))

from graph_files import GraphDataset, digest, write_json
from export_behavior_graph import behavior_graph
from social_behaviors.campus import build_campus
from social_behaviors.evidence import number, require
from social_behaviors.pattern_eval import validate_split
from social_behaviors.patterns import discover


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def validate_config(config):
    require(set(config) == {'schema_version', 'train_weeks', 'test_weeks', 'seed', 'patterns',
                            'academic_per_length'}, 'Unknown or missing configuration fields')
    require(config['schema_version'] == 1, 'Unsupported configuration version')
    validate_split(config['train_weeks'], config['test_weeks'])
    for week in config['train_weeks'] + config['test_weeks']:
        require(date.fromisoformat(week).weekday() == 0, 'Weeks must be ISO Monday dates')
    number(config['seed'], 'seed', 0, integer=True)
    number(config['academic_per_length'], 'academic_per_length', 0, 30, integer=True)
    limits = {'min_support': (1, None), 'per_length': (1, 1000), 'min_devices': (1, None),
              'min_dates': (1, None), 'shape_quota': (0, None)}
    require(set(config['patterns']) == set(limits), 'Unknown or missing pattern configuration')
    for key, (low, high) in limits.items():
        number(config['patterns'][key], key, low, high, integer=True)
    # Academic coverage uses the established >=20 days / >=5 devices / >=3 dates rule.
    require(not config['academic_per_length'] or
            all(config['patterns'][k] == v for k, v in
                {'min_support': 20, 'min_devices': 5, 'min_dates': 3}.items()),
            'Academic extension requires the established 20/5/3 support thresholds')


def code_hashes():
    paths = [Path(__file__).resolve()] + list(EXTRACTOR.glob('*.py')) + [EXTRACTOR / 'taxonomy.json']
    paths += [p for p in (PACKAGE / 'social_behaviors').rglob('*')
              if p.is_file() and p.suffix in {'.py', '.json', '.html', '.js'}]
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(paths)}


def verify_files(root, hashes):
    root = Path(root).resolve()
    for name, expected in hashes.items():
        path = (root / name).resolve()
        require(path.is_relative_to(root), 'Artifact path escapes output directory')
        require(path.is_file() and digest(path) == expected, 'Artifact checksum mismatch: ' + name)


def inventory(root):
    root = Path(root)
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob('*')) if p.is_file()}


def verify_extraction(path, source):
    dataset = GraphDataset(path)
    manifest = dataset.manifest
    require(manifest['source'] == source, 'Extraction belongs to a different raw input')
    defaults = {'max_session_hours': 24, 'min_shared_minutes': 15, 'score_threshold': .5,
                'history_weeks': 3, 'recurrence_days': 3, 'recurrence_minutes': 45,
                'recurrence_threshold': .5}
    require(manifest['parameters'] == defaults, 'Extraction parameters differ from pipeline defaults')
    hashes = {name: info['sha256'] for name, info in manifest['staging']['catalogs'].items()}
    for week in manifest['weeks']:
        hashes.update({f"weeks/{week['week']}/{name}": info['sha256']
                       for name, info in week['files'].items()})
    verify_files(path, hashes)
    hashes['manifest.json'] = digest(path / 'manifest.json')
    return hashes


def execute(source_path, output, config):
    validate_config(config)
    source_path, output = Path(source_path).resolve(), Path(output).resolve()
    require(not source_path.is_relative_to(output), 'Raw input must be outside generated output')
    source = {'name': source_path.name, 'bytes': source_path.stat().st_size, 'sha256': digest(source_path)}
    signature = {'source': source, 'config': config, 'code_sha256': code_hashes()}
    signature_hash = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    output.mkdir(parents=True, exist_ok=True)
    lock = output / '.pipeline.lock'
    try:
        lock_handle = lock.open('x')
    except FileExistsError:
        raise ValueError(f'Another run holds {lock}; after a crashed process, remove this lock explicitly')
    try:
        return run_stages(source_path, output, source, signature, signature_hash)
    finally:
        lock_handle.close()
        lock.unlink()


def run_stages(source_path, output, source, signature, signature_hash):
    record = output / 'pipeline.json'
    config = signature['config']
    if record.exists():
        state = read(record)
        require(state['signature_sha256'] == signature_hash,
                'Input, configuration or code changed. Choose a new --output for this run.')
    else:
        # A verified extraction may be migrated here; other pre-existing results are never adopted.
        require(not any(p.name not in {'extraction', '.pipeline.lock'} for p in output.iterdir()),
                'Unowned output files exist; choose a new --output')
        state = {'schema_version': 1, 'signature_sha256': signature_hash, **signature,
                 'created_utc': datetime.now(timezone.utc).isoformat(), 'python': platform.python_version(),
                 'stages': {}, 'external_api_calls': 0, 'role_assignment_target': 'synthetic_simulation_agents'}
    state['status'] = 'running'
    state.pop('error', None)
    write_json(record, state)
    (output / 'logs').mkdir(exist_ok=True)

    def stage(name, action, extraction=False):
        destination = output / name
        previous = state['stages'].get(name)
        if previous and previous['status'] == 'completed':
            verify_files(destination, previous['files'])
            print(f'{name}: verified existing results', flush=True)
            return
        started = time.perf_counter()
        print(f'{name}: running', flush=True)
        state['stages'][name] = {'status': 'running'}
        write_json(record, state)
        with (output / 'logs' / (name + '.log')).open('a', encoding='utf-8') as log:
            if extraction:
                reused = (destination / 'manifest.json').exists() and read(destination / 'manifest.json')['complete']
                if not reused:
                    command = [sys.executable, str(EXTRACTOR / 'export_dataset.py'), '--input', str(source_path),
                               '--output', str(destination)]
                    if (destination / 'manifest.json').exists():
                        command.append('--resume')
                    subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
                hashes = verify_extraction(destination, source)
            else:
                require(not destination.exists(), f'Uncommitted stage directory: {destination}')
                # Only private, newly created temporary files are cleaned up on failure.
                with tempfile.TemporaryDirectory(prefix='.' + name + '-', dir=output) as temporary:
                    pending = Path(temporary) / 'result'
                    with redirect_stdout(log):
                        action(pending)
                    hashes = inventory(pending)
                    pending.rename(destination)
                reused = False
        state['stages'][name] = {'status': 'completed', 'seconds': time.perf_counter() - started,
                                 'reused_extraction': reused, 'files': hashes}
        write_json(record, state)
        print(f'{name}: completed ({state["stages"][name]["seconds"]:.1f}s)', flush=True)

    try:
        stage('extraction', None, extraction=True)
        available = set(GraphDataset(output / 'extraction').weeks)
        require(set(config['train_weeks'] + config['test_weeks']) <= available,
                'Configured train/test weeks are missing from the raw data; edit --config')

        def export_graph(path):
            write_json(path / 'graph.json', behavior_graph(GraphDataset(output / 'extraction'), 'recurrence'))

        stage('behaviors', export_graph)
        stage('movements', lambda path: discover(output / 'extraction', path, config['train_weeks'],
              config['test_weeks'], seed=config['seed'], **config['patterns']))
        stage('campus', lambda path: build_campus(output / 'extraction', output / 'movements', path,
              academic_per_length=config['academic_per_length'], seed=config['seed'],
              train_weeks=config['train_weeks'], test_weeks=config['test_weeks']))
        campus = read(output / 'campus/results.json')
        state['summary'] = {'assets': campus['ablations']['full_combined']['assets'],
                            'places': campus['ablations']['full_combined']['named_places'],
                            'scenario_agents': campus['scenario_agents'], 'viewer': 'campus/campus.html'}
        state['status'] = 'completed'
        state['last_verified_utc'] = datetime.now(timezone.utc).isoformat()
        write_json(record, state)
        print(json.dumps({'status': state['status'], 'output': str(output), **state['summary']}, indent=2))
        return state
    except Exception as error:
        state['status'], state['error'] = 'failed', str(error)
        write_json(record, state)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, help='Raw Wi-Fi CSV; defaults to the single SabanciWifiLogs CSV in data/')
    parser.add_argument('--output', type=Path, default=HERE / 'output')
    parser.add_argument('--config', type=Path, default=HERE / 'config.json')
    args = parser.parse_args()
    try:
        candidates = list((ROOT / 'data').glob('*SabanciWifiLogs.csv'))
        require(args.input is not None or len(candidates) == 1, 'Specify --input with the raw CSV path')
        execute(args.input or candidates[0], args.output, read(args.config))
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(2, f'error: {error}\n')


if __name__ == '__main__':
    main()
