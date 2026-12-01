import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    import numpy as np
    from PIL import Image
    import torch
    from crowd_simulation.retarget import campus_diffusion as trial
    from crowd_simulation.retarget.campus_trajectories import is_walkable_path
    from crowd_simulation.retarget.campus_walkways import data_url
except ModuleNotFoundError as exc:
    if exc.name not in {"torch", "PIL", "numpy", "scipy"}:
        raise
    torch = None


@unittest.skipIf(torch is None, "campus diffusion needs PyTorch, NumPy, SciPy and Pillow")
class CampusDiffusionTest(unittest.TestCase):
    def test_train_reload_evaluate_and_sample(self):
        mask = np.ones((11, 100), dtype=bool)
        mask[3:8, 40:60] = False
        a, b = (3, 5), (97, 5)
        original_threads = torch.get_num_threads()
        self.addCleanup(torch.set_num_threads, original_threads)
        with tempfile.TemporaryDirectory() as directory, patch.dict(trial.LANDMARKS, {"Across the yard": (b, a)}, clear=True):
            directory = Path(directory)
            public = directory / "public.pt"
            saved = directory / "campus.pt"
            viewer = directory / "map.html"
            viewer.write_text('maskImage.src="' + data_url(Image.fromarray(mask), "PNG") + '"', encoding="utf-8")
            torch.save({"window": 6, "model_state_dict": trial.BridgeDiffusion(6).state_dict()}, public)

            def run(*arguments):
                command = ["campus_diffusion", "--viewer", str(viewer), "--checkpoint", str(saved), *arguments]
                output = io.StringIO()
                with patch("sys.argv", command), contextlib.redirect_stdout(output):
                    trial.main()
                return json.loads(output.getvalue())

            run("train", "--public", str(public), "--epochs", "1", "--train-pairs", "6", "--test-pairs", "3")
            _, checkpoint = trial.load_model(saved, mask)
            meta = checkpoint["map_training"]
            canonical = lambda pair: tuple(sorted(map(tuple, pair)))
            train = set(map(canonical, meta["train_pairs"]))
            held = set(map(canonical, meta["test_pairs"]))
            self.assertEqual((len(train), len(held)), (6, 3))
            self.assertTrue(train.isdisjoint(held))
            self.assertNotIn(canonical((a, b)), train | held)
            different = mask.copy()
            different[0, 0] = False
            with self.assertRaisesRegex(ValueError, "map"):
                trial.load_model(saved, different)

            examples = directory / "samples.json"
            score = run("evaluate", "--public", str(public), "--model-examples", str(examples))
            self.assertEqual(score["legal_projected_draws"], 3 * score["draws_per_pair"])
            published, = json.loads(examples.read_text(encoding="utf-8"))
            self.assertTrue(all(is_walkable_path(mask, line) for line in published["paths"]))
            result = run("sample", "--start", *map(str, a), "--end", *map(str, b), "--draws", "3")
            self.assertEqual(len(result["paths"]), 3)
            for line in result["paths"]:
                self.assertEqual((line[0], line[-1]), (list(a), list(b)))
                self.assertTrue(is_walkable_path(mask, line))
