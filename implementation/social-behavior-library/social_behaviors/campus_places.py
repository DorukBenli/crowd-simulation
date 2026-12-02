"""Resolve local AP names into named places with explicit convention provenance."""
from collections import Counter, defaultdict
from copy import deepcopy
import gzip
import html
import json
import math
import re
import unicodedata

from .evidence import fingerprint, read_json, require
from .pattern_data import file_hash

PLACE_TYPES = {'classroom', 'lecture_theatre', 'room', 'corridor', 'stairs', 'cafe',
               'gate', 'outdoor', 'courtyard', 'parking', 'library', 'residence', 'office', 'unknown'}
RULE_VERSION = 'campus-places-1'


def normalized(text):
    text = text.replace('ı', 'i').replace('İ', 'I')
    return ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))


def parse_ap_name(name, classroom_convention=True, *, ambiguous_as_unknown=False):
    require(isinstance(name, str) and name.strip(), 'AP name must be nonempty')
    core = html.unescape(name.split('@')[0]).strip()
    core = re.sub(r'[_:](?:n)?[0-9a-f]{2}:[0-9a-f]{2}$', '', core, flags=re.I).strip('_ ')
    tokens = core.split('_')
    building = normalized(tokens[0]).upper()
    tail = '_'.join(tokens[1:])
    lower = normalized(tail).lower()
    match = re.match(r'^(\d{4}[A-Z]?|[GL]\d{3}[A-Z]?)(?=_|$)', tail, re.I)
    room = match[1].upper() if match else None
    place_type, source = 'unknown', 'unresolved'
    rules = [('sinifici', 'classroom'), ('amfi', 'lecture_theatre'), ('koridor', 'corridor'),
             ('merdiven', 'stairs'), ('cafe', 'cafe'), ('starbucks', 'cafe'), ('otopark', 'parking'),
             ('avlu', 'courtyard'), ('outway', 'outdoor'), ('outdoor', 'outdoor'),
             ('kapi', 'gate'), ('gate', 'gate'), ('giris', 'gate')]
    for token, kind in rules:
        if token in lower:
            place_type, source = kind, 'router_name_token:' + token
            break
    if place_type == 'unknown' and room:
        place_type, source = 'room', 'router_room_code'
        if classroom_convention and building in {'FENS', 'FASS'} and re.fullmatch(r'\d{4}[A-Z]?', room):
            place_type, source = 'classroom', 'user_convention:FENS/FASS_four_digit_classroom'
    if place_type == 'unknown' and building in {'KUT', 'KUTUPHANE'}:
        place_type, source = 'library', 'router_building_prefix'
    if place_type == 'unknown' and building == 'YURT':
        place_type, source = 'residence', 'router_building_prefix'
    if ambiguous_as_unknown and len({kind for token, kind in rules if token in lower}) > 1:
        place_type, source = 'unknown', 'conflicting_router_name_tokens'
    # Coalesce only named room endpoints with trailing AP/instance markers.
    is_room_instance = room and re.fullmatch(re.escape(room) + r'(?:_(?:AP)?\d+)?', tail, re.I)
    if is_room_instance:
        descriptor = room
    else:
        descriptor = tail.replace('_', ' ').strip()
        replacements = {'amfi': 'Lecture theatre', 'koridor': 'corridor', 'sinifici': 'classroom',
                        'avlu': 'courtyard', 'otopark': 'parking', 'outway': 'outdoor', 'outdoor': 'outdoor',
                        'gate': 'gate', 'merdiven': 'stairs'}
        for token, replacement in replacements.items():
            descriptor = re.sub(r'\b' + token + r'\b', replacement, descriptor, flags=re.I)
    label = (building + ' ' + descriptor).strip()
    key = re.sub(r'[^a-z0-9]+', '-', normalized(label).lower()).strip('-')
    require(key, 'AP name did not produce a stable place key')
    return {'id': key, 'label': label, 'building': building, 'room': room, 'place_type': place_type,
            'type_source': source, 'name_source': 'router_catalog', 'router_aliases': [core],
            'encoding_warning': '\ufffd' in core, 'rule_version': RULE_VERSION}


