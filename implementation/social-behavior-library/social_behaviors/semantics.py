"""Deterministic semantic baseline and explicit structured-output schema."""
from .evidence import require
from .features import safe_context

CATEGORIES = ['dwelling','waiting','walking','walking_together','gathering','dispersing','transitioning','unknown']
FEATURES = ['duration_s','observed_entities','group_size','mean_speed_mps','dwell_s','displacement_m','mean_spacing_m','spacing_change_m',
            'co_motion_fraction','roster_delta','standing_fraction','walking_fraction']


def object_schema(properties):
    return {'type':'object','properties':properties,'required':list(properties),'additionalProperties':False}


ITEM_SCHEMA=object_schema({
    'record_id':{'type':'string'},
    'classification':{'type':'string','enum':CATEGORIES},
    'explanation':{'type':'string'},
    'evidence_ids':{'type':'array','items':{'type':'string'},'minItems':1},
    'alternatives':{'type':'array','items':{'type':'string'},'minItems':1},
    'uncertainty':{'type':'string','enum':['low','medium','high']},
    'parameters':object_schema({
        'speed_mps':{'type':'number','minimum':0,'maximum':3},
        'dwell_s':{'type':'number','minimum':0,'maximum':3600},
        'spacing_m':{'type':'number','minimum':0.2,'maximum':5},
        'cohesion':{'type':'number','minimum':0,'maximum':1}})})
BATCH_SCHEMA=object_schema({'interpretations':{'type':'array','items':ITEM_SCHEMA}})


def public_record(record, record_id):
    """Reconstruct the outbound payload, never forward arbitrary source/context keys."""
    require(record['modality'] in ('wifi_proxy','metric_trajectory'), 'Unknown modality')
    from .evidence import number
    features={k:record['features'][k] for k in FEATURES}
    for value in features.values():
        if value is not None:
            number(value,'feature',-1e9,1e9)
    return {'record_id':record_id,'modality':record['modality'],'features':features,
            'evidence':[{'id':'e'+str(i),'feature':key,'value':value} for i,(key,value) in enumerate(features.items()) if value is not None],
            'context':safe_context(record.get('context'))}


def baseline(record, record_id='r0', *, use_context=True):
    record=public_record(record,record_id)
    f,c=record['features'],record['context']
    delta=f['spacing_change_m'] or 0
    if f['roster_delta']>0 or delta < -1:
        category='gathering'
    elif f['roster_delta']<0 or delta > 1:
        category='dispersing'
    elif f['standing_fraction']>=0.8:
        category='dwelling'
    elif f['walking_fraction']>=0.8:
        category='walking_together' if f['group_size']>=2 else 'walking'
    else:
        category='unknown'
    if use_context:
        if category=='dwelling' and c['zone_function'] in ('shuttle_stop','airport_gate') and c['schedule_event'] in ('shuttle_departure','boarding') and c['minutes_to_event'] is not None and 0<=c['minutes_to_event']<=30:
            category='waiting'
        elif category in ('walking','walking_together') and c['zone_function']=='corridor' and c['schedule_event']=='class_end':
            category='transitioning'
    uncertainty='high' if record['modality']=='wifi_proxy' or category in ('waiting','transitioning','unknown') else 'medium'
    explanation=f"Possible {category.replace('_',' ')}: standing fraction {f['standing_fraction']:.2f}, moving fraction {f['walking_fraction']:.2f}, candidate group size {f['group_size']}."
    if use_context and category in ('waiting','transitioning'):
        explanation+=' Authored zone/schedule context supports this hypothesis; purpose is not directly observed.'
    if record['modality']=='wifi_proxy':
        explanation+=' AP association cannot establish physical motion, conversation, or intent.'
    return {'record_id':record_id,'classification':category,'explanation':explanation,
            'evidence_ids':[e['id'] for e in record['evidence']],
            'alternatives':['Coincidental co-location or a different destination/purpose.'],
            'uncertainty':uncertainty,'parameters':{'speed_mps':min(3,f['mean_speed_mps'] if f['mean_speed_mps'] is not None else 1.2),
            'dwell_s':min(3600,f['dwell_s'] if f['dwell_s'] is not None else 30),
            'spacing_m':min(5,max(0.2,f['mean_spacing_m'] or 1.2)),'cohesion':0.7}}


def validate_interpretations(result, records):
    from jsonschema import Draft202012Validator
    Draft202012Validator(BATCH_SCHEMA).validate(result)
    expected={r['record_id']:r for r in records}
    items=result['interpretations']
    require(len(items)==len(expected) and {i['record_id'] for i in items}==set(expected),'Output record IDs mismatch')
    for item in items:
        record=expected[item['record_id']]
        require(set(item['evidence_ids']) <= {e['id'] for e in record['evidence']},'Unknown evidence reference')
        require(record['modality']!='wifi_proxy' or item['uncertainty']=='high','Wi-Fi intention requires high uncertainty')
    return result
