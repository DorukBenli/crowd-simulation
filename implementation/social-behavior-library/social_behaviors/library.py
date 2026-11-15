"""Behavior cards, creator config contract, and geometry-aware applicability."""
from copy import deepcopy
from pathlib import Path

from .evidence import BANDS, number, read_json, require, size_band, support, validate_bands, validate_model


OPERATIONS = ('meet', 'socialize', 'join', 'leave', 'split', 'merge', 'walk_together', 'disperse')
ROOT = Path(__file__).resolve().parent


def keys(value, expected, optional=()):
    require(isinstance(value, dict), 'Expected an object')
    require(set(expected) <= set(value), 'Missing fields: ' + ', '.join(sorted(set(expected) - set(value))))
    require(set(value) <= set(expected) | set(optional), 'Unknown fields: ' + ', '.join(sorted(set(value) - set(expected) - set(optional))))


def load_catalog(path=None):
    return validate_catalog(read_json(path or ROOT / 'catalog.json'))


def validate_catalog(catalog):
    """Validate loaded or in-memory behavior cards using the same contract."""
    require(isinstance(catalog, dict), 'Catalog must be an object')
    require(catalog['schema_version'] == 1, 'Unsupported catalog schema')
    cards = {card['id']: card for card in catalog['behaviors']}
    require(len(cards) == len(catalog['behaviors']) and set(cards) == set(OPERATIONS), 'Expected eight unique operations')
    for card in cards.values():
        number(card['min_people'], 'min_people', 2, integer=True)
        require(len(card['duration_minutes']) == 2, 'Duration requires min/max')
        lo, hi = card['duration_minutes']
        number(lo, 'duration minimum', 1)
        number(hi, 'duration maximum', lo)
        number(card['min_width_m'], 'min_width_m', 0.1)
        number(card['area_per_person_m2'], 'area_per_person_m2', 0.1)
        require(set(card['next']) <= set(OPERATIONS), 'Unknown next operation')
        require(set(card['required_affordances']) <= {'social', 'walkable'}, 'Unknown affordance')
    return catalog


def validate_config(config, catalog, model=None):
    keys(config, ('schema_version', 'population', 'clock', 'size_bands', 'max_group_size',
                  'zones', 'schedule', 'parameters'), ('initial_groups', 'description'))
    require(config['schema_version'] == 1, 'Unsupported config schema')
    number(config['population'], 'population', 2, 100000, integer=True)
    validate_bands(config['size_bands'])
    number(config['max_group_size'], 'max_group_size', 2, config['population'], integer=True)
    clock = config['clock']
    keys(clock, ('start_minute', 'horizon_minutes', 'step_minutes'))
    number(clock['start_minute'], 'start_minute', 0, 1439, integer=True)
    number(clock['horizon_minutes'], 'horizon_minutes', 1, 10080, integer=True)
    number(clock['step_minutes'], 'step_minutes', 1, 1440, integer=True)
    params = config['parameters']
    keys(params, ('behavior_weights', 'size_weights', 'evidence_strength', 'duration_scale',
                  'min_support', 'candidates_per_behavior', 'max_events_per_interval'))
    require(set(params['behavior_weights']) == set(OPERATIONS), 'Specify all eight behavior weights')
    require(set(params['size_weights']) == set(BANDS), 'Specify all three size weights')
    for distribution in ('behavior_weights', 'size_weights'):
        for value in params[distribution].values():
            number(value, distribution, 0)
        require(sum(params[distribution].values()) > 0, distribution + ' cannot all be zero')
    number(params['evidence_strength'], 'evidence_strength', 0, 1)
    number(params['duration_scale'], 'duration_scale', 0.1, 10)
    number(params['min_support'], 'min_support', 1, integer=True)
    number(params['candidates_per_behavior'], 'candidates_per_behavior', 1, 100, integer=True)
    number(params['max_events_per_interval'], 'max_events_per_interval', 1, 10000, integer=True)
    require(isinstance(config['zones'], list) and config['zones'], 'At least one zone is required')
    zones = {}
    for zone in config['zones']:
        keys(zone, ('id', 'population', 'capacity', 'social_area_m2', 'width_m', 'affordances'))
        require(isinstance(zone['id'], str) and zone['id'] and zone['id'] not in zones, 'Duplicate/invalid zone')
        number(zone['capacity'], 'zone capacity', 0, integer=True)
        number(zone['population'], 'zone population', 0, zone['capacity'], integer=True)
        number(zone['social_area_m2'], 'social_area_m2', 0)
        number(zone['width_m'], 'width_m', 0)
        require(isinstance(zone['affordances'], list) and
                set(zone['affordances']) <= {'social', 'walkable'}, 'Invalid affordances')
        zones[zone['id']] = zone
    require(sum(z['population'] for z in zones.values()) == config['population'], 'Zone populations must sum to population')
    require(isinstance(config['schedule'], list), 'schedule must be a list')
    previous_end = 0
    for window in config['schedule']:
        keys(window, ('start_minute', 'end_minute', 'max_social_people', 'zone_ids', 'allowed_behaviors'), ('name',))
        number(window['start_minute'], 'window start', previous_end, clock['horizon_minutes'], integer=True)
        number(window['end_minute'], 'window end', window['start_minute'] + 1, clock['horizon_minutes'], integer=True)
        number(window['max_social_people'], 'max_social_people', 0, config['population'], integer=True)
        require(isinstance(window['zone_ids'], list) and set(window['zone_ids']) <= set(zones), 'Unknown scheduled zone')
        require(isinstance(window['allowed_behaviors'], list) and
                set(window['allowed_behaviors']) <= set(OPERATIONS), 'Unknown scheduled behavior')
        previous_end = window['end_minute']
    assigned = {zone_id: 0 for zone_id in zones}
    for group in config.get('initial_groups', []):
        keys(group, ('zone', 'size'))
        require(group['zone'] in zones, 'Unknown initial group zone')
        number(group['size'], 'initial group size', 2, config['max_group_size'], integer=True)
        assigned[group['zone']] += group['size']
    require(all(n <= zones[z]['population'] for z, n in assigned.items()), 'Initial groups exceed population')
    if model:
        validate_model(model)
        require(model['size_bands'] == config['size_bands'], 'Refit evidence with config size_bands')
    return config


