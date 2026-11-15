"""Portable motion recipes and deterministic 2D execution for downstream animation."""
import math
import random
from copy import deepcopy

from .evidence import fingerprint, number, require
from .semantics import ITEM_SCHEMA, object_schema

PARAM_SCHEMA=object_schema({
    'population':{'type':'integer','minimum':1,'maximum':100},
    'speed_mps':{'type':'number','minimum':0,'maximum':3},
    'dwell_s':{'type':'number','minimum':0,'maximum':3600},
    'spacing_m':{'type':'number','minimum':0.2,'maximum':5},
    'cohesion':{'type':'number','minimum':0,'maximum':1},
    'duration_s':{'type':'number','minimum':1,'maximum':3600},
    'dt_s':{'type':'number','minimum':0.1,'maximum':10},
    'destination':{'type':'array','items':{'type':'number'},'minItems':2,'maxItems':2},
    'origin':{'type':'array','items':{'type':'number'},'minItems':2,'maxItems':2}})


def build_motion_asset(record, interpretation, *, engine='template'):
    from jsonschema import Draft202012Validator
    Draft202012Validator(ITEM_SCHEMA).validate(interpretation)
    f=record['features']
    metric=record['modality']=='metric_trajectory'
    values=deepcopy(interpretation['parameters'])
    sources={k:'semantic_authoring_suggestion' for k in values}
    for parameter,feature in [('speed_mps','mean_speed_mps'),('dwell_s','dwell_s'),('spacing_m','mean_spacing_m')]:
        if metric and f[feature] is not None:
            values[parameter]=min({'speed_mps':3,'dwell_s':3600,'spacing_m':5}[parameter],max(0.2 if parameter=='spacing_m' else 0,f[feature]))
            sources[parameter]='observed_metric_summary_clamped_to_authoring_range'
    population=sum(len(g) for g in record.get('group_analysis',{}).get('groups',[])) or int(f['group_size'])
    # Match observed mean spacing before applying later designer overrides.
    if metric and f['mean_spacing_m'] is not None and population>1:
        chords=[math.sin(math.pi*(j-i)/population)/math.sin(math.pi/population)
                for i in range(population) for j in range(i+1,population)]
        factor=sum(chords)/len(chords)
        values['spacing_m']=min(5,max(0.2,f['mean_spacing_m']/factor/(1.5-values['cohesion'])))
        sources['spacing_m']='observed_mean_spacing_calibrated_to_formation_and_cohesion_clamped'
    values.update(population=population,duration_s=min(3600,max(1,f['duration_s'])) if metric else 60,
                  dt_s=1,origin=[0,0],destination=[100,0])
    sources.update(population='observed_tracks' if metric else 'device_roster_used_as_authored_population',
                   duration_s='observed_window' if metric else 'authored_not_wifi_dwell',
                   dt_s='authored',origin='authored',destination='authored')
    body={'schema_version':1,'asset_type':'parametric_motion_recipe','behavior':interpretation['classification'],
          'semantic':deepcopy(interpretation),'semantic_engine':engine,'parameters':values,
          'parameter_sources':sources,'preconditions':['Destination and origin supplied in target environment meters.',
          'Collision-free execution is not guaranteed; connect a navigation controller for production.'],
          'trigger':deepcopy(record['context']),'evidence':deepcopy(record['evidence']),
          'provenance':deepcopy(record['provenance']),
          'limitations':['Intent is a hypothesis.','No skeletal animation, obstacle avoidance or learned dynamics.',
          'Wi-Fi observations never establish metric movement fidelity.']}
    return seal_asset(body)


def seal_asset(body):
    body=deepcopy(body)
    body.pop('sha256',None)
    body['sha256']=fingerprint(body)
    validate_motion_asset(body)
    return body


def validate_motion_asset(asset):
    from jsonschema import Draft202012Validator
    require(type(asset.get('schema_version')) is int and asset['schema_version']==1 and asset.get('asset_type')=='parametric_motion_recipe','Unsupported motion asset')
    require(set(asset)=={'schema_version','asset_type','behavior','semantic','semantic_engine','parameters','parameter_sources','preconditions','trigger','evidence','provenance','limitations','sha256'},'Unexpected asset fields')
    Draft202012Validator(PARAM_SCHEMA).validate(asset['parameters'])
    Draft202012Validator(ITEM_SCHEMA).validate(asset['semantic'])
    require(asset['behavior']==asset['semantic']['classification'],'Asset semantic mismatch')
    require(asset['sha256']==fingerprint({k:v for k,v in asset.items() if k!='sha256'}),'Motion asset checksum mismatch')
    for key in ('origin','destination'):
        for value in asset['parameters'][key]:
            number(value,key,-1e6,1e6)
    require(asset['parameters']['duration_s']/asset['parameters']['dt_s']<=10000,'Too many simulation frames')
    return asset


