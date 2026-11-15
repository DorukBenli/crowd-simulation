# Unified raw Wi-Fi to named behavior assets and mini simulation

## 1. Executive summary

The complete workflow now runs with `python wifi/pipeline/behavior-library/run.py`: raw Wi-Fi CSV -> extracted observation/group behavior evidence -> reusable movement pool -> named semantic assets and role-assigned mini simulation. Every generated stage is under `wifi/pipeline/behavior-library/output`. No named historical run is an input dependency. The existing empirical patterns now have router-derived building/room names, semantic route titles and assigned student/professor/staff/visitor roles in an interactive mini simulation. The final catalog contains **114 semantic assets, 42 named places and 41 classroom-related routes**. All 114 source patterns recur in the unchanged held-out weeks.

Open the [Campus movement studio](output/campus/campus.html) and [usage guide](campus-simulation-guide.md). Roles change displayed scenario activities—students attend class, professors teach class—while preserving the underlying observed movement evidence. The map is schematic. The existing LLM workflow is preserved; this new extension uses local explicit semantic rules and makes zero API calls.

Validation: 76 tests pass (69 package tests and seven new raw-input integration tests), 4,104 role/seed/scale instantiations pass, Python/browser schedules agree on 114 real assets, and 18 browser interaction checks pass. The final rendered page was inspected. Previous reports are preserved: [empirical pattern extraction](movement-patterns-report-2026-11-14.md) and [original LLM workflow](workflow-report-2026-11-14.md).

## 2. Problem definition

The user requested semantic movement names, meaningful router-derived places such as FENS/FASS classrooms, assigned roles and a mini simulation. The pipeline input is the raw Wi-Fi CSV plus a configuration specifying training/evaluation weeks. Extraction produces cleaned time sequences, group detections and 613 named AP records; the movement stage creates 90 base assets before the semantic stage adds 24 academic routes. The user supplied the convention that FENS/FASS four-digit room numbers signify classrooms.

Outputs: a traceable place registry; standalone semantic assets embedding unchanged empirical assets; explicit role/activity schedules; an offline simulator with route/building/purpose filters, population, seed, duration, play/pause/reset/scrub/speed controls, live agent activities and downloads. Success means grounded names and mechanically faithful reuse, not verified occupation or attendance recognition.

## 3. Related work

The [eight-paper research report](../../../research/semantic-campus-movement-2026-11-14.md) reviews six newly retrieved full texts and reuses two preceding full-text reviews. POI/activity annotation [S1, S2] motivates separating a named place from its possible uses. Shared-location semantics [S3] supports multiple possible activities at one place. Generative Agents and TrajLLM [S4, S6] motivate visible persona/activity/destination state and interaction. LLMob and daily-mobility evaluation [S5, S8] demonstrate why semantic usability and spatial fidelity need separate metrics. TiPam [S7] supports retaining temporal evidence.

These methods are adapted at the architectural level. No full LLM agent-memory system, Bayesian classifier or published model is reproduced. Known router metadata and the supplied convention make explicit local rules sufficient for this stage. No novelty claim is made.

## 4. Final methodology

**Place resolution.** Verify AP-catalog bytes/SHA-256 against the graph manifest. Remove the hardware suffix and @site field; normalize building names; extract room codes. FENS/FASS four-digit rooms are classrooms under the supplied convention. Explicit tokens identify classroom interiors, lecture theatres, corridors, stairs, cafes, gates, outdoor areas, courtyards and parking. Other coded rooms remain generic; unmatched types stay unknown. Equal room names with explicit AP-instance suffixes share one canonical place. Sourced overrides can change label/type/position; unknown IDs and unsourced changes are rejected.

**Semantic overlay.** Join each saved route's AP IDs to places and verify its hash/slot structure. Embed the original empirical asset unchanged. Generate a named route and an explicit-rule category such as classroom visit, classroom return, classroom transfer, cafe/library visit, gate departure, local movement or same-place stay. Activity-related labels are marked contextual hypotheses. Every place carries its naming/type source.

**Assigned roles.** Student/professor/staff/visitor are available scenario roles, not inferred real-device identities. At classroom stays, the scenario displays Attend class / Teach class / Visit classroom as appropriate. Other phases display names such as Take a cafe break or Go to FASS 1086. The same evidence can drive several roles without altering its support or sampled stay durations.

**Execution.** Sample an original joint timing vector. Collapse consecutive equal semantic places into one stay, sum their durations and retain source-step indices/censor flags. No travel is emitted for that router-only change. Other moves use an explicit authored duration (default two minutes), with time scaling applied to stays and travel. The schematic layout groups rooms by building; supplied positions are supported. Browser and Python compilers agree when given the same sample index and controls. Their seeded samplers differ and are documented.

