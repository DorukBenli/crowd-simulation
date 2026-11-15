"""Validate saved movement assets, CLI reuse, JS syntax and an optional wheel installation."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[4]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--run', type=Path, required=True)
parser.add_argument('--installed', type=Path)
parser.add_argument('--wheel', type=Path)
args = parser.parse_args()
if args.installed:
    sys.path.insert(0, str(args.installed.resolve()))

from social_behaviors.evidence import read_json, write_new
from social_behaviors.pattern_assets import instantiate, validate_asset
import social_behaviors.patterns as patterns

run = args.run.resolve()
if args.installed:
    assert Path(patterns.__file__).is_relative_to(args.installed.resolve())
catalog = read_json(run / 'catalog.json')
assets = [read_json(run / item['file']) for item in catalog['assets']]
source_routes = read_json(run / 'source-index.local.json')
source_identifiers = {ap for route in source_routes.values() for ap in route}
for asset in assets:
    validate_asset(asset)
    assert all(identifier not in json.dumps(asset) for identifier in source_identifiers)
checks = patterns.verify_reuse(assets)
example = next(a for a in assets if a['shape'] == 'return')
binding_path = run / 'verification-binding.json'
schedule_path = run / 'verification-schedule.json'
points_path = run / 'verification-trajectory.json'
binding = patterns.demo_binding(example, 'compact')
write_new(binding_path, binding)
patterns.main(['instantiate', '--asset', str(run / 'assets' / (example['id'] + '.json')),
               '--binding', str(binding_path), '--output', str(schedule_path),
               '--trajectory-output', str(points_path), '--seed', '19', '--time-scale', '0.5'])
assert read_json(schedule_path) == instantiate(example, binding, seed=19, time_scale=.5)
html = (run / 'catalog.html').read_text(encoding='utf-8')
script_path = run / 'verification-gallery.js'
script_path.write_text(html.split('<script>', 1)[1].split('</script>', 1)[0], encoding='utf-8')
subprocess.run(['node', '--check', str(script_path)], check=True, capture_output=True)
wheel_files = None
if args.wheel:
    with zipfile.ZipFile(args.wheel) as wheel:
        wheel_files = wheel.namelist()
        assert all('experiments/' not in p and 'api-state/' not in p and '.env' not in p for p in wheel_files)
        assert all('social_behaviors/' + name + '.py' in wheel_files
                   for name in ('patterns', 'pattern_data', 'pattern_assets', 'pattern_eval'))
        assert 'movement-patterns' in wheel.read('social_behavior_library-0.1.0.dist-info/entry_points.txt').decode()
result = {'status': 'passed', 'asset_count': len(assets), 'reuse': checks,
          'cli_schedule_and_trajectory': 'passed', 'gallery_javascript_syntax': 'passed',
          'gallery_rendered_ui': 'not tested; no browser-rendering claim',
          'loaded_module': str(Path(patterns.__file__).resolve()), 'wheel_files': wheel_files}
write_new(run / 'verification.json', result)
print(json.dumps({k: v for k, v in result.items() if k not in ('wheel_files', 'loaded_module')}, indent=2))
