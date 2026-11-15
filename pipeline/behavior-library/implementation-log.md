# Implementation log

2026-11-14. Existing user changes were present in Wi-Fi README files, reports and the untracked social-behavior prototype. No commits, resets or detector/data changes were performed.

| TODO | Files / change | Validation and result |
| --- | --- | --- |
| A1–B1 | Task definition, review, methodology; pre-change baseline | 26 original tests passed; 12 canonical plan hashes saved before changes |
| C1 | `social_behaviors/{evidence,library,planner,cli}.py`, old-file compatibility imports | Original 26 tests preserved; 12/12 exact hashes and validation pass |
| C2 | `api.py`, versioned self-contained scenario recipe | Roundtrip, input/output isolation, checksum/version/no-overwrite tests pass |
| W1 | `features.py`, metric JSON and existing Wi-Fi graph adapters | Units/time-grid validation, group pair fixture and no-identifier outbound projection tests pass |
| W2 | `semantics.py`, movement/context baselines and explicit JSON schema | Synthetic context comparison: 6/8 versus 8/8; not independent real-world accuracy |
| W3 | `llm.py`, official OpenAI Responses SDK, exact model, strict schema, persistent ledger/cache, lock/retries | Four successful synthetic batches across two iterations; cache replay makes zero new requests; fake-client failure/budget/refusal tests pass |
| W4 | `motion.py`, serializable recipes, measured/authored parameter provenance, 2D formation state execution | Speed/dwell/spacing/retargeting tests pass; spacing calibration corrected from measured errors |
| W5/C3 | `workflow.py`, `demo.py`, three CLI entry points, `LIBRARY.md`, HTML/SVG report | 14-case full local/cached workflow executed; real Wi-Fi now has six approved, validated GPT-6 Luna interpretations |
| D1/W6 | `experiments/`, `test_workflow.py` | 39 tests pass; baseline, context, actual LLM and controls logged; no LLM superiority claim |
| D2 | `pyproject.toml`, wheel/sdist, isolated install smoke | Wheel imported from isolated target outside checkout; resources and workflow execute; source data/secrets excluded |
| E1 | `iteration-log.md` | Population/group-size contract fix did not improve accuracy; formation calibration fixed spacing fidelity |
| F1 | Research mapping, updated methodology, final report | Traceable sources, measured metrics, reproducible commands, limitations and resolved export approval documented |

Environment: Python 3.12.1; project-local virtualenv. Exact installed dependency versions are in `experiments/environment.txt`. Initial pip build lacked setuptools; installed locally. No external model training, GPU use or remote publication occurred. The approved real-data aggregate API experiment subsequently succeeded. Failed connection reservations were retained.

Visual QA: native computer-use pipe unavailable. HTML structure/escaped content and SVG generation checked through code and output inspection; no rendered-browser visual QA claimed. Demo is a static standalone HTML artifact, not a deployed site.

## Approved Wi-Fi follow-up
User explicitly approved the six aggregate summaries on 2026-11-14. Executed the unchanged workflow with the existing persistent ledger: eight synthetic cases reused caches, six Wi-Fi cases used two new requests. Validated all 14 semantic outputs, asset checksums and exact saved-rollout reproduction. New estimated usage cost $0.0006274; cumulative $0.0023898, accounted $0.0092894. Updated final report/demo; no implementation code changes or unnecessary full-test rerun.
# Movement-pattern extension, 2026-11-14

- P5b/P6: v1/v2 completed on verified six-week inputs in 31.46s/30.22s. Added shape quotas after training-catalog imbalance; retained support-only comparison. All 90 final assets recur in test. 55 tests pass, 12 legacy hashes match, 1,620 reuse combinations pass. Wheel installed into isolated target and verified without editable source. Node syntax check passes; rendered browser QA not performed.
- P7: completed guide and self-contained final report with measured coverage, baselines, timing error, diversity tradeoff and limits. Preserved previous report as `workflow-report-2026-11-14.md`. Ignore rules verified for generated artifacts; no new API export/spending.

- P1/P2: reviewed eight retrieved papers (six full-text, two access-limited); saved research, methodology and fixed evaluation design before implementation.
- P3: added `pattern_data.py`: validated schema-1 RLE streaming, unknown/midnight boundaries, independent support, empirical joint reservoirs and first-/second-order baselines.
- P4: added `pattern_assets.py` and `patterns.py`: versioned hashed portable assets, exact slot binding, provenance-marked context, seeded schedules, authored trajectory adapter, offline interactive catalog, examples, CLI entry point.
- P5: added `pattern_eval.py` and `experiments/run_patterns.py`: fixed later-week evaluation, support sensitivity, hypothetical gap-bridging diagnostic and source/code fingerprints.
- Initial validation: 15 new focused tests pass; all 54 package tests pass. All 12 legacy planner hashes still match and their plans validate. Synthetic end-to-end smoke exports three assets and validates 54 instantiations. No API calls or package downloads required.