**Coverage extension.** Preserve the original 90 assets. From the same training data, add up to four supported candidates per length 2/3/4 per building FENS/FASS, requiring an academic classroom/theatre and at least two distinct semantic places. Keep the prior support rules: >=20 device-days, >=5 devices, >=3 dates. Rank only by training support and deduplicate existing routes. No held-out tuning.

## 5. Implementation

| Component | Purpose |
|---|---|
| `campus_places.py` | Catalog integrity, place parsing, aliasing, overrides, schematic layout |
| `campus_assets.py` | Semantic overlays, assigned role activities, schedule compilation |
| `campus.py` | Build/instantiate CLI, coverage extension, evaluation and exports |
| `templates/campus.html` | Interactive movement studio and SVG simulation |
| `templates/campus-core.js` | Pure browser schedule compiler and playback positions |
| `test_campus.py` | 14 new tests, including 21 parser fixtures and cross-runtime parity |
| Pipeline `run.py` / `config.json` | Single entry point, raw extraction, checked resume and shared experiment configuration |
| Pipeline `test_pipeline.py` | Seven cold-run, corruption, failure/recovery and configuration checks |
| Pipeline `experiments/run_campus.py` | Optional semantic-stage helper using canonical outputs |
| Pipeline `experiments/verify_campus*.py` | Wheel/CLI/browser validation |

The implementation extends the existing package; reports/runners/results remain under this pipeline. The wheel bundles HTML/JS and exposes `campus-behaviors`. No new runtime dependency was required. Generated run directories, browser profiles, assets and screenshots remain Git-ignored.

### Consolidated execution verified on 2026-11-15

The previous semantic runner depended on `experiments/movement-patterns-v2`. The new runner invokes every required stage and records source/config/code hashes, completion and output checksums in [pipeline.json](output/pipeline.json). Group extraction and individual movement mining share the cleaned observation dataset; the group graph is a parallel extracted view, not the source of individual route sequences.

A 300-row synthetic raw CSV spanning three different weeks exercised extraction through named assets and all four assigned roles without any pre-existing extraction/run. The fixture produced six semantic assets, two named rooms and 32 agents. Failure injection, resume, changed inputs/configuration, missing weeks, concurrent-run locks and corrupted outputs are checked.

For actual data, the 709,344,159-byte raw CSV was hashed and matched to the existing completed extraction. All 201 declared extraction/manifest files were verified; that 1.01 GB extraction was relocated into `output/extraction` with its original code provenance intact. Raw extraction was **reused, not recomputed** for this actual-data run. The behavior graph, 90 movement assets, 114 semantic assets and simulation were regenerated. Cold raw extraction is covered by the integration fixture.

Measured stage runtimes: extraction integrity/reuse 0.77s; behavior graph 0.48s; movement mining/evaluation 35.17s; semantic extension/simulation 40.32s. These are cached-extraction pipeline timings, not a full 9-million-row extraction benchmark. All 90 movement assets and 114 semantic assets match their previous JSON contents; some semantic dictionaries serialize keys in a different order. No scientific selection rule changed. [Validation record](output/validation.json).

The 14 obsolete experiment run directories plus `dist` and `installed` were removed after replacement validation. Dated research reports, the small baseline fixture, raw data and API expense/cache state remain. Prior approved LLM audit/evaluation/workflow records were retained in `api-state/approved-run-*.json`. The latest route-semantic pipeline makes zero API calls.

### Project location

On 2026-11-15 the entire pipeline folder moved beneath `wifi/`, including all existing outputs and API records. Commands and relative links now use `wifi/pipeline/behavior-library`. The runner and helpers resolve the new repository depth; algorithm code and saved stage artifacts are unchanged. Seven integration tests and all 12 baseline plan hashes pass after relocation. The current 114-asset pipeline resumes from its new location, including when invoked from a different working directory. Original signatures/code provenance are retained in the local relocation history.

## 6. Experimental setup

Training weeks: 2016-10-17, 10-24, 10-31, 11-07. Test weeks: 2016-11-14, 11-21. These are unchanged from the empirical-pattern experiment. Same devices may recur across time; this is not unseen-person or geographic generalization. The previous training support counts, gap policy, timing reservoirs and seed 7 are reused.

Baselines compare slot-only assets, named-router semantics without the supplied four-digit classroom convention, and full semantics. Metrics concern naming coverage and traceability, not classification accuracy. Additional routes receive exact AP-tuple recurrence/coverage evaluation. Role execution checks use four roles, seeds 7/19/41 and scales 0.5/1/2 for every final asset. The new parser fixtures were authored before implementation; a 21st fixture was added for an observed unusual suffix.

