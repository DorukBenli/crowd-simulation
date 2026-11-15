"""Portable empirical location-slot patterns and authored-environment execution."""
from copy import deepcopy
import math
import random
from statistics import median

from .evidence import fingerprint, number, require


def route_slots(route):
    slots = {}
    return [slots.setdefault(ap, 'L' + str(len(slots))) for ap in route]


def shape_of(slots):
    if len(slots) == 2:
        return 'transition'
    if len(set(slots)) == 2:
        return 'return' if slots[0] == slots[-1] else 'alternating'
    return 'loop' if slots[0] == slots[-1] else 'multi_stop'


def quantiles(values):
    values = sorted(values)
    return {'p10': values[int((len(values) - 1) * .1)], 'median': median(values),
            'p90': values[int((len(values) - 1) * .9)]}


def make_asset(route, item, provenance):
    slots = route_slots(route)
    distributions = [quantiles([s['durations_minutes'][i] for s in item['samples']]) for i in range(len(route))]
    asset = {
        'schema_version': 1, 'kind': 'empirical_movement_pattern',
        'id': 'pattern-' + fingerprint(list(route))[:16], 'route': slots, 'shape': shape_of(slots),
        'observed_stay_signature': ['long' if d['median'] >= 30 else 'brief' if d['median'] < 10 else 'medium'
                                    for d in distributions],
        'support': {'device_days': item['support'], 'distinct_devices': item['distinct_devices'],
                    'distinct_dates': item['distinct_dates'], 'occurrences': item['occurrences']},
        'timing': {'units': 'minutes', 'resolution_minutes': 5,
                   'meaning': 'observed_AP_association_proxy',
                   'sampling': 'one random occurrence per device-day; joint reservoir',
                   'samples': deepcopy(item['samples']), 'position_quantiles': distributions,
                   'start_hour_histogram': item['start_hours'], 'weekday_histogram': item['weekdays']},
        'provenance': deepcopy(provenance),
        'limitations': ['AP transitions can reflect radio handoffs, not physical movement.',
                        'Censored observed stays are lower bounds; even interior stays are association proxies.',
                        'No metric path, speed, group choreography, occupation or intent is inferred.',
                        'Location binding and travel times in a new environment are authored.']}
    asset['sha256'] = fingerprint(asset)
    validate_asset(asset)
    return asset


def validate_asset(asset):
    require(isinstance(asset, dict) and asset.get('schema_version') == 1 and
            asset.get('kind') == 'empirical_movement_pattern', 'Unsupported movement asset')
    require(asset.get('sha256') == fingerprint({k: v for k, v in asset.items() if k != 'sha256'}),
            'Movement asset hash mismatch')
    route = asset.get('route')
    require(isinstance(route, list) and 2 <= len(route) <= 6 and
            all(isinstance(s, str) for s in route), 'Invalid route')
    require(route == route_slots(route) and all(a != b for a, b in zip(route, route[1:])),
            'Route must use canonical distinct-adjacent slots')
    require(asset.get('shape') == shape_of(route), 'Incorrect pattern shape')
    support = asset['support']
    for key in ('device_days', 'distinct_devices', 'distinct_dates', 'occurrences'):
        number(support[key], key, 1, integer=True)
    require(max(support['distinct_devices'], support['distinct_dates']) <= support['device_days'] <= support['occurrences'],
            'Inconsistent support')
    timing = asset['timing']
    require(timing['units'] == 'minutes' and timing['resolution_minutes'] == 5 and
            timing['meaning'] == 'observed_AP_association_proxy', 'Invalid timing units/meaning')
    samples = timing['samples']
    require(isinstance(samples, list) and 1 <= len(samples) <= min(2048, support['device_days']), 'Invalid sample count')
    for sample in samples:
        require(set(sample) == {'durations_minutes', 'censored', 'start_minute', 'weekday'}, 'Invalid timing sample fields')
        durations, censored = sample['durations_minutes'], sample['censored']
        require(len(durations) == len(censored) == len(route) and all(type(c) is bool for c in censored),
                'Timing dimensions/censor flags differ from route')
        for value in durations:
            number(value, 'duration', 5, 1440, integer=True)
            require(value % 5 == 0, 'Duration must use source resolution')
        number(sample['start_minute'], 'start_minute', 0, 1435, integer=True)
        number(sample['weekday'], 'weekday', 0, 6, integer=True)
        require(sample['start_minute'] % 5 == 0 and sample['start_minute'] + sum(durations) <= 1440,
                'Sample crosses source-day boundary')
    expected = [quantiles([s['durations_minutes'][i] for s in samples]) for i in range(len(route))]
    require(timing['position_quantiles'] == expected, 'Timing quantiles do not match samples')
    for name, length in [('start_hour_histogram', 24), ('weekday_histogram', 7)]:
        histogram = timing[name]
        require(len(histogram) == length, 'Invalid histogram size')
        for count in histogram:
            number(count, 'histogram count', 0, integer=True)
        require(sum(histogram) == support['device_days'], 'Histogram support mismatch')
    return asset


