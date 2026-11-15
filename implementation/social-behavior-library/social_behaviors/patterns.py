"""Discover reusable movement patterns, inspect a catalog, and instantiate a saved asset."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

from .evidence import fingerprint, number, read_json, require, write_new
from .pattern_assets import instantiate, make_asset, trajectory, validate_asset
from .pattern_data import StateDataset, file_hash, fit_patterns, select_patterns
from .pattern_eval import evaluate, validate_split

TRAIN = ['2016-10-17', '2016-10-24', '2016-10-31', '2016-11-07']
TEST = ['2016-11-14', '2016-11-21']


def demo_binding(asset, environment='campus'):
    """Authored examples only. Names do not identify source AP functions."""
    coordinates = [[0, 0], [12, 0], [12, 8], [0, 8], [-5, 4], [6, 12]] if environment == 'campus' else [
        [5, 5], [5, 9], [1, 9], [1, 5], [3, 3], [8, 8]]
    return {'locations': {slot: {'name': environment + '_location_' + str(i + 1), 'position': coordinates[i]}
                          for i, slot in enumerate(dict.fromkeys(asset['route']))}}


def verify_reuse(assets):
    checked = 0
    for asset in assets:
        reloaded = json.loads(json.dumps(asset))
        validate_asset(reloaded)
        for environment in ('campus', 'compact'):
            binding = demo_binding(asset, environment)
            for seed in (7, 19, 41):
                base = instantiate(reloaded, binding, seed=seed)
                require(base == instantiate(reloaded, binding, seed=seed), 'Replay is not deterministic')
                for scale in (.5, 1, 2):
                    run = instantiate(reloaded, binding, seed=seed, time_scale=scale)
                    require(run['duration_minutes'] == base['duration_minutes'] * scale, 'Duration scaling differs')
                    require([e['slot'] for e in run['events'] if e['type'] == 'stay'] == asset['route'], 'Route changed')
                    points = trajectory(run, step_minutes=5)
                    require(points[0]['position'] == binding['locations'][asset['route'][0]]['position'] and
                            points[-1]['position'] == binding['locations'][asset['route'][-1]]['position'], 'Binding differs')
                    checked += 1
    return {'validated_instantiations': checked, 'environments': 2, 'seeds': [7, 19, 41],
            'time_scales': [.5, 1, 2], 'status': 'passed', 'scope': 'mechanical reuse, not behavioral transfer validity'}


def gallery(path, assets):
    # JSON is embedded safely; all labels enter the DOM through textContent.
    data = json.dumps(assets, ensure_ascii=True).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    template = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Reusable movement patterns</title><style>
body{font:16px system-ui;margin:32px auto;max-width:1120px;padding:0 20px;background:#f1f5f9;color:#152536}h1{font-size:32px}p{line-height:1.5}.layout{display:grid;grid-template-columns:300px 1fr;gap:24px}.card{background:white;padding:22px;border-radius:12px}select,input,button{font:inherit;padding:8px;max-width:100%;box-sizing:border-box}select{width:100%}#list{height:400px}label{display:block;margin:10px 0}svg{width:100%;height:230px;background:#f6fafc;border-radius:8px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}button{cursor:pointer;background:#184f69;color:white;border:0;border-radius:5px}#route{font-size:24px}#timeline{display:flex;height:36px;gap:2px;margin:12px 0}.bar{min-width:4px;background:#357a9a;color:white;text-align:center;overflow:hidden}small{color:#536578}@media(max-width:740px){.layout{grid-template-columns:1fr}#list{height:180px}}
</style><h1>Reusable movement patterns</h1><p>Discovered from repeated Wi-Fi location sequences. Select a pattern, inspect its evidence, then reuse its location slots and observed timing. The preview uses <b>authored geometry</b>; it is not a recovered physical path.</p>
<div class="layout"><aside class="card"><label>Filter shape <select id="filter"><option value="">All shapes</option><option>transition</option><option>return</option><option>alternating</option><option>loop</option><option>multi_stop</option></select></label><select id="list" size="16" aria-label="Movement patterns"></select><p id="count"></p></aside>
<main class="card"><div id="route"></div><p id="support"></p><p id="signature"></p><label>Target environment <select id="environment"><option>campus</option><option>compact</option></select></label><label>Joint timing sample <input id="sample" type="number" min="0" value="0"></label><label>Duration scale <select id="scale"><option>0.5</option><option selected>1</option><option>2</option></select></label><svg id="map" viewBox="-3 -3 23 20" aria-label="Illustrative route"></svg><div id="timeline"></div><label>Preview progress <input id="progress" type="range" min="0" max="1000" value="0" style="width:100%"></label><p id="clock"></p><button id="download">Download reusable asset JSON</button><p><small>Each transition adds one authored minute before scaling. Brief alternating AP associations may be radio handoffs. Censored stays are lower bounds. Student/professor roles and lecture attendance are not inferred.</small></p><details><summary>Asset evidence and timing</summary><pre id="details"></pre></details></main></div>
<script>const assets=__DATA__;const $=id=>document.getElementById(id);let current,events,total;
function choices(){const rows=assets.filter(a=>!$('filter').value||a.shape===$('filter').value);$('list').replaceChildren();for(const a of rows){const o=document.createElement('option');o.value=a.id;o.textContent=a.shape+' · '+a.route.join(' → ')+' · '+a.support.device_days+' days';$('list').append(o)}$('count').textContent=rows.length+' patterns';if(rows.length){$('list').selectedIndex=0;select()}}
function select(){current=assets.find(a=>a.id===$('list').value);$('sample').max=current.timing.samples.length-1;$('sample').value=0;$('route').textContent=current.route.join(' → ');$('support').textContent=current.support.device_days+' device-days · '+current.support.distinct_devices+' devices · '+current.support.distinct_dates+' dates';$('signature').textContent='Observed stays: '+current.observed_stay_signature.join(' → ');$('details').textContent=JSON.stringify(current,null,2);render()}
function node(tag,attrs){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v]of Object.entries(attrs))n.setAttribute(k,v);$('map').append(n);return n}
function render(){const idx=Math.max(0,Math.min(current.timing.samples.length-1,Number($('sample').value)||0));const s=current.timing.samples[idx],scale=Number($('scale').value),coords=$('environment').value==='campus'?[[0,0],[12,0],[12,8],[0,8],[6,12],[16,4]]:[[5,5],[5,9],[1,9],[1,5],[3,3],[8,8]];const pos=slot=>coords[Number(slot.slice(1))];events=[];total=0;$('map').replaceChildren();$('timeline').replaceChildren();for(let i=0;i<current.route.length;i++){const slot=current.route[i],p=pos(slot),duration=s.durations_minutes[i]*scale;events.push({start:total,end:total+duration,from:p,to:p,phase:slot+' stay'});total+=duration;const b=document.createElement('div');b.className='bar';b.style.flexGrow=duration;b.textContent=slot;b.title=duration+' observed minutes'+(s.censored[i]?' (censored)':'');$('timeline').append(b);if(i+1<current.route.length){const q=pos(current.route[i+1]);events.push({start:total,end:total+scale,from:p,to:q,phase:'authored travel'});total+=scale;node('line',{x1:p[0],y1:p[1],x2:q[0],y2:q[1],stroke:'#88a8b5','stroke-width':.2})}}
for(const slot of new Set(current.route)){const p=pos(slot);node('circle',{cx:p[0],cy:p[1],r:.5,fill:'#184f69'});node('text',{x:p[0]+.7,y:p[1]+.5,'font-size':.8}).textContent=slot}node('circle',{id:'agent',r:.35,fill:'#e87524'});scrub()}
function scrub(){const t=total*Number($('progress').value)/1000,e=events.find(e=>t<e.end)||events.at(-1),f=e.end===e.start?1:(t-e.start)/(e.end-e.start);$('agent').setAttribute('cx',e.from[0]+f*(e.to[0]-e.from[0]));$('agent').setAttribute('cy',e.from[1]+f*(e.to[1]-e.from[1]));$('clock').textContent=t.toFixed(1)+' / '+total.toFixed(1)+' minutes · '+e.phase}
$('filter').onchange=choices;$('list').onchange=select;for(const id of ['environment','scale','sample'])$(id).onchange=render;$('progress').oninput=scrub;$('download').onclick=()=>{const u=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download=current.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};choices();</script></html>'''
    with Path(path).open('x', encoding='utf-8') as handle:
        handle.write(template.replace('__DATA__', data))


def discover(dataset_path, output, train_weeks=TRAIN, test_weeks=TEST, *, min_support=20,
             per_length=30, min_devices=5, min_dates=3, seed=7, shape_quota=5):
    start = time.perf_counter()
    validate_split(train_weeks, test_weeks)
    number(min_support, 'min_support', 1, integer=True)
    number(per_length, 'per_length', 1, 1000, integer=True)
    output = Path(output)
    require(not output.exists(), 'Choose a new output directory; existing runs are preserved')
    dataset = StateDataset(dataset_path)
    hashes = dataset.verify(list(train_weeks) + list(test_weeks))
    print('Verified source files; fitting training patterns...', flush=True)
    model = fit_patterns(dataset, train_weeks, candidate_support=min(10, min_support),
                         min_devices=min_devices, min_dates=min_dates, seed=seed)
    catalogs = {str(threshold): select_patterns(model, threshold, per_length, shape_quota)
                for threshold in sorted({10, min_support, 20, 50})}
    catalogs['support_only'] = select_patterns(model, min_support, per_length, 0)
    chosen = catalogs[str(min_support)]
    require(chosen, 'No patterns pass independent support thresholds')
    print(f'Mined {len(model["candidates"])} supported candidates; selected {len(chosen)} assets. Evaluating later weeks...', flush=True)
    result = evaluate(dataset, test_weeks, model, catalogs)
    source_files = {week: hashes[week] for week in sorted(train_weeks)}
    provenance = {'source': 'five-minute filtered AP state runs', 'train_files': source_files,
                  'gap_policy': 'split_at_every_unknown_and_midnight', 'config': model['config'],
                  'selection': {'min_support': min_support, 'per_length': per_length, 'shape_quota': shape_quota},
                  'source_fingerprint': fingerprint(source_files)}
    assets = [make_asset(route, item, provenance) for route, item in chosen.items()]
    result['reuse_checks'] = verify_reuse(assets)
    output.mkdir(parents=True)
    for asset in assets:
        write_new(output / 'assets' / (asset['id'] + '.json'), asset)
    write_new(output / 'catalog.json', {'schema_version': 1, 'kind': 'movement_pattern_catalog',
        'assets': [{'id': a['id'], 'file': 'assets/' + a['id'] + '.json', 'shape': a['shape'],
                    'route': a['route'], 'support': a['support'], 'observed_stay_signature': a['observed_stay_signature']}
                   for a in assets]})
    write_new(output / 'source-index.local.json', {a['id']: list(route) for a, route in zip(assets, chosen)})
    gallery(output / 'catalog.html', assets)
    # Include each discovered shape as an executable example.
    examples = {}
    for asset in assets:
        if asset['shape'] not in examples:
            examples[asset['shape']] = asset
    for shape, asset in examples.items():
        for environment in ('campus', 'compact'):
            binding = demo_binding(asset, environment)
            run = instantiate(asset, binding, seed=seed)
            write_new(output / 'examples' / f'{shape}-{environment}-binding.json', binding)
            write_new(output / 'examples' / f'{shape}-{environment}-schedule.json', run)
            write_new(output / 'examples' / f'{shape}-{environment}-trajectory.json', trajectory(run))
    code_hashes = {p.name: file_hash(p) for p in sorted(Path(__file__).parent.glob('pattern*.py'))}
    try:
        revision = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        revision = None
    result.update({'experiment_id': 'reusable-movement-patterns', 'status': 'completed',
        'created_utc': datetime.now(timezone.utc).isoformat(), 'train_weeks': sorted(train_weeks),
        'train_stats': model['stats'], 'candidate_count': len(model['candidates']),
        'candidate_count_before_device_filter': model['candidate_count_before_device_filter'],
        'candidate_counts_by_threshold': {str(t): sum(v['support'] >= t for v in model['candidates'].values()) for t in (10, 20, 50)},
        'primary_threshold': min_support, 'per_length_cap': per_length, 'shape_quota': shape_quota, 'config': model['config'],
        'shape_counts': dict(Counter(a['shape'] for a in assets)), 'file_integrity': hashes,
        'environment': {'python': platform.python_version(), 'platform': platform.platform(),
                        'processor': platform.processor(), 'git_head': revision, 'code_sha256': code_hashes},
        'runtime_seconds': time.perf_counter() - start,
        'resource_notes': 'CPU only; no API/network calls; peak memory not instrumented'})
    write_new(output / 'results.json', result)
    print(json.dumps({'output': str(output), 'assets': len(assets), 'shapes': result['shape_counts'],
                      'next_ap': result['next_ap_prediction'], 'runtime_seconds': result['runtime_seconds']}, indent=2))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    mine = commands.add_parser('discover')
    mine.add_argument('--dataset', required=True)
    mine.add_argument('--output', required=True)
    mine.add_argument('--train-weeks', nargs='+', default=TRAIN)
    mine.add_argument('--test-weeks', nargs='+', default=TEST)
    mine.add_argument('--min-support', type=int, default=20)
    mine.add_argument('--per-length', type=int, default=30)
    mine.add_argument('--min-devices', type=int, default=5)
    mine.add_argument('--min-dates', type=int, default=3)
    mine.add_argument('--seed', type=int, default=7)
    mine.add_argument('--shape-quota', type=int, default=5)
    play = commands.add_parser('instantiate')
    play.add_argument('--asset', required=True)
    play.add_argument('--binding', required=True)
    play.add_argument('--output', required=True)
    play.add_argument('--trajectory-output')
    play.add_argument('--seed', type=int, default=7)
    play.add_argument('--time-scale', type=float, default=1)
    play.add_argument('--travel-minutes', type=float, default=1)
    play.add_argument('--start-minute', type=float, default=0)
    args = parser.parse_args(argv)
    try:
        if args.command == 'discover':
            discover(args.dataset, args.output, args.train_weeks, args.test_weeks,
                     min_support=args.min_support, per_length=args.per_length,
                     min_devices=args.min_devices, min_dates=args.min_dates, seed=args.seed, shape_quota=args.shape_quota)
        else:
            outputs = [Path(p).resolve() for p in (args.output, args.trajectory_output) if p]
            require(len(set(outputs)) == len(outputs) and not any(p.exists() for p in outputs),
                    'Choose distinct new output files')
            run = instantiate(read_json(args.asset), read_json(args.binding), seed=args.seed,
                              time_scale=args.time_scale, start_minute=args.start_minute,
                              travel_minutes=args.travel_minutes)
            points = trajectory(run) if args.trajectory_output else None
            write_new(args.output, run)
            if points is not None:
                write_new(args.trajectory_output, points)
            print(json.dumps({'asset': run['asset_id'], 'duration_minutes': run['duration_minutes'], 'output': args.output}))
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(2, f'error: {error}\n')


if __name__ == '__main__':
    main()
