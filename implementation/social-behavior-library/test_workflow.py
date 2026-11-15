"""Workflow contracts, adversarial responses, budget recovery and controls."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from social_behaviors import BehaviorAsset, BehaviorLibrary, example_config
from social_behaviors.demo import synthetic_cases
from social_behaviors.features import metric_record
from social_behaviors.llm import BudgetExceeded, SemanticAPIError, SemanticClient
from social_behaviors.motion import build_motion_asset, simulate, vary_asset, validate_motion_asset
from social_behaviors.semantics import baseline, public_record


class FakeClient:
    def __init__(self, response=None, error=None):
        self.response,self.error,self.calls=response,error,[]
        self.responses=self
    def create(self,**kwargs):
        self.calls.append(kwargs)
        if self.error: raise self.error
        return self.response


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.cases=synthetic_cases()
        self.record=metric_record(self.cases[3]['data'])

    def response(self,change=None,status='completed'):
        result={'interpretations':[baseline(self.record)]}
        if change: change(result)
        return SimpleNamespace(status=status,output_text=json.dumps(result),usage=SimpleNamespace(input_tokens=100,output_tokens=100))

    def test_facade_roundtrip_and_isolation(self):
        config=example_config(); library=BehaviorLibrary(); asset=library.asset(config)
        expected=asset.generate(seed=7)
        config['population']=999
        snapshot=asset.config; snapshot['population']=3
        self.assertEqual(expected,asset.generate(seed=7))
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'asset.json'; asset.save(path)
            self.assertEqual(expected,BehaviorAsset.load(path).generate(seed=7))
            with self.assertRaises(FileExistsError): asset.save(path)
        corrupt=asset.to_dict(); corrupt['config']['population']=999
        with self.assertRaises(ValueError): BehaviorAsset.from_dict(corrupt)

    def test_asset_version_rejected(self):
        value=BehaviorLibrary().asset(example_config()).to_dict(); value['schema_version']=2
        with self.assertRaises(ValueError): BehaviorAsset.from_dict(value)

    def test_queries_do_not_mutate_catalog(self):
        library=BehaviorLibrary(); before=library.catalog
        result=library.query(example_config()); result['cards'][0]['duration_minutes'][0]=999
        self.assertEqual(before,library.catalog)

    def test_metric_contract_and_group_pairs(self):
        self.assertEqual(self.record['group_analysis']['pairs'],[[0,1],[0,2],[1,2]])
        data=deepcopy(self.cases[3]['data']); data['tracks'][0]['samples'][1][0]=0
        with self.assertRaises(ValueError): metric_record(data)
        data=deepcopy(self.cases[3]['data']); data['units']='pixels'
        with self.assertRaises(ValueError): metric_record(data)

    def test_privacy_projection_discards_identifiers(self):
        record=deepcopy(self.record)
        record['provenance']['secret_person']='private'; record['members']=['private']
        record['evidence'][0]['value']='private'
        payload=json.dumps(public_record(record,'r0'))
        self.assertNotIn('private',payload); self.assertNotIn('provenance',payload)
        record['context']['person']='private'
        with self.assertRaises(ValueError): public_record(record,'r0')

    def test_context_is_explicit(self):
        item=self.cases[1]; record=metric_record(item['data'],context=item['context'])
        self.assertEqual(baseline(record,use_context=False)['classification'],'dwelling')
        self.assertEqual(baseline(record)['classification'],'waiting')

    def test_cache_and_resumed_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            fake=FakeClient(self.response()); client=SemanticClient(folder,client=fake)
            first=client.interpret([self.record]); second=SemanticClient(folder,client=fake).interpret([self.record])
            self.assertFalse(first['cache_hit']); self.assertTrue(second['cache_hit'])
            self.assertEqual(len(fake.calls),1)
            self.assertAlmostEqual(second['usage']['usage_estimated_usd'],0.00006)
            self.assertEqual(fake.calls[0]['model'],'gpt-6-luna'); self.assertFalse(fake.calls[0]['store'])

    def test_zero_budget_never_calls(self):
        with tempfile.TemporaryDirectory() as folder:
            fake=FakeClient(self.response())
            with self.assertRaises(BudgetExceeded): SemanticClient(folder,client=fake,max_budget_usd=0).interpret([self.record])
            self.assertEqual(len(fake.calls),0)

    def test_unknown_failure_retains_reservation_and_bounded_retries(self):
        class RateLimitError(Exception): status_code=429
        with tempfile.TemporaryDirectory() as folder:
            fake=FakeClient(error=RateLimitError('do not log secret details'))
            client=SemanticClient(folder,client=fake,sleep=lambda n:None)
            with self.assertRaises(SemanticAPIError) as error: client.interpret([self.record])
            self.assertNotIn('secret',str(error.exception)); self.assertEqual(len(fake.calls),2)
            self.assertGreater(client.usage()['unknown_reserved_usd'],0)

    def test_invalid_reference_and_incomplete_not_cached(self):
        for response in [self.response(lambda r:r['interpretations'][0].update(evidence_ids=['invented'])),self.response(status='incomplete')]:
            with tempfile.TemporaryDirectory() as folder:
                client=SemanticClient(folder,client=FakeClient(response))
                with self.assertRaises(SemanticAPIError): client.interpret([self.record])
                self.assertEqual(list(Path(folder).glob('*.json')),[Path(folder)/'ledger.json'])
                self.assertGreater(client.usage()['usage_estimated_usd'],0)

    def test_concurrent_ledger_lock_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder)/'budget.lock').touch(); fake=FakeClient(self.response())
            with self.assertRaises(SemanticAPIError): SemanticClient(folder,client=fake).interpret([self.record])
            self.assertEqual(fake.calls,[])

    def test_motion_parameters_and_retargeting(self):
        asset=build_motion_asset(self.record,baseline(self.record))
        def features(a): return metric_record(simulate(a,seed=7))['features']
        base=features(asset); fast=features(vary_asset(asset,speed_mps=2)); close=features(vary_asset(asset,cohesion=1))
        self.assertAlmostEqual(base['mean_spacing_m'],self.record['features']['mean_spacing_m'],places=5)
        self.assertAlmostEqual(fast['mean_speed_mps'],2*base['mean_speed_mps'],places=5)
        self.assertAlmostEqual(fast['mean_spacing_m'],base['mean_spacing_m'],places=5)
        self.assertLess(close['mean_spacing_m'],base['mean_spacing_m'])
        target=features(vary_asset(asset,origin=[50,20],destination=[50,120]))
        self.assertAlmostEqual(target['mean_speed_mps'],base['mean_speed_mps'],places=5)
        invalid=deepcopy(asset); invalid['parameters']['speed_mps']=999
        with self.assertRaises(Exception): validate_motion_asset(invalid)

    def test_wait_duration_controls_and_seed(self):
        record=metric_record(self.cases[1]['data'],context=self.cases[1]['context'])
        asset=vary_asset(build_motion_asset(record,baseline(record)),speed_mps=1,dwell_s=5)
        first=simulate(asset,seed=7)
        self.assertEqual(first,simulate(asset,seed=7))
        self.assertAlmostEqual(metric_record(first)['features']['dwell_s'],5)
        second=simulate(vary_asset(asset,dwell_s=10),seed=7)
        self.assertAlmostEqual(metric_record(second)['features']['dwell_s'],10)


if __name__=='__main__': unittest.main()
