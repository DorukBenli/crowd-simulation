# Discover and reuse movement patterns

For the complete raw CSV-to-simulation workflow, use [the canonical runner](README.md). The commands below are advanced movement-only operations.

Next stage: [named campus movements and assigned-role simulation](campus-simulation-guide.md). It enriches these assets with FENS/FASS room names, semantic route labels and interactive playback; the empirical patterns described below remain unchanged.

This extends the existing pipeline. A movement asset now contains an **observed recurring location sequence**, observed stay timing, and support across devices/days. It can be saved, selected and replayed in another environment. The original social-operation catalog, LLM interpretation workflow and authored motion recipes remain available.

The completed local run is [movement-patterns-v2/catalog.html](output/movements/catalog.html): 90 assets across five route shapes. The default selector reserves up to five places per shape within each length, then fills by support. Use `--shape-quota 0` for support-only ranking. [Measured results](../../reports/behaviour-retargeting.md#earlier-pipeline-results) describe coverage and limits.

## Run discovery

From the repository root, using the existing virtual environment:

```powershell
.venv\Scripts\python.exe wifi/pipeline/behavior-library/experiments/run_patterns.py --output wifi/pipeline/behavior-library/experiments/my-patterns
```

Use a new output directory for each run. The runner verifies the source state-file hashes, trains on four weeks, evaluates on two later weeks, exports assets, and checks reuse. It makes no external API requests. Generated experiment directories are already ignored by Git.

The module command also exposes split/support controls:

```powershell
.venv\Scripts\python.exe -m social_behaviors.patterns discover --dataset wifi/pipeline/behavior-library/output/extraction --output wifi/pipeline/behavior-library/experiments/custom-patterns --min-support 20 --min-devices 5 --min-dates 3 --per-length 30
```

The package installs `movement-patterns` as an equivalent console command. Reinstall after adding the entry point with `python -m pip install --no-deps --no-build-isolation -e wifi/implementation/social-behavior-library` if using an older editable installation.

## Inspect the assets

Open `catalog.html` in the run directory. Filter by shape, choose an asset, inspect support, and use the preview slider. Change the joint timing sample, duration scale and example geometry. Download an individual asset from the catalog. The geometry and one-minute transition times in the preview are explicitly authored.

Files in each run:

| File | Use |
|---|---|
| `catalog.html` | Self-contained interactive catalog; no internet required |
| `catalog.json` | Machine-readable asset index |
| `assets/pattern-*.json` | Standalone, versioned, hash-checked reusable patterns |
| `source-index.local.json` | Local source-AP mapping for audit; not needed for reuse |
| `examples/*-binding.json` | Authored target-location bindings, one per discovered shape/environment |
| `examples/*-schedule.json` | Timed stays and movement instructions |
| `examples/*-trajectory.json` | Illustrative position samples for consumers/visualization |
| `results.json` | Measured held-out results, data/code hashes, configuration and runtime |

Shapes describe location order: `transition` (A→B), `return` (A→B→A), `alternating` (A→B→A→B), `loop` (e.g. A→B→C→A), or `multi_stop` (other ordered visits). These are extracted AP sequences, not verified activity names. Each position also has an observed-stay signature: brief (<10 minutes), medium (10–<30), or long (>=30), computed from the timing reservoir median.

## Reuse a selected pattern

For a return pattern, create a binding file like this. Names and coordinates belong to **your target scenario**:

```json
{
  "locations": {
    "L0": {"name": "corridor", "position": [0, 0]},
    "L1": {"name": "lecture_room", "position": [12, 8]}
  },
  "context": {
    "label": "lecture attendance scenario",
    "source": "Authored scenario; room roles are not labels from the Wi-Fi data"
  }
}
```

Define exactly the slots in the asset's `route`. Repeated L0 always returns to the same bound location. A context label requires a source and is marked `user_supplied_not_inferred` in the schedule.

```powershell
.venv\Scripts\python.exe -m social_behaviors.patterns instantiate --asset path/to/pattern.json --binding path/to/binding.json --output wifi/pipeline/behavior-library/experiments/my-patterns/custom-schedule.json --trajectory-output wifi/pipeline/behavior-library/experiments/my-patterns/custom-trajectory.json --seed 19 --time-scale 0.5 --travel-minutes 2
```

`time-scale` scales observed stays and authored travel together. `travel-minutes` is the duration of each straight-line transition before scaling. `start-minute` offsets the schedule; otherwise it starts at zero. Original start-time/weekday samples are retained as contextual metadata, not automatically imposed on the new scenario. Reusing a seed selects the same joint timing sample. The output preserves location order; it does not interpolate over source observation gaps.

Python usage:

```python
from social_behaviors.evidence import read_json, write_new
from social_behaviors.pattern_assets import instantiate, trajectory

asset = read_json("path/to/pattern.json")
binding = read_json("path/to/binding.json")
schedule = instantiate(asset, binding, seed=19, time_scale=0.5, travel_minutes=2)
points = trajectory(schedule, step_minutes=1)
write_new("new-schedule.json", schedule)
```

Consumers can implement the schedule's `stay`/`move` events using their own navigation engine; the illustrative straight-line trajectory has no obstacle avoidance. Sampling multiple agents does not establish group coordination.

## Interpretation and limits

The assets learn ordered AP associations and timing proxies. Five-minute data cannot recover exact speed, gait, within-room motion or detailed paths. Rapid AP alternation can be radio handoff. A gap ends a sequence, and boundary stays are marked censored. Support refers to device pseudonyms, not verified people. Joint samples are balanced to one random occurrence per device-day, with a bounded reservoir; quantiles describe the reservoir.

Student/professor roles, classrooms and timetables are absent from the supplied dataset. A long stay and return may be useful in a lecture-attendance scenario, but this does not establish who attended a lecture. Supply verified role/place/schedule context for any later role-specific study. Existing LLM semantics can interpret allowed contextual features; its output is a hypothesis and cannot supply missing physical evidence. No new real movement sequences were sent to an LLM by this extension.
