"""Bounded social-event sampling and independent replay validation.

Roster changes take effect at event start. Participants and floor area are reserved
for the entire planning interval, even when an event ends early. Zones are fixed;
walk_together is an in-zone behavior request, not a path or motion simulation.
"""
import random
from collections import Counter
from copy import deepcopy

from .evidence import BANDS, fingerprint, lookup, number, require, size_band, support, transition_distribution
from .library import (OPERATIONS, boundaries, effective_card, geometry_limit, initial_world,
                     validate_config)


def candidate(behavior, zone, participants, source_groups, result_memberships, evidence_size):
    return {'behavior': behavior, 'zone': zone, 'participants': sorted(participants),
            'source_groups': sorted(source_groups),
            'result_memberships': [sorted(members) for members in result_memberships],
            'evidence_size': evidence_size}


def proposals(groups, agents, config, catalog, window, start, end, busy, used_area, budget, rng, model):
    """O(population + groups * cards) proposals; no subset or pair enumeration.

    Merge considers shuffled adjacent pairs. Meet samples one size per band.
    At most candidates_per_behavior per operation survive into the choice set.
    """
    cards = {card['id']: effective_card(card, config) for card in catalog['behaviors']}
    by_operation = {op: [] for op in OPERATIONS}
    rejected = Counter()
    grouped = {m for group in groups.values() for m in group['members']}
    free_by_zone = {z['id']: [] for z in config['zones']}
    for agent, zone_id in agents.items():
        if agent not in grouped and agent not in busy:
            free_by_zone[zone_id].append(agent)
    eligible_groups = {z['id']: [] for z in config['zones']}
    for gid, group in groups.items():
        if not set(group['members']) & busy:
            eligible_groups[group['zone']].append((gid, group))

    def add(item, zone):
        op, members = item['behavior'], item['participants']
        card = cards[op]
        if op not in window['allowed_behaviors'] or config['parameters']['behavior_weights'][op] == 0:
            return
        limit, reasons = geometry_limit(card, zone, config['max_group_size'])
        if reasons:
            rejected.update(reasons)
            return
        if len(members) < card['min_people'] or len(members) > limit:
            rejected['group_size_or_geometry_limit'] += 1
            return
        if len(members) > budget:
            rejected['participant_budget'] += 1
            return
        if used_area.get(zone['id'], 0) + len(members) * card['area_per_person_m2'] > zone['social_area_m2'] + 1e-9:
            rejected['shared_area_budget'] += 1
            return
        if end - start < card['duration_minutes'][0]:
            rejected['duration_does_not_fit'] += 1
            return
        for gid in item['source_groups']:
            if op not in cards[groups[gid]['last_behavior']]['next']:
                rejected['transition_not_allowed'] += 1
                return
        item['evidence'] = support(model, card, item['evidence_size'],
                                   config['clock']['start_minute'] + start, config['size_bands'],
                                   config['parameters']['min_support'])
        by_operation[op].append(item)

    for zone in config['zones']:
        zone_id = zone['id']
        if zone_id not in window['zone_ids']:
            continue
        free = sorted(free_by_zone[zone_id])
        rng.shuffle(free)
        available = sorted(eligible_groups[zone_id])
        rng.shuffle(available)
        meet_limit, _ = geometry_limit(cards['meet'], zone, config['max_group_size'])
        meet_limit = min(meet_limit, budget, int((zone['social_area_m2'] - used_area.get(zone_id, 0) + 1e-9)
                                                / cards['meet']['area_per_person_m2']))
        for band in BANDS:
            sizes = [n for n in range(2, min(len(free), meet_limit) + 1)
                     if size_band(n, config['size_bands']) == band]
            if not sizes or config['parameters']['size_weights'][band] == 0:
                continue
            # Size sampling mixes a uniform authored distribution with observed sizes.
            counts, _ = lookup(model, band, config['clock']['start_minute'] + start, 'sizes',
                               config['parameters']['min_support'])
            total = sum(counts.get(str(n), 0) for n in sizes)
            strength = config['parameters']['evidence_strength'] if total else 0
            weights = [(1 - strength) / len(sizes) + strength * counts.get(str(n), 0) / max(1, total) for n in sizes]
            count = rng.choices(sizes, weights=weights, k=1)[0]
            add(candidate('meet', zone_id, free[:count], [], [free[:count]], count), zone)
        for gid, group in available:
            members = list(group['members'])
            for op in ('socialize', 'walk_together'):
                add(candidate(op, zone_id, members, [gid], [members], len(members)), zone)
            add(candidate('disperse', zone_id, members, [gid], [], len(members)), zone)
            if free:
                joined = members + [free[0]]
                add(candidate('join', zone_id, joined, [gid], [joined], len(members)), zone)
            shuffled = list(members)
            rng.shuffle(shuffled)
            if len(members) >= 3:
                add(candidate('leave', zone_id, members, [gid], [shuffled[1:]], len(members)), zone)
            if len(members) >= 4:
                cut = rng.randint(2, len(members) - 2)
                add(candidate('split', zone_id, members, [gid], [shuffled[:cut], shuffled[cut:]], len(members)), zone)
        for (aid, a), (bid, b) in zip(available[::2], available[1::2]):
            members = a['members'] + b['members']
            add(candidate('merge', zone_id, members, [aid, bid], [members], len(members)), zone)
    bounded = []
    for items in by_operation.values():
        rng.shuffle(items)
        bounded.extend(items[:config['parameters']['candidates_per_behavior']])
    return bounded, rejected