# Named-campus extension

- S5 complete: final v2 completed in 41.71s, 114/114 patterns recur in held-out weeks, 41 classroom-related assets/42 named places. All 69 tests and 21 parser cases pass, 4,104 role/seed/scale checks pass, 12 planner hashes match. Isolated wheel verifies 114 Python/browser schedule comparisons, 590 hardware-free labels, resources and professor CLI. All 18 final headless browser checks pass and final screenshot inspected. Added template package marker to resolve distribution warning.
- S6 complete: current final report and campus guide written, previous final preserved as `movement-patterns-report-2026-11-14.md`; linked the new stage from prior guide and library documentation. Generated HTML/assets/results/browser profiles remain ignored. Zero external API calls and no new route-data export.

- S0/S1: inspected 613 AP names and existing source routes; reviewed eight papers (six newly retrieved full text, two reused previous full-text reviews). Specified semantics/role provenance, parsing fixtures, academic selection and metrics before implementation.
- S2: added `campus_places.py` with verified AP catalog join, hardware-suffix normalization, room-instance aliases, optional sourced overrides, explicit classroom convention, unresolved types and schematic layout. Initial 20 fixtures passed; one observed unusual hardware suffix added as a 21st regression case.
- S3: added `campus_assets.py` semantic overlays embedding unchanged movement assets; explicit role activities; co-located router compression with source-step/timing conservation; reproducible schedules.
- S4: added `campus.py`, packaged HTML/JS templates, CLI and `experiments/run_campus.py`. Added route/building/activity filters, assigned roles, populations, seed/scale, play/pause/reset/scrub, live agent roster and downloads. Browser compiler checked against Python for four roles and merged/unmerged routes.
- S5 progress: 69 tests pass and prior 12 plan hashes match. Smoke headless browser passes 18 DOM checks and screenshot inspection. Full v1 exports 114 semantic assets with 4,104 passing reuse checks; v2 parser/display repair is being verified. No new API exports or calls.


## 2026-11-15 ? U1?U4, consolidated raw-input execution

Implemented `run.py`, shared `config.json` and seven integration tests; parameterized the existing campus API's training/test weeks without changing default scientific selection. The runner invokes the existing extractor and graph exporter, then movement and campus builders; all outputs are under output/. Source/config/code signatures, file checksums, lock, stage logs, private build directories and fail/resume state prevent mixing results. Completed legacy extraction was checksum-verified and relocated; original provenance was preserved. Actual-data stages regenerated 90 movement and 114 semantic assets with identical parsed contents. Some semantic JSON key ordering differed; equality was verified structurally rather than asserting false byte identity. 69 package + 7 pipeline tests, 12 legacy plan hashes, 114 Python/browser schedules and 18 browser checks passed; screenshot inspected. No API calls or new spending. Updated the canonical README, guides and report; advanced helpers now reference canonical outputs. Cleanup is recorded separately after verification.

U4 completed: removed 16 explicitly inventoried generated directories (1525 files, 56,621,126 bytes) plus three obsolete machine metadata files. Re-ran the canonical command after deletion: all four stages verified and completed, proving no dependence on removed run folders. Rechecked all 12 legacy plan hashes. Git ignores canonical outputs and retained API records.

## 2026-11-15 ? Relocate the pipeline under Wi-Fi

Moved the entire repository-root pipeline directory to `wifi/pipeline/behavior-library`, including generated extraction/assets/simulation, API ledger/cache, fixtures and reports. All 793 existing files were verified byte-for-byte immediately after the move. Updated the runner's repository-root depth, experiment-helper paths, commands and relative research/implementation links. The migration verifies that the only fingerprinted code change is the runner's root-depth adjustment (allowing line-ending normalization); all algorithm files and saved stage hashes are unchanged. The prior code map/signature remain in the local relocation audit and manifest history. Seven raw-input integration tests pass at the new path; the actual-data pipeline resumes successfully from the wifi working directory, and all 12 legacy plan hashes match. Outputs and API state remain Git-ignored; the baseline fixture remains versioned.