def resolve_places(dataset, overrides=None, classroom_convention=True, *, ambiguous_as_unknown=False):
    path = dataset.path / 'access_points.jsonl.gz'
    expected = dataset.manifest['staging']['catalogs']['access_points.jsonl.gz']
    actual = file_hash(path)
    require(actual == expected['sha256'] and path.stat().st_size == expected['bytes'], 'AP catalog integrity mismatch')
    places, ap_map = {}, {}
    with gzip.open(path, 'rt', encoding='utf-8') as handle:
        for line in handle:
            row = json.loads(line)
            require(row['id'] not in ap_map, 'Duplicate AP identifier')
            place = parse_ap_name(row['name'], classroom_convention, ambiguous_as_unknown=ambiguous_as_unknown)
            key = place['id']
            if key in places:
                if ambiguous_as_unknown:
                    places[key]['encoding_warning'] |= place['encoding_warning']
                    if places[key]['place_type'] != place['place_type']:
                        places[key].update(place_type='unknown', type_source='conflicting_alias_types')
                        place['place_type'] = 'unknown'
                require(all(place[k] == places[key][k] for k in ('room', 'building', 'place_type')), 'Ambiguous normalized place')
                places[key]['router_aliases'] = sorted(set(places[key]['router_aliases'] + place['router_aliases']))
                places[key]['router_count'] += 1
            else:
                places[key] = {**place, 'router_count': 1}
            ap_map[row['id']] = key
    require(len(ap_map) == expected['rows'], 'AP catalog row-count mismatch')
    if overrides is not None:
        require(isinstance(overrides, dict) and set(overrides) == {'places'}, 'Overrides require a places object')
        for key, change in overrides['places'].items():
            require(key in places, 'Unknown override place: ' + key)
            require(isinstance(change, dict) and set(change) <= {'label', 'place_type', 'position', 'evidence'} and
                    isinstance(change.get('evidence'), str) and change['evidence'].strip(), 'Override needs evidence and known fields')
            if 'place_type' in change:
                require(change['place_type'] in PLACE_TYPES, 'Unknown override place_type')
                places[key]['type_source'] = 'user_override'
            if 'label' in change:
                require(isinstance(change['label'], str) and change['label'].strip(), 'Override label must be nonempty')
                places[key]['name_source'] = 'user_override'
            if 'position' in change:
                position = change['position']
                require(isinstance(position, list) and len(position) == 2 and
                        all(type(v) in (int, float) and math.isfinite(v) for v in position), 'Position must be finite 2D')
                places[key]['position_source'] = 'user_override'
            places[key].update(deepcopy(change))
    return {'places': places, 'ap_map': ap_map, 'provenance': {'catalog_sha256': actual,
             'parser': RULE_VERSION, 'classroom_convention': classroom_convention,
             'overrides_sha256': fingerprint(overrides) if overrides is not None else None}}


def schematic_layout(places):
    """Deterministic schematic groups; positions are never presented as geography."""
    placed, groups = deepcopy(places), defaultdict(list)
    for key, place in placed.items():
        groups[place['building']].append(key)
    buildings = sorted(groups, key=lambda name: (name not in {'FENS', 'FASS'}, name))
    boxes, row_y = [], 55
    for offset in range(0, len(buildings), 3):
        row = buildings[offset:offset + 3]
        heights = [90 + math.ceil(len(groups[b]) / 3) * 62 for b in row]
        for column, (building, height) in enumerate(zip(row, heights)):
            x, y = 30 + column * 390, row_y
            boxes.append({'building': building, 'x': x, 'y': y, 'width': 365, 'height': height})
            for i, key in enumerate(sorted(groups[building], key=lambda key: placed[key]['label'])):
                placed[key].setdefault('position', [x + 64 + i % 3 * 116, y + 72 + i // 3 * 62])
                placed[key].setdefault('position_source', 'schematic_not_geographic')
        row_y += max(heights) + 35
    xs = [p['position'][0] for p in placed.values()]
    ys = [p['position'][1] for p in placed.values()]
    min_x, min_y = min([0] + xs) - 20, min([0] + ys) - 20
    return placed, {'boxes': boxes, 'viewbox': [min_x, min_y, max([1200] + xs) - min_x + 20,
                                               max([row_y] + ys) - min_y + 30],
                    'meaning': 'schematic campus; room order and distances are authored'}
