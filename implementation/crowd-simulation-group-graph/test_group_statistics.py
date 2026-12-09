"""Stage G: aggregate group statistics on hand-built instances."""
import json
import unittest

import group_statistics as gs
import motifs as mo
from test_motifs import exposure_file, lecture_cafe_library, many


class StatisticsTests(unittest.TestCase):
    def setUp(self):
        self.total, _ = mo.combine_exposure([exposure_file('2016-10-24')])

    def test_kaplan_meier_quantiles(self):
        q = gs.km_quantiles([(10, True), (20, False), (30, True), (40, True)])
        self.assertEqual((q['p25'], q['p50'], q['p90']), (10, 30, 40))
        self.assertIsNone(gs.km_quantiles([(10, False)])['p50'])

    def test_core_tables(self):
        out = gs.compute(many(20), self.total, min_cell=5)
        self.assertEqual(out['instances'], 20)
        self.assertEqual(out['size_at_formation'], {'3': 1.0})
        self.assertEqual(out['lifetime_minutes']['p50'], 210)
        self.assertEqual(out['transitions']['classroom'], {'cafe': 1.0})
        self.assertEqual(out['transitions']['cafe'], {'library': 1.0})
        self.assertEqual(out['transitions']['library'], {'dissolve': 1.0})
        rates = {(r['place_type'], r['hour_band']): r for r in out['formation_rate']}
        early = sum(1 for k in range(20) if (170 + k) * 5 // 60 < 15)
        self.assertEqual(rates['classroom', '12-15']['formations'], early)

    def test_group_od(self):
        out = gs.compute(many(20), self.total, min_cell=5)
        cells = {(c['origin_type'], c['destination_type']): c for c in out['group_od']}
        cafe = [c for c in out['group_od'] if c['origin_type'] == 'classroom' and c['destination_type'] == 'cafe']
        self.assertTrue(all(c['context']['origin_scheduled'] for c in cafe))
        self.assertEqual(sum(c['support']['transitions'] for c in cafe), 20)
        self.assertTrue(all(c['group_size'] == {'3': 1.0} for c in cafe))
        lib = [c for c in out['group_od'] if c['destination_type'] == 'library']
        self.assertTrue(all(c['group_size'] == {'2': 1.0} for c in lib))       # the two who moved on
        self.assertTrue(all(c['continuation'] == {'dissolves': 1.0} for c in lib))
        self.assertTrue(cells)

    def test_membership_and_participation(self):
        out = gs.compute(many(20), self.total, min_cell=5)
        self.assertGreater(out['membership_change']['cafe']['leaves_per_member_hour'], 0)
        self.assertEqual(out['membership_change']['library']['leaves_per_member_hour'], 0)
        share = [p for p in out['participation'] if p['place_type'] == 'classroom' and p['hour_band'] == '12-15']
        self.assertTrue(share and 0 < share[0]['share_in_groups'] <= 1)

    def test_small_cells_are_suppressed_and_no_ids_leak(self):
        out = gs.compute(many(20), self.total)              # default floor 20
        self.assertGreater(sum(out['suppressed_cells'].values()), 0)
        text = json.dumps(out)
        for secret in ('k0a', 'FENS-1054', 'UC-cafe', 'IC-lib', '_keys', 'place_id'):
            self.assertNotIn(secret, text)

    def test_sequence_frequencies(self):
        out = gs.compute(many(20), self.total, min_cell=5)
        [seq] = out['sequence_frequencies']
        self.assertEqual(seq['key']['place_types'], ['classroom', 'cafe', 'library'])
        self.assertEqual(seq['share'], 1.0)


if __name__ == '__main__':
    unittest.main()
