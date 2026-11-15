"""Run observations -> features -> intent -> semantics -> assets -> simulation."""
import argparse
import html
import json
import math
import time
from pathlib import Path

from .demo import synthetic_cases
from .evidence import fingerprint, read_json, require, write_new
from .features import metric_record, wifi_records
from .llm import SemanticClient, SemanticAPIError, BudgetExceeded
from .motion import build_motion_asset, simulate, vary_asset
from .semantics import CATEGORIES, baseline


def classification_metrics(labels, predictions):
    matrix={a:{b:0 for b in CATEGORIES} for a in CATEGORIES}
    for a,b in zip(labels,predictions):
        matrix[a][b]+=1
    f1=[]
    for a in sorted(set(labels)):
        tp=matrix[a][a]; fp=sum(matrix[b][a] for b in CATEGORIES if b!=a); fn=sum(matrix[a][b] for b in CATEGORIES if b!=a)
        f1.append(2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0)
    return {'n':len(labels),'accuracy':sum(a==b for a,b in zip(labels,predictions))/len(labels),
            'macro_f1':sum(f1)/len(f1),'confusion_matrix':matrix,
            'protocol':'Authored synthetic cases; not independent real-world intent labels'}


def _trajectory_svg(data):
    points=[p for track in data['tracks'] for p in track['samples']]
    xs=[p[1] for p in points]; ys=[p[2] for p in points]
    xmin,xmax=min(xs),max(xs); ymin,ymax=min(ys),max(ys)
    scale=min(500/max(5,xmax-xmin),180/max(5,ymax-ymin))
    colors=['#2563eb','#d97706','#16a34a','#9333ea']
    paths=[]
    for i,track in enumerate(data['tracks']):
        coords=' '.join(f'{30+(p[1]-xmin)*scale:.2f},{30+(p[2]-ymin)*scale:.2f}' for p in track['samples'])
        paths.append(f'<polyline fill="none" stroke="{colors[i%len(colors)]}" stroke-width="3" points="{coords}"/>')
    return '<svg viewBox="0 0 560 240" role="img" aria-label="2D trajectories in meters">'+''.join(paths)+'</svg>'


def render_demo(bundle,path):
    esc=lambda v:html.escape(str(v))
    blocks=[]
    for case in bundle['cases']:
        raw=_trajectory_svg(case['raw']) if case.get('raw') else '<p>Existing Wi-Fi group snapshot → aggregate association evidence. Raw device IDs are kept out of this report and the API.</p>'
        if case['record'].get('local_observation_excerpt'):
            raw+='<pre>'+esc(json.dumps(case['record']['local_observation_excerpt'],indent=2))+'</pre>'
        features=''.join(f'<tr><td>{esc(k)}</td><td>{esc(v)}</td></tr>' for k,v in case['record']['features'].items())
        semantic=case['semantic']
        blocks.append(f'''<section><h2>{esc(case['name'])}</h2><div class="steps"><article><h3>1 · Observations</h3>{raw}<p>{esc(case['record']['modality'])}</p></article>
<article><h3>2 · Extracted features</h3><table>{features}</table></article>
<article><h3>3 · Intent hypothesis</h3><p>Movement only: <b>{esc(case['movement']['classification'])}</b></p><p>With context: <b>{esc(case['contextual']['classification'])}</b></p><pre>{esc(json.dumps(case['record']['context'],indent=2))}</pre></article>
<article><h3>4 · Semantic explanation</h3><p class="tag">{esc(case['engine'])} · {esc(semantic['classification'])} · {esc(semantic['uncertainty'])} uncertainty</p><p>{esc(semantic['explanation'])}</p><p>Alternatives: {esc('; '.join(semantic['alternatives']))}</p><p>Evidence: {esc(', '.join(semantic['evidence_ids']))}</p></article>
<article><h3>5 · Reusable asset</h3><pre>{esc(json.dumps(case['asset']['parameters'],indent=2))}</pre><p>Triggers and provenance are preserved in the JSON asset.</p></article>
<article><h3>6 · Executed movement</h3>{_trajectory_svg(case['rollout'])}<p>Authored target geometry; no obstacle or skeletal simulation.</p></article></div></section>''')
    text='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Movement → intent → behavior assets</title><style>
