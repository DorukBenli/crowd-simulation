import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.e1.contracts import ContractError, load_config
from experiments.e1.tracking import save_json
from experiments.v2 import protocol
from experiments.v2.trace import bound_pairs, by_kind, detected_pairs


class ProtocolTests(unittest.TestCase):
    def test_matrix_and_duplicate(self):
        cfg = load_config()
        cfg["lock_sha256"] = "fixture"
        with patch("experiments.e1.runner._load_gz_json", side_effect=AssertionError):
            self.assertEqual(protocol.enumeration(cfg)["unique"], 480)
        cfg["stages"]["m5"]["seeds"][0] = cfg["stages"]["m5"]["seeds"][1]
        with self.assertRaises(ContractError):
            protocol.planned(cfg)

    def test_lock_rejects_edits_and_stale_inputs(self):
        with (TemporaryDirectory() as tmp, patch.object(protocol, "LOCK", Path(tmp)/"lock.json"),
              patch.object(protocol, "manifest", return_value={"digest": "A"}) as current):
            cfg = protocol.freeze()
            self.assertEqual(protocol.verify(dry=True), cfg)
            current.assert_called_with(cfg, dry=True)
            with self.assertRaises(ContractError):
                protocol.freeze()
            current.return_value = {"digest": "B"}
            with self.assertRaises(ContractError):
                protocol.verify()
            cfg["uncertainty"]["draws"] = 9
            save_json(protocol.LOCK, cfg)
            with self.assertRaisesRegex(ContractError, "Invalid v2"):
                protocol.verify()

    def test_exact_transition_identity_and_unbound_day(self):
        visits = [dict(start_min=5, end_min=10, handoff_bounds=None),
                  dict(start_min=10, end_min=20, handoff_bounds=[0,5])]
        offers = {"agent_day_offers": {0: {k: {"solo_visits": visits} for k in ("a","b")}}}
        result = {"weekly_agent_stays": {"a": [
            dict(start_week_min=v["start_min"], end_week_min=v["end_min"], place_id=p)
            for v,p in zip(visits, ("outside","inside"))]},
            "binding_records":[dict(demand_id="solo:0:b", reason="empty_solo_bank:travel")]}
        pairs, dropped = bound_pairs(offers, result)
        self.assertEqual(dropped, 1)
        detected = detected_pairs([dict(id="a", day=0, spans=[[
            dict(start_bin=1, end_bin=2, place="outside"), dict(start_bin=2, end_bin=4, place="inside")]])])
        self.assertEqual(pairs, detected)
        self.assertEqual(by_kind(pairs, {"inside"}), {"in": 1})
