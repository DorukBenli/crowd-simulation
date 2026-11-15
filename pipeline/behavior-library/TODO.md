# Implementation TODO

Named-campus extension (S1–S3):
- [x] S0 Inspect AP names/source coverage and review eight sources before design.
- [x] S1 Specify place conventions, role provenance, academic selection and evaluation (depends S0).
- [x] S2 Implement tested AP/place resolver and sourced overrides (S1; depends S1).
- [x] S3 Implement semantic assets, role activities and faithful schedule compilation (S2; depends S2).
- [x] S4 Build named-place mini simulation with interactive agent/route controls (S2; depends S3).
- [x] S5 Run parser/semantic ablations, training-only academic coverage extension, held-out evaluation and regression/replay/UI checks (S3; depends S4).
- [x] S6 Record measured results, iteration evidence, guide and current final report; preserve previous reports (depends S5).

Current movement-pattern extension (methodology M1–M3):
- [x] P1 Inspect state files and available labels; review eight papers and document decisions (M1).
- [x] P2 Specify schema, support/timing algorithm, chronological split and baselines before implementation (M2–M3; depends P1).
- [x] P3 Implement validated streaming states and support discovery; test gap/day boundaries and independent support (M1–M2; depends P2).
- [x] P4 Implement portable assets, seeded replay, binding and catalog viewer; test corruption and timing controls (M2; depends P3).
- [x] P5 Implement fixed split evaluation, support/gap diagnostics and reproducibility manifests (M3; depends P3).
- [x] P5b Address v1 support-cap shape imbalance with training-only shape quotas; compare unchanged split and retain measured tradeoffs (M3 refinement; depends P6 v1).
- [x] P6 Execute smoke, full experiment, existing regression checks and two-environment reuse tests; record errors and justified fixes (M3; depends P4/P5).
- [x] P7 Update guide, implementation/iteration logs and final report with actual results and limitations (depends P6).

Confirmed scope extension (user correction):
- [x] W1 Implement Wi-Fi summary and metric trajectory adapters with capability-aware features (methodology 0).
- [x] W2 Implement movement/context baseline and explicit semantic JSON contract (depends W1).
- [x] W3 Implement gpt-6-luna Responses adapter, schema validation, privacy allowlist, cache, persistent budget/usage and bounded retries (depends W2).
- [x] W4 Convert interpretations to reusable motion recipes and executable 2D rollouts with provenance and parameter controls (depends W2).
- [x] W5 Provide one-command workflow and offline visual demonstration (depends W3/W4).
- [x] W6 Run synthetic baseline/context/LLM ablations, real graph smoke, group/fidelity/control metrics, API budget/recovery tests (depends W5).

- [x] A1 Inspect existing code/data/user changes; baseline 26 tests pass (methodology 1).
- [x] A2 Review eight sources and document applicability/access limitations (methodology 3).
- [x] B1 Record 12 pre-change runs and model fingerprint; complete before implementation (methodology 5).
- [x] C1 Package core with relative imports/resources and compatibility shims; preserve legacy tests (methodology 2; depends B1).
- [x] C2 Add facade and versioned portable assets; validate roundtrip, defensive copies, corruption and config rejection (methodology 2; depends C1).
- [x] C3 Add installed CLI and Python quickstart; test away from checkout (methodology 2; depends C2).
- [x] D1 Compare all baseline hashes; execute evidence/geometry sensitivity and duration control (methodology 4–5; depends C3).
- [x] D2 Build/install distribution and verify contents exclude data/secrets/generated local outputs (methodology 5; depends C3).
- [x] E1 Investigate observed failures, fix smallest cause, record iteration evidence (depends D1/D2).
- [x] F1 Write examples, logs and self-contained final report with measured results and limits (depends D1/D2/E1).

Completed approved external experiment: the user explicitly approved the six aggregate summaries on 2026-11-14. Two new gpt-6-luna requests completed; 6/6 outputs passed schema/evidence checks with high uncertainty. All 14 assets and saved rollouts validated. See api-state/approved-run-wifi-audit.json. No export approval blocker remains.

## Unified execution (2026-11-15; methodology U1)
- [x] U1 Add one raw-input runner, shared configuration, provenance and resumable stages.
- [x] U2 Verify a cold raw CSV-to-simulation run, resume, failure and corruption handling.
- [x] U3 Regenerate canonical actual-data assets; verify regression and browser parity.
- [x] U4 Remove superseded generated runs after replacement; update commands and final report.