body{font:16px/1.5 system-ui;background:#f4f6fa;color:#182235;max-width:1500px;margin:auto;padding:32px}h1{font-size:36px}h2{margin-top:0}section{background:white;border-radius:16px;padding:24px;margin:24px 0}.steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px}article{border:1px solid #d9e0ec;border-radius:10px;padding:16px;overflow:auto}h3{font-size:17px;color:#1e40af}.tag{background:#e0e7ff;padding:8px}table{font-size:13px;width:100%;border-collapse:collapse}td{padding:4px;border-bottom:1px solid #eee}pre{white-space:pre-wrap;font-size:12px}svg{width:100%;background:#f8fafc}a{color:#1d4ed8}@media(max-width:900px){.steps{grid-template-columns:1fr}} </style>
<h1>Movement → intent → behavior assets</h1><p>Observed features, uncertain interpretations, controllable recipes and executable 2D movement. Synthetic examples demonstrate mechanics; Wi-Fi examples demonstrate proxy-based interpretation.</p>'''
    evaluation=bundle['evaluation']
    rows=[]
    for key,label in [('movement','Movement rules'),('contextual','Rules + context'),('llm_classification','GPT-6 Luna')]:
        if key in evaluation:
            metrics=evaluation[key]
            rows.append(f'<tr><td>{label}</td><td>{metrics["n"]}</td><td>{metrics["accuracy"]:.1%}</td><td>{metrics["macro_f1"]:.3f}</td></tr>')
    text+='<section><h2>Measured evaluation</h2><p>Eight authored synthetic scenarios. These results test mechanics and label agreement; they do not measure real-world intention accuracy.</p><table><tr><th>Method</th><th>Cases</th><th>Accuracy</th><th>Macro-F1</th></tr>'+''.join(rows)+'</table>'
    text+='<p>LLM status: '+esc(evaluation['llm']['status'])+' · Scope: '+esc(evaluation['llm'].get('scope','local only'))+'</p>'
    if 'usage' in evaluation['llm']:
        usage=evaluation['llm']['usage']
        text+=f'<p>Usage-derived API cost: ${usage["usage_estimated_usd"]:.6f}; accounted including uncertain reservations: ${usage["accounted_usd"]:.6f} / ${usage["budget_usd"]:.2f} ceiling.</p>'
    text+='<p><a href="evaluation.json">Full evaluation JSON</a> · <a href="workflow.json">All features, interpretations and recipes</a></p></section>'
    text+=''.join(blocks)+'</html>'
    Path(path).write_text(text,encoding='utf-8')


def run_workflow(output, *, graph=None, tracks=None, context=None, llm=False, state_dir=None, budget=2.0, demo=False, synthetic_only=False):
    output=Path(output)
    require(not output.exists(),'Output directory already exists; choose a new run directory (API cache is reusable)')
    require(demo or graph is not None or tracks is not None,'Choose --demo, --graph or --tracks')
    start=time.perf_counter(); cases=[]
    if demo:
        for item in synthetic_cases():
            cases.append({'name':item['name'],'label':item['label'],'truth_pairs':item['group_pairs'],
                          'raw':item['data'],'record':metric_record(item['data'],context=item['context'])})
    if tracks is not None:
        data=read_json(tracks)
        cases.append({'name':'metric-input','raw':data,'record':metric_record(data,context=context)})
    model=None
    if graph is not None:
        records,model=wifi_records(read_json(graph),limit=6,context=context)
        cases.extend({'name':f'wifi-example-{i}','record':record} for i,record in enumerate(records))
    for i,case in enumerate(cases):
        case['movement']=baseline(case['record'],f'r{i}',use_context=False)
        case['contextual']=baseline(case['record'],f'r{i}',use_context=True)
        case['semantic']=case['contextual']; case['engine']='template'
    llm_status={'requested':llm,'status':'not_requested','calls':[]}
    if llm:
        require(state_dir is not None,'LLM requires a persistent --state-dir shared across runs')
        client=SemanticClient(state_dir,max_budget_usd=budget)
        try:
            selected=[c for c in cases if 'label' in c] if synthetic_only else cases
            require(bool(selected),'No synthetic cases selected; include --demo')
            llm_status['scope']='synthetic_only' if synthetic_only else 'all_aggregate_records'
            for offset in range(0,len(selected),4):
                batch=selected[offset:offset+4]
                answer=client.interpret([c['record'] for c in batch])
                by_id={i['record_id']:i for i in answer['result']['interpretations']}
                for j,case in enumerate(batch):
                    case['semantic']=by_id[f'r{j}']; case['engine']='gpt-6-luna'
                llm_status['calls'].append({'cache_hit':answer['cache_hit'],'records':len(batch)})
            llm_status['status']='completed'
        except (SemanticAPIError,BudgetExceeded,ValueError) as error:
            llm_status.update(status='blocked_or_failed',error=str(error))
            # Remaining template cases are explicitly labeled; never count them as LLM results.
        llm_status['usage']=client.usage()
    for case in cases:
        case['asset']=build_motion_asset(case['record'],case['semantic'],engine=case['engine'])
        case['rollout']=simulate(case['asset'],seed=7)
    evaluation={'llm':llm_status,'seed':7,'api_budget_usd':budget,
                'limits':['No human explanation quality study.','Evidence references do not establish prose groundedness.',
                'No real-world intent labels or metric Wi-Fi fidelity.','Synthetic retargeting is not real cross-environment generalization.']}
    labeled=[c for c in cases if 'label' in c]
    if labeled:
        for variant in ('movement','contextual'):
            evaluation[variant]=classification_metrics([c['label'] for c in labeled],[c[variant]['classification'] for c in labeled])
        actual=[c for c in labeled if c['engine']=='gpt-6-luna']
        if actual:
            evaluation['llm_classification']=classification_metrics([c['label'] for c in actual],[c['semantic']['classification'] for c in actual])
        tp=fp=fn=0
        for c in labeled:
            truth={tuple(p) for p in c['truth_pairs']}; predicted={tuple(p) for p in c['record']['group_analysis']['pairs']}
            tp+=len(truth&predicted); fp+=len(predicted-truth); fn+=len(truth-predicted)
        evaluation['group_pairs']={'tp':tp,'fp':fp,'fn':fn,'precision':tp/(tp+fp) if tp+fp else 0,'recall':tp/(tp+fn) if tp+fn else 0,'dataset':'8 synthetic scenes, authored pair labels'}
        fidelity=[]
        for c in labeled:
            if c['label'] in ('walking','walking_together','dwelling','waiting'):
                generated=metric_record(c['rollout'])['features']; original=c['record']['features']
                fidelity.append({'case':c['name'],'speed_absolute_error_mps':abs(generated['mean_speed_mps']-original['mean_speed_mps']),
                                 'dwell_absolute_error_s':abs(generated['dwell_s']-original['dwell_s']),
                                 'spacing_absolute_error_m':abs(generated['mean_spacing_m']-original['mean_spacing_m']) if original['mean_spacing_m'] is not None else None})
        evaluation['fidelity']=fidelity
        control_case=next(c for c in labeled if c['label']=='walking_together')
        moving=build_motion_asset(control_case['record'],control_case['contextual'],engine='template')
        controls=[]
        for name,changes in [('base',{}),('double_speed',{'speed_mps':2}),('more_cohesion',{'cohesion':1}),('retarget',{'origin':[50,20],'destination':[50,120]})]:
            rollout=simulate(vary_asset(moving,**changes),seed=7)
            features=metric_record(rollout)['features']
            controls.append({'variant':name,'changes':changes,'mean_speed_mps':features['mean_speed_mps'],'mean_spacing_m':features['mean_spacing_m']})
        evaluation['controls']=controls
        waiting=next(c for c in labeled if c['label']=='waiting')
        waiting_asset=build_motion_asset(waiting['record'],waiting['contextual'])
        evaluation['dwell_controls']=[{'requested_dwell_s':duration,
            'measured_dwell_s':metric_record(simulate(vary_asset(waiting_asset,speed_mps=1,dwell_s=duration),seed=7))['features']['dwell_s']}
            for duration in (5,10)]
    evaluation['runtime_seconds']=time.perf_counter()-start
    bundle={'schema_version':1,'workflow':'movement-intent-behavior','cases':cases,'evaluation':evaluation}
    output.mkdir(parents=True)
    write_new(output/'workflow.json',bundle)
    write_new(output/'evaluation.json',evaluation)
    if model is not None:
        write_new(output/'proxy-model.json',model)
    for i,c in enumerate(cases):
        write_new(output/'assets'/f'{i:02d}-{c["name"]}.json',c['asset'])
        write_new(output/'rollouts'/f'{i:02d}-{c["name"]}.json',c['rollout'])
    render_demo(bundle,output/'demo.html')
    return bundle


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--graph',type=Path)
    parser.add_argument('--tracks',type=Path)
    parser.add_argument('--context',type=Path)
    parser.add_argument('--demo',action='store_true')
    parser.add_argument('--llm',action='store_true')
    parser.add_argument('--llm-synthetic-only',action='store_true',help='Keep real inputs on the local template path')
    parser.add_argument('--state-dir',type=Path)
    parser.add_argument('--env-file',type=Path)
    parser.add_argument('--budget',type=float,default=2.0)
    args=parser.parse_args(argv)
    if args.env_file:
        from dotenv import dotenv_values
        import os
        # Only load the requested credential; never evaluate/interpolate other settings.
        key=dotenv_values(args.env_file,interpolate=False).get('OPENAI_API_KEY')
        if key:
            os.environ.setdefault('OPENAI_API_KEY',key)
    try:
        bundle=run_workflow(args.output,graph=args.graph,tracks=args.tracks,
                            context=read_json(args.context) if args.context else None,llm=args.llm,
                            state_dir=args.state_dir,budget=args.budget,demo=args.demo,synthetic_only=args.llm_synthetic_only)
    except (ValueError,OSError,KeyError,TypeError) as error:
        parser.error(str(error))
    print(json.dumps({'output':str(args.output),'cases':len(bundle['cases']),
                      'llm':bundle['evaluation']['llm']},indent=2))
    return 2 if args.llm and bundle['evaluation']['llm']['status']!='completed' else 0


if __name__=='__main__':
    raise SystemExit(main())
