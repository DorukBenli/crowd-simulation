# Methodology

## 0. Confirmed workflow scope
The user clarified during implementation that the requested library is the full workflow in the attached brief, including LLM interpretation. The following extension supersedes the packaging-only scope below while retaining its reproducibility tests.

### Movement and semantic contract
Wi-Fi adapter reads validated detector graph snapshots/adjacent links and produces pseudonymous episode summaries: group size, observed windows, standing/walking/unclassified proxy fractions, membership growth/shrinkage and time bucket. Never infer meter speeds from AP records. A separate metric-trajectory JSON adapter computes speed, displacement, dwell and pairwise co-motion on synthetic/reference 2D tracks, preserving source resolution/units. Semantic context is explicit (zone function and optional schedule cue), not inferred from device identities. No student/nonstudent classifier without data.

### Intent and LLM
Rule baseline labels observable patterns, then proposes uncertain intents. Optional context distinguishes waiting/meeting/transition hypotheses. LLM receives only allowlisted aggregate fields, evidence IDs, authored context and parameter limits, in bounded batches. Strict JSON contains classification, explanation, supporting evidence IDs, alternatives, uncertainty and suggested asset parameters. Validate schema and evidence references; reject invalid/refused/incomplete answers. Keep LLM interpretation separate from observation and numerical feature extraction. No claim that valid evidence IDs prove prose groundedness.

### Budget and recovery
Use gpt-6-luna, official SDK, Responses structured JSON. Defaults verified from official model docs on 2026-11-14: standard input $0.10/M and output $0.50/M; use conservative reserve including request/schema byte bounds, output cap and retry attempts. Persist reservations before calls, usage after calls, retain uncertain charges for failed requests, use an exclusive lock to prevent concurrent overspend and cache validated responses by model/prompt/schema/features. Stop before exceeding $2; report usage-derived cost separately from unavailable invoice cost. Load only OPENAI_API_KEY from environment/.env; never log request errors that may contain credentials.

### Assets and execution
Create versioned behavior recipes with semantic output, numeric parameters, provenance, triggers, alternative interpretations and uncertainty. Wi-Fi yields authored movement controls with explicit provenance; metric traces support measured speed/dwell/spacing. Execute a simple 2D finite-state/steering rollout (move/wait/group variants), with designer-set destination, speed, dwell, spacing, seed and cohesion; no learned skeletal animation or collision avoidance claim. Portable event planner remains available for membership plans.

### Evaluation extension
Run deterministic movement-only, contextual and LLM variants on labeled synthetic scenarios; report accuracy/macro-F1/confusion and evidence-reference validity, with synthetic-label limitations. Real graph: descriptive coverage, semantic examples, no social F1. Test pairwise group precision/recall on synthetic tracks, speed/dwell/spacing fidelity and predictable control changes, source/target synthetic geometry retargeting, cached rerun, refusal/error/budget tests. A no-context ablation is meaningful; independent human explanation quality and real transfer remain unmeasured. Keep expensive experiment budget at $2, start with one small live batch. Failure to access API must be reported, not replaced silently by templates.

## 1. Formulation
Given graph G, authored scene C, catalog K, optional aggregate model M and seed s, retain existing planner P(C,K,M,s). Produce a versioned reusable asset A containing C,K,M, metadata and integrity checksum; generation yields P unchanged. An asset is a scenario recipe at the behavioral event layer, not an animation clip or a detected intention.

## 2. Architecture
```mermaid
flowchart LR
  R[Wi-Fi observations] --> E[Existing extractor]
  E --> G[Behavior graph]
  G --> M[Aggregate proxy model]
  C[Authored zones and schedule] --> A[Portable behavior asset]
  K[Eight behavior cards] --> A
  M --> A
  A --> Q[Context eligibility]
  A --> P[Seeded event planner]
  P --> V[Independent replay validation]
  V --> O[JSON event plan for downstream consumers]
```
Package the existing algorithms with relative imports, packaged resources, a public facade and CLI entry points. Preserve old script entry points through shims. Bundle config/catalog/model in an asset so validation never depends on repository-relative files. Deep-copy inputs and returned state. Use schema version 1, strict field validation and SHA-256 canonical serialization for accidental corruption detection (not authentication). Reject unknown versions and output overwrites. Export no raw graph memberships in default assets: existing model aggregates counts; provenance supplied by callers may contain their own metadata.

## 3. Foundations and design choice
Adapt event/motion separation from P5/P6 and control-specific evaluation from P7. Preserve observation-versus-hypothesis distinction highlighted by P1/P2/P8. Reuse all numerical algorithms, backoff policy and eight operation semantics. Python facade, packaging and asset envelope are proposed engineering changes. No model training. The confirmed extension uses optional LLM interpretation with a deterministic baseline; diffusion training remains infeasible without appropriate metric/skeletal data.

## 4. Hypotheses
H1: packaging preserves all 12 pre-change canonical plan hashes. H2: a wheel works outside the checkout, including resource lookup, CLI and asset replay. H3: asset corruption and invalid config are rejected; generated plans preserve roster/time/geometry invariants. H4: duration-scale controls change durations predictably in a controlled single-operation fixture.

