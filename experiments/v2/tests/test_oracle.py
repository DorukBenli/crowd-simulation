import unittest
from experiments.v2.oracle import generation_bundle


class OracleTests(unittest.TestCase):
    def test_generation_keeps_masked_observation_and_scene(self):
        oracle = {'scene': 'oracle scene', 'ap_weights_by_place': 'oracle sensor',
                  'group_model': 'oracle support', 'templates': 'oracle templates', 'bundle_key': 'oracle'}
        masked = {'scene': 'masked scene', 'ap_weights_by_place': 'masked sensor', 'group_model': 'masked support'}
        result = generation_bundle(oracle, masked)
        assert result == {**oracle, **masked}
        assert oracle['scene'] == 'oracle scene'