Local CPU/Python 3.12.1/Windows, zero new API calls. Full v1: 40.35 seconds; final v2: 41.71 seconds. Results record parser/override provenance, source/code hashes, platform and configuration. Peak memory was not measured. Browser QA used a separate headless Edge profile in the run directory, not the user's browser profile.

## 7. Results

### Place and semantic coverage

All 613 AP records resolve to 590 canonical named places; 23 redundant router endpoints are consolidated. The full registry has 49 convention/token-based classrooms and 16 lecture theatres. Sixty place types remain unknown; names are still retained. The selected catalog uses 42 places, of which 11 are classrooms and three have unresolved types.

| Configuration | Assets | Named places | Classroom-related assets |
|---|---:|---:|---:|
| Original slot-only catalog | 90 | 0 | 0 |
| Original catalog + router names, without four-digit convention | 90 | 33 | 0 |
| Original catalog + full semantics | 90 | 33 | 17 |
| Expanded catalog + router names, without four-digit convention | 114 | 42 | 9 |
| Expanded catalog + full semantics | 114 | 42 | 41 |

These are rule-coverage counts, not measured activity accuracy. The 41 classroom-related assets comprise 15 visits, 18 transfers and eight returns. The remaining catalog includes 52 cafe visits, four library visits, two gate departures, seven local transfers, three local returns and five same-place stays. Ten apparent AP transitions are suppressed because both endpoints resolve to the same place; all observed stay minutes are preserved.

Actual examples:

| Named route | Device-days / devices / dates |
|---|---:|
| [FASS 1086 → FASS 1099](output/campus/assets/pattern-02e4dcf79b4eb634-semantic.json) | 2,435 / 1,430 / 27 |
| [FENS outdoor → FASS 1086](output/campus/assets/pattern-414074338e22129a-semantic.json) | 2,808 / 1,498 / 28 |
| [FENS 1054 → FENS 1066 → FENS 1054 → FENS 1066](output/campus/assets/pattern-ff01e35f9c46eac4-semantic.json) | 65 / 21 / 23 |

### Held-out recurrence and coverage

All 24 added routes and all 114 combined routes recur in test. The added routes are selected only from training data. Combining more routes predictably improves catalog coverage; this is not an equal-size prediction comparison.

| Length | Original 90: occurrence coverage | Combined 114: matched / total | Combined coverage |
|---|---:|---:|---:|
| 2 | 6.9968% | 51,385 / 689,202 | 7.4557% |
| 3 | 2.0975% | 13,128 / 563,493 | 2.3298% |
| 4 | 0.8097% | 4,153 / 464,149 | 0.8948% |

Combined eligible-device-day coverage is 39.5125%, 14.1849% and 4.8712% for lengths 2/3/4. Coverage remains limited, especially for longer routes. First-/second-order AP prediction remains 20.99%/27.39%; semantic labels do not improve this unchanged predictor. For 138,028 matched uncensored positions, combined pattern-position duration MAE is 10.0287 minutes versus global-median 10.6580 and AP-median 10.6511. Overlapping windows are occurrence-weighted; do not compare this directly with the smaller catalog's differently matched timing subset.

### Verification

- 76 total tests pass: 69 package tests plus seven pipeline integration tests. All 21 parser fixture cases pass.
- 4,104 role/seed/scale instantiations preserve route, observed duration and repeated-place behavior.
- All 114 semantic assets validate, and 114 real-asset schedules match between Python and browser code.
- All 590 public place labels are free of hardware suffix fragments.
- All 12 legacy planner hashes still match and their plans validate.
- Previous installed-wheel checks passed. Consolidation rechecked the working source package and a professor CLI schedule containing Teach class; no new wheel build was needed.
- 18 browser interaction checks pass: initialization, role assignment/activity, filtering/route selection, search, mixed population, scaling, deterministic rebuild, invalid-seed recovery, play/pause/reset/scrub, downloads and rendered SVG agents.
- Final screenshot was inspected: [preview](output/campus/campus-preview.png). [Browser results](output/campus/browser-checks.json), [package/parity results](output/campus/verification.json), [experiment results](output/campus/results.json).

## 8. Iterations and failures

The existing-asset smoke run validated naming and simulation before the academic refit. Native computer-use IPC was unavailable; sandboxed Edge also failed to create IPC. Isolated headless Edge execution outside that sandbox was approved and succeeded. This was an environment issue, not a simulation failure.

