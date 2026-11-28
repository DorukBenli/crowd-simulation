# Raw Wi-Fi to reusable behavior assets

This folder, `wifi/pipeline/behavior-library`, is the canonical pipeline entry point. One command starts with the raw CSV, runs behavior extraction, mines reusable movement patterns, names their places/routes, assigns simulation roles and builds the offline mini simulation. No historical experiment directory is required.

From the repository root:

```powershell
.venv\Scripts\python.exe wifi/pipeline/behavior-library/run.py
```

Open [the simulation](output/campus/campus.html). The runner automatically finds the single `*SabanciWifiLogs.csv` in `wifi/data`. On a fresh checkout, install dependencies once with `.venv\Scripts\python.exe -m pip install -e wifi/implementation/social-behavior-library`.

For a different input, explicitly supply `--input path/to/raw.csv`. Required columns are `router_name,connect_at,disconnect_at,kbps,os,device_id`; timestamps use the existing extractor's month/day/year and AM/PM format. Set training and later evaluation Mondays in [config.json](config.json), or pass `--config path/to/config.json`. The defaults reproduce the six-week experiment described in [the final report](../../reports/behaviour-retargeting.md#earlier-pipeline-results). Use `--output path/to/new-output` for another source, configuration or code version.

## One workflow, four saved stages

```text
Raw Wi-Fi CSV
    |
    v
extraction/  cleaned device/AP time sequences + group behavior detections
    |\
    | +----> behaviors/graph.json  temporal group behavior pool
    v
movements/  recurring routes + observed stay durations + support
    |
    v
campus/     named behavior assets + role/activity schedules + mini simulation
```

Movement mining consumes the cleaned sequences produced by extraction. The group graph is a parallel output of that extraction; group-category labels are not treated as individual movement trajectories.

All generated files live under the Git-ignored `output/`:

| Path | Contents |
|---|---|
| `pipeline.json` | Completion status, input/config/code hashes, each stage's runtime and output checksums |
| `extraction/manifest.json` | Raw-data provenance and extraction results for all weeks |
| `behaviors/graph.json` | Recurrence-based group snapshots and temporal transitions |
| `movements/catalog.json` | Reusable movement pattern index |
| `movements/assets/` | Portable route/timing/support assets |
| `campus/catalog.json` | Final named behavior asset pool |
| `campus/assets/` | Semantic assets embedding the movement evidence |
| `campus/scenario.json` | Assigned student/professor/staff/visitor agents and schedules |
| `campus/campus.html` | Self-contained interactive simulation |
| `logs/` | Stage execution logs |

The default catalog has 114 semantic assets; 90 come from general movement selection and 24 from the training-only academic-room extension. `academic_per_length: 0` disables the latter. Its established support thresholds are 20 device-days, five devices and three dates; the runner rejects incompatible thresholds while this extension is enabled.

## Resume and reproducibility

Run the same command again to verify and reuse completed stages. There is no API key, database or service requirement. A fresh output invokes raw CSV extraction automatically. A complete extraction is reused only after matching the source CSV hash, extraction settings and all declared output hashes. The migrated extraction retains its original recorded code provenance; reuse is recorded explicitly in `pipeline.json`.

Changed source/config/code or a corrupted artifact is rejected rather than silently mixed with old results. Choose a new output for a changed run. Interrupted downstream work is built in a private temporary directory and is published only after success; recorded completed stages can be reused. If the process is forcibly killed, remove `output/.pipeline.lock` only after confirming it is no longer running. An uncommitted final stage directory requires inspection before retrying. Extraction staging interrupted before `staging.json` is complete requires a fresh output, as documented by the upstream extractor.

The folder was relocated from the repository-root `pipeline/` on 2026-11-15. Existing outputs and API state moved with it. The local relocation audit preserves the original code/signature provenance and verifies that all algorithm files and saved stage artifacts are unchanged.

The runner imports the existing implementations in `wifi/implementation/`; it does not duplicate those algorithms here. Raw data remain in `wifi/data`. Previous generated experiment runs have been retired; research reports, regression fixtures and the API expense ledger/cache are retained. The earlier optional LLM interpretation code remains available, but this route/naming pipeline uses the established local semantic rules and makes no external calls.

## What the labels establish

`FASS 1086 -> FASS 1099` is a named route supported by Wi-Fi observations. A **classroom transfer** label follows the supplied room-name convention. **Student attending class** and **professor teaching class** are assigned activities in the simulation; they are not measured occupations of the source device holders. Repeated routes demonstrate recurrence, while verifying actual lecture participation would require independent evidence such as a timetable or labeled observations. This distinction does not prevent the whole pipeline from running.

See [the simulation guide](campus-simulation-guide.md) for role controls and asset reuse.

## Verification

```powershell
.venv\Scripts\python.exe -m unittest discover -s wifi/pipeline/behavior-library -p test_pipeline.py -v
.venv\Scripts\python.exe -m unittest discover -s wifi/implementation/social-behavior-library -p "test_*.py" -v
.venv\Scripts\python.exe wifi/pipeline/behavior-library/experiments/verify_parity.py
```

The integration tests create raw CSV fixtures with different weeks, run every stage from scratch, verify names/roles, resume without recomputation, inject a failure, and reject changed inputs, corrupt outputs and conflicting runs.