def geometry_limit(card, zone, max_group_size):
    reasons = []
    missing = set(card['required_affordances']) - set(zone['affordances'])
    if missing:
        reasons.append('missing_affordance:' + ','.join(sorted(missing)))
    if zone['width_m'] < card['min_width_m']:
        reasons.append('insufficient_width')
    limit = min(max_group_size, zone['capacity'], zone['population'],
                int((zone['social_area_m2'] + 1e-9) / card['area_per_person_m2']))
    if limit < card['min_people']:
        reasons.append('insufficient_area_or_population')
    return (0 if reasons else limit), reasons


def catalog_query(catalog, config, model=None, minute=0, size=2):
    """A compact, explainable retrieval result, with no device IDs or roster powerset."""
    validate_config(config, catalog, model)
    number(minute, 'query minute', 0, config['clock']['horizon_minutes'] - 1, integer=True)
    number(size, 'query size', 2, config['max_group_size'], integer=True)
    window = next((w for w in config['schedule'] if w['start_minute'] <= minute < w['end_minute']), None)
    output = []
    for zone in config['zones']:
        for card in catalog['behaviors']:
            limit, reasons = geometry_limit(card, zone, config['max_group_size'])
            reasons = list(reasons)
            if size < card['min_people'] or size > limit:
                reasons.append('size_outside_applicability')
            if not window or zone['id'] not in window['zone_ids'] or card['id'] not in window['allowed_behaviors']:
                reasons.append('outside_schedule')
            elif size > window['max_social_people']:
                reasons.append('schedule_participant_budget')
            if window and card['duration_minutes'][0] * config['parameters']['duration_scale'] > min(
                    window['end_minute'] - minute, config['clock']['step_minutes'] - minute % config['clock']['step_minutes']):
                reasons.append('insufficient_time')
            if config['parameters']['behavior_weights'][card['id']] == 0:
                reasons.append('disabled_by_weight')
            if config['parameters']['size_weights'][size_band(size, config['size_bands'])] == 0:
                reasons.append('disabled_size_class')
            evidence_size = max(2, size - 1) if card['id'] == 'join' else size
            output.append({'behavior': card['id'], 'name': card['name'], 'zone': zone['id'],
                           'applicable_context': not reasons, 'reasons': sorted(set(reasons)),
                           'max_people_from_geometry': limit, 'requested_people': size,
                           'use_when': card['use_when'], 'precondition': card['precondition'],
                           'effect': card['effect'], 'duration_minutes': card['duration_minutes'],
                           'evidence_conditioning_size': evidence_size,
                           'evidence': support(model, card, evidence_size, config['clock']['start_minute'] + minute,
                                               config['size_bands'], config['parameters']['min_support'])})
    return {'scope': 'Context eligibility only; roster preconditions checked by planner', 'cards': output}


def initial_world(config):
    agents, by_zone, groups = {}, {}, {}
    for zone in config['zones']:
        members = []
        for _ in range(zone['population']):
            agent = f'agent{len(agents):05d}'
            agents[agent] = zone['id']
            members.append(agent)
        by_zone[zone['id']] = members
    for index, group in enumerate(config.get('initial_groups', [])):
        members = by_zone[group['zone']][:group['size']]
        by_zone[group['zone']] = by_zone[group['zone']][group['size']:]
        groups[f'initial{index:05d}'] = {'zone': group['zone'], 'members': members, 'last_behavior': 'socialize'}
    return agents, groups


def boundaries(config):
    horizon, step = config['clock']['horizon_minutes'], config['clock']['step_minutes']
    result = {0, horizon, *range(0, horizon, step)}
    for window in config['schedule']:
        result.update((window['start_minute'], window['end_minute']))
    return sorted(result)


def effective_card(card, config):
    result = deepcopy(card)
    result['duration_minutes'] = [value * config['parameters']['duration_scale'] for value in card['duration_minutes']]
    return result
