# Wi-Fi behaviour retargeting

**Updated 16 December 2026** · **Target venue** SIGGRAPH Asia 2027

We are testing whether routines learned from campus Wi-Fi logs can reproduce activity in a building excluded from training. **Individual retargeting is the primary method.** The corrected FENS pilot favors Individual on the three primary distances. It still generates only 49.1% of observed device-minutes and 29.2% of motif windows. The next step is to report volume by method, direction and seed before changing the model.

## Current priorities

Use the [active task checklist](todo.md) to track implementation and verification.

| Order | Work | Status |
| --- | --- | --- |
| 1 | Match E2 historical controls, equalize motif samples for Jensen–Shannon divergence (JSD), and compute paired device intervals. | [Tasks 01–05 complete](../experiments/measurements/implementation-report.md). The [audit replay](../experiments/measurements/implementation-report.md#audit-follow-up) confirmed the change from 6.12× to 2.99×. |
| 2 | Diagnose missing FENS activity, report volume ratios for every method, and run a simple FENS oracle to distinguish transfer errors from simulator limitations. | The largest shortfall is in windows crossing the building boundary. The cause remains open. |
| 3 | Preregister the revised protocol, then evaluate FENS, FASS, UM and CP in both device-split directions. | The revised protocol is still open. |

## Decision log

When a project decision changes, update the current priorities and add a dated entry here with the decision, its rationale, the evidence and any earlier decision it replaces. Keep earlier entries for context. Record proposals separately until agreed.

### 2026-12-16 — Measurement audit follow-up

For the development replay, keep every contributing fold and building in each valid bootstrap draw. Allowing a region to disappear produced a spurious interval of [0, 10] minutes for two constant effects that cancel. The [regression test](../experiments/e1/tests/test_primary_uncertainty.py) now gives [0, 0] on 153 complete draws out of 200. E2 also applies the existing requirement for a known training sequence to every matched group subsample. These corrections leave the future protocol and its eligibility decisions open.

After the cache, sampling and reporting fixes, [independent verification](../experiments/measurements/implementation-report.md#audit-follow-up) passed with only the current real feature cache. All six measurement files matched their earlier hashes. The FENS volume gap remains the next priority.

### 2026-12-16 — Measurement corrections applied to exploratory results

The [replay](../experiments/measurements/implementation-report.md) implements the 15 December decision. It preserves the original E1 and E2 tables and leaves the simulator unchanged. The settings below describe this development analysis. They remain proposals for the revised preregistration.

- Compare two pooled weeks to the next week in E2. Three earlier weeks permit exactly one such historical control on 7 November. The later dates permit two and three. Use the same direction and frozen motif categories throughout each comparison. Set the window count from historical controls alone so the test volume cannot change its reference. [Calendar](../experiments/measurements/plan.md#e2-calendar) · [Old and revised references](../experiments/measurements/results/e2-matched.csv)
- Match Individual and B2 at 33,987 windows per side, the minimum across the primary FENS comparisons. With 200 subsamples the mean real reference rose from 0.01283 to 0.02886 bits, while Individual rose from 0.07853 to 0.08631. This explains the smaller ratio. The full activity counts are unchanged. [Cells](../experiments/measurements/results/e1-cells.csv) · [Real-week controls](../experiments/measurements/results/e1-controls.csv)
- Use one whole-device draw per arm and paired simulation seeds for each E1 contrast. The combined paired differences favor Individual by 0.06266 bits on motif JSD, 2.17 minutes on dwell and 31.13 minutes on occupancy. The E2 matched motif percentile intervals show bias and some draws had too few windows. Treat them as diagnostics. [Paired intervals](../experiments/measurements/results/e1-contrasts.csv) · [E2 limitations](../experiments/measurements/implementation-report.md#e2-historical-controls)

### 2026-12-15 — Professor feedback on the E1 and E2 drafts

| Decision | Rationale |
| --- | --- |
| Lead with Individual. Evaluate the group layer separately for coordination. | Individual led on motif shape, dwell and occupancy timing. Group improved group-specific JSD but lost to B2 on individual motif JSD. |
| Require Individual to beat B2 Markov on motif JSD and dwell distance, and B4 Timetable on occupancy timing distance. Require simulated-to-observed ratios of 0.5–2.0 for both device-minutes and motif windows. | The previous Group-versus-B4 motif comparison was too easy. A close distributional match can also hide missing activity. |
| Use matched references, equal-size JSD comparisons and whole-device cluster bootstrap intervals. | E2 compared pooled history against a single week but used pairs of single weeks as its reference. Overlapping windows from one device also share observations. |
| Train on the weeks starting 17, 24 and 31 October 2016. Use 7 November for development and reserve 14 and 21 November for the revised four-building run. | This separates model development from evaluation. Earlier E2 analyses already examined these weeks, so the study remains exploratory. |
| Limit the oracle to FENS for now. Defer the G score and full oracle validation. Revisit the end-to-end scene and UPC transfer after the four-building results. | First establish how much of the discrepancy comes from transfer and how much persists when the simulator has historical FENS data. |
| Target SIGGRAPH Asia 2027. | The revised schedule allows time for the measurement work and the four-building evaluation. |

**Protocol history.** The [original E1 protocol](../experiments/e1/configs/prereg-e1-v1.json) was frozen on 14 December 2026. The [run registry](../experiments/e1/registry.jsonl) contains 12 completed M5 prediction records under that version. No completed M5 scoring report was found. Preserve that record and document what changes in the revised preregistration.

## Evidence behind the decisions

### FENS development pilot · Week starting 7 November 2016

Means across five seeds and both device-split directions, using the original scoring procedure. Lower distances are better. The final two columns show simulated volume as a percentage of observed volume. The target range is 50–200% for each.

| Method | Motif JSD (bits) | Dwell W1 (min) | Occupancy W1 (min) | Device-minutes | Motif windows |
| --- | ---: | ---: | ---: | ---: | ---: |
| B1 Random | 0.2796 | 3.50 | 141.85 | 47.7% | 35.4% |
| B2 Markov | 0.1406 | 3.55 | 143.00 | 47.8% | 31.7% |
| B4 Timetable | 0.7454 | 10.90 | 64.75 | 44.4% | 2.7% |
| **Individual** | **0.0785** | **1.38** | **33.62** | **49.1%** | **29.2%** |
| Group | 0.1490 | 2.22 | 37.28 | 55.1% | 23.1% |
| Shuffled | 0.1493 | 2.18 | 38.47 | 54.0% | 22.8% |

**Volume diagnosis.** Individual reproduced 59.2% of windows entirely inside FENS and 20.7% of windows with stops on both sides of the boundary. The latter account for 87.2% of the missing windows. This identifies where the shortfall occurs. The effects of masking, travel constraints and Wi-Fi observation remain untested.

**Exploratory sample-size check.** Across 200 subsamples without replacement at 33,987 windows per distribution, Individual scored 0.0863 bits versus 0.1490 for B2. The real-to-real reference rose from 0.0128 to 0.0289 bits, bringing Individual's ratio from 6.12× to 2.99×. The [16 December replay](../experiments/measurements/implementation-report.md) reproduced these rounded values and added paired device intervals. The revised protocol remains open.

[Pilot results by method and seed](../experiments/e1/results/m4-cells.csv) · [Within-building and crossing counts](../experiments/e1/results/m4-metrics.csv) · [Original E1 decisions](../experiments/e1/decisions.md) · [E2 stability report](../experiments/e2/implementation-report.md)

The group layer produced more detected tracks, with larger discrepancies in group size and lifetime. Its group motif JSD advantage nearly disappeared when sample sizes were matched. The literature review in the local `research/` folder connects these findings to proposed FENS tests for group detection and shared events on individual schedules. [Local literature review](../research/group-behavior-extraction-and-modeling.md)

## Open questions before preregistration

- Should the revised protocol retain the two-week E2 design and historical sampling rule given the limited controls and bootstrap bias?
- What sample-size rule, confidence interval criterion and aggregation across buildings will define a win on each primary metric?
- At which stage do FENS boundary crossings disappear, and how much of the shortfall remains with the FENS oracle?