def instantiate(asset, binding, *, seed=7, time_scale=1.0, start_minute=0.0, travel_minutes=1.0):
    validate_asset(asset)
    number(seed, 'seed', 0, integer=True)
    number(time_scale, 'time_scale', 0)
    require(time_scale > 0, 'time_scale must be positive')
    number(start_minute, 'start_minute', 0)
    number(travel_minutes, 'travel_minutes', 0)
    require(isinstance(binding, dict) and set(binding) <= {'locations', 'context'} and 'locations' in binding,
            'Binding requires locations and optional context')
    locations = binding['locations']
    require(set(locations) == set(asset['route']), 'Binding must define exactly the asset slots')
    for location in locations.values():
        require(set(location) == {'name', 'position'} and isinstance(location['name'], str) and location['name'],
                'Each location needs name and position')
        require(isinstance(location['position'], list) and len(location['position']) == 2, 'Position must be 2D')
        require(all(type(v) in (float, int) and math.isfinite(v) for v in location['position']), 'Position must be finite')
    context = binding.get('context')
    if context is not None:
        require(isinstance(context, dict) and set(context) == {'label', 'source'} and
                all(isinstance(v, str) and v.strip() for v in context.values()), 'Context needs label and source')
    rng = random.Random(seed)
    sample_index = rng.randrange(len(asset['timing']['samples']))
    sample = asset['timing']['samples'][sample_index]
    events, cursor = [], float(start_minute)
    for i, slot in enumerate(asset['route']):
        duration = sample['durations_minutes'][i] * time_scale
        require(math.isfinite(duration + cursor), 'Scaled schedule overflows')
        events.append({'type': 'stay', 'slot': slot, 'location': deepcopy(locations[slot]),
                       'start_minute': cursor, 'end_minute': cursor + duration,
                       'source_observation_censored': sample['censored'][i]})
        cursor += duration
        if i < len(asset['route']) - 1:
            target = asset['route'][i + 1]
            duration = travel_minutes * time_scale
            require(math.isfinite(duration + cursor), 'Scaled schedule overflows')
            events.append({'type': 'move', 'from_slot': slot, 'to_slot': target,
                           'from_position': deepcopy(locations[slot]['position']),
                           'to_position': deepcopy(locations[target]['position']),
                           'start_minute': cursor, 'end_minute': cursor + duration,
                           'geometry_source': 'authored_straight_line_not_observed'})
            cursor += duration
    return {'schema_version': 1, 'kind': 'movement_pattern_schedule', 'asset_id': asset['id'],
            'asset_sha256': asset['sha256'], 'seed': seed, 'sample_index': sample_index,
            'time_scale': time_scale, 'travel_minutes_before_scaling': travel_minutes,
            'duration_minutes': cursor - start_minute, 'events': events,
            'context': None if context is None else {**context, 'status': 'user_supplied_not_inferred'},
            'geometry_source': 'authored', 'timing_source': 'sampled_observed_AP_stays_plus_authored_travel'}


def trajectory(schedule, step_minutes=1.0):
    """Adapter for visualization/agents; metric movement is authored interpolation."""
    number(step_minutes, 'step_minutes', 0)
    require(step_minutes > 0, 'step_minutes must be positive')
    begin, end = schedule['events'][0]['start_minute'], schedule['events'][-1]['end_minute']
    require((end - begin) / step_minutes <= 100000, 'Requested trajectory is too large')
    times = [begin + i * step_minutes for i in range(math.ceil((end - begin) / step_minutes))] + [end]
    result, cursor = [], 0
    for time in times:
        while cursor + 1 < len(schedule['events']) and time >= schedule['events'][cursor]['end_minute']:
            cursor += 1
        event = schedule['events'][cursor]
        if event['type'] == 'stay':
            position = event['location']['position'][:]
        else:
            width = event['end_minute'] - event['start_minute']
            fraction = (time - event['start_minute']) / width if width else 1
            position = [a + fraction * (b - a) for a, b in zip(event['from_position'], event['to_position'])]
        result.append({'minute': time, 'position': position, 'phase': event['type']})
    return result
