"""Fit aggregate, retrospective Wi-Fi proxy statistics. Standard library only."""
import hashlib
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path


BANDS = ('small', 'medium', 'large')
NODE_CATEGORIES = ('standing_gathering', 'walking_gathering', 'unclassified')
EDGE_CATEGORIES = ('continuation', 'membership_change', 'merging', 'dispersing')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value, name, minimum=0, maximum=None, integer=False):
    require(type(value) in (int, float) and math.isfinite(value), name + ' must be finite numeric')
    require(not integer or type(value) is int, name + ' must be an integer')
    require(value >= minimum and (maximum is None or value <= maximum), name + ' out of range')
    return value


def read_json(path):
    def invalid(value):
        raise ValueError('Non-finite JSON number: ' + value)

    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'Duplicate JSON key: ' + key)
            result[key] = value
        return result

    return json.loads(Path(path).read_text(encoding='utf-8-sig'),
                      parse_constant=invalid, object_pairs_hook=unique)


def write_new(path, value):
    path = Path(path)
    payload = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as handle:
        handle.write(payload)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False).encode('utf-8')).hexdigest()


def validate_bands(bands):
    require(set(bands) == {'small_max', 'medium_max'}, 'Expected small_max and medium_max')
    number(bands['small_max'], 'small_max', 2, integer=True)
    number(bands['medium_max'], 'medium_max', bands['small_max'] + 1, integer=True)


def size_band(size, bands):
    number(size, 'group size', 2, integer=True)
    if size <= bands['small_max']:
        return 'small'
    return 'medium' if size <= bands['medium_max'] else 'large'


def timestamp(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.tzinfo is None, 'Expected source-local naive timestamp; no timezone conversion is inferred')
    return parsed


