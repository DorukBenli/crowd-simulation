import importlib.util
import unittest
from collections import Counter
from datetime import date
from unittest.mock import patch

from crowd_simulation.retarget import neural_destinations as neural
from crowd_simulation.retarget.online_replay import NextAssociation, pairs


class NeuralDestinationsTest(unittest.TestCase):
    @patch.object(neural, "building_prefix", side_effect=lambda ap: ap)
    def test_input_history_and_baseline_targets(self, _):
        start = date(2016, 10, 17).toordinal() * 1440 + 8 * 60
        observed = {1: "A", 3: "B", 29: "C", 40: "A", 44: "D", 45: None, 58: "C",
                    60: "D", 91: "X", 94: "Y", 959: "E", 960: "F", 961: "G"}
        stream = {start + offset: ap for offset, ap in reversed(observed.items())}
        rows = list(neural.examples({"sim": stream}, 30))
        self.assertEqual([(history[-1], target) for history, _, _, target in rows],
                         list(pairs({"sim": stream}, Counter(), 30)))
        self.assertEqual(rows[3], (("B", "C", "A"), 8, 0, "D"))
        self.assertEqual(rows[-3:], [(("C",), 8, 0, "D"), (("X",), 9, 0, "Y"), (("F",), 0, 1, "G")])
        # Adding a later event can only append a target. All already-issued predictions stand.
        prefix = {t: ap for t, ap in stream.items() if t <= start + 44}
        self.assertEqual(list(neural.examples({"sim": prefix}, 30)), rows[:4])

    @unittest.skipUnless(importlib.util.find_spec("torch"), "optional local PyTorch")
    @patch.object(neural, "building_prefix", side_effect=lambda ap: ap)
    def test_initial_prior_and_unknown_target(self, _):
        import torch
        edges = Counter({("A", "A"): 8, ("A", "B"): 3, ("B", "A"): 1})
        prior = NextAssociation(edges)
        inputs, targets = {"A": 2, "B": 3}, {"A": 1, "B": 2}
        net = neural.make_network(inputs, targets, prior)
        rows, actual = neural.tensor_rows({"agent": {1: "A", 2: "B", 5: "A", 6: "C"}},
                                         30, inputs, targets)
        self.assertEqual(actual, Counter({("A", "B"): 1, ("B", "A"): 1, ("A", "C"): 1}))
        self.assertEqual(rows[:, 5].tolist(), [2, 1, 0])
        probs = net(rows[:, :5]).softmax(1).detach()
        for i, source in enumerate(("A", "B", "A")):
            for key, idx in [(None, 0), *targets.items()]:
                self.assertAlmostEqual(probs[i, idx].item(), prior.probability(source, key)[1], places=5)
        report = neural.evaluate(net, rows, torch.tensor([0, 0, 1, 2]), seed=13)
        self.assertAlmostEqual(report["all"]["top3"], 2 / 3)
        reference = neural.scores(prior, actual)["all"]["markov"]
        for field in ("top1", "set90_coverage", "set90_mean_named_targets", "nll_nats"):
            self.assertAlmostEqual(report["all"][field], reference[field], places=5)
        self.assertEqual(report["all"]["events"], report["changed"]["events"])


if __name__ == "__main__":
    unittest.main()
