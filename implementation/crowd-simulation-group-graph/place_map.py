"""AP -> place table: the only venue-specific input of the cohort stage.

The table is a CSV with columns

    ap_name, place_id, place_type, label, rule, source_type, type_source, zone, building

zone is a coarser area within which moving does not count as going to another
place (a residence floor, a building's corridors, an office floor); segmentation
can work at place, zone or building level (read_levels). type_source says where
place_type came from: 'name' (router-name rules), 'name_token' (extra
vocabulary), 'usage' (a proposal from Wi-Fi usage in training weeks, to be
checked by hand) or 'manual'. Older tables without the last three columns
still load: zone and building then equal place_id.

Several APs with the same place_id are one place (e.g. two APs of one lecture
hall). place_type uses the plan taxonomy (classroom, library, cafe, office, residence,
circulation, unknown) and is carried along as a feature. A new venue supplies its own
table, written by hand or from
its floor plan; APs missing from the table are their own place. Rows with
place_type 'excluded' (here: the off-campus Karaköy building) are dropped by
drop_excluded() before any extraction.

For Sabancı a first table is proposed from router names with parse_ap_name:
APs whose names differ only by an instance suffix after a room code
(FASS_G062_1, FASS_G062_2) share a place; every other AP, including names with
no room code (SGM_27:ec, SGM_28:9e), stays its own place. The proposal is not
checked against floor plans; edit the CSV to correct it.

    python3 implementation/crowd-simulation-group-graph/place_map.py \
        --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --output output/group-trial/place-map-sabanci.csv
"""
import argparse
import csv
import gzip
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import build_graph as bg

sys.path.insert(0, str(bg.ROOT / 'implementation' / 'social-behavior-library'))
try:
    from social_behaviors.campus_places import parse_ap_name   # Sabancı router-name rules, proposal only
finally:
    sys.path.pop(0)

COLUMNS = ['ap_name', 'place_id', 'place_type', 'label', 'rule', 'source_type', 'type_source', 'zone', 'building']
LEVELS = ('place', 'zone', 'building')

# Sabancı APs outside the Tuzla campus (Karaköy building): out of scope.
EXCLUDED_BUILDINGS = {'KARAKOY'}
EXCLUDED = 'excluded'

# Plan taxonomy (research plan v3, section 4.1). 'unknown' rows, which include
# every Sabancı 'room' (office or teaching room cannot be told from the name),
# need manual verification.
PLAN_TYPE = {'classroom': 'classroom', 'lecture_theatre': 'classroom', 'cafe': 'cafe', 'library': 'library',
             'residence': 'residence', 'corridor': 'circulation', 'stairs': 'circulation', 'gate': 'circulation',
             'courtyard': 'circulation', 'outdoor': 'circulation', 'parking': 'circulation'}


# Sabancı router-name vocabulary beyond parse_ap_name, for APs it leaves unknown (proposal; check by hand).
NAME_TOKENS = [
    (('helpdesk', 'netsys', 'sys_room', 'bm_web', 'it_dizustu', 'depo', 'marangozhane', 'machine_shop',
      'baraka', 'elektrik', 'dinlenme', 'akbank', 'banko', 'ogrencibirligi', 'gursel', '_oda'), 'office'),
    (('ic_7/24', 'kut_20'), 'library'),
    (('simacafe',), 'cafe'),
    (('cardak', 'yesilalan', 'balkon'), 'circulation'),
]
# Usage proposal for the remaining room codes (training weeks only; fixed a priori).
CLASSROOM_MIN_ANCHORS = 2          # recurring scheduled events of >= 8 devices at the AP
OFFICE_MAX_MEDIAN_DEVICES = 4      # weekday 09-18 median devices when anyone is present
OFFICE_MIN_DAYS = 4                # weekdays with presence


def building_of(name, prefix_building):
    """Building alias after '@'; '-' falls back to the alias most used by APs with the same prefix."""
    alias = name.rsplit('@', 1)[1] if '@' in name else '-'
    if alias not in ('-', ''):
        return alias
    return prefix_building.get(name.split('_')[0].upper(), name.split('_')[0])


def floor_of(name):
    core = name.split('@')[0]
    m = re.search(r'_Kat([0-9A-Z]+)', core, re.I)
    if m:
        return m[1].upper()
    m = re.search(r'_(?:[A-Z]_)?([GLF])(\d{2,3})', core)
    if m:
        return m[1]
    m = re.search(r'_([0-9])\d{2,3}[A-Z]?(?:_|$)', core)
    return m[1] if m else ''


def zone_of(row, building):
    """Coarser area of one AP (Sabancı proposal): residence block floor, library floor, building corridors,
    building office floor; classrooms and cafes stay their own place."""
    name, kind = row['ap_name'], row['place_type']
    floor = floor_of(name)
    if kind == 'residence':
        parts = name.split('@')[0].split('_')
        block = parts[1] if len(parts) > 1 else ''
        return f'{building}-{block}-{floor or "?"}-residence'
    if kind == 'library':
        return f'{building}-{floor or "?"}-library'
    if kind == 'circulation':
        return f'{building}-circulation'
    if kind in ('office', 'unknown'):
        return f'{building}-{floor or "?"}-{kind}'
    return row['place_id']


def name_token_type(name):
    lower = name.split('@')[0].lower()
    for tokens, kind in NAME_TOKENS:
        if any(t in lower for t in tokens):
            return kind
    return None