## 5. Evaluation
Baseline: pre-change 26-test suite plus campus/compact x authored/evidence x seeds 7,19,41. Same existing full graph for parity only, no train/test accuracy claim. Primary metric exact hash agreement; secondary validity, roundtrip equality and runtime. Evidence/no-evidence and two geometries are sensitivity checks, not accuracy improvements. Add meaningful API isolation, tampering, unknown-version, no-overwrite, CLI and installed-resource tests. Build wheel and sdist; install to isolated local target and exercise from a temporary working directory. Budget: CPU-only local runs and a persistent $2 ceiling for requested gpt-6-luna experiments. Independent real labels are absent; synthetic-label macro-F1 and synthetic motion fidelity are reported separately without real social generalization claims.

## 6. Risks and alternatives
Resource paths, global import collisions, mutable caller dictionaries, stale bundled parameters and incomplete serialization are key library risks. Exact parity and away-from-checkout testing address these. Asset checksums are not security signatures. Existing geometry thresholds/durations remain authored. Semantic context, group detector accuracy and real cross-environment transfer require separate studies.

## 7. Final controlled iteration
Added observed population separately from largest detected group size after LLM misinterpretation; no accuracy gain measured. Calibrated metric mean spacing to the formation geometry and initial cohesion before designer overrides. Controls use a fixed template asset (cohesion 0.7), avoiding a saturated LLM suggestion of cohesion 1 that would make a 1.0 intervention a no-op. These are software/measurement corrections, not new learned models.
# Current extension: empirical reusable movement assets

### Recorded refinement after v1 (training-catalog observation)

V1 selected 30 two-state transitions, 28 returns, 30 alternating patterns and only two multi-stop patterns; no loop survived the support-only top cap. For reusable catalog variety, v2 reserves up to five slots per observed shape within each length, then fills the remaining slots by device-day support. All original support thresholds and the 30-per-length cap remain. Compare support-only and shape-diverse selection on the identical split; retain diversity for usability, not because of test-score gains. This is an exploratory follow-up using the same held-out weeks, not an independent confirmatory experiment. Source sequences, timing and baselines are unchanged. No radio-handoff correction is claimed.

## M1. Formulation and observations

Input: complete schema-1 full-graph `states` files, five-minute RLE AP associations. A case is a pseudonymous device on a source-local calendar day. Split at midnight and every unknown interval; never concatenate across either boundary. AP association durations are observed proxies. Endpoint runs touching gaps/day boundaries are censored. No geometry or occupation can be learned from these observations alone.

## M2. Discovery and asset representation

Mine contiguous ordered AP tuples of lengths 2–4. Support counts distinct device-days, capped once per case; also require >=5 distinct devices and >=3 dates. Initial experiment: >=20 device-days, up to 30 assets per length. Two streaming passes: count candidate support and transition baselines; then collect candidate device/date support and bounded empirical timing reservoirs. Sample one random occurrence per device-day before a seeded reservoir of at most 128 joint observed-stay vectors. Preserve within-example duration dependence, censor flags, and start-minute/weekday context. Timing quantiles describe this reservoir; support counts describe all qualifying observations.

Replace source AP names with equality-preserving slots (A→B→A becomes L0→L1→L0). Keep source route provenance only in a separate local index. A portable versioned/hash-checked JSON asset contains route, support, joint timing samples, quantiles, categorical pattern shape and explicit limitations, with no source device/AP IDs. Rebinding assigns slots to target named positions; seeded execution samples one vector and applies a positive time scale. User-specified transition times and straight-line interpolation are authored geometry, not recovered source motion. Repeated slots must return to the same target. Semantic annotations need supplied source/context; student/professor classification remains unavailable.

This bounded contiguous algorithm and support/timing schema are task-specific adaptations, not a novel method or full PrefixSpan/TiPam reproduction. P1/P2 motivate order/time/support. P3/P4 motivate separating reusable parameters from observations. P6 motivates explicit gaps.

## M3. Evaluation fixed before implementation

Six nonempty weeks: train 2016-10-17, 10-24, 10-31, 11-07; held out 2016-11-14, 11-21. These provide regular-term coverage with bounded CPU/memory cost; other weeks are not used to choose parameters. Same devices may occur across time: this tests future observations, not new-person generalization. Verify compressed file hashes against the manifest. Source bin preprocessing is inherited; retrospective group/recurrence labels are not used.

H1: later weeks contain supported recurring routes. Measure held-out exact tuple occurrence coverage and distinct-device-day coverage, separately by length, and catalog reuse fraction. H2: two-location context improves next-AP accuracy versus one-location context. Train maximum-frequency next-AP counts, deterministic ties; second order backs off to first, then global frequency. Evaluate both on the same positions with >=2 preceding observed AP runs. Report coverage of second-order contexts and full denominator including unseen states. H3: selected pattern-position median improves MAE of observed uncensored duration versus global training median, on identical matched held-out positions; also compare AP-only median. Report overlap-weighting explicitly.

