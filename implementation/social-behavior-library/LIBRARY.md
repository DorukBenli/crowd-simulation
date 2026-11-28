# Movement → intent → behavior workflow

For the complete raw Wi-Fi-to-asset workflow, use [the canonical pipeline runner](../../pipeline/behavior-library/README.md). This document describes the component APIs.

This is an executable workflow over the existing behavior extractor: observations → numerical features → uncertain intent → semantic explanation → reusable parametric assets → 2D movement. Wi-Fi and metric trajectory inputs have separate capability contracts. The existing eight-operation group-event planner is also available.

## Install and run

From the repository root (Python 3.10+; validated on 3.12):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "./wifi/implementation/social-behavior-library[llm]"
.\.venv\Scripts\movement-behavior.exe --demo --graph wifi/implementation/wifi-group-graph/output/behavior-graph.json --llm --llm-synthetic-only --env-file .env --state-dir wifi/pipeline/behavior-library/api-state --budget 2 --output outputs/movement-demo
```

Open `outputs/movement-demo/demo.html`. It shows observations, extracted features, baseline/context interpretations, LLM explanations, parameters and generated trajectories. JSON assets and rollouts are in the corresponding subdirectories. `evaluation.json` contains measured synthetic classification, group detection, fidelity, control and API usage results. Choose a new output directory for each run. Reuse the **same state directory** across all experiments to share the total budget and cache. Cache hits cost nothing. Omitting `--llm` runs the explicit template baseline. Failed LLM calls are labeled and return exit code 2; they are never presented as successful model outputs.

The API key is loaded only from `OPENAI_API_KEY` or the explicitly named `.env` file. No credentials, raw device identifiers or precise personal histories enter semantic payloads. Context fields are an allowlist of zone/event enums and a relative event-time value. Do not commit your `.env` or API state directory. The fixed requested model is `gpt-6-luna`. Maximum initial budget is $2. SDK retries are disabled; the adapter makes at most two attempts with bounded exponential backoff. Each attempt reserves a conservative bound in a persistent ledger before sending. Unknown charges remain reserved. Reported usage costs use standard published rates; invoice-level actual charges are unavailable. Concurrent calls use an exclusive ledger lock. Following an interrupted process, inspect the ledger and confirm no process is active before manually removing only `budget.lock`; never erase the ledger to resume.

## Your data

Pass `--graph path/to/behavior-graph.json` for the existing schema-1 Wi-Fi extractor output. This does not rerun detection. Six stratified examples are explained; full graph counts remain in the proxy model. Membership changes and AP standing/walking categories are proxies; physical speeds and social intentions cannot be recovered from them.

Pass `--tracks tracks.json` for metric trajectories. Schema:

```json
{"schema_version":1,"units":"m","tracks":[{"id":"local-person","samples":[[0,0,0],[1,1,0],[2,2,0]]}]}
```

Samples are `[time_seconds,x_meters,y_meters]`, strictly increasing and on a common grid across tracks. Resampling is explicit; missing/asynchronous tracks are rejected. Local IDs remain local and are absent from the API aggregate projection. A `--context context.json` can contain:

```json
{"zone_function":"shuttle_stop","schedule_event":"shuttle_departure","minutes_to_event":5}
```

Allowed zone values: `unknown`, `classroom`, `shuttle_stop`, `lounge`, `corridor`, `airport_gate`; events: `none`, `class_end`, `shuttle_departure`, `boarding`. These are supplied context, not automatically inferred schedules. No student/staff identity inference is performed.

## Reuse and change an asset

Run directly from the command line:

```powershell
.\.venv\Scripts\behavior-rollout.exe --asset outputs/movement-demo/assets/03-walking_together.json --speed-mps 1.8 --cohesion 0.9 --destination 20 80 --output outputs/retargeted
```

`--llm-synthetic-only` in the quickstart keeps real Wi-Fi summaries local. Omitting it sends aggregate summaries from all selected inputs to OpenAI; do so only when that data export is authorized. API state must be preserved across runs.

```python
from social_behaviors import read_json, write_new
from social_behaviors.motion import vary_asset, simulate

asset = read_json("outputs/movement-demo/assets/03-walking_together.json")
variant = vary_asset(asset, speed_mps=1.8, cohesion=0.9,
                     origin=[20, 10], destination=[20, 80])
write_new("variant.json", variant)
write_new("rollout.json", simulate(variant, seed=7))
```

Motion recipes contain behavior category, explanation, alternatives, uncertainty, evidence IDs, preconditions, triggers, parameter provenance and a canonical checksum. Metric speed/dwell/spacing summaries override LLM suggestions where available; clamping is labeled. Wi-Fi movement parameters are authored. The executor implements move/wait/formation states, not obstacle navigation or skeletal animation. `cohesion` changes target spacing by `spacing_m * (1.5 - cohesion)`. Gathering/dispersing scale formation radius; their kinematics are authored and not claimed to reproduce measured velocities. Unknown behavior stays still. Destination is the formation center goal.

## Existing membership planner

```python
from social_behaviors import BehaviorLibrary, BehaviorAsset, example_config

library = BehaviorLibrary.from_graph("wifi/implementation/wifi-group-graph/output/behavior-graph.json")
config = example_config("campus")
recipe = library.asset(config, name="Campus social scenario")
recipe.save("campus.asset.json")
plan = BehaviorAsset.load("campus.asset.json").generate(seed=7)
assert recipe.validate(plan)["valid"]
```

`BehaviorLibrary.query(config, minute=0, size=3)` explains context eligibility. `generate`, `validate`, `asset`, `catalog`, and `model` provide the public interface; inputs and returned state are defensively copied. `BehaviorAsset.with_config` creates validated variants. The old scripts remain compatible; `social-behaviors` exposes the fit/catalog/generate/validate/compare commands, with explicit `fit --graph` for installed use. No output is overwritten.

## Validation and limitations

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s wifi/implementation/social-behavior-library -p "test_*.py" -v
```

Synthetic labels test expected mechanics, not real social recognition. Evidence-reference validation checks that a cited feature exists, not that every prose claim is grounded. Human evaluation, real annotated group/intent datasets, obstacle-aware execution, and genuine source-to-target transfer remain necessary for stronger claims. Portable checksums detect accidental modifications; they are not authenticity signatures. Custom behavior cards can tune the eight existing operations but cannot add executable operation types by naming them.

See [methodology](../../pipeline/behavior-library/methodology.md), [research](../../../research/behavior-library-2026-11-14.md) and [final report](../../reports/behaviour-retargeting.md#earlier-pipeline-results).
# Data-derived movement patterns

The [campus simulation guide](../../pipeline/behavior-library/campus-simulation-guide.md) adds router-derived building/room names, semantic movement labels, assigned student/professor roles and a local animated simulator. Run `python -m social_behaviors.campus --help` or `campus-behaviors --help`.

The pipeline now discovers recurring location sequences and empirical stay timing from the existing full-graph state files. Use `python -m social_behaviors.patterns discover` and `instantiate`, or the `movement-patterns` console command. See the [movement pattern guide](../../pipeline/behavior-library/movement-patterns-guide.md) for the complete workflow, interactive catalog, target bindings, and observation limits. These learned assets complement the original APIs below.

