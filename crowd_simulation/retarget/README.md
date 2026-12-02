# Campus observation and evaluation

## Campus-wide outdoor routes

Open the [walkway map](../../reports/campus-walkways.html) in a browser. Under **Diffusion samples**, choose a trip and use **Next sample** to cycle through distinct routes selected by the fitted model. Click any two highlighted points to see their shortest route and the pixel coordinates of its endpoints. The green overlay runs up to the Main Gate (9). The long exterior road is excluded. **Map key** shows the original building numbers.

To rebuild the offline viewer, run the following from the repository root with NumPy, SciPy, Pillow and Poppler installed. If `pdftoppm` is outside the shell search path, pass its executable path with `--pdftoppm`.

```powershell
python -m crowd_simulation.retarget.campus_walkways "$env:USERPROFILE/Desktop/Sabancı Map/campus_map.pdf" reports/campus-walkways.html
```

### Run the campus diffusion checkpoint

Open the [interactive destination viewer](../../reports/campus-destination-inference.html) locally. It runs the bundled campus denoiser in the browser. Select a starting place, click the last-seen location on the map, then press **Run inference**. Select a destination in the results to see its raw diffusion sample and the corresponding legal walkway route. Keyboard users can focus the map and move the observation with the arrow keys.

The checkpoint is conditioned on both endpoints. The viewer compares five new samples for each of three candidate destinations, ranking candidates by the median of the shortest distances from the observation to each sampled polyline. Scores are in map pixels. Several destinations can fit a shared stretch of walkway equally well. The initial point is a synthetic example and the first run uses seed 73. Subsequent clicks use fresh noise. The HTML embeds the weights, geometry and base map and runs offline. Rebuild it from the versioned checkpoint and campus map with `python -m crowd_simulation.retarget.destination_viewer`.

The [fitted checkpoint](models/campus-walkways.pt) works offline on CPU with PyTorch, NumPy, SciPy and Pillow. From the repository root, this command returns four draws for the Main Gate to the dormitories. For another trip, use the two pixel coordinates shown after clicking the map. Endpoints must lie on the same connected walkable area.

```powershell
python -m crowd_simulation.retarget.campus_diffusion sample --start 521 1389 --end 1509 993 --draws 4 --seed 73
```

The JSON contains every turn of each walk in cropped map pixels. Consecutive points form a straight walkable segment. These coordinates describe geometry. The experiment supplies no travel times or scale in metres.

To repeat the training or rebuild the viewer examples, use the original public pedestrian checkpoint from the WI-7 L4 run. You can also fit a new public prior using the HERMES command below with `--save-checkpoint`. A new prior requires a new campus fit before evaluating that pair of models. The bundled checkpoint can be sampled directly.

```powershell
$routeSamples = "$env:TEMP/campus-model-routes.json"
python -m crowd_simulation.retarget.campus_diffusion --checkpoint "$env:TEMP/campus-fit.pt" train --device cpu
python -m crowd_simulation.retarget.campus_diffusion evaluate --fresh-pairs --model-examples $routeSamples
python -m crowd_simulation.retarget.campus_walkways "$env:USERPROFILE/Desktop/Sabancı Map/campus_map.pdf" reports/campus-walkways.html --model-examples $routeSamples
```