V1 added the 24 academic patterns and passed mechanical checks. Inspection exposed one atypical `_n03:a2` hardware suffix; v2 handles it and adds a regression fixture. Render review led to larger map labels and classroom-first browsing. Patterns, thresholds and held-out splits did not change. A template package marker resolved a distribution warning; final wheel/resource verification passed. No further statistical/model tuning was performed.

## 9. Discussion

H1 is supported as metadata resolution: all AP records are mapped, with traceable conventions and remaining unknown types. H2 is supported mechanically: student/professor activities differ on identical route/timing evidence. H3 is supported: same-room AP changes produce no false travel events in the compiler. These outcomes make the assets understandable and usable in a mini simulation; they do not validate real student/professor behavior.

## 10. Limitations

The classroom convention is supplied context, not an independent room inventory. Room function can be corrected through sourced overrides. AP association is not exact room occupancy and can change without physical movement; named-room merging only addresses explicit aliases. Wi-Fi timing is coarse and can be censored. Coordinates, travel times, role distributions and scenario activities are authored. No actual timetable, role labels, attendance ground truth, collision avoidance, crowd coordination or behavioral realism evaluation exists. The miniature playback is not an autonomous social world. Semantic rules are inspectable but bounded; LLM naming/inference was not evaluated in this extension. Native GUI testing was unavailable, but headless browser rendering and DOM checks were completed.

## 11. Conclusion and reproduction

The requested next stage is complete: observed patterns now carry real building/room names, semantic movement labels and assignable roles in a working mini simulation. Source movement assets and the earlier LLM workflow are preserved. No new real-data API export occurred.

```powershell
.venv\Scripts\python.exe wifi/pipeline/behavior-library/run.py
.venv\Scripts\python.exe -m unittest discover -s wifi/pipeline/behavior-library -p test_pipeline.py
.venv\Scripts\python.exe -m unittest discover -s wifi/implementation/social-behavior-library -p test_*.py
```

The default command verifies and reuses existing completed stages; a fresh output starts with raw extraction. Use a new output for changed input/config/code. See the [pipeline README](README.md), [guide](campus-simulation-guide.md), [methodology](methodology.md), [TODO](TODO.md), [implementation log](implementation-log.md) and [iteration log](iteration-log.md).

## References

- [S1] Liu, Y.; Kuai, C.; Liao, X.; Ma, H.; He, B. Y.; Ma, J. (2024). *Semantic Trajectory Data Mining with LLM-Informed POI Classification*. arXiv:2405.11715. [Full text](https://arxiv.org/html/2405.11715).
- [S2] Cheng, J.; Zhang, X.; Luo, P.; Huang, J.; Huang, J. (2022). *An unsupervised approach for semantic place annotation of trajectories based on the prior probability*. Information Sciences 607, 1311–1327. [Preprint](https://arxiv.org/pdf/2204.09054).
- [S3] Golze, J.; Sester, M.; Feuerhake, U.; Brenner, C. (2024). *Exploring User Semantic Annotation from Trajectories in the Scenario of Shared Locations*. AGILE GIScience Series 5, 25. [Paper](https://agile-giss.copernicus.org/articles/5/25/2024/agile-giss-5-25-2024.pdf).
- [S4] Park, J. S.; O'Brien, J. C.; Cai, C. J.; Morris, M. R.; Liang, P.; Bernstein, M. S. (2023). *Generative Agents: Interactive Simulacra of Human Behavior*. UIST. [Text](https://arxiv.org/html/2304.03442).
- [S5] Wang, J.; Jiang, R.; Yang, C.; Wu, Z.; Onizuka, M.; Shibasaki, R.; Koshizuka, N.; Xiao, C. (2024). *Large Language Models as Urban Residents: An LLM Agent Framework for Personal Mobility Generation*. arXiv:2402.14744. [Text](https://arxiv.org/html/2402.14744).
- [S6] Ju, C.; Liu, J.; Sinha, S.; Xue, H.; Salim, F. (2025). *TrajLLM: A Modular LLM-Enhanced Agent-Based Framework for Realistic Human Trajectory Simulation*. arXiv:2502.18712. [Text](https://arxiv.org/html/2502.18712).
- [S7] Yang, H.; Yao, X. A.; Whalen, C. C.; Kiwanuka, N. (2025). *Exploring Human Mobility: A Time-Informed Approach to Pattern Mining and Sequence Similarity*. IJGIS. [Manuscript](https://pmc.ncbi.nlm.nih.gov/articles/PMC11906185/).
- [S8] Wang, W.; Osaragi, T. (2024). *Learning Daily Human Mobility with a Transformer-Based Model*. ISPRS IJGI 13(2), 35. [Article](https://www.mdpi.com/2220-9964/13/2/35).
