# NEON behaviour style transfer

[NEON on Colab](https://colab.research.google.com/drive/1wr3V_k0Fpu8-ZM9KuWlQcnjJAanyAZkd#scrollTo=NW38up8KzlPr) · [Swap controls](https://colab.research.google.com/drive/1wr3V_k0Fpu8-ZM9KuWlQcnjJAanyAZkd#scrollTo=FFioT7Za11fz) · [Standalone notebook](NEON_Style_Transfer.ipynb) · [Decision log](../../project/status.md) · [NEON review](../../research/style-transfer-critical-review-2026-12-18.md) · [Pilot corrections](../../research/evaluate-id/neon-style-transfer/proposal.md)

The recipient keeps the assignment. The donor supplies a history of other journeys. An encoder turns that history into a mixture of six learned archetypes. A swap changes the mixture without refitting. The planner chooses between direct travel, a café visit of 10 or 20 minutes, and a library visit of 10 or 20 minutes. This tests itinerary and dwell style. The records do not identify gait.

## Try a swap

Run all cells once on CPU or GPU. Change the form and rerun **Transfer style**. A blend of 1 exchanges codes, 0 leaves both in place and intermediate values interpolate in utility space. Strength 0 removes the style residual. Choose **custom** to set the six archetype weights. The order comes from the fitted dictionary. It can change when retraining.

**Mode** picks the most probable choice. **Sample** uses the same Gumbel draws across the paired plans. Try 30 minutes, then 10 minutes, then a closure. The top view, probability chart and timeline follow A. The exported `neon-replay18.json` includes A and B before and after the edit. A new run replaces that runtime's preview export. Training writes `neon-style18-1801.pt`. CPU and GPU random number generators can produce different simulated histories.

| Example recorded on 19 December | Before | After a full swap |
| --- | --- | --- |
| Simulated references, mode, strength 1.5, 30 minutes | A direct in 1.11 min | A via café with 20 min dwell in 27.86 min |
| Local associations, sample, strength 1, draw 18, 30 minutes | Both direct | Probabilities exchanged, both still direct |

These are pipeline checks. A full swap under an identical task and draw must exchange the two policies by construction. The research question is whether those policies express repeatable preferences on new assignments. No held-out transfer benchmark has been run here.

## What is learned

1. [SceneFlow](routes.py) uses the original trained weights to draw a path and project it onto a checked route bank. [Asset preparation](assets.py) verifies endpoints, mesh edges and the 05P offset. Twelve anchors yield 132 directed banks. [Graph preparation](features.py) loads the trained §13 node projection and both spatial attention blocks, rebuilds outdoor edges from travel costs and caches their outputs in [graph13.json](graph13.json). The prior temporal readout is replaced by a reference encoder for this five-choice problem.
2. [Training](fit.py) fits the population utility on a separate group and freezes it. The [encoder](model.py) uses each observation, its expected population report, residual, opportunity mask, confidence and age. A set Transformer pools the events and outputs convex weights over a centered dictionary. Empty or forced-only histories receive the neutral code. No identity, future task outcome or donor path is an input to the planner.
3. The planner scores feasible itineraries with `U_env + gamma * dot(z, phi)`. The three features indicate café, library and long dwell. Direct travel fixes utility zero. The loss uses marginal report likelihood, a supported style difference loss (0.65) and soft lateness (0.03 on simulated training, 0 on local data). The simulation uses matched query pairs. Unpaired local records use the population comparator. Auxiliary penalties use categorical KL (0.002) and linear HSIC against source area (0.005). These weights and the dictionary size are engineering choices. The deterministic mixture does not provide a calibrated posterior.
4. [Decoding](planner.py) considers one optional insertion on the chosen leg. It accounts for subsequent mandatory visits, stays, returns, per-visit arrival limits, closures, opening hours, queue times and the full completion deadline. Blocked pairs exclude travel in both directions. Unsupported tasks return a reason. Each trace row is elapsed minutes and world XYZ. [Queue replay](queueing.py) is a separate scenario with equal speeds, shared first leg and staggered departures. Prior agents reserve service inside their dwell. Use fixed waits for isolated style edits.

**Map assumptions.** The outdoor routes have a single ground elevation, authored speed of 75 m/min and an authored café at 10. The original FASS anchor 05 is disconnected. 05P is a staging point 23.97 m away. Requests for 05 fail explicitly. Campus routing does not establish indoor movement, collision avoidance or a person's actual walking path.

## Local Wi-Fi run

From the repository root with Python 3.11+, PyTorch, NumPy and Matplotlib, use the staged E2 files already present on this machine. The public notebook needs no Wi-Fi inputs. Local model and preview files stay under the ignored `output/scene-flow/neon18/` directory.

```powershell
python -B -m experiments.neon18.campus
python -B -m experiments.neon18.checks
python -B -m experiments.neon18.edit --reference-seed 1824 --draw 18 --budget 30 --blend 1 --gamma 1
python -B -m experiments.neon18.verify_notebook
```

[Local training](campus.py) checks input digests, uses only arm A weeks starting 17, 24 and 31 October 2016 and partitions by device. It fits population utility on 6,600 reports from 1,166 devices. It trains style on 1,659 queries from 495 other devices. Earlier histories come from the first two weeks, with the query route excluded in both directions. The three demonstration pairs are excluded from both fitting stages. [Local editing](edit.py) samples two distinct histories with at least four eligible events before the third week, without sorting by effect. Change `--reference-seed` to draw another pair. `--anchors 04 05P 04 --leg 1` inserts the decision on the return.

Only continuous known spans qualify. Anchors require at least two five-minute bins. An intermediate café or library report of two or three bins maps to short, four or more to long. Unknown intervals and multiple supported intermediate reports are excluded. The local direct category means no qualifying report. Library support is sparse at 15 of 1,659 training queries. The local model uses a common 40-minute slack covariate, no estimated historical waits, all report categories available and an identity observation channel over those categories. Historical clock gaps cannot establish deadlines, optionality or sensor error. The local example can include training devices. Reserve independent data for evaluation.

## Replay and checks

Open `output/scene-flow/neon18/NEON_Style_Transfer.blend` for the simulated example or `NEON_Local_WiFi.blend` for the local example. Play the timeline. Blue follows A before the swap and orange follows A after it. Marker heights are offset for visibility. One simulated minute lasts 1.5 seconds. Both scenes were reopened and checked against the timestamps. To turn a new JSON export into a new scene, choose an unused output name and run the following from the repository root.

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe' --background --disable-autoexec 'output/scene-flow/Sabanci_Campus_Flow_Replay.blend' --python-exit-code 1 --python 'experiments/neon18/blender.py' -- 'output/scene-flow/neon18/neon-replay18.json' 'output/scene-flow/neon18/Next_swap.blend'
```

[Checks](checks.py) cover source separation, frozen parameters, neutral and interpolated codes, identical shared draws, blocked or closed choices, missing geometry, queue feedback, deadlines, mandatory returns and the XYZ clock. The [standalone check](verify_notebook.py) runs the notebook in a fresh temporary directory on CPU and checks both embedded assets. The original pretrained checkpoints are needed only when rebuilding the assets through `experiments.neon18.assets` and `experiments.neon18.features`.

## Next measurement

The last notebook cell exposes `prepare18(reference_pairs, assignments, draws)`. Each pair contains two independent codes. It yields both originals, both swaps and the zero-residual population control. Retain unsupported tasks and cases with a single legal choice for coverage. Select independent tasks and matched wrong references before scoring. Test whether reference-specific choices align with unseen evidence under comparable opportunities. Report probability shifts and realised stops separately from deadline compliance and path validity. This protocol remains a proposal.
