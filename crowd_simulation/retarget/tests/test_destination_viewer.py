"""Check the browser implementation against the PyTorch sampler with identical noise."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest

try:
    import numpy as np
    import torch
    from crowd_simulation.retarget.campus_diffusion import CHECKPOINT, VIEWER, load_model
    from crowd_simulation.retarget.campus_walkways import load_viewer_mask
    from crowd_simulation.retarget.campus_trajectories import project, resample
    from crowd_simulation.retarget.destination_viewer import prepare_trip, sampler_parameters
    from crowd_simulation.retarget.trajectory_diffusion import sample_campus
except ModuleNotFoundError as exc:
    if exc.name not in {"torch", "PIL", "scipy", "numpy"}:
        raise
    torch = None


@unittest.skipUnless(torch is not None and shutil.which("node"), "Requires PyTorch, scientific stack and Node")
class DestinationViewerTest(unittest.TestCase):
    def test_all_steps_and_projection_match_reference(self):
        model, _ = load_model(CHECKPOINT, load_viewer_mask(VIEWER))
        bank = [np.array([[521, 1389], mid, [1509, 993]]) for mid in [[900, 1200], [1020, 1100]]]
        options = np.stack([resample(p, model.window) for p in bank])[None]
        reference = sample_campus(model, options[:, 0], route_options=options, draws=3,
                                  steps=16, seed=51)[0].numpy()
        expected_routes, _ = project(reference, bank)
        noise = torch.randn((3, model.window - 2, 2), generator=torch.Generator().manual_seed(51))
        case = dict(model=sampler_parameters(model), trip=prepare_trip(model, bank),
                    noise=noise.flatten(1).tolist())
        js = Path(__file__).resolve().parents[1] / "destination_sampler.js"
        driver = js.read_text(encoding="utf-8") + """
const c = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
console.log(JSON.stringify(c.noise.map(n => sampleRoute(c.model, c.trip, n))));
"""
        run = subprocess.run(["node", "-e", driver], input=json.dumps(case),
                             text=True, capture_output=True, check=True)
        draws = json.loads(run.stdout)
        np.testing.assert_allclose([draw["raw"] for draw in draws], reference, atol=.002, rtol=0)
        self.assertEqual([draw["routeIndex"] for draw in draws], expected_routes.tolist())
