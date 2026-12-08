import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from crowd_simulation.retarget.binding import candidates
from crowd_simulation.retarget.binding_benchmark import fixture
from crowd_simulation.retarget.group_binding import assign
from crowd_simulation.retarget.gravity_baseline import predict, score
from crowd_simulation.retarget.perception_trials import CONDITIONS, build, design
from crowd_simulation.retarget.synthetic_transfer import rehearse
from crowd_simulation.retarget.upc_scene import polygons
from crowd_simulation.retarget.weekday_oracle import evaluate


class TransferTests(unittest.TestCase):
    def test_gravity_models_transfer_and_conserve_declared_origin_totals(self):
        import torch

        torch.set_num_threads(1)
        scene, _, _ = fixture(24)
        names = sorted(scene["regions"])
        counts = [
            dict(origin=a, destination=b, count=20 if scene["travel_minutes"][a][b] < 5 else 1)
            for a in names
            for b in names
            if a != b
        ]
        supply = {a: sum(r["count"] for r in counts if r["origin"] == a) for a in names}
        for method in ("gravity", "deep-gravity"):
            result = predict(scene, counts, scene, supply, method=method, seed=17, epochs=50)
            self.assertEqual(result["eligible_metrics"], ["od_distance"])
            self.assertLess(score(result, counts), 0.1)
            for a in names:
                self.assertAlmostEqual(
                    sum(r["count"] for r in result["flows"] if r["origin"] == a), supply[a], places=4
                )

    def test_validation_only_population_swaps(self):
        result = rehearse()
        for swap, s in result["swaps"].items():
            training, evaluation = swap.split("-to-")
            self.assertNotEqual(training, evaluation)
            self.assertTrue(s["training"]["oracle"]["fold"].startswith(training + "-inside-"))
            self.assertTrue(s["training"]["B4"]["fold"].startswith(training + "-outside-"))
            self.assertEqual(s["identity_days"], 56)
            self.assertEqual(s["distances"]["oracle"]["motif_shape_jsd"], 0)
            self.assertLess(s["score"]["metrics"]["occupancy_w1"]["denominator"], 0)
            self.assertIsNone(s["score"]["composite"])
        self.assertNotIn(result["validation_week"], result["fit_weeks"])

    def test_overlapping_rosters_and_missing_member(self):
        scene, days, _ = fixture(24)
        banks = {p: candidates(days[i % 2], scene) for i, p in enumerate(("a", "b", "c"))}
        events = [
            dict(id=str(i), roster=ids, window=[615, 630], visits=dict.fromkeys(ids, 1), minute=620)
            for i, ids in enumerate((["a", "b"], ["b", "c"], ["a", "b"], ["c", "missing"]))
        ]
        selected, outcomes = assign(banks, events, scene)
        self.assertEqual(outcomes[-1]["drop_reason"], "missing_member")
        for e in outcomes[:3]:
            self.assertIsNone(e["drop_reason"])
            self.assertEqual({selected[p]["stays"][1]["region"] for p in e["roster"]}, {e["region"]})

    def test_irregular_target_oracle_uses_only_first_half(self):
        week = 604800
        rows = [
            dict(unit_id="u", t_s=t, count=v)
            for t, v in ((60, 1), (70, 3), (week + 80, 6), (2 * week + 90, 10), (2 * week + 1000, 1000))
        ]
        r = evaluate(rows, [0, 1, 2, 3], sensor="upc")
        self.assertEqual([x["predicted_count"] for x in r["predictions"]], [4, None])
        self.assertEqual(r["rmse_devices"], 6)
        with self.assertRaises(ValueError):
            evaluate(rows, [0, 1, 2, 3], sensor="iiit")
        a = evaluate(
            [dict(unit_id="h", t_s=t, count=v) for t, v in [(600, 4), (week + 600, 7)]],
            [0, 1],
            sensor="iiit",
        )
        self.assertEqual(a["mae_devices"], 3)

    def test_raster_holes_and_disconnected_cells(self):
        try:
            from shapely.geometry import shape
        except ImportError:
            self.skipTest("UPC geometry requires Shapely")
        raster = np.array([[1, 1, 1, 0, 1], [1, 0, 1, 0, 0], [1, 1, 1, 0, 2]])
        a, b = polygons(raster, 2)
        self.assertEqual(a["source_cells"], 9)
        geom = shape(a["geometry"])
        self.assertEqual(geom.area, 9)
        self.assertEqual(sum(len(p.interiors) for p in geom.geoms), 1)
        self.assertEqual(b["source_cells"], 1)


class StudyTests(unittest.TestCase):
    def test_control_counterbalance_and_export(self):
        clips = [
            dict(id=f"{c}-{i}", block="wide", condition=c, path=f"{c}-{i}.mp4")
            for c in CONDITIONS
            for i in range(2)
        ]
        public, key = design(clips, 0, 73)
        self.assertEqual((public, key), design(clips, 0, 73))
        self.assertNotEqual(public[0]["task"], design(clips, 1, 73)[0][0]["task"])
        control = next(
            k
            for k in key
            if k["task"] == "abx" and set(k["conditions"]) == {"week_a", "week_b"} and not k["attention"]
        )
        self.assertNotIn(control["clips"][2], control["clips"][:2])
        self.assertEqual(control["conditions"][2], control["conditions"]["AB".index(control["correct"])])
        self.assertEqual(sum(k["attention"] for k in key), 1)
        self.assertEqual(len({x["trial"] for x in public}), len(public))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for c in clips:
                (root / c["path"]).write_bytes(c["id"].encode())
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps(clips))
            build(manifest, root / "session", 0, 73)
            html = (root / "session" / "viewer" / "index.html").read_text(encoding="utf8")
            self.assertNotIn("week_a", html)
            self.assertNotIn("retargeted", html)
            if shutil.which("node"):
                # Exercise the actual browser callbacks with a tiny DOM and capture the downloaded Blob.
                harness = """
const nodes = new Map();
function element(){return {append(){},replaceChildren(){},click(){}}}
const document = {getElementById(k){if(!nodes.has(k))nodes.set(k,element());return nodes.get(k)},
   createElement:element,querySelectorAll(){return []}};
let downloaded;
URL.createObjectURL=b=>{downloaded=b;return "blob:test"}; URL.revokeObjectURL=()=>{};
const setTimeout=()=>{};
"""
                script = html.split("<script>")[1].split("</script>")[0]
                end = """
while (!stopped) answer(trials[index].task==="rating"?7:"A");
downloaded.text().then(console.log);
"""
                proc = subprocess.run(
                    ["node", "-"], input=harness + script + end, text=True, capture_output=True, check=True
                )
                responses = json.loads(proc.stdout)
                self.assertTrue(responses["complete"])
                private = json.loads((root / "session" / "scoring-key.json").read_text())
                self.assertEqual(responses["design_id"], private["design_id"])
                for r, k in zip(responses["responses"], private["trials"], strict=True):
                    self.assertEqual(r["trial"], k["trial"])
                    self.assertEqual(r["clips"], [private["media"][c] for c in k["clips"]])
