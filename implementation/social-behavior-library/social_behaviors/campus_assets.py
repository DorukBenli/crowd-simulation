"""Semantic overlays and explicitly assigned roles on unchanged empirical evidence."""
from copy import deepcopy
import math
import random

from .evidence import fingerprint, number, require
from .pattern_assets import route_slots, validate_asset

ROLES = {'student': {'label': 'Student', 'color': '#2563eb'},
         'professor': {'label': 'Professor', 'color': '#d97706'},
         'staff': {'label': 'Staff', 'color': '#0d9488'},
         'visitor': {'label': 'Visitor', 'color': '#a855f7'}}
ACADEMIC_TYPES = {'classroom', 'lecture_theatre'}


def collapse_route(route):
    result = []
    for key in route:
        if not result or result[-1] != key:
            result.append(key)
    return result


def describe_route(route, places):
    path = collapse_route(route)
    visited = [places[key] for key in path]
    classrooms = [p for p in visited if p['place_type'] in ACADEMIC_TYPES]
    if len(path) == 1:
        code, label = 'same_place', 'Stay within ' + visited[0]['label']
    elif len({p['id'] for p in classrooms}) >= 2:
        code, label = 'classroom_transfer', 'Between classrooms'
    elif classrooms:
        code = 'classroom_return' if path[0] == path[-1] else 'classroom_visit'
        label = ('Classroom visit and return' if code == 'classroom_return' else 'Classroom visit') + ' — ' + classrooms[0]['label']
    elif any(p['place_type'] == 'cafe' for p in visited):
        code, label = 'cafe_visit', 'Cafe visit' + (' and return' if path[0] == path[-1] else '')
    elif any(p['place_type'] == 'library' for p in visited):
        code, label = 'library_visit', 'Library visit'
    elif visited[0]['place_type'] == 'gate':
        code, label = 'arrival', 'Arrival from ' + visited[0]['label']
    elif visited[-1]['place_type'] == 'gate':
        code, label = 'departure', 'Departure through ' + visited[-1]['label']
    elif len({p['building'] for p in visited}) > 1:
        code, label = 'building_transfer', 'Between buildings'
    elif path[0] == path[-1]:
        code, label = 'local_return', 'Local visit and return'
    else:
        code, label = 'local_transfer', 'Within-building movement'
    return {'code': code, 'label': label, 'route_label': ' → '.join(p['label'] for p in visited),
            'status': 'place_context_hypothesis' if code.startswith(('classroom', 'cafe', 'library')) else 'route_description',
            'method': 'local_explicit_rules_v1',
            'evidence': [{'place_id': p['id'], 'place_type': p['place_type'], 'source': p['type_source']} for p in visited],
            'alternatives': ['passing through', 'radio association without physical movement'],
            'roles': list(ROLES), 'role_status': 'available_scenario_assignments_not_inferred'}


def semantic_asset(movement, source_route, resolved):
    validate_asset(movement)
    require(movement['id'] == 'pattern-' + fingerprint(source_route)[:16], 'Source index does not match asset ID')
    require(route_slots(source_route) == movement['route'], 'Source route does not match movement slots')
    route = [resolved['ap_map'][ap] for ap in source_route]
    places = {key: deepcopy(resolved['places'][key]) for key in set(route)}
    asset = {'schema_version': 1, 'kind': 'semantic_movement_asset', 'id': movement['id'],
             'movement': deepcopy(movement), 'places': places, 'place_route': route,
             'display_route': collapse_route(route), 'semantics': describe_route(route, places),
             'provenance': {**deepcopy(resolved['provenance']), 'source_route_sha256': fingerprint(source_route)},
             'role_policy': 'Roles are assigned to synthetic agents, never inferred for source devices.'}
    asset['sha256'] = fingerprint(asset)
    validate_semantic_asset(asset)
    return asset


def validate_semantic_asset(asset):
    require(isinstance(asset, dict) and asset.get('schema_version') == 1 and
            asset.get('kind') == 'semantic_movement_asset', 'Unsupported semantic asset')
    require(asset.get('sha256') == fingerprint({k: v for k, v in asset.items() if k != 'sha256'}), 'Semantic asset hash mismatch')
    validate_asset(asset['movement'])
    route, places = asset['place_route'], asset['places']
    require(asset['id'] == asset['movement']['id'] and len(route) == len(asset['movement']['route']), 'Semantic route mismatch')
    require(set(route) == set(places), 'Place definitions differ from route')
    slot_map = {}
    for slot, key in zip(asset['movement']['route'], route):
        require(slot_map.setdefault(slot, key) == key, 'Repeated movement slot bound to different places')
        require(places[key]['id'] == key and isinstance(places[key]['label'], str) and places[key]['label'], 'Invalid place')
    require(asset['display_route'] == collapse_route(route), 'Display route mismatch')
    require(asset['semantics'] == describe_route(route, places), 'Semantics do not match declared rules/evidence')
    return asset


