"""Verify saved semantic assets and Python/browser schedule parity from an installed wheel."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--run', type=Path, required=True)
parser.add_argument('--installed', type=Path)
parser.add_argument('--wheel', type=Path)
args = parser.parse_args()
if args.installed:
    sys.path.insert(0, str(args.installed.resolve()))

from social_behaviors.campus_assets import compile_agent, validate_semantic_asset
from social_behaviors.campus import main
from social_behaviors.evidence import read_json, write_new
import social_behaviors.campus as campus

run = args.run.resolve()
if args.installed:
    assert Path(campus.__file__).is_relative_to(args.installed.resolve())
catalog = read_json(run / 'catalog.json')
assets = [read_json(run / row['file']) for row in catalog['assets']]
places = read_json(run / 'places.json')['places']
all_places = read_json(run / 'all-places.json')['places']
assert all(not re.search(r'[a-f0-9]{2}:[a-f0-9]{2}', p['label'], re.I) for p in all_places.values())
jobs, expected = [], []
roles = ['student', 'professor', 'staff', 'visitor']
for i, asset in enumerate(assets):
    validate_semantic_asset(asset)
    role = roles[i % 4]
    sample = i % len(asset['movement']['timing']['samples'])
    result = compile_agent(asset, places, role=role, sample_index=sample, time_scale=.5, start_minute=3)
    result.pop('seed')
    expected.append(result)
    jobs.append({'asset': asset, 'places': places,
                 'options': {'role': role, 'sampleIndex': sample, 'timeScale': .5, 'start': 3}})
core = Path(campus.__file__).parent / 'templates/campus-core.js'
script = 'const c=require(process.argv[1]);let s="";process.stdin.on("data",d=>s+=d);process.stdin.on("end",()=>process.stdout.write(JSON.stringify(JSON.parse(s).map(j=>c.compile(j.asset,j.places,j.options)))));'
actual = subprocess.run(['node', '-e', script, str(core)], input=json.dumps(jobs), text=True,
                        encoding='utf-8', capture_output=True, check=True)
assert json.loads(actual.stdout) == expected
asset = next(a for a in assets if a['semantics']['code'].startswith('classroom'))
main(['instantiate', '--asset', str(run/'assets'/(asset['id']+'-semantic.json')), '--places', str(run/'places.json'),
      '--role', 'professor', '--output', str(run/'verified-professor-schedule.json')])
assert any('Teach class' in e['activity'] for e in read_json(run/'verified-professor-schedule.json')['events'])
wheel_checked = False
if args.wheel:
    with zipfile.ZipFile(args.wheel) as wheel:
        names = wheel.namelist()
        assert all('social_behaviors/' + name in names for name in ['campus.py', 'campus_places.py',
            'campus_assets.py', 'templates/campus.html', 'templates/campus-core.js'])
        assert not any('.env' in name or 'experiments/' in name or 'api-state/' in name for name in names)
        assert 'campus-behaviors' in wheel.read('social_behavior_library-0.1.0.dist-info/entry_points.txt').decode()
        wheel_checked = True
result = {'status': 'passed', 'assets_validated': len(assets), 'python_browser_schedule_parity': len(jobs),
          'public_labels_without_hardware_suffix': len(all_places), 'professor_cli': 'passed',
          'installed_wheel_verified': wheel_checked, 'module': str(Path(campus.__file__).resolve())}
write_new(run/'verification.json', result)
print(json.dumps(result, indent=2))
