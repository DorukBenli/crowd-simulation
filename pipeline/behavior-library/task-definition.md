# Behavior library task definition

## Current extension: named places, semantic routes and role-based mini simulation

Continue the same pipeline. User requests actual router-derived building/room names (FENS/FASS and four-digit classroom convention), meaningful movement names and assigned simulation roles. Read the AP catalog locally and join the existing asset source index; inspect duplicate routers per room. Produce reusable semantic assets and an interactive mini campus simulation with students/professors as explicit scenario assignments, not inferred device identities. Preserve source route/timing evidence and the existing LLM workflow. No new real route data export is needed.

Inputs: 613 named access points, 90 saved empirical assets, full-graph states if additional academic-room patterns are needed, previous verified splits and tests. Existing catalog uses only 36 APs and is frequency-dominated; inspect academic coverage before designing selection. Geometry is absent: use a clearly schematic layout. User supplies the four-digit classroom naming convention; other functions can come from unambiguous router text or explicit overrides. No .env inspection is needed.

Success: traceable source-to-place mapping without hardware suffixes in public labels; semantic route/phase names; explicit role assignments and provenance; place overrides; moving agents with play/pause/time/role/route controls; deterministic replay; support/timing integrity; parser and semantic ablations; old tests preserved; research, experiments and updated final report under this pipeline.

## Current extension: data-derived reusable movement patterns (2026-11-14)

User clarified that assets must be reusable movement patterns extracted from data, and requested continuation under this same pipeline. The previous authored motion executor is a consumer/baseline, not the pattern-discovery solution. Inspect and reuse full-graph per-device AP state sequences rather than infer routes from group labels.

Available: 22 calendar weeks (20 nonempty) of validated, five-minute, run-length-encoded AP states; raw coordinates, verified student/professor labels, room functions and timetables are absent. Stable device pseudonyms are local units, not people. Proposed deliverable must discover recurring ordered stays/transitions with empirical timing and support, export a reusable location-slot recipe, and instantiate it in another authored environment with independently specified geometry. Semantic roles/context must be supplied with provenance; no automatic occupational inference.

Acceptance: extract real patterns; hold out later weeks; compare one-step Markov and order-aware sequence baselines; test support thresholds and gap handling; demonstrate asset roundtrip, seeded timing, route-slot binding and time scaling; deliver an inspectable pattern catalog plus exact reproduction commands. All results stay under this pipeline; implementation extends the existing package. Existing output-ignore rules remain in force. No new real-data export is authorized by the earlier approval of six different summaries; new mining runs remain local. No new API spending is needed to discover sequences. Existing LLM interpretation remains available, but is not empirical evidence for pattern discovery.

Date: 2026-11-14. Confirmed objective: a usable end-to-end movement-to-intent-to-behavior workflow, including OpenAI semantic interpretation, as specified in the attachment. The user clarified that library means workflow, not merely Python packaging. Existing packaging work remains supporting infrastructure.

Inputs: existing schema-1 Wi-Fi behavior graph, authored population/zone/schedule configuration, eight behavior cards, optional fitted proxy model and seed. Outputs: applicability queries, validated event plans, portable self-contained behavior assets, CLI and examples.

Reuse `implementation/social-behavior-library` and upstream `crowd-simulation-group-graph`; preserve existing uncommitted work. Baseline: 26 tests pass on Python 3.12.1; 12 runs recorded before changes. Available graph: 8,289 snapshots and 7,205 links. No independent intention labels, metric coordinates, demographic labels or new environment dataset.

Success: install a wheel into an isolated directory and run away from the repository; preserve all 12 baseline plan hashes and existing tests; bundle/reload/replay assets; reject malformed/tampered assets and accidental overwrite; document Python and CLI usage. Evaluate two authored geometries with seeds 7, 19, 41, with/without evidence. This tests portability and mechanical correctness, not social accuracy.

Constraints: reuse existing extraction; CPU-first; official OpenAI SDK Responses API with gpt-6-luna, environment-loaded credentials, structured schema, redacted aggregate features, persistent cache and bounded retries. Total initial API experiment ceiling $2. No ground-truth social labels or real metric geometry. Implement deterministic baseline, optional contextual inference, semantic comparison, parameterized simulation-ready assets, a concrete visual demonstration and reproducible evaluation. Full skeletal animation and real cross-environment accuracy remain unvalidated.

## Unified execution, 2026-11-15
The requested deliverable is one runnable raw-CSV-to-semantic-asset pipeline under this folder, without dependencies on named historical runs. Preserve source data and established scientific methods. Consolidate validated outputs and remove obsolete generated runs after verification. Roles remain explicit simulation assignments.