def vary_asset(asset, **parameters):
    validate_motion_asset(asset)
    require(set(parameters)<=set(PARAM_SCHEMA['properties']),'Unknown asset parameter')
    result=deepcopy(asset)
    result['parameters'].update(parameters)
    result['parameter_sources'].update({k:'designer_override' for k in parameters})
    return seal_asset(result)


def simulate(asset, *, seed=0):
    """Analytic move/wait/formation state machine. Position output in meters.

    Cohesion scales target spacing as spacing*(1.5-cohesion). No obstacles are
    modeled. Destination controls the center path, not each formation member.
    """
    validate_motion_asset(asset)
    number(seed,'seed',0,integer=True)
    rng=random.Random(seed)
    p=asset['parameters']; category=asset['behavior']
    n=p['population']; duration=p['duration_s']; dt=p['dt_s']
    times=[i*dt for i in range(int(duration/dt)+1)]
    if times[-1]<duration:
        times.append(duration)
    phase=rng.uniform(0,2*math.pi)
    origin,destination=p['origin'],p['destination']
    distance=math.dist(origin,destination)
    direction=[(destination[i]-origin[i])/distance if distance else 0 for i in range(2)]
    spacing=p['spacing_m']*(1.5-p['cohesion'])
    radius=spacing/(2*math.sin(math.pi/n)) if n>1 else 0
    tracks=[]
    for index in range(n):
        angle=phase+2*math.pi*index/n
        samples=[]
        for t in times:
            if category in ('dwelling','unknown'):
                travel=0; state='dwell' if category=='dwelling' else 'unresolved'
            else:
                elapsed=max(0,t-p['dwell_s'])
                travel=min(distance,p['speed_mps']*elapsed)
                state='dwell' if t<p['dwell_s'] else 'arrived' if travel>=distance else 'move'
            factor=1
            if category=='gathering':
                factor=2-min(1,t/max(1,duration))
                travel=0; state='gather'
            elif category=='dispersing':
                factor=1+min(1,t/max(1,duration))
                travel=0; state='disperse'
            x=origin[0]+direction[0]*travel+radius*factor*math.cos(angle)
            y=origin[1]+direction[1]*travel+radius*factor*math.sin(angle)
            samples.append([round(t,6),round(x,6),round(y,6)])
        tracks.append({'id':f'agent{index:03d}','samples':samples})
    return {'schema_version':1,'units':'m','tracks':tracks,'seed':seed,'asset_sha256':asset['sha256'],
            'execution':'move/wait/formation states; no collision avoidance',
            'state_contract':{'initial_dwell_s':p['dwell_s'],'after_dwell':category}}


def main(argv=None):
    """Execute a saved motion asset with optional designer controls."""
    import argparse
    import json
    from pathlib import Path
    from .evidence import read_json, write_new
    parser=argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--asset',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--seed',type=int,default=7)
    for name in ('speed_mps','dwell_s','spacing_m','cohesion','duration_s'):
        parser.add_argument('--'+name.replace('_','-'),type=float)
    parser.add_argument('--destination',type=float,nargs=2)
    parser.add_argument('--origin',type=float,nargs=2)
    args=parser.parse_args(argv)
    try:
        require(not args.output.exists(),'Output directory already exists')
        controls={k:v for k,v in vars(args).items() if k not in ('asset','output','seed') and v is not None}
        asset=vary_asset(read_json(args.asset),**controls)
        rollout=simulate(asset,seed=args.seed)
        args.output.mkdir(parents=True)
        write_new(args.output/'asset.json',asset)
        write_new(args.output/'rollout.json',rollout)
    except (ValueError,OSError,KeyError,TypeError) as error:
        parser.error(str(error))
    print(json.dumps({'output':str(args.output),'population':asset['parameters']['population'],'frames':len(rollout['tracks'][0]['samples'])}))


if __name__=='__main__': main()
