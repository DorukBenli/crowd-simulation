"""AP -> place table: the only venue-specific input of the cohort stage.

The table is a CSV with columns

    ap_name, place_id, place_type, label, rule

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
import sys
from collections import defaultdict
from pathlib import Path

import build_graph as bg

sys.path.insert(0, str(bg.ROOT / 'implementation' / 'social-behavior-library'))
try:
    from social_behaviors.campus_places import parse_ap_name   # Sabancı router-name rules, proposal only
finally:
    sys.path.pop(0)

COLUMNS = ['ap_name', 'place_id', 'place_type', 'label', 'rule', 'source_type']

# Sabancı APs outside the Tuzla campus (Karaköy building): out of scope.
EXCLUDED_BUILDINGS = {'KARAKOY'}
EXCLUDED = 'excluded'

# Plan taxonomy (research plan v3, section 4.1). 'unknown' rows, which include
# every Sabancı 'room' (office or teaching room cannot be told from the name),
# need manual verification.
PLAN_TYPE = {'classroom': 'classroom', 'lecture_theatre': 'classroom', 'cafe': 'cafe', 'library': 'library',
             'residence': 'residence', 'corridor': 'circulation', 'stairs': 'circulation', 'gate': 'circulation',
             'courtyard': 'circulation', 'outdoor': 'circulation', 'parking': 'circulation'}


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
    args = parser.parse_args()
    rows = propose(router_names(args.input))
    write(args.output, rows)
    groups = defaultdict(list)
    for r in rows:
        groups[r['place_id']].append(r['ap_name'])
    shared = {p: names for p, names in groups.items() if len(names) > 1}
    print(f'{len(rows)} APs -> {len(groups)} places; {len(shared)} places have several APs:')
    for p, names in sorted(shared.items()):
        print(f'  {p}: {", ".join(names)}')


if __name__ == '__main__':
    main()