def usage_type(name, anchors_at, occupancy):
    """Proposal for a room AP from training-week usage, or None."""
    if anchors_at.get(name, 0) >= CLASSROOM_MIN_ANCHORS:
        return 'classroom'
    bins = occupancy.get(name, {})
    day = 288
    daytime = [n for t, n in bins.items() if t // day < 5 and 9 * 12 <= t % day < 18 * 12 and n > 0]
    days = {t // day for t, n in bins.items() if t // day < 5 and n > 0}
    if daytime and len(days) >= OFFICE_MIN_DAYS and statistics.median(daytime) <= OFFICE_MAX_MEDIAN_DEVICES:
        return 'office'
    return None


def refine(rows, anchors=None, occupancy=None):
    """Add type_source, building and zone; type unknown APs by name tokens, then (if given) by usage."""
    prefix = defaultdict(Counter)
    for r in rows:
        alias = r['ap_name'].rsplit('@', 1)[1] if '@' in r['ap_name'] else '-'
        if alias not in ('-', ''):
            prefix[r['ap_name'].split('_')[0].upper()][alias] += 1
    prefix_building = {k: c.most_common(1)[0][0] for k, c in prefix.items()}
    anchors_at = Counter(a['place'] for a in anchors or [])
    for r in rows:
        r.setdefault('type_source', 'name' if r['place_type'] != 'unknown' else '')
        if r['place_type'] == 'unknown':
            kind = name_token_type(r['ap_name'])
            if kind:
                r['place_type'], r['type_source'] = kind, 'name_token'
            elif occupancy is not None and r['source_type'] == 'room':
                kind = usage_type(r['ap_name'], anchors_at, occupancy)
                if kind:
                    r['place_type'], r['type_source'] = kind, 'usage'
        r['building'] = building_of(r['ap_name'], prefix_building)
        r['zone'] = zone_of(r, r['building']) if r['place_type'] != EXCLUDED else r['place_id']
    return rows


def own_place(name):
    """An AP missing from the table: its own place, type unknown."""
    return name, 'unknown', name.split('@')[0]


def propose(ap_names):
    """Rows for a Sabancı-style table from router names."""
    rows = []
    for name in sorted(set(ap_names)):
        info = parse_ap_name(name)
        kind = PLAN_TYPE.get(info['place_type'], 'unknown')
        if info['building'] in EXCLUDED_BUILDINGS:
            rows.append({'ap_name': name, 'place_id': name, 'place_type': EXCLUDED, 'label': name.split('@')[0],
                         'rule': 'off_campus', 'source_type': info['place_type']})
            continue
        if info['room'] and info['label'] == f"{info['building']} {info['room']}":
            place, label, rule = info['id'], info['label'], 'room_code'
        else:
            place, _, label = own_place(name)
            rule = 'own_ap'
        rows.append({'ap_name': name, 'place_id': place, 'place_type': kind, 'label': label, 'rule': rule,
                     'source_type': info['place_type']})
    return rows


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, COLUMNS)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: (r['place_id'], r['ap_name'])))


def read_levels(path):
    """{ap_name: {'place': place_id, 'zone': zone, 'building': building}}; old tables fall back to place_id."""
    with Path(path).expanduser().open(encoding='utf-8', newline='') as handle:
        return {r['ap_name']: {'place': r['place_id'], 'zone': r.get('zone') or r['place_id'],
                               'building': r.get('building') or r['place_id']}
                for r in csv.DictReader(handle)}


def read(path):
    """{ap_name: (place_id, place_type, label)}."""
    with Path(path).expanduser().open(encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        missing = set(COLUMNS[:4]) - set(reader.fieldnames or [])
        if missing:
            raise SystemExit(f'place map {path} lacks columns {sorted(missing)}')
        return {r['ap_name']: (r['place_id'], r['place_type'] or 'unknown', r['label'] or r['place_id'])
                for r in reader}


def drop_excluded(by_week, table):
    """Remove sessions at APs whose table type is 'excluded'. Returns (by_week, removed sessions)."""
    if not table:
        return by_week, 0
    out, removed = {}, 0
    for w, by_device in by_week.items():
        week = {}
        for dev, intervals in by_device.items():
            kept = {iv for iv in intervals if table.get(iv[2], ('', ''))[1] != EXCLUDED}
            removed += len(intervals) - len(kept)
            if kept:
                week[dev] = kept
        out[w] = week
    return out, removed


def router_names(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return {row['router_name'] for row in csv.DictReader(handle)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--input', type=lambda p: Path(p).expanduser(), required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--anchors', type=Path, help='cohorts.py --anchors-out of training weeks (usage proposal)')
    parser.add_argument('--occupancy', type=Path, help='episodes.py --occupancy-out of a training week (usage proposal)')
    args = parser.parse_args()
    anchors = json.load(gzip.open(args.anchors, 'rt')) if args.anchors else None
    occupancy = None
    if args.occupancy:
        with gzip.open(args.occupancy, 'rt') as handle:
            occupancy = {ap: dict(map(tuple, rows)) for ap, rows in json.load(handle)['occupancy'].items()}
    rows = refine(propose(router_names(args.input)), anchors, occupancy)
    write(args.output, rows)
    groups = defaultdict(list)
    for r in rows:
        groups[r['place_id']].append(r['ap_name'])
    shared = {p: names for p, names in groups.items() if len(names) > 1}
    zones = {r['zone'] for r in rows if r['place_type'] != EXCLUDED}
    print(f'types: {dict(Counter(r["place_type"] for r in rows))}')
    print(f'type sources: {dict(Counter(r["type_source"] for r in rows))}')
    print(f'{len(zones)} zones, {len({r["building"] for r in rows})} buildings')
    print(f'{len(rows)} APs -> {len(groups)} places; {len(shared)} places have several APs:')
    for p, names in sorted(shared.items()):
        print(f'  {p}: {", ".join(names)}')


if __name__ == '__main__':
    main()