def table_keys(band, minute, bin_minutes):
    bucket = str(int(minute % 1440 // bin_minutes))
    return ('*|*', band + '|*', '*|' + bucket, band + '|' + bucket)


def new_table():
    return {'nodes': {}, 'edges': {}, 'sizes': {}, 'transition_proxies': {}}


def increment(table, section, key):
    counts = table[section]
    counts[str(key)] = counts.get(str(key), 0) + 1


def fit_graph(graph, bands=None, bin_minutes=120, before=None):
    """Count one detector's snapshots/links, never fabricate absent/unknown events.

    before is an exclusive observation boundary: only windows ending at/before it
    enter the summary. The upstream detector is retrospective, not retrained here.
    """
    bands = dict(bands or {'small_max': 3, 'medium_max': 6})
    validate_bands(bands)
    number(bin_minutes, 'bin_minutes', 30, 1440, integer=True)
    require(1440 % bin_minutes == 0, 'bin_minutes must divide 1440')
    cutoff = timestamp(before) if before else None
    require(graph.get('schema_version') == 1 and graph.get('graph_type') == 'behavior',
            'Expected behavior-graph schema 1')
    method = graph.get('method')
    require(method in ('movement', 'recurrence'), 'Expected exactly one detector')
    nodes, edges = graph['nodes'], graph['edges']
    require(graph['counts']['nodes'] == len(nodes) and graph['counts']['edges'] == len(edges),
            'Graph manifest counts do not match')
    by_id, times, kept, occupancy = {}, {}, {}, set()
    tables = {'*|*': new_table()}
    for node in nodes:
        key = node['id']
        require(isinstance(key, str) and key not in by_id, 'Duplicate/invalid snapshot id')
        require(node['method'] == method, 'Mixed detector nodes')
        require(node['category'] in NODE_CATEGORIES, 'Unknown node category')
        band = size_band(node['size'], bands)
        require(len(node['members']) == node['size'] == len(set(node['members'])), 'Invalid roster')
        require(all(isinstance(member, str) for member in node['members']), 'Invalid member id')
        start, end = timestamp(node['start']), timestamp(node['end'])
        require((end - start).total_seconds() == 1800, 'Expected source 30-minute snapshots')
        for member in node['members']:
            item = (node['start'], member)
            require(item not in occupancy, 'Device belongs to multiple groups in one source window')
            occupancy.add(item)
        by_id[key], times[key] = node, (start, end)
        if cutoff and end > cutoff:
            continue
        kept[key] = node
        minute = start.hour * 60 + start.minute
        for table_key in table_keys(band, minute, bin_minutes):
            table = tables.setdefault(table_key, new_table())
            increment(table, 'nodes', node['category'])
            increment(table, 'sizes', node['size'])
    seen_edges, kept_edges = set(), 0
    for edge in edges:
        source, target = edge['source'], edge['target']
        require(source in by_id and target in by_id, 'Missing temporal endpoint')
        require((source, target) not in seen_edges, 'Duplicate temporal edge')
        seen_edges.add((source, target))
        a, b = by_id[source], by_id[target]
        require(edge['method'] == method and edge['category'] in EDGE_CATEGORIES, 'Invalid temporal category/method')
        require(a['week'] == b['week'] and times[source][1] == times[target][0], 'Nonadjacent temporal edge')
        left, right = set(a['members']), set(b['members'])
        require(set(edge['added_members']) == right - left and
                set(edge['removed_members']) == left - right, 'Incorrect membership difference')
        category = edge['category']
        require(category != 'continuation' or left == right, 'Continuation must retain roster')
        require(category != 'merging' or left < right, 'Merging proxy must grow a roster')
        require(category != 'dispersing' or right < left, 'Dispersing proxy must shrink a roster')
        if source not in kept or target not in kept:
            continue
        kept_edges += 1
        proxy = None
        if category == 'merging':
            proxy = 'join'
        elif category == 'dispersing':
            proxy = 'leave'
        elif category == 'continuation':
            proxy = {'standing_gathering': 'socialize', 'walking_gathering': 'walk_together'}.get(b['category'])
        start = times[source][0]
        for key in table_keys(size_band(a['size'], bands), start.hour * 60 + start.minute, bin_minutes):
            table = tables.setdefault(key, new_table())
            increment(table, 'edges', category)
            if proxy:
                increment(table, 'transition_proxies', proxy)
    require(kept, 'No observations remain before the requested boundary')
    global_table = tables['*|*']
    return {
        'schema_version': 1, 'model_type': 'retrospective_proxy_tables',
        'method': method, 'size_bands': bands, 'bin_minutes': bin_minutes,
        'provenance': {'graph_sha256_canonical': fingerprint(graph), 'source_provenance': graph.get('provenance', {}),
                       'fit_before': before, 'first_start': min(n['start'] for n in kept.values()),
                       'last_end': max(n['end'] for n in kept.values())},
        'counts': {'nodes': len(kept), 'edges': kept_edges, 'excluded_nodes': len(nodes) - len(kept),
                   'sizes': global_table['sizes'], 'node_categories': global_table['nodes'],
                   'edge_categories': global_table['edges']},
        'interpretation': {
            'unit': 'device-group snapshot or recorded adjacent-window link; not people',
            'sampling': 'snapshot-weighted; long observed groups contribute multiple times',
            'clock': 'source-local clock; timezone not inferred',
            'transitions': 'conditional on a recorded edge; missing edges are not termination',
            'roles': 'Only empirical association profiles; no learned student/staff/friend roles',
            'durations': '30-minute observation windows; social durations remain authored',
            'forecasting': 'Cutoff filters this summary only; upstream retrospective detector is not refitted',
        },
        'tables': dict(sorted(tables.items())),
    }


def lookup(model, band, minute, section, min_support=1):
    """Time+size -> size-only backoff. Never borrow small-group evidence for large groups."""
    if model is None:
        return {}, 'no_model'
    bucket = int(minute % 1440 // model['bin_minutes'])
    for key in (f'{band}|{bucket}', f'{band}|*'):
        counts = model['tables'].get(key, {}).get(section, {})
        if sum(counts.values()) >= min_support:
            return counts, 'time_and_size' if '|' + str(bucket) in key else 'size_only'
    return {}, 'no_size_support'


def support(model, card, size, minute, bands, min_support=1):
    band = size_band(size, bands)
    proxy = card['proxy']
    if proxy is None:
        return {'status': 'authored_only', 'size_class': band, 'count': 0, 'denominator': 0,
                'backoff': 'not_applicable', 'social_action_verified': False}
    counts, backoff = lookup(model, band, minute, proxy['kind'], min_support)
    count = counts.get(proxy['category'], 0)
    return {'status': 'proxy_supported' if count else 'unsupported_in_selected_data',
            'size_class': band, 'count': count, 'denominator': sum(counts.values()),
            'proxy': proxy, 'backoff': backoff, 'social_action_verified': False}


def transition_distribution(model, band, minute, min_support=1):
    """Numerator and denominator always come from the same backoff row."""
    if model is None:
        return {}, 0
    bucket = int(minute % 1440 // model['bin_minutes'])
    for key in (f'{band}|{bucket}', f'{band}|*'):
        table = model['tables'].get(key, new_table())
        total = sum(table['edges'].values())
        if total >= min_support:
            return table['transition_proxies'], total
    return {}, 0


def validate_model(model):
    require(model.get('schema_version') == 1 and model.get('model_type') == 'retrospective_proxy_tables',
            'Unsupported evidence model')
    validate_bands(model['size_bands'])
    number(model['bin_minutes'], 'model bin_minutes', 30, 1440, integer=True)
    require(1440 % model['bin_minutes'] == 0, 'Invalid model time bins')
    require('*|*' in model['tables'], 'Missing global model table')
    for table in model['tables'].values():
        require(set(table) == set(new_table()), 'Invalid model table')
        for section, counts in table.items():
            require(isinstance(counts, dict), 'Invalid counts')
            for key, count in counts.items():
                number(count, 'model count', 0, integer=True)
                if section == 'nodes':
                    require(key in NODE_CATEGORIES, 'Invalid model node category')
                elif section == 'edges':
                    require(key in EDGE_CATEGORIES, 'Invalid model edge category')
                elif section == 'transition_proxies':
                    require(key in ('socialize', 'walk_together', 'join', 'leave'), 'Invalid proxy operation')
                else:
                    require(key.isdigit() and int(key) >= 2, 'Invalid model group size')
        require(sum(table['nodes'].values()) == sum(table['sizes'].values()), 'Model node/size counts disagree')
        require(sum(table['transition_proxies'].values()) <= sum(table['edges'].values()), 'Proxy transitions exceed observed links')