def choose(items, config, model, minute, rng):
    """Mix authored candidate weights with conditional observed transition shares.

    Both components are renormalized over feasible candidates. Counts are proxy
    frequencies, not calibrated social probabilities. Zero authored weight is a
    hard disable. All-zero proxy support falls back to the authored component.
    """
    params = config['parameters']
    multiplicities = Counter((i['behavior'], size_band(len(i['participants']), config['size_bands'])) for i in items)
    authored, empirical = [], []
    for item in items:
        band = size_band(len(item['participants']), config['size_bands'])
        factor = multiplicities[(item['behavior'], band)]
        authored.append(params['behavior_weights'][item['behavior']] * params['size_weights'][band] / factor)
        source_band = size_band(item['evidence_size'], config['size_bands'])
        counts, total = transition_distribution(model, source_band, minute, params['min_support'])
        empirical.append(counts.get(item['behavior'], 0) / max(1, total) / factor
                         if authored[-1] > 0 else 0)
    total_authored, total_empirical = sum(authored), sum(empirical)
    if total_authored == 0:
        return None
    strength = params['evidence_strength'] if total_empirical else 0
    weights = [(1 - strength) * a / total_authored + strength * e / max(1e-15, total_empirical)
               for a, e in zip(authored, empirical)]
    selected = deepcopy(rng.choices(items, weights=weights, k=1)[0])
    selected['selection'] = {'method': 'feasible_authored_proxy_mixture',
                             'effective_evidence_strength': strength,
                             'fallback': None if total_empirical else 'no_supported_transition_candidates',
                             'candidate_count': len(items), 'is_social_probability': False}
    return selected