The evaluation command above scores the bundled L4 weights. Add `--checkpoint "$env:TEMP/campus-fit.pt"` before `evaluate` to score your own fit. [Experiment and results](../../reports/behaviour-retargeting.md#campus-wide-map-conditioned-diffusion)

## Real-time movement experiments

From the repository root, fit the WI-2 partition once using the instructions below. The following commands print aggregate measurements from historical data and a separate, explicitly simulated walk. The profile analysis uses NumPy and scikit-learn. The optional neural baseline uses CPU PyTorch. On the development machine these packages are available in the system Python.

```powershell
$wi2Map = 'pipeline/behavior-library/output/retarget/wi2-identity.json'
python -m crowd_simulation.retarget.device_profiles --identity-map $wi2Map
python -m crowd_simulation.retarget.online_replay --identity-map $wi2Map
python -m crowd_simulation.retarget.neural_destinations --identity-map $wi2Map --epochs 5 --seeds 17 43
python -m crowd_simulation.retarget.path_replay --seed 73 --draws 10000 --track unscheduled --from-second 60 --cue art_studios
```

The first command assigns network-behaviour profiles from completed sessions. The next two evaluate the next recorded association from the raw connection starts. The last command returns the probability and current XY position of each candidate path at the 60-second mark, plus one sampled future walk. It uses a synthetic observation and coordinates in the 2022 site plan's drawing units. For a different authored agenda use `--track visitor_on_art_tour`. Omit `--cue` to replay without an observation. See the [research, results and live-feed design](../../reports/behaviour-retargeting.md#real-time-movement-and-2d-trajectories) and [animated example](../../reports/campus-route-replay.gif).

## Train and evaluate the WI-7 diffusion model

Run from the repository root with PyTorch and NumPy. The loader downloads the checksum-pinned public HERMES archives to the specified cache. The trial trains on corridor and corner walks, evaluates paths between known endpoints on a held-out T-junction, and runs a separate simulated two-agent meeting test. The Colab replication used an NVIDIA L4 and seeds 17 and 43. Use `--device cpu` for local execution.

```powershell
python -m crowd_simulation.retarget.diffusion_trial --data-dir pipeline/behavior-library/output/retarget/public-tracks --device cuda --epochs 30 --seed 17 --draws 16 --steps 16 --scenarios 192
```

The Colab checkpoints contain `window` and `model_state_dict`. To sample a 20-position walk with supplied endpoints in metres, load one checkpoint and ask the model for candidate paths:

```python
import torch
from crowd_simulation.retarget.trajectory_diffusion import BridgeDiffusion, sample

saved = torch.load("wi7-l4-17.pt", map_location="cpu", weights_only=True)
model = BridgeDiffusion(saved["window"])
model.load_state_dict(saved["model_state_dict"])
model.eval()
paths = sample(model, [[0.0, 0.0]], [[4.0, 1.0]], draws=16, steps=16, seed=73)
```

[Methods and results](../../reports/behaviour-retargeting.md#wi-7-diffusion-pilot)

## Training-only device linking

From the project root, fit the WI-2 map on the first three configured weeks. The command verifies input hashes, keeps the mapping on local disk under the pipeline's ignored output directory, and prints aggregate results. Omit `--save-map` for an aggregate-only run. The optional sensitivity grid uses the same fitting data for all 27 settings.

```powershell
$wi2Map = 'pipeline/behavior-library/output/retarget/wi2-identity.json'
python -m crowd_simulation.retarget.identity --save-map $wi2Map --sensitivity
python -m crowd_simulation.retarget.tests.test_link_benchmark
python -m crowd_simulation.retarget.detector_check --identity-map $wi2Map
python -m crowd_simulation.retarget.validation_timing --identity-map $wi2Map
python -m crowd_simulation.retarget.motif_sweep --identity-map $wi2Map
```

The fitted key keeps every accepted group on one side of the A/B split. A device first seen later stays a singleton. `LinkedStateDataset` provides the same weekly rows and day spans as the original miner and checks the fit against the expected weeks and state-file hashes. The original single-route timing command still defaults to the historical device-level split.

The sweep chooses all exact three-place routes in a single building with complete observations on at least 20 fitting-A days **counted per identity**, from five identities and three dates. It reports how many also meet the retained support floors in validation B. `--limit 10` runs a smaller check using the first ten routes ranked on fitting data. Routes use independent, reproducible reservoirs. [Methods, accuracy and limitations](../../reports/behaviour-retargeting.md#device-linking-and-split)

## Freeze a WI-3 motif library

From the repository root, this runs the entire freeze on synthetic histories. It generates a three-week extraction, fits the WI-2 identity map, and builds both population swaps outside and inside the fixture's FENS building, plus the pooled E3 source.

```powershell
python -m crowd_simulation.retarget.freeze_motifs --synthetic --output pipeline/behavior-library/output/retarget/wi3-synthetic
python -m unittest crowd_simulation.retarget.tests.test_freeze_motifs
```

For an authorised local extraction, omit `--synthetic`, pass the fitted `--identity-map`, and specify each E1 building with `--building`. A JSON object supplied via `--regions` can also name wings or floors and list their exact resolved place IDs. Use `--fold A-outside-FENS` together with `--building FENS` to rebuild one source fold independently. The runner reads the first three configured training weeks. The fourth week remains available for validation.

Each fold is written under `<output>/<fold>/<manifest-sha256>/`. Repeating a build checks the bytes of an existing version. The manifest records the fitted map, weekly state and AP catalog hashes, configuration, code hashes, output checksums, counts and timing coverage by place type.

| File | Contents |
| --- | --- |
| `aggregate/motifs.json` | Validated two- through four-stay motifs with typed location slots, support counts and up to 128 joint timing vectors. `draw_joint` samples an entire vector. |
| `internal/days-<week>.jsonl` | One row per retained pseudo-person and date. Each span contains ordered `[place, start_bin, end_bin]` stays, using zero-based, five-minute day bins and exclusive ends. Each span's first stay is left-censored and its last stay is right-censored. The unrepresented intervals are unknown or masked. A repeated place ID binds to the same slot across the day. |
| `internal/timing-estimates.json` | By motif, weekday histograms of known start minutes and position-specific Kaplan–Meier dwell curves. One randomly selected occurrence per supporting identity-day contributes before the reservoir cap. Unknown arrivals are excluded from both estimates. Observed arrivals with unknown departures contribute right-censored follow-up. Curves end at the last supported duration. |
| `internal/events-<week>.jsonl` | Detector snapshots and membership links with rosters, half-hour windows, anchor place when supported, and matching member motif occurrences. Each reference locates a span and first stay in that member's day. An empty reference list means the window overlaps no supported motif. Operation IDs come from the authored catalog's proxy rules. |
| `internal/place-types.json` | Fold-allowed place IDs, common types and resolver evidence. Generic rooms, unresolved or conflicting functions and encoding-damaged names map to `other`. |

The handoff bound uses the last and first observed bin centres as reference times. For adjacent bins it assigns 0–5 minutes of possible travel. One missing bin widens that observation envelope to 0–10 minutes and splits the sequence. Only adjacent-bin transitions enter the mined motifs. Both detectors reuse their original evidence thresholds with contiguous same-day handoffs and up to two preceding weeks of fold-local recurrence history. [Synthetic fold counts and timing coverage](../../reports/behaviour-retargeting.md#wi-3-synthetic-library-freeze)

## Timing-shuffle experiment

Run the synthetic positive control, independent-stops control and queue simulation with `python -m crowd_simulation.retarget.timing_shuffle`. Run `python -m crowd_simulation.retarget.validation_timing` locally from the repository root to score a three-stop route selected using the first three Sabancı fitting weeks against a distinct device partition in the fourth week. The commands print aggregate JSON. [Pilot results, assumptions and seeds](../../reports/behaviour-retargeting.md#timing-pilot)

To score a different prepared motif, run `python -m crowd_simulation.retarget.timing_shuffle --input motif.json --stop 1`. The zero-based stop index selects the column to permute. Put only one ordered motif and conditioning stratum in each file. Supply an independent reference and evaluation set in minutes, with an explicit censor flag for every stop. For example, this two-stop input verifies the file format:

```json
{
  "motif": ["classroom", "cafe"],
  "reference": [
    {"durations_minutes": [30, 10], "censored": [false, false]},
    {"durations_minutes": [60, 30], "censored": [false, false]}
  ],
  "evaluation": [
    {"durations_minutes": [45, 20], "censored": [false, false]},
    {"durations_minutes": [75, 40], "censored": [false, false]}
  ]
}
```

The scorer excludes rows with any censored stay and reports counts for both samples. It shows raw minute distances and a second score standardised using the reference stop variances. A constant reference column makes the standardised comparison undefined. The printed shuffle range describes variability across permutations. For the one-building pilot, the [four distance metrics](pilot_metrics.py) and [validation-based baseline and gap scorer](pilot_score.py) can be used independently.

## Campus observation operators

Use these WI-8 operators to compare a simulated schedule with the measurements available at each campus. They share the same stay representation. Each applies its own clock, spatial units and counting rules.

| Sensor | Observation | Output |
| --- | --- | --- |
| Sabancı | Map each simulated device to an access point (AP). Project interval endpoints onto whole minutes and use the existing weekly extractor to assign five-minute bins. A bin needs three minutes at an AP. Simultaneous conflicting APs make the bin unknown. A known run must span at least two bins. | One record per in-scope agent. Each `runs` entry is `[first_bin, past_last_bin, AP_or_null]` across the 2,016 bins of the requested week. |
| UPC Campus Nord | Count distinct agents in each AP’s coverage cell at exactly the requested timestamps. Each AP can have a different, irregular sampling schedule. | One `{unit_id, t_s, count}` row per requested AP/timestamp. |
| IIIT-Delhi | Sample simultaneous building occupancy at the beginning of each of ten consecutive minutes. Take the largest of those ten counts. | One `{unit_id, t_s, count}` row per requested building/window. The timestamp denotes the start of the window. |

## Run a synthetic example

From the repository root in PowerShell:

```powershell
@'
{
  "unit_by_region": {"library": "ap-1"},
  "stays": [
    {"agent_id": "a", "region_id": "library", "planned_start_s": 0, "stay_s": 90},
    {"agent_id": "b", "region_id": "library", "planned_start_s": 75, "stay_s": 25}
  ],
  "sample_times_by_ap": {"ap-1": [70, 78, 90, 105]}
}
'@ | .\.venv\Scripts\python.exe -m crowd_simulation.retarget.observe upc -
```

The expected counts are **1, 2, 1, 0**. Both agents are present at second 78. At second 90 only agent B remains. The command also accepts a JSON file path in place of `-`.

For IIIT, set `unit_by_region` to building IDs, replace `sample_times_by_ap` with `"window_starts_by_building": {"library-building": [0, 600]}` and select `iiit`. With both example agents mapped to that building the counts are **1, 0**. Their short overlap falls between the minute readings. For Sabancı, omit the sample grid and select `sabanci`. Both example agents have entirely unknown weeks because their stays are too short to establish a run.

## Inputs and conventions

- **Runs and time.** Supply schedule rows for one run, with the same optional `run_id` on all rows. A stay includes its start and excludes its end. Supply seconds on a common campus-local clock for schedules and sensor grids. For Sabancı, second zero is a local Monday at midnight and `week_start_s` selects a week in multiples of 604800. For IIIT, align zero to local midnight and request ten-minute window starts at multiples of 600. Match real timestamps to the chosen clock before comparing results.
- **Spatial mapping.** Supply `unit_by_region` from the experiment’s scene descriptor. Each input region maps to exactly one AP or building. Multiple regions may map to the same unit. Explicitly map uncovered regions to JSON `null`. An absent region is an input error. For a place served by several APs, resolve visits or split stays into coverage-cell intervals upstream. The schematic campus replay by itself supplies no within-room AP choice.
- **Counting.** For UPC and IIIT, the default is one device per simulated agent. A positive `devices_per_agent` multiplies the observed count to produce expected device counts, which can be fractional. Both operators return a zero for a requested reading with no occupants. Omit a missing sensor reading from the request to keep it missing.
- **Sabancı input scope.** The adapter reuses the real extractor’s state-construction step. Source-specific cleaning, such as rejecting malformed raw log rows and overlong raw sessions, belongs to ingestion. For schedules, a long valid simulated stay can span a week boundary.
- **Current campus replay.** Supply `--scenario path/to/scenario.json` to read the existing `campus_mini_simulation` format. In that case, omit `stays` from the request. The adapter converts relative minutes to seconds and can add `scenario_offset_s` to align the replay clock. Stay events supply the location, and time spent moving contributes no observed location. A navigation simulation with transit coverage can supply those intervals explicitly as schedule rows.

The Python interfaces are `sabanci_states` in `crowd_simulation.retarget.observe.sabanci`, and `upc_counts` and `iiit_counts` in `crowd_simulation.retarget.observe.aggregate`. They take an iterable of `Stay` records and an explicit region mapping. The fixtures run without campus datasets.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s crowd_simulation/retarget/tests -v
```
