"""Capability-aware local feature extraction. Raw identifiers never enter prompts."""
import math
from collections import Counter
from itertools import combinations
from statistics import mean

from .evidence import fingerprint, fit_graph, number, require, timestamp

CONTEXT_VALUES = {
    'zone_function': ('unknown', 'classroom', 'shuttle_stop', 'lounge', 'corridor', 'airport_gate'),
    'schedule_event': ('none', 'class_end', 'shuttle_departure', 'boarding'),
}


def safe_context(context=None):
    context = context or {}
    require(set(context) <= {*CONTEXT_VALUES, 'minutes_to_event'}, 'Unknown context field')
    result = {k: context.get(k, values[0]) for k, values in CONTEXT_VALUES.items()}
    for key, values in CONTEXT_VALUES.items():
        require(result[key] in values, 'Invalid semantic context: ' + key)
    result['minutes_to_event'] = context.get('minutes_to_event')
    if result['minutes_to_event'] is not None:
        number(result['minutes_to_event'], 'minutes_to_event', -1440, 1440)
    return result


def make_record(modality, values, *, context=None, provenance=None):
    """One aggregate record; evidence IDs refer to observable numeric fields."""
    evidence = [{'id': 'e' + str(i), 'feature': key, 'value': value}
                for i, (key, value) in enumerate(values.items()) if value is not None]
    return {'schema_version': 1, 'modality': modality, 'features': values,
            'evidence': evidence, 'context': safe_context(context),
            'provenance': provenance or {}}


def wifi_records(graph, *, limit=6, context=None):
    """Stratified representative snapshots with adjacent membership changes.

    Windows are device association observations. Their duration is NOT measured
    social dwell time. No inferred metric velocity/spacing is supplied.
    """
    number(limit, 'limit', 1, 100, integer=True)
    model = fit_graph(graph)  # existing graph integrity checks, same detector only
    outgoing = {}
    for edge in graph['edges']:
        outgoing.setdefault(edge['source'], []).append(edge)
    strata = {}
    for node in graph['nodes']:
        edges = outgoing.get(node['id'], [])
        delta = sum(len(e['added_members']) - len(e['removed_members']) for e in edges) if len(edges) == 1 else 0
        key = (node['category'], 1 if delta > 0 else -1 if delta < 0 else 0)
        strata.setdefault(key, []).append((node, delta))
    selected = []
    while len(selected) < limit and any(strata.values()):
        for key in sorted(strata):
            if strata[key] and len(selected) < limit:
                selected.append(strata[key].pop(0))
    records = []
    for node, delta in selected:
        values = {'duration_s': (timestamp(node['end']) - timestamp(node['start'])).total_seconds(),
                  'observed_entities': node['size'], 'group_size': node['size'], 'mean_speed_mps': None, 'dwell_s': None,
                  'displacement_m': None, 'mean_spacing_m': None, 'spacing_change_m': None,
                  'co_motion_fraction': None, 'roster_delta': delta,
                  'standing_fraction': float(node['category'] == 'standing_gathering'),
                  'walking_fraction': float(node['category'] == 'walking_gathering')}
        record=make_record('wifi_proxy', values, context=context,
                       provenance={'graph_sha256': model['provenance']['graph_sha256_canonical'],
                                   'snapshot_sha256': fingerprint(node), 'method': graph['method'],
                                   'resolution_s': 1800, 'claim': 'device association proxy, not social ground truth'})
        diagnostics=node.get('diagnostics',{})
        record['local_observation_excerpt']={
            'kind':'Saved extractor diagnostics, not raw coordinate measurements',
            'detector_category':node['category'],
            'shared_ap_minutes':diagnostics.get('all_member_shared_minutes'),
            'unknown_member_time_percent':diagnostics.get('unknown_member_time_percent'),
            'phases':[{'status':p.get('status'),'duration_minutes':5*(p['end_bin']-p['start_bin'])}
                      for p in diagnostics.get('phases',[])]}
        records.append(record)
    return records, model


