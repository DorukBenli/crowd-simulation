"""Behavior invariants, sparse evidence, geometry and schedule regression tests."""
import json
import random
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from evidence import (fit_graph, read_json, size_band, support, transition_distribution,
                      validate_model, write_new)
from library import (OPERATIONS, ROOT, catalog_query, initial_world, load_catalog,
                     validate_config)
from planner import apply_transition, candidate, generate, proposals, validate_plan


def graph_fixture():
    memberships = [['a', 'b'], ['a', 'b'], ['a', 'b', 'c'], ['a', 'b'], ['a', 'b', 'c'], ['a', 'b']]
    categories = ['standing_gathering'] * 6
    categories[3], categories[5] = 'unclassified', 'walking_gathering'
    nodes, edges = [], []
    for i, members in enumerate(memberships):
        start = 480 + 30 * i
        nodes.append({'id': f'n{i}', 'size': len(members), 'members': members,
                      'category': categories[i], 'method': 'recurrence', 'week': '2016-11-07',
                      'start': f'2016-11-07T{start // 60:02d}:{start % 60:02d}:00',
                      'end': f'2016-11-07T{(start + 30) // 60:02d}:{(start + 30) % 60:02d}:00'})
    for i, category in enumerate(['continuation', 'merging', 'membership_change', 'merging', 'dispersing']):
        left, right = set(memberships[i]), set(memberships[i + 1])
        edges.append({'source': f'n{i}', 'target': f'n{i+1}', 'category': category, 'method': 'recurrence',
                      'added_members': sorted(right - left), 'removed_members': sorted(left - right)})
    return {'schema_version': 1, 'graph_type': 'behavior', 'method': 'recurrence',
            'nodes': nodes, 'edges': edges, 'counts': {'nodes': 6, 'edges': 5}}


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.graph = graph_fixture()
        self.catalog = load_catalog()
        self.bands = self.catalog['size_bands']

    def test_size_boundaries(self):
        self.assertEqual([size_band(n, self.bands) for n in (2, 3, 4, 6, 7, 50)],
                         ['small', 'small', 'medium', 'medium', 'large', 'large'])
        with self.assertRaises(ValueError):
            size_band(1, self.bands)

    def test_fit_preserves_unknown_and_does_not_infer_missing_end(self):
        model = fit_graph(self.graph)
        validate_model(model)
        self.assertEqual(model['counts']['nodes'], 6)
        self.assertEqual(model['counts']['edges'], 5)
        self.assertEqual(model['counts']['node_categories']['unclassified'], 1)
        self.assertEqual(model['counts']['edge_categories']['membership_change'], 1)
        self.assertEqual(model['tables']['*|*']['transition_proxies'], {'socialize': 1, 'join': 2, 'leave': 1})
        self.assertNotIn('disperse', model['tables']['*|*']['transition_proxies'])
        self.assertNotIn('"members":', json.dumps(model))
        self.assertNotIn('"a"', json.dumps(model))

    def test_cutoff_excludes_straddling_windows_and_their_links(self):
        model = fit_graph(self.graph, before='2016-11-07T09:00:00')
        self.assertEqual((model['counts']['nodes'], model['counts']['edges']), (2, 1))
        self.assertEqual(fit_graph(self.graph, before='2016-11-07T08:45:00')['counts']['nodes'], 1)
        with self.assertRaises(ValueError):
            fit_graph(self.graph, before='2016-11-07T08:00:00')

    def test_large_group_support_is_not_borrowed(self):
        model = fit_graph(self.graph)
        card = next(c for c in self.catalog['behaviors'] if c['id'] == 'socialize')
        evidence = support(model, card, 8, 480, self.bands)
        self.assertEqual(evidence['backoff'], 'no_size_support')
        self.assertEqual(evidence['count'], 0)
        small = support(model, card, 2, 60, self.bands)
        self.assertEqual(small['backoff'], 'size_only')
        self.assertEqual(small['count'], 4)

    def test_no_proxy_for_two_group_merge(self):
        card = next(c for c in self.catalog['behaviors'] if c['id'] == 'merge')
        self.assertEqual(support(fit_graph(self.graph), card, 4, 480, self.bands)['status'], 'authored_only')

    def test_transition_numerator_uses_same_row_as_denominator(self):
        model = fit_graph(self.graph)
        row = model['tables']['small|4']
        row['transition_proxies'] = {}
        self.assertEqual(transition_distribution(model, 'small', 480), ({}, sum(row['edges'].values())))

    def test_malformed_graphs_fail(self):
        changes = [lambda g: g['nodes'][0].update(method='movement'),
                   lambda g: g['nodes'][0].update(size=3),
                   lambda g: g['edges'][0].update(target='missing'),
                   lambda g: g['edges'][0].update(added_members=['ghost']),
                   lambda g: g['nodes'][0].update(category='talking')]
        for change in changes:
            with self.subTest(change=change):
                graph = deepcopy(self.graph)
                change(graph)
                with self.assertRaises(ValueError):
                    fit_graph(graph)

    def test_json_rejects_nonfinite_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'bad.json'
            for text in ('{"x":NaN}', '{"x":1,"x":2}'):
                path.write_text(text)
                with self.assertRaises(ValueError):
                    read_json(path)


class BehaviorTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog()
        self.cards = {c['id']: c for c in self.catalog['behaviors']}
        self.config = read_json(ROOT / 'examples/campus.json')
        self.model = fit_graph(graph_fixture())

    def world(self):
        agents = {m: 'z' for m in 'abcdefghij'}
        groups = {'g1': {'zone': 'z', 'members': list('abcd'), 'last_behavior': 'socialize'},
                  'g2': {'zone': 'z', 'members': list('ef'), 'last_behavior': 'socialize'}}
        return agents, groups

    def test_all_eight_effects_preserve_population_and_exclusive_membership(self):
        cases = [
            ('meet', 'gh', [], ['gh']),
            ('socialize', 'abcd', ['g1'], ['abcd']),
            ('join', 'abcdg', ['g1'], ['abcdg']),
            ('leave', 'abcd', ['g1'], ['abc']),
            ('split', 'abcd', ['g1'], ['ab', 'cd']),
            ('merge', 'abcdef', ['g1', 'g2'], ['abcdef']),
            ('walk_together', 'abcd', ['g1'], ['abcd']),
            ('disperse', 'abcd', ['g1'], [])]
        for op, members, sources, results in cases:
            with self.subTest(operation=op):
                agents, groups = self.world()
                item = candidate(op, 'z', list(members), sources, [list(r) for r in results], len(members))
                apply_transition(groups, agents, item, 'test', self.cards)
                roster = [m for g in groups.values() for m in g['members']]
                self.assertEqual(len(roster), len(set(roster)))
                self.assertTrue(set(roster) <= set(agents))
                self.assertEqual(len(agents), 10)

    def test_invalid_split_merge_and_concurrent_ownership_rejected(self):
        cases = [candidate('split', 'z', list('abcd'), ['g1'], [list('ab'), list('bd')], 4),
                 candidate('merge', 'z', list('abcde'), ['g1', 'g2'], [list('abcde')], 5),
                 candidate('meet', 'z', list('ag'), [], [list('ag')], 2),
                 candidate('leave', 'z', list('abcd'), ['g1'], [list('ab')], 4)]
        for item in cases:
            agents, groups = self.world()
            original = deepcopy(groups)
            with self.assertRaises(ValueError):
                apply_transition(groups, agents, item, 'test', self.cards)
            self.assertEqual(groups, original)

    def test_state_transition_guard(self):
        agents, groups = self.world()
        groups['g1']['last_behavior'] = 'meet'
        with self.assertRaises(ValueError):
            apply_transition(groups, agents, candidate('split', 'z', list('abcd'), ['g1'], [list('ab'), list('cd')], 4), 'test', self.cards)

    def test_geometry_retrieval_explains_ineligible_behavior(self):
        compact = read_json(ROOT / 'examples/compact.json')
        cards = catalog_query(self.catalog, compact, self.model, minute=240, size=4)['cards']
        walking = next(c for c in cards if c['behavior'] == 'walk_together' and c['zone'] == 'courtyard')
        self.assertFalse(walking['applicable_context'])
        self.assertIn('insufficient_width', walking['reasons'])
        small_meet = catalog_query(self.catalog, compact, self.model, minute=240, size=2)['cards'][0]
        self.assertTrue(small_meet['applicable_context'])

    def test_seed_reproducibility_and_diversity(self):
        a = generate(self.config, self.catalog, self.model, 7)
        self.assertEqual(a, generate(self.config, self.catalog, self.model, 7))
        self.assertNotEqual(a['events'], generate(self.config, self.catalog, self.model, 19)['events'])
        self.assertTrue(validate_plan(a, self.config, self.catalog, self.model)['valid'])

    def test_query_join_uses_source_size_and_honors_disabled_size_class(self):
        config = deepcopy(self.config)
        config['parameters']['size_weights']['medium'] = 0
        cards = catalog_query(self.catalog, config, self.model, size=4)['cards']
        card = next(c for c in cards if c['behavior'] == 'join')
        self.assertEqual(card['evidence_conditioning_size'], 3)
        self.assertEqual(card['evidence']['size_class'], 'small')
        self.assertIn('disabled_size_class', card['reasons'])

    def test_generated_events_respect_all_budgets_across_seeds(self):
        for filename in ('campus.json', 'compact.json'):
            config = read_json(ROOT / 'examples' / filename)
            for seed in range(12):
                with self.subTest(config=filename, seed=seed):
                    plan = generate(config, self.catalog, self.model, seed)
                    self.assertEqual(validate_plan(plan, config, self.catalog, self.model)['population'], 24)
                    for interval in plan['intervals']:
                        self.assertEqual(sum(interval['participants_by_size_class'].values()), interval['participating_people'])

    def test_24_hours_crosses_midnight_and_respects_schedule_gaps(self):
        config = deepcopy(self.config)
        config['clock'] = {'start_minute': 1200, 'horizon_minutes': 1440, 'step_minutes': 30}
        config['schedule'] = [dict(config['schedule'][0], start_minute=17, end_minute=103),
                              dict(config['schedule'][0], start_minute=600, end_minute=1440)]
        plan = generate(config, self.catalog, self.model, 7)
        self.assertEqual(plan['intervals'][-1]['clock_end'], 'day+1 20:00')
        self.assertTrue(all((17 <= e['start_minute'] < e['end_minute'] <= 103) or
                            (600 <= e['start_minute'] < e['end_minute'] <= 1440) for e in plan['events']))
        self.assertEqual(plan['intervals'][0]['participating_people'], 0)

    def test_no_schedule_and_zero_social_area_are_valid_empty_plans(self):
        config = deepcopy(self.config)
        config['schedule'] = []
        self.assertEqual(generate(config, self.catalog)['summary']['event_count'], 0)
        config = deepcopy(self.config)
        for zone in config['zones']:
            zone['social_area_m2'] = 0
        self.assertEqual(generate(config, self.catalog)['summary']['event_count'], 0)

    def test_fit_smaller_meet_when_larger_size_does_not_fit(self):
        config = deepcopy(self.config)
        config['initial_groups'] = []
        config['zones'][0]['social_area_m2'] = 3
        config['zones'][1]['social_area_m2'] = 0
        config['parameters']['behavior_weights'] = {op: int(op == 'meet') for op in OPERATIONS}
        plan = generate(config, self.catalog, seed=7)
        self.assertEqual(len(plan['events'][0]['participants']), 2)

    def test_candidate_count_is_bounded(self):
        agents, groups = initial_world(self.config)
        self.config['parameters']['candidates_per_behavior'] = 1
        items, _ = proposals(groups, agents, self.config, self.catalog, self.config['schedule'][0],
                              0, 30, set(), {}, 12, random.Random(7), self.model)
        self.assertLessEqual(len(items), 8)

    def test_hard_disabled_behavior_stays_disabled_at_full_evidence_strength(self):
        config = deepcopy(self.config)
        config['parameters']['evidence_strength'] = 1
        config['parameters']['behavior_weights']['socialize'] = 0
        plan = generate(config, self.catalog, self.model, 7)
        self.assertNotIn('socialize', plan['summary']['event_counts'])

    def test_large_authored_group_is_explicitly_unsupported(self):
        config = deepcopy(self.config)
        config['initial_groups'] = [{'zone': 'courtyard', 'size': 8}]
        config['parameters']['behavior_weights'] = {op: int(op == 'socialize') for op in OPERATIONS}
        plan = generate(config, self.catalog, self.model, 7)
        self.assertGreater(len(plan['events']), 0)
        self.assertTrue(all(e['evidence']['status'] == 'unsupported_in_selected_data' for e in plan['events']))

    def test_duration_tuning_changes_duration_not_membership_randomness(self):
        config = deepcopy(self.config)
        config['parameters']['duration_scale'] = 0.5
        a, b = generate(self.config, self.catalog, seed=7), generate(config, self.catalog, seed=7)
        self.assertEqual([e['participants'] for e in a['events']], [e['participants'] for e in b['events']])
        self.assertAlmostEqual(b['summary']['participant_minutes'], a['summary']['participant_minutes'] / 2, places=3)

    def test_bad_configs_fail_early(self):
        changes = [lambda c: c.update(typo=1),
                   lambda c: c['clock'].update(horizon_minutes=True),
                   lambda c: c['zones'][0].update(capacity=1),
                   lambda c: c['schedule'][1].update(start_minute=200),
                   lambda c: c['parameters'].update(evidence_strength=float('nan')),
                   lambda c: c['parameters']['behavior_weights'].update(mete=1)]
        for change in changes:
            config = deepcopy(self.config)
            change(config)
            with self.assertRaises(ValueError):
                validate_config(config, self.catalog)

    def test_evidence_bands_must_match_config(self):
        config = deepcopy(self.config)
        config['size_bands']['small_max'] = 2
        with self.assertRaises(ValueError):
            generate(config, self.catalog, self.model)

    def test_plan_validator_rejects_timing_roster_claim_and_summary_tampering(self):
        base = generate(self.config, self.catalog, self.model, 7)
        changes = [lambda p: p['events'][0].update(end_minute=9999),
                   lambda p: p['events'][0]['participants'].append('ghost'),
                   lambda p: p['events'][0].update(semantic_status='observed_conversation'),
                   lambda p: p['intervals'][0].update(participating_people=0),
                   lambda p: p['summary'].update(event_count=0),
                   lambda p: p['events'][0]['evidence'].update(count=999999)]
        for change in changes:
            plan = deepcopy(base)
            change(plan)
            with self.assertRaises(ValueError):
                validate_plan(plan, self.config, self.catalog, self.model)

    def test_cli_smoke_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'plan.json'
            command = [sys.executable, str(ROOT / 'behavior_cli.py'), 'generate', '--output', str(path)]
            completed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            content = path.read_bytes()
            self.assertTrue(validate_plan(read_json(path), self.config, self.catalog)['valid'])
            completed = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn('already exists', completed.stderr)
            self.assertEqual(path.read_bytes(), content)
            with self.assertRaises(FileExistsError):
                write_new(path, {})


if __name__ == '__main__':
    unittest.main()