def apply_transition(groups, agents, item, event_id, cards):
    """Check membership semantics before mutating the roster state."""
    op, zone = item['behavior'], item['zone']
    require(op in cards, 'Unknown behavior')
    members = item['participants']
    require(len(members) == len(set(members)), 'Duplicate event participant')
    require(all(agents.get(m) == zone for m in members), 'Unknown participant or wrong zone')
    sources = item['source_groups']
    require(len(sources) == len(set(sources)) and all(g in groups for g in sources), 'Invalid source group')
    require(all(groups[g]['zone'] == zone and op in cards[groups[g]['last_behavior']]['next'] for g in sources),
            'Invalid group context/transition')
    prior = set(m for g in sources for m in groups[g]['members'])
    outsiders = set(m for g, row in groups.items() if g not in sources for m in row['members'])
    require(not set(members) & outsiders, 'Participant belongs to another group')
    results = item['result_memberships']
    flat = [m for roster in results for m in roster]
    require(all(len(roster) >= 2 for roster in results) and len(flat) == len(set(flat)), 'Invalid result partition')
    require(set(flat) <= set(members), 'Created participant')
    participant_set = set(members)
    if op == 'meet':
        valid = not sources and len(results) == 1 and set(flat) == participant_set
    elif op in ('socialize', 'walk_together'):
        valid = len(sources) == 1 and participant_set == prior and len(results) == 1 and set(flat) == prior
    elif op == 'join':
        valid = len(sources) == 1 and prior < participant_set and len(participant_set - prior) == 1 and len(results) == 1 and set(flat) == participant_set
    elif op == 'leave':
        valid = len(sources) == 1 and participant_set == prior and len(results) == 1 and set(flat) < prior and len(prior - set(flat)) == 1
    elif op == 'split':
        valid = len(sources) == 1 and participant_set == prior and len(results) == 2 and set(flat) == prior
    elif op == 'merge':
        valid = len(sources) == 2 and participant_set == prior and len(results) == 1 and set(flat) == prior
    else:
        valid = len(sources) == 1 and participant_set == prior and not results
    require(valid and len(members) >= cards[op]['min_people'], 'Invalid ' + op + ' membership effect')
    before = {g: deepcopy(groups[g]) for g in sources}
    result_ids = sources if op in ('socialize', 'walk_together', 'join', 'leave') else [f'{event_id}:g{i}' for i in range(len(results))]
    require(all(g not in groups or g in sources for g in result_ids), 'Result group id collision')
    for gid in sources:
        del groups[gid]
    for gid, roster in zip(result_ids, results):
        groups[gid] = {'zone': zone, 'members': sorted(roster), 'last_behavior': op}
    return before, {g: deepcopy(groups[g]) for g in result_ids}


def generate(config, catalog, model=None, seed=0):
    validate_config(config, catalog, model)
    number(seed, 'seed', 0, integer=True)
    rng = random.Random(seed)
    cards = {c['id']: effective_card(c, config) for c in catalog['behaviors']}
    agents, groups = initial_world(config)
    initial = deepcopy(groups)
    events, intervals = [], []
    ticks = boundaries(config)
    for start, end in zip(ticks, ticks[1:]):
        window = next((w for w in config['schedule'] if w['start_minute'] <= start < w['end_minute']), None)
        busy, used_area, rejected = set(), Counter(), Counter()
        interval_events = []
        if window:
            for _ in range(config['parameters']['max_events_per_interval']):
                available, reasons = proposals(groups, agents, config, catalog, window, start, end, busy, used_area,
                                                window['max_social_people'] - len(busy), rng, model)
                rejected.update(reasons)
                if not available:
                    break
                item = choose(available, config, model, config['clock']['start_minute'] + start, rng)
                if item is None:
                    break
                card = cards[item['behavior']]
                duration = round(rng.uniform(card['duration_minutes'][0], min(card['duration_minutes'][1], end - start)), 6)
                event_id = f'event{len(events):06d}'
                before, after = apply_transition(groups, agents, item, event_id, cards)
                event = {**item, 'id': event_id, 'start_minute': start, 'end_minute': start + duration,
                         'interval_end_minute': end, 'size_class': size_band(len(item['participants']), config['size_bands']),
                         'before_groups': before, 'after_groups': after,
                         'semantic_status': 'authored_social_hypothesis'}
                events.append(event)
                interval_events.append(event)
                busy.update(item['participants'])
                used_area[item['zone']] += len(item['participants']) * card['area_per_person_m2']
        intervals.append({'start_minute': start, 'end_minute': end,
                          'clock_start': clock_label(config['clock']['start_minute'] + start),
                          'clock_end': clock_label(config['clock']['start_minute'] + end),
                          'participant_limit': window['max_social_people'] if window else 0,
                          'participating_people': len(busy), 'inactive_people': len(agents) - len(busy),
                          'event_counts': dict(Counter(e['behavior'] for e in interval_events)),
                          'participants_by_size_class': {band: sum(len(e['participants']) for e in interval_events if e['size_class'] == band) for band in BANDS},
                          'reserved_social_area_m2': dict(used_area), 'rejected_candidate_reasons': dict(rejected),
                          'group_count_after': len(groups)})
    result = {'schema_version': 1, 'scenario_type': 'social_behavior_plan', 'seed': seed,
              'provenance': {'config_sha256': fingerprint(config), 'catalog_sha256': fingerprint(catalog),
                             'model_sha256': fingerprint(model) if model else None},
              'semantics': {'people': 'Synthetic configured population; never copied from device ids',
                            'time': 'Minutes from configured start; half-open intervals',
                            'rosters': 'Changes occur at event start; actors reserved until interval end',
                            'geometry': 'Fixed zone population, area and affordance checks; no paths or collisions simulated',
                            'claim': 'Possible authored scenarios with Wi-Fi proxy support; not reconstructed social facts'},
              'population': len(agents), 'initial_groups': initial, 'events': events, 'intervals': intervals,
              'final_groups': groups,
              'summary': {'event_count': len(events), 'event_counts': dict(Counter(e['behavior'] for e in events)),
                          'distinct_participants': len({m for e in events for m in e['participants']}),
                          'participant_minutes': round(sum(len(e['participants']) * (e['end_minute'] - e['start_minute']) for e in events), 6),
                          'peak_interval_participants': max((i['participating_people'] for i in intervals), default=0),
                          'authored_only_events': sum(e['evidence']['status'] == 'authored_only' for e in events),
                          'unsupported_proxy_events': sum(e['evidence']['status'] == 'unsupported_in_selected_data' for e in events)}}
    validate_plan(result, config, catalog, model)
    return result


