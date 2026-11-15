from copy import deepcopy
import gzip
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from social_behaviors.campus import academic_candidates, render_campus, semantic_metrics, verify_semantic_reuse
from social_behaviors.campus_assets import compile_agent, semantic_asset, validate_semantic_asset
from social_behaviors.campus_places import parse_ap_name, resolve_places, schematic_layout
from social_behaviors.evidence import fingerprint, read_json
from social_behaviors.pattern_data import file_hash
from test_patterns import sample_asset

ROOT = Path(__file__).parent
SOURCE_ROUTE = ['private-ap-a', 'private-ap-b', 'private-ap-a']


def semantic_fixture(same_room=False):
    a = parse_ap_name('FENS_L045_AP1_aa:bb@FENS' if same_room else 'FENS_1002_aa:bb@FENS')
    b = parse_ap_name('FENS_L045_AP2_aa:bc@FENS' if same_room else 'FASS_1086_aa:bc@FASS')
    resolved = {'places': {a['id']: a, b['id']: b},
                'ap_map': {'private-ap-a': a['id'], 'private-ap-b': b['id']}, 'provenance': {'test': True}}
    return semantic_asset(sample_asset(), SOURCE_ROUTE, resolved)


class CampusTests(unittest.TestCase):
    def test_predeclared_parser_fixtures(self):
        fixtures = read_json(ROOT / 'examples/place-parser-fixtures.json')
        for name, building, room, kind, label in fixtures['cases']:
            with self.subTest(name=name):
                place = parse_ap_name(name)
                self.assertEqual([place[k] for k in ('building', 'room', 'place_type', 'label')],
                                 [building, room, kind, label])
                self.assertNotIn('@', place['label'])
                self.assertNotIn(':', place['label'])

    def test_classroom_convention_is_explicit_and_optional(self):
        name = 'FASS_1086_aa:bb@FASS'
        a, b = parse_ap_name(name), parse_ap_name(name, False)
        self.assertEqual(a['id'], b['id'])
        self.assertEqual(b['place_type'], 'room')
        self.assertTrue(a['type_source'].startswith('user_convention'))
        self.assertEqual(parse_ap_name('FMAN_1086_aa:bb@FMAN')['place_type'], 'room')

    def test_only_equal_room_instances_merge(self):
        a = parse_ap_name('FASS_G062_1_aa:bb@FASS')
        b = parse_ap_name('FASS_G062_2_aa:bc@FASS')
        c = parse_ap_name('FASS_G063_1_aa:bd@FASS')
        d = parse_ap_name('FASS_G062_koridor_aa:be@FASS')
        self.assertEqual(a['id'], b['id'])
        self.assertNotEqual(a['id'], c['id'])
        self.assertNotEqual(a['id'], d['id'])

    def test_encoding_is_flagged_not_invented(self):
        place = parse_ap_name('Unknown_Bad\ufffdroom_aa:bb@-')
        self.assertTrue(place['encoding_warning'])
        self.assertEqual(place['place_type'], 'unknown')

    def test_resolver_integrity_overrides_and_duplicates(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'access_points.jsonl.gz'
            with gzip.open(path, 'wt') as f:
                for id, name in [('a', 'FASS_2199_aa:bb@FASS'), ('b', 'FASS_2199_aa:bc@FASS')]:
                    f.write(json.dumps({'id': id, 'name': name}) + '\n')
            dataset = SimpleNamespace(path=Path(tmp), manifest={'staging': {'catalogs': {'access_points.jsonl.gz':
                {'sha256': file_hash(path), 'bytes': path.stat().st_size, 'rows': 2}}}})
            plain = resolve_places(dataset)
            self.assertEqual(len(plain['places']), 1)
            override = {'places': {'fass-2199': {'place_type': 'office', 'evidence': 'Synthetic room inventory'}}}
            changed = resolve_places(dataset, override)
            self.assertEqual(changed['places']['fass-2199']['type_source'], 'user_override')
            self.assertEqual(changed['places']['fass-2199']['place_type'], 'office')
            with self.assertRaises(ValueError):
                resolve_places(dataset, {'places': {'fass-2199': {'place_type': 'office'}}})
            path.write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError, 'integrity'):
                resolve_places(dataset)

    def test_source_mapping_mismatch_rejected(self):
        asset = semantic_fixture()
        fake = {'places': asset['places'], 'ap_map': {}, 'provenance': {}}
        with self.assertRaisesRegex(ValueError, 'Source index'):
            semantic_asset(sample_asset(), ['wrong', 'index', 'wrong'], fake)

    def test_overlay_preserves_evidence_and_hash(self):
        asset = semantic_fixture()
        self.assertEqual(asset['movement'], sample_asset())
        validate_semantic_asset(json.loads(json.dumps(asset)))
        self.assertEqual(asset['semantics']['code'], 'classroom_transfer')
        asset['semantics']['label'] = 'Verified professor'
        with self.assertRaisesRegex(ValueError, 'hash'):
            validate_semantic_asset(asset)
        asset['sha256'] = fingerprint({k: v for k, v in asset.items() if k != 'sha256'})
        with self.assertRaisesRegex(ValueError, 'Semantics'):
            validate_semantic_asset(asset)

    def test_roles_change_activity_not_evidence(self):
        asset = semantic_fixture()
        places, _ = schematic_layout(asset['places'])
        student = compile_agent(asset, places, role='student')
        professor = compile_agent(asset, places, role='professor')
        self.assertIn('Attend class', student['events'][0]['activity'])
        self.assertIn('Teach class', professor['events'][0]['activity'])
        self.assertEqual(student['end'], professor['end'])
        self.assertEqual(student['sample_index'], professor['sample_index'])
        self.assertEqual(professor['role_status'], 'assigned_scenario_role')

    def test_same_room_handoffs_have_no_travel(self):
        asset = semantic_fixture(True)
        places, _ = schematic_layout(asset['places'])
        run = compile_agent(asset, places)
        self.assertEqual(asset['semantics']['code'], 'same_place')
        self.assertEqual(len(run['events']), 1)
        self.assertEqual(run['end'], 50)
        self.assertEqual(run['suppressed_same_place_changes'], 2)
        self.assertEqual(run['events'][0]['source_steps'], [0, 1, 2])

    def test_role_duration_seed_scale_and_controls(self):
        asset = semantic_fixture()
        places, _ = schematic_layout(asset['places'])
        self.assertEqual(verify_semantic_reuse([asset], places)['instantiations'], 36)
        for kwargs in ({'role': 'unknown'}, {'time_scale': 0}, {'travel_minutes': -1}, {'sample_index': 99}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                compile_agent(asset, places, **kwargs)

    def test_schematic_layout_deterministic_and_overrides_preserved(self):
        asset = semantic_fixture()
        a = schematic_layout(asset['places'])
        self.assertEqual(a, schematic_layout(asset['places']))
        key = next(iter(asset['places']))
        asset['places'][key]['position'] = [-500, 30]
        places, layout = schematic_layout(asset['places'])
        self.assertEqual(places[key]['position'], [-500, 30])
        self.assertLess(layout['viewbox'][0], -500)

    def test_academic_selection_uses_support_and_excludes_existing(self):
        fens = parse_ap_name('FENS_1002_aa:bb@FENS')
        unknown = parse_ap_name('Other_X_aa:bc@Other')
        resolved = {'places': {p['id']: p for p in [fens, unknown]},
                    'ap_map': {'A': fens['id'], 'B': unknown['id'], 'C': unknown['id']}}
        model = {'candidates': {('A', 'B'): {'support': 100}, ('B', 'A'): {'support': 90},
                                ('A', 'C'): {'support': 19}, ('B', 'C'): {'support': 200}}}
        selected = academic_candidates(model, resolved, {('A', 'B')}, 4)
        self.assertEqual(list(selected), [('B', 'A')])

    def test_browser_compiler_matches_python(self):
        for same in (False, True):
            asset = semantic_fixture(same)
            places, _ = schematic_layout(asset['places'])
            script = 'const c=require(process.argv[1]);let s="";process.stdin.on("data",d=>s+=d);process.stdin.on("end",()=>{let v=JSON.parse(s);process.stdout.write(JSON.stringify(c.compile(v.asset,v.places,v.options)));});'
            for role in ('student', 'professor', 'staff', 'visitor'):
                expected = compile_agent(asset, places, role=role, sample_index=0, time_scale=.5, start_minute=3)
                expected.pop('seed')
                actual = subprocess.run(['node', '-e', script, str((ROOT/'social_behaviors/templates/campus-core.js').resolve())],
                    input=json.dumps({'asset': asset, 'places': places, 'options': {'role': role, 'sampleIndex': 0, 'timeScale': .5, 'start': 3}}),
                    text=True, capture_output=True, check=True)
                self.assertEqual(json.loads(actual.stdout), expected)

    def test_html_escapes_data_and_scripts_parse(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'campus.html'
            render_campus(path, {'injection': '</script><script>alert(1)</script>', 'template': '__CORE__'})
            content = path.read_text(encoding='utf-8')
            self.assertNotIn('"injection": "</script>', content)
            for i, script in enumerate(content.split('<script>')[1:]):
                js = Path(tmp) / f'{i}.js'
                js.write_text(script.split('</script>')[0], encoding='utf-8')
                subprocess.run(['node', '--check', str(js)], check=True, capture_output=True)


if __name__ == '__main__':
    unittest.main()
