# Campus observation and evaluation

## Training-only device linking

From the project root, fit the WI-2 map on the first three configured weeks. The command verifies input hashes, keeps the mapping on local disk under the pipeline's ignored output directory, and prints aggregate results. Omit `--save-map` for an aggregate-only run. The optional sensitivity grid uses the same fitting data for all 27 settings.

```powershell
$wi2Map = 'wifi/pipeline/behavior-library/output/retarget/wi2-identity.json'
python -m wifi.retarget.identity --save-map $wi2Map --sensitivity
python -m wifi.retarget.tests.test_link_benchmark
python -m wifi.retarget.detector_check --identity-map $wi2Map
python -m wifi.retarget.validation_timing --identity-map $wi2Map
python -m wifi.retarget.motif_sweep --identity-map $wi2Map
```

The fitted key keeps every accepted group on one side of the A/B split. A device first seen later stays a singleton. `LinkedStateDataset` provides the same weekly rows and day spans as the original miner and checks the fit against the expected weeks and state-file hashes. The original single-route timing command still defaults to the historical device-level split.

The sweep chooses all exact three-place routes in a single building with complete observations on at least 20 fitting-A days **counted per identity**, from five identities and three dates. It reports how many also meet the retained support floors in validation B. `--limit 10` runs a smaller check using the first ten routes ranked on fitting data. Routes use independent, reproducible reservoirs. [Methods, accuracy and limitations](../reports/behaviour-retargeting.md#device-linking-and-split)

## Timing-shuffle experiment

Run the synthetic positive control, independent-stops control and queue simulation with `python -m wifi.retarget.timing_shuffle`. Run `python -m wifi.retarget.validation_timing` locally from the repository root to score a three-stop route selected using the first three Sabancı fitting weeks against a distinct device partition in the fourth week. The commands print aggregate JSON. [Pilot results, assumptions and seeds](../reports/behaviour-retargeting.md#timing-pilot)

To score a different prepared motif, run `python -m wifi.retarget.timing_shuffle --input motif.json --stop 1`. The zero-based stop index selects the column to permute. Put only one ordered motif and conditioning stratum in each file. Supply an independent reference and evaluation set in minutes, with an explicit censor flag for every stop. For example, this two-stop input verifies the file format:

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
'@ | .\.venv\Scripts\python.exe -m wifi.retarget.observe upc -
```

The expected counts are **1, 2, 1, 0**. Both agents are present at second 78. At second 90 only agent B remains. The command also accepts a JSON file path in place of `-`.

For IIIT, set `unit_by_region` to building IDs, replace `sample_times_by_ap` with `"window_starts_by_building": {"library-building": [0, 600]}` and select `iiit`. With both example agents mapped to that building the counts are **1, 0**. Their short overlap falls between the minute readings. For Sabancı, omit the sample grid and select `sabanci`. Both example agents have entirely unknown weeks because their stays are too short to establish a run.

## Inputs and conventions

- **Runs and time.** Supply schedule rows for one run, with the same optional `run_id` on all rows. A stay includes its start and excludes its end. Supply seconds on a common campus-local clock for schedules and sensor grids. For Sabancı, second zero is a local Monday at midnight and `week_start_s` selects a week in multiples of 604800. For IIIT, align zero to local midnight and request ten-minute window starts at multiples of 600. Match real timestamps to the chosen clock before comparing results.
- **Spatial mapping.** Supply `unit_by_region` from the experiment’s scene descriptor. Each input region maps to exactly one AP or building. Multiple regions may map to the same unit. Explicitly map uncovered regions to JSON `null`. An absent region is an input error. For a place served by several APs, resolve visits or split stays into coverage-cell intervals upstream. The schematic campus replay by itself supplies no within-room AP choice.
- **Counting.** For UPC and IIIT, the default is one device per simulated agent. A positive `devices_per_agent` multiplies the observed count to produce expected device counts, which can be fractional. Both operators return a zero for a requested reading with no occupants. Omit a missing sensor reading from the request to keep it missing.
- **Sabancı input scope.** The adapter reuses the real extractor’s state-construction step. Source-specific cleaning, such as rejecting malformed raw log rows and overlong raw sessions, belongs to ingestion. For schedules, a long valid simulated stay can span a week boundary.
- **Current campus replay.** Supply `--scenario path/to/scenario.json` to read the existing `campus_mini_simulation` format. In that case, omit `stays` from the request. The adapter converts relative minutes to seconds and can add `scenario_offset_s` to align the replay clock. Stay events supply the location, and time spent moving contributes no observed location. A navigation simulation with transit coverage can supply those intervals explicitly as schedule rows.

The Python interfaces are `sabanci_states` in `wifi.retarget.observe.sabanci`, and `upc_counts` and `iiit_counts` in `wifi.retarget.observe.aggregate`. They take an iterable of `Stay` records and an explicit region mapping. The fixtures run without campus datasets.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s wifi/retarget/tests -v
```
