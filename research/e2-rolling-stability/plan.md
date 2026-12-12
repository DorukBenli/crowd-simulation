# E2 | Rolling-week stability at Sabancı

Protocol frozen before this run on 12 December 2026. Base revision 58705e9, behavior-generation.
Sources are Behaviour Retargeting Research Plan v3 §§7.1–7.5 (especially §7.3 E2),
behaviour-retargeting-todo.md WI-8/9 and the agreed E2 scope in the conversation.
This is a descriptive supporting experiment. Earlier project work used some of these weeks.
Do not treat this as a fresh confirmatory holdout or use the outcomes to tune extraction.

## Question and observations

How closely do patterns from earlier weeks reproduce the distribution of observations
in a different device population in the following week? Report the stability curve and
real-week reference distances. Compare recurrence with ordinary week-to-week variation.
Changes in coverage, sensor support, the mix of devices and calendar events can affect
distances. There is no pre-specified pass threshold for E2 and no claim about social ties,
identity accuracy, transfer to unseen buildings, simulation fidelity or causality.

## Fixed protocol

* Use the six consecutive Mondays in pipeline/behavior-library/config.json. For k = 3, 4, 5
  pool weeks 1 through k from arm A and evaluate on B in week k+1. Repeat with arms exchanged.
  Use identity.partition on the raw device key, before any group detection. No merged identities.
  Check disjointness on actual device keys, chronology and completeness. No future sessions in
  training, including cohort detection. Use the corrected Pacific/Turkish time reader, 24 h cap,
  five-minute states and the existing conflict and minimum-run rules. Use place_map's deterministic
  name rules, exclude off-campus APs and retain unknown types. No usage-based typing.
* Primary descriptive distances are base-2 JSD of typed 2–4-stop motif shapes, restricted
  Kaplan–Meier dwell W1 (minutes, 30 min horizon, observed starts, censor unknown ends)
  by place type and W1 (minutes) of daily occupancy mass on the 288-bin clock.
  Include distinct-place-count JSD by active device-day, place rank-frequency JSD and
  Kendall tau-b. Respect gaps and midnight. Report per-type and overall timing.
* Run v4-direct on each arm separately, aggregating zone-level structural motifs with
  existing thresholds (20 roster-days, 5 devices, 3 dates, at most 4 segments).
  Report held-out multi-segment and exact eligible sequence coverage, group sequence JSD,
  formation size W1, censored lifetime W1 and origin-conditioned next-outcome JSD.
  Keep individual and group results separate. Detection on half the campus changes crowd
  evidence, so earlier full-cohort coverage is not a target.
* For each k compute D_real as the median over all earlier unequal week pairs in both
  cross-arm directions. No observations from week k+1 enter the floor. Report raw values
  for all pairs, D/D_real for distances, 1 minus coverage or tau for similarity metrics,
  and null for undefined values or zero denominators. This describes a reference scale,
  not an equivalence test. No pooled hypothesis test. Do not fit an E1 model or oracle.
* 95% percentile intervals on fold metrics, 500 bootstrap samples, seed 7 with separate
  streams per fold. Sample whole device histories within each arm. Group results are
  conditional on detected groups and the fitted library, with fractional per-member
  attribution for multi-member events. Do not treat every stay as independent.
  Describe conditional uncertainty and missing strata. Report every fold.
* Keep raw records and all pseudonymous data under ignored output/e2 only. Track aggregate
  diagnostics, CSV/JSON tables, logs, config and implementation report here.

## Milestones and stop rule

Build local extraction and independent metric modules under crowd_simulation/retarget.
Run deterministic fixture checks, extraction, a two-arm pilot and the six comparisons.
Recompute distances independently, check the registry, and document any deviations.
CPU only, up to two concurrent detector jobs, target under 3 GB working memory per job
and 5 GB scratch. Run locally until all six comparisons and checks finish or a documented
blocker makes them invalid. Preserve null or negative findings. No external data transfer.