Fixed diagnostics: support thresholds 10/20/50 (same top-30-per-length cap), plus count of extra transitions created by bridging a single five-minute unknown interval. Do not select thresholds based on test performance. Tests: gap/day splitting, support across devices, timing reservoir bounds, schema/hash corruption, deterministic replay, equality-preserving slots, invalid parameters and input data, fixed temporal splits. Reuse in two authored geometries at scales 0.5/1/2 with seeds 7/19/41. Existing 39 tests and 12 plan hashes must remain valid.

Budget: local CPU, one main run plus smoke/diagnostics; no GPU, network export or new API spending. If long-route coverage is poor, report it; do not relax observation integrity. LLM annotations can continue in the existing workflow but are not a source of extracted movement evidence. No occupational-label claim or statistical-significance claim without labeled/independent evaluation.

---

# Current extension: semantic campus assets and mini simulation

## S1. Place mapping

Verify `access_points.jsonl.gz` against the dataset manifest; join local source-index AP IDs to catalog names. Strip @site and hardware suffixes; normalize case/building tokens. Parse FENS/FASS four-digit rooms as classrooms under the user's explicit naming convention (record source as user convention, not independent ground truth). Explicit `Amfi`, `Sinifici`, `koridor`, `merdiven`, `cafe`, `gate/kapi`, `outway/outdoor`, `avlu`, `otopark` indicate lecture theatre/classroom/corridor/stairs/cafe/gate/outdoor/courtyard/parking. Other room codes remain generic rooms; unmatched locations remain unknown. Do not repair irrecoverable source encoding by guessing. Merge only equal canonical named rooms with known router-instance suffixes, not nearby room numbers. Allow explicit sourced overrides for label/type/position and validate them.

## S2. Semantics, roles and execution

A semantic asset embeds the unchanged empirical movement asset, per-slot named-place bindings, source mapping fingerprint, semantic route title, type/rule/evidence, and eligible scenario roles. Distinguish observed names, user room convention, inferred activity hypotheses and assigned roles. Rule order: same-place association change; classroom transfer/visit/return; cafe/library visit; gate arrival/departure; cross-building/within-building transfer; loop/circulation. Titles include real place labels. Student classroom activity is 'Attend class (scenario)', professor is 'Teach class (scenario)'; these are assignments, never inferred original occupations. Both roles can reuse the same route. Staff/visitor roles use non-teaching activity names.

Sample the original joint observed-stay vector with a deterministic seed. Collapse only consecutive equal semantic places into a single stay, summing durations and preserving source-step indices/censor flags. No travel event for a same-room AP change. Other transitions receive explicit authored travel time. Preserve source support without recounting merged-room patterns. Use deterministic schematic building/room coordinates, with optional supplied positions. No geographic accuracy or navigation realism claim. Export complete semantic JSON assets, scenario JSON and self-contained animated HTML with route/building/role selection, population, play/pause/reset/scrub/speed, agent activity details and downloads.

## S3. Coverage and fixed experiment

Retain the existing 90 assets. To show FENS/FASS classrooms absent from much of the top-support catalog, reuse the exact training weeks/seed/thresholds from the previous experiment and add up to four candidates per length (2/3/4) per academic building FENS/FASS, with a classroom and at least two distinct semantic places. Rank by training device-day support only; deduplicate existing IDs. This is coverage selection, not discovery of student/professor identities. Evaluate added patterns on the unchanged held-out weeks. No holdout-based selection or threshold tuning.

Baselines: generic slot labels; router-name mapping without the four-digit classroom convention; full semantics. Metrics: readable-place coverage, classroom-specific naming coverage, duplicate-room changes suppressed, unresolved types, added-asset held-out reuse and exact-route coverage, schedule duration/route preservation, role provenance, deterministic outputs and parser fixture agreement. Author parser/role fixtures before coding; they validate the stated rules, not real room-use accuracy. Verify regression tests and browser interaction if the available computer/browser surface supports it. Local CPU budget: one training refit plus evaluation, no new API requests. H1 naming resolves source metadata; H2 explicit roles produce different scenario activities on identical evidence; H3 co-located routers should not animate physical trips. No activity-accuracy hypothesis without labels.

---


## U1. Unified execution and cleanup (2026-11-15)
Reuse the existing extraction, contiguous-pattern mining, semantic mapping and simulation compilers without changing their scientific rules. One runner owns extraction, movement and campus outputs under output/. Accept a completed extraction only after checking its original raw-source hash and every declared artifact hash; retain its original code provenance. Cold execution invokes the raw CSV extractor. Persist input/config/code signatures and per-stage artifact hashes for safe resume; refuse changed or corrupted results. Test cold raw CSV execution on a known multi-week fixture, then regenerate actual-data movement and semantic outputs using verified cached extraction. Retain baseline parity fixtures and API expense/cache state. Delete obsolete generated run directories only after successful replacement, using a checked explicit path list. No new network exports or API charges. This is orchestration of the existing researched method, not a new scientific method requiring another literature search.