def activity_for(place, role):
    require(role in ROLES, 'Unknown simulation role')
    kind = place['place_type']
    if kind in ACADEMIC_TYPES:
        verb = {'student': 'Attend class', 'professor': 'Teach class', 'staff': 'Visit classroom', 'visitor': 'Visit classroom'}[role]
    elif kind == 'cafe':
        verb = 'Take a cafe break'
    elif kind == 'library':
        verb = 'Study in library' if role == 'student' else 'Work in library'
    elif kind in {'corridor', 'stairs', 'gate', 'outdoor', 'courtyard', 'parking'}:
        verb = 'Pause'
    elif kind == 'residence':
        verb = 'Visit residence'
    else:
        verb = 'Stay'
    return verb + ' at ' + place['label']


def compile_agent(asset, layout_places, *, role='student', seed=7, time_scale=1, start_minute=0,
                  travel_minutes=2, agent_id='agent-1', sample_index=None):
    validate_semantic_asset(asset)
    require(role in ROLES, 'Unknown role')
    number(seed, 'seed', 0, integer=True)
    number(time_scale, 'time_scale', 0)
    require(time_scale > 0, 'time_scale must be positive')
    number(start_minute, 'start_minute', 0)
    number(travel_minutes, 'travel_minutes', 0)
    if sample_index is None:
        sample_index = random.Random(seed).randrange(len(asset['movement']['timing']['samples']))
    number(sample_index, 'sample_index', 0, len(asset['movement']['timing']['samples']) - 1, integer=True)
    sample = asset['movement']['timing']['samples'][sample_index]
    merged = []
    for i, (key, duration, censored) in enumerate(zip(asset['place_route'], sample['durations_minutes'], sample['censored'])):
        if merged and merged[-1]['place_id'] == key:
            merged[-1]['observed_minutes'] += duration
            merged[-1]['source_steps'].append(i)
            merged[-1]['censored'] |= censored
        else:
            merged.append({'place_id': key, 'observed_minutes': duration, 'source_steps': [i], 'censored': censored})
    events, cursor = [], float(start_minute)
    for i, stay in enumerate(merged):
        key = stay['place_id']
        place, point = asset['places'][key], layout_places[key]['position']
        require(len(point) == 2 and all(type(v) in (int, float) and math.isfinite(v) for v in point), 'Invalid layout point')
        duration = stay['observed_minutes'] * time_scale
        events.append({**stay, 'type': 'stay', 'start': cursor, 'end': cursor + duration,
                       'from': point[:], 'to': point[:], 'activity': activity_for(place, role),
                       'activity_status': 'assigned_scenario_activity', 'place_label': place['label']})
        cursor += duration
        if i + 1 < len(merged):
            target = merged[i + 1]['place_id']
            duration = travel_minutes * time_scale
            events.append({'type': 'move', 'start': cursor, 'end': cursor + duration,
                           'from': point[:], 'to': layout_places[target]['position'][:],
                           'from_place': key, 'to_place': target,
                           'activity': 'Go to ' + asset['places'][target]['label'], 'timing_source': 'authored'})
            cursor += duration
    require(math.isfinite(cursor), 'Schedule overflow')
    return {'id': agent_id, 'role': role, 'role_status': 'assigned_scenario_role',
            'asset_id': asset['id'], 'asset_sha256': asset['sha256'], 'seed': seed,
            'sample_index': sample_index, 'time_scale': time_scale, 'start': start_minute, 'end': cursor,
            'events': events, 'observed_minutes_before_scale': sum(sample['durations_minutes']),
            'suppressed_same_place_changes': len(asset['place_route']) - len(merged),
            'geometry_source': 'schematic_or_user_supplied', 'travel_minutes': travel_minutes}


def make_scenario(assets, layout_places, *, seed=7, per_role=8, time_scale=1):
    number(per_role, 'agents per role', 1, 50, integer=True)
    rng, agents = random.Random(seed), []
    academic = [a for a in assets if a['semantics']['code'].startswith('classroom')]
    for role in ROLES:
        choices = academic if role in {'student', 'professor'} and academic else assets
        for i in range(per_role):
            asset = choices[rng.randrange(len(choices))]
            agent = compile_agent(asset, layout_places, role=role, seed=seed + len(agents),
                                  time_scale=time_scale, start_minute=(i % 4) * 2,
                                  agent_id=role + '-' + str(i + 1))
            agents.append(agent)
    return {'schema_version': 1, 'kind': 'campus_mini_simulation', 'seed': seed, 'agents': agents,
            'duration_minutes': max(a['end'] for a in agents), 'roles': deepcopy(ROLES),
            'meaning': 'synthetic role assignments replaying observed association patterns',
            'geometry': 'schematic; not actual campus coordinates', 'clock': 'relative scenario minutes'}
