"""Place table: building, zone, floor and type proposals; older tables still load."""
import csv
import tempfile
import unittest
from pathlib import Path

import place_map as pm


def row(name, kind, source='room'):
    return {'ap_name': name, 'place_id': name, 'place_type': kind, 'label': name, 'rule': 'own_ap',
            'source_type': source}


class PlaceMapTests(unittest.TestCase):
    def test_floor_of(self):
        self.assertEqual(pm.floor_of('Yurt_A1_Kat1_AP1_f8:27@-'), '1')
        self.assertEqual(pm.floor_of('Yurt_B3_KatG_AP2_aa:bb@-'), 'G')
        self.assertEqual(pm.floor_of('Yurt_G_G03_0a:6a@Yurt'), 'G')
        self.assertEqual(pm.floor_of('FMAN_2054_15:88@-'), '2')
        self.assertEqual(pm.floor_of('FENS_L021_93:5d@FENS'), 'L')
        self.assertEqual(pm.floor_of('SGM_27:ec@SGM'), '')

    def test_residence_floor_is_one_zone_and_classrooms_stay_rooms(self):
        rows = pm.refine([row('Yurt_A1_Kat1_AP1_f8:27@-', 'residence', 'unknown'),
                          row('Yurt_A1_Kat1_AP2_5d:dc@-', 'residence', 'unknown'),
                          row('Yurt_A1_Kat2_AP1_f8:37@-', 'residence', 'unknown'),
                          row('Yurt_Cafe1_35:f7@Yurt', 'cafe', 'cafe'),
                          row('FASS_1006_33:ab@FASS', 'classroom', 'classroom'),
                          row('FASS_1015_3c:1c@FASS', 'classroom', 'classroom')])
        zone = {r['ap_name']: r['zone'] for r in rows}
        self.assertEqual(zone['Yurt_A1_Kat1_AP1_f8:27@-'], zone['Yurt_A1_Kat1_AP2_5d:dc@-'])
        self.assertNotEqual(zone['Yurt_A1_Kat1_AP1_f8:27@-'], zone['Yurt_A1_Kat2_AP1_f8:37@-'])
        self.assertNotEqual(zone['FASS_1006_33:ab@FASS'], zone['FASS_1015_3c:1c@FASS'])
        self.assertEqual({r['building'] for r in rows if r['ap_name'].startswith('Yurt')}, {'Yurt'})  # '-' falls back

    def test_name_tokens_and_usage_proposals_are_marked(self):
        occupancy = {'FMAN_1014_34:9b@FMAN': {d * 288 + 120 + k: 2 for d in range(5) for k in range(10)},
                     'LC_G016_8c:27@UM': {d * 288 + 120: 30 for d in range(5)}}
        anchors = [{'place': 'FENS_G035_Gecici_7b:99@-'}] * 2
        rows = pm.refine([row('BM_IT_HelpDesk_8e:a1@Kütüphane', 'unknown', 'unknown'),
                          row('FMAN_1014_34:9b@FMAN', 'unknown'), row('LC_G016_8c:27@UM', 'unknown'),
                          row('FENS_G035_Gecici_7b:99@-', 'unknown')], anchors, occupancy)
        got = {r['ap_name'].split('_')[0]: (r['place_type'], r['type_source']) for r in rows}
        self.assertEqual(got['BM'], ('office', 'name_token'))
        self.assertEqual(got['FMAN'], ('office', 'usage'))          # small, steady, every weekday
        self.assertEqual(got['LC'], ('unknown', ''))                 # busy but no recurring events
        self.assertEqual(got['FENS'], ('classroom', 'usage'))        # recurring scheduled events

    def test_old_tables_still_load_with_levels_equal_to_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'old.csv'
            with path.open('w', newline='') as f:
                w = csv.DictWriter(f, ['ap_name', 'place_id', 'place_type', 'label', 'rule', 'source_type'])
                w.writeheader()
                w.writerow(row('A_1@X', 'cafe'))
            self.assertEqual(pm.read_levels(path), {'A_1@X': {'place': 'A_1@X', 'zone': 'A_1@X',
                                                              'building': 'A_1@X'}})
            self.assertEqual(pm.read(path)['A_1@X'][1], 'cafe')


if __name__ == '__main__':
    unittest.main()