def clock_label(minute):
    day, minute = divmod(minute, 1440)
    hour, minute = divmod(minute, 60)
    return f'day+{day} {hour:02d}:{minute:02d}'


def validate_plan(plan, config, catalog, model=None):
    """Replay external or generated plans; check budgets and every membership effect."""
    validate_config(config, catalog, model)
    require(plan.get('schema_version') == 1 and plan.get('scenario_type') == 'social_behavior_plan', 'Invalid plan schema')
    require(plan['provenance'] == {'config_sha256': fingerprint(config), 'catalog_sha256': fingerprint(catalog),
                                   'model_sha256': fingerprint(model) if model else None}, 'Plan provenance mismatch')
    cards = {c['id']: effective_card(c, config) for c in catalog['behaviors']}
    zones = {z['id']: z for z in config['zones']}
    agents, groups = initial_world(config)
    require(plan['initial_groups'] == groups and plan['population'] == len(agents), 'Initial state mismatch')
    ticks = boundaries(config)
    intervals = {(a, b): [] for a, b in zip(ticks, ticks[1:])}
    group_counts = {}
    seen_ids, last_start = set(), -1
    for event in plan['events']:
        require(event['id'] not in seen_ids, 'Duplicate event id')
        seen_ids.add(event['id'])
        start, end = event['start_minute'], event['end_minute']
        number(start, 'event start', 0)
        number(end, 'event end', start)
        require(start >= last_start, 'Events not in chronological order')
        last_start = start
        pair = (start, event['interval_end_minute'])
        require(pair in intervals and end <= pair[1], 'Event outside planning interval')
        window = next((w for w in config['schedule'] if w['start_minute'] <= start < w['end_minute']), None)
        require(window is not None and end <= window['end_minute'], 'Event outside schedule')
        op = event['behavior']
        require(op in cards and op in window['allowed_behaviors'] and
                config['parameters']['behavior_weights'][op] > 0, 'Disabled event')
        require(event['zone'] in window['zone_ids'], 'Event zone unavailable')
        card, zone = cards[op], zones[event['zone']]
        limit, reasons = geometry_limit(card, zone, config['max_group_size'])
        require(not reasons and card['min_people'] <= len(event['participants']) <= limit, 'Infeasible event geometry/size')
        band = size_band(len(event['participants']), config['size_bands'])
        require(event['size_class'] == band and config['parameters']['size_weights'][band] > 0, 'Invalid/disabled size class')
        require(card['duration_minutes'][0] - 1e-6 <= end - start <= card['duration_minutes'][1] + 1e-6, 'Invalid event duration')
        require(event['semantic_status'] == 'authored_social_hypothesis', 'Invalid semantic claim')
        expected_size = (len(groups[event['source_groups'][0]]['members'])
                         if len(event['source_groups']) == 1 and event['source_groups'][0] in groups
                         else len(event['participants']))
        require(event['evidence_size'] == expected_size, 'Invalid evidence conditioning size')
        require(event['evidence'] == support(model, card, expected_size, config['clock']['start_minute'] + start,
                                              config['size_bands'], config['parameters']['min_support']), 'Evidence mismatch')
        before, after = apply_transition(groups, agents, event, event['id'], cards)
        require(before == event['before_groups'] and after == event['after_groups'], 'Recorded group effects mismatch')
        intervals[pair].append(event)
        group_counts[pair] = len(groups)
    require(plan['final_groups'] == groups, 'Final roster mismatch')
    require(len(plan['intervals']) == len(intervals), 'Missing interval summaries')
    prior_group_count = len(plan['initial_groups'])
    for summary, ((start, end), events) in zip(plan['intervals'], intervals.items()):
        require(summary['start_minute'] == start and summary['end_minute'] == end, 'Wrong interval summary order')
        people = [m for e in events for m in e['participants']]
        require(len(people) == len(set(people)), 'Participant has concurrent events')
        window = next((w for w in config['schedule'] if w['start_minute'] <= start < w['end_minute']), None)
        require(len(people) <= (window['max_social_people'] if window else 0), 'Participant budget exceeded')
        require(len(events) <= config['parameters']['max_events_per_interval'], 'Event budget exceeded')
        areas = Counter()
        for event in events:
            areas[event['zone']] += len(event['participants']) * cards[event['behavior']]['area_per_person_m2']
        require(all(area <= zones[z]['social_area_m2'] + 1e-9 for z, area in areas.items()), 'Concurrent area budget exceeded')
        require(summary['participating_people'] == len(people) and summary['inactive_people'] == len(agents) - len(people), 'Participant summary mismatch')
        require(summary['event_counts'] == dict(Counter(e['behavior'] for e in events)) and
                summary['reserved_social_area_m2'] == dict(areas), 'Event/area summary mismatch')
        require(summary['participant_limit'] == (window['max_social_people'] if window else 0), 'Wrong participant limit')
        require(summary['clock_start'] == clock_label(config['clock']['start_minute'] + start) and
                summary['clock_end'] == clock_label(config['clock']['start_minute'] + end), 'Wrong clock labels')
        require(summary['participants_by_size_class'] == {
            band: sum(len(e['participants']) for e in events if e['size_class'] == band) for band in BANDS}, 'Wrong size summary')
        prior_group_count = group_counts.get((start, end), prior_group_count)
        require(summary['group_count_after'] == prior_group_count, 'Wrong group count summary')
    events = plan['events']
    require(plan['summary'] == {
        'event_count': len(events), 'event_counts': dict(Counter(e['behavior'] for e in events)),
        'distinct_participants': len({m for e in events for m in e['participants']}),
        'participant_minutes': round(sum(len(e['participants']) * (e['end_minute'] - e['start_minute']) for e in events), 6),
        'peak_interval_participants': max((i['participating_people'] for i in plan['intervals']), default=0),
        'authored_only_events': sum(e['evidence']['status'] == 'authored_only' for e in events),
        'unsupported_proxy_events': sum(e['evidence']['status'] == 'unsupported_in_selected_data' for e in events)}, 'Wrong plan summary')
    return {'valid': True, 'events': len(plan['events']), 'intervals': len(intervals), 'population': len(agents)}