def metric_record(data, *, context=None):
    """Input: schema_version=1, units=m, tracks=[{id,samples:[[t_s,x_m,y_m],...]}].

    Tracks must share a strictly increasing time grid. Group detection uses the
    fraction of frames with distance <=2 m AND velocity difference <=0.35 m/s.
    Connected components with pair fraction >=0.8 define candidate groups.
    """
    require(data.get('schema_version') == 1 and data.get('units') == 'm', 'Expected metric trajectory schema 1, units m')
    tracks = data.get('tracks')
    require(isinstance(tracks, list) and 1 <= len(tracks) <= 100, 'Expected 1..100 tracks')
    require(all(isinstance(t.get('id'), str) for t in tracks), 'Track IDs must be strings')
    require(len({t['id'] for t in tracks}) == len(tracks), 'Duplicate track ID')
    grid = None
    velocities, distances, dwells = [], [], []
    for track in tracks:
        samples = track['samples']
        require(isinstance(samples, list) and 2 <= len(samples) <= 10000, 'Need 2..10000 samples')
        for sample in samples:
            require(isinstance(sample, list) and len(sample) == 3, 'Expected [t,x,y]')
            for value in sample:
                number(value, 'trajectory coordinate/time', -1e9, 1e9)
        times = [p[0] for p in samples]
        require(all(b > a for a,b in zip(times,times[1:])), 'Time must strictly increase')
        require(grid is None or times == grid, 'Tracks must share a time grid; resample explicitly')
        grid = times
        velocity, dwell, distance = [], 0.0, 0.0
        for a,b in zip(samples,samples[1:]):
            dt=b[0]-a[0]
            v=((b[1]-a[1])/dt,(b[2]-a[2])/dt)
            speed=math.hypot(*v)
            velocity.append(v)
            distance += speed*dt
            if speed < 0.1:
                dwell += dt
        velocities.append(velocity)
        distances.append(distance)
        dwells.append(dwell)
    duration=grid[-1]-grid[0]
    pairs, fractions, spacings, changes = [], [], [], []
    parent=list(range(len(tracks)))
    def find(i):
        while parent[i]!=i:
            i=parent[i]
        return i
    for i,j in combinations(range(len(tracks)),2):
        ds=[math.dist(a[1:],b[1:]) for a,b in zip(tracks[i]['samples'],tracks[j]['samples'])]
        aligned=[d<=2 and math.dist(va,vb)<=0.35 for d,va,vb in zip(ds[1:],velocities[i],velocities[j])]
        fraction=mean(aligned)
        fractions.append(fraction)
        spacings.extend(ds)
        changes.append(ds[-1]-ds[0])
        if fraction>=0.8:
            parent[find(i)]=find(j)
            pairs.append([i,j])
    components={}
    for i in range(len(tracks)):
        components.setdefault(find(i),[]).append(i)
    groups=list(components.values())
    values={'duration_s':duration,'observed_entities':len(tracks),'group_size':max(map(len,groups)),
            'mean_speed_mps':mean(distances)/duration,'dwell_s':mean(dwells),
            'displacement_m':mean(math.dist(t['samples'][0][1:],t['samples'][-1][1:]) for t in tracks),
            'mean_spacing_m':mean(spacings) if spacings else None,
            'spacing_change_m':mean(changes) if changes else None,
            'co_motion_fraction':mean(fractions) if fractions else None,'roster_delta':0,
            'standing_fraction':mean(dwells)/duration,'walking_fraction':1-mean(dwells)/duration}
    record=make_record('metric_trajectory',values,context=context,
                       provenance={'source_sha256':fingerprint(data),'units':'m','resolution_s':max(b-a for a,b in zip(grid,grid[1:]))})
    record['group_analysis']={'groups':groups,'pairs':pairs,'thresholds':{'distance_m':2,'velocity_difference_mps':0.35,'fraction':0.8}}
    return record
