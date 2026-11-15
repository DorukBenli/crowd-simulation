# Iterations

## 1 — Scope correction
User clarified that library means the full usable workflow, including LLM semantics. Kept compatibility packaging but added adapters, baseline/context inference, budgeted LLM, parameterized execution and demonstration. This is scope correction, not a scientific improvement.

## 2 — Observed population versus detected group size
First live synthetic run: LLM 5/8 accuracy, macro-F1 0.520833; movement baseline 6/8, context baseline 8/8. Gathering and dispersing records contained two tracks but `group_size=1` (largest cohesive component). LLM interpreted this as a singleton and rejected pairwise spacing evidence. Hypothesis: the input contract conflated population with group size. Added `observed_entities` and clarified component versus population semantics. Kept all scenarios and labels fixed. Follow-up results recorded separately. This is an input-contract bug fix, not evidence of broad model accuracy gains. Context-versus-observation ambiguity for transitioning remains a legitimate limitation of authored labels.

## 3 — Formation spacing calibration
After adding spacing fidelity measurement, the LLM-suggested cohesion changed the effective spacing despite preserving the observed mean spacing parameter (errors 0.4 m for stationary pairs and 0.53333 m for the walking trio). Hypothesis: measured pairwise spacing and formation control spacing use different conventions. Calibrated initial spacing by the formation chord factor and cohesion scale, retaining independent later designer overrides. Added an observed-spacing regression assertion. Re-executed local rollouts using cached LLM outputs; no additional API calls needed. Speed and dwell must stay unchanged.

## Execution failures
Initial SDK installation required network escalation. Initial live call in restricted execution failed twice with APIConnectionError; full conservative reservations retained ($0.0068996). Automatic review rejected the expanded real-Wi-Fi export; explicit user approval was requested. Synthetic-only live calls then succeeded. Editable build initially lacked setuptools in the Python 3.12 virtual environment; dependency installation resolves this environment issue.

Follow-up population-contract run: still 5/8, macro-F1 0.520833. Explanations now correctly describe two observed entities; disagreement is about slow-motion thresholds and uncertain intent, not population count. Retained truthful contract without claiming accuracy improvement.

## 4 ? Approved real-data execution
The user explicitly approved the six aggregate summaries. Ran the same model, prompt, schema, selected records and $2 ledger without modifying the methodology. Six valid high-uncertainty outputs: three dwelling, three unknown; 2/6 agreement with rules, not accuracy. This completes the previously blocked experiment. New cost estimate $0.0006274. No scientific superiority claim follows.
# Movement-pattern extraction iterations (2026-11-14)

1. V1 support-only selection: synthetic smoke and 15 focused tests passed; real extraction completed in 31.46s. All 90 assets recurred later, but training-selected shape counts were 30 transitions, 28 returns, 30 alternations and two multi-stop routes. No loop survived the cap. Hypothesis: support-only ranking suppresses useful observed shape variety.
2. V2 shape reservation: reserve up to five places per observed shape within each length, then fill by support, preserving thresholds and 90 total. Added quota/cap/support-floor test. Same split, data, timing model and prediction baselines. Final counts: 30 transitions, 25 returns, 20 alternations, 10 multi-stop routes, five loops. All recur in test. Length-4 occurrence coverage drops 1.0223% to 0.8097%; retain for usability, not predictive gains. Runtime 30.22s. One refinement after baseline; no independent confirmatory test.

No discovery execution failed. No radio-handoff fix or semantic labeling was introduced. Final validation: 55 tests pass; 12 planner hashes unchanged. Isolated wheel passes 1,620 instantiations, CLI replay and JS syntax. Browser-rendered QA was not performed. Earlier workflow iterations follow.

# Named-campus extension iterations

Final v2 result: 41.71s, 114 assets, 42 named places, 41 classroom-related routes; same held-out counts and 4,104 successful instantiations as v1. All 21 parser cases/69 tests pass. Final 18 headless interaction checks and screenshot review pass; installed wheel verifies 114 Python/browser schedule matches. Retain v2 parser/display repair. Stop: scope and verification criteria satisfied; no model tuning or API spending needed.

1. Initial smoke: 613 routers resolve to 590 places; 90 existing assets become 33 named places and 17 classroom-specific route labels under the user convention. All 14 new tests pass; all 69 tests pass. Browser native pipe unavailable; sandboxed headless Edge could not create required IPC. Approved isolated headless execution succeeded: 18 DOM interaction checks and a rendered screenshot.
2. Full v1: fixed training-only academic quotas add 24 routes; 114/114 combined routes and 24/24 additions recur in unchanged held-out weeks. 41 classroom-specific assets, 42 places; 4,104 role/seed/scale checks pass. Runtime 40.35s. No accuracy claim for roles/activities.
3. Evidence-driven v2 repair: metadata inspection found one atypical `_n03:a2` hardware suffix; strip the optional `n` prefix and add a fixture (21 total fixture cases). Render review motivated larger map labels and placing classroom routes first in the browser list. No pattern-selection, threshold or evaluation-split change. Re-run to record current code and artifacts. This is a parser/display repair, not predictive model tuning.


## 2026-11-15 ? Consolidation

Observed issue: semantic execution depended on a manually produced, version-named movement folder, so the intended raw-to-asset workflow had no single entry point. Reused the established scientific components in an explicit orchestrator; no statistical tuning or new literature method. A cold raw fixture and the actual-data cached-extraction run passed. Retained all 114 prior semantic asset contents. The first comparison incorrectly required byte-identical semantic JSON; inspection found only dictionary key order differences, and full parsed-JSON equality passed for every asset. Retained the new orchestration and removed obsolete generated runs after browser/regression verification.
