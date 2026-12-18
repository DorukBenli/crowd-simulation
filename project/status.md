# Wi-Fi behaviour retargeting

**Updated 18 December 2026** · **Target venue** SIGGRAPH Asia 2027

**Current direction.** The team agreed with the professor to explore style transfer for agent behaviour and movement. We have selected a [three-term training objective](style-transfer.md#training-objective-for-the-pilot) for the pilot. It measures agreement with Wi-Fi observations, transfer of style and timing. Required activities and physical feasibility constrain which schedules the model can choose.

**Previous baseline.** The four-building evaluation is complete. The registered verdict is inconclusive. Individual improved the three pooled distances but missed the motif-window floor in 12 of 16 folds. Occupancy timing improved in only two buildings. Four resamples of one CP week lacked enough windows for the matched motif comparison. The [report](../experiments/v2/implementation-report.md) covers all 480 cases, the [registered rule](../experiments/v2/decisions.md) and its limitations.

## Current priorities

The starting data are locations mapped from Wi-Fi sessions. The immediate research question is which observed choices recur when the route and available time change. The [proposed first experiment](style-transfer.md#first-experiment) tests whether earlier visits help predict an optional stop on a new route under comparable conditions. The [project report](implementation-report.md) and [task checklist](todo.md) document the completed work below.

### Completed evaluation and retained baseline

| Order | Work | Status |
| --- | --- | --- |
| 1 | Match E2 historical controls, equalize motif samples for Jensen–Shannon divergence (JSD), and compute paired device intervals. | [Tasks 01–05 complete](../experiments/measurements/implementation-report.md). The [audit replay](../experiments/measurements/implementation-report.md#audit-follow-up) confirmed the change from 6.12× to 2.99×. |
| 2 | Diagnose missing FENS activity and decide whether to change the model. | [Volume](../experiments/v2/results/volume.csv), [trace](../experiments/v2/trace.md) and [oracle](../experiments/v2/oracle.md) complete. Retain the masked model. |
| 3 | Preregister the revised protocol, then evaluate FENS, FASS, UM and CP in both device-split directions. | [v2 registration](../experiments/v2/configs/prereg-e1-v2.json) and [independent verification](../experiments/v2/results/audit.json) complete. No exclusions or failed cases. |
| 4 | Preserve v2 as the exploratory baseline. | The [volume and timing requirements](../experiments/v2/results/decision.json) remain unmet. A change to spatial assignment is a proposal for development. |

## Decision log

When a project decision changes, update the current priorities and add a dated entry here with the decision, its rationale, the evidence and any earlier decision it replaces. Keep earlier entries for context. Record proposals separately until agreed.

### 2026-12-18 — Select the three-term objective for the style transfer pilot

**Decision.** Use `L = L_obs + λ L_style + μ L_time` for the pilot. This resolves the earlier choice between three and five loss terms. Enforce the required visits, their order, returns to the same place, route connectivity, minimum travel times and explicit deadlines when constructing feasible schedules. Score style only when the agent has a genuine choice. Reserve the time penalty for soft preferences.

**Reason and evidence.** A weighted penalty for missing a class could let a better style score compensate for skipping it. The [Wi-Fi records](implementation-report.md) give five-minute observations at mapped locations, so they cannot establish exact walking speeds or appointment deadlines. Use the map and authored task for physical and activity constraints. Treat uncertain session times as intervals. The [synthetic routes](style-transfer.md#where-the-route-matrix-flow-model-and-lora-fit) provide alternative paths for controlled tests. No comparison has established that the three-term objective outperforms the five-term proposal.

**Scope.** This choice concerns the pilot objective only. The weights, architecture, LoRA, route matrix and evaluation protocol remain open. The earlier four-building verdict and frozen evaluation remain unchanged.

### 2026-12-18 — Explore style transfer for agent behaviour and motion

**Agreed direction.** Following the discussion with the professor, the team will investigate how to transfer a behavioural or movement style across tasks and routes. The aim is to change how agents carry out a routine while controlling what they must accomplish. This sets the next research direction. The earlier placement diagnostic remains available as a control. The frozen v2 results and verdict stand.

**Evidence and limits.** The [four-building results](../experiments/v2/results/primary.csv) show that motif mix, activity volume and timing can vary separately. The [outdoor model](../crowd_simulation/retarget/corrected-campus-flow.md) already supports alternative routes under congestion, and the [noon experiment](../reports/behaviour-retargeting.md#corrected-campus-noon-release) measures how execution affects shared time. These are tools for testing style control. They do not establish that individual walking styles are identifiable in Wi-Fi sessions.

**Data clarification.** The project owner confirmed that the coordinates correspond to locations mapped from Wi-Fi sessions. The timestamps describe associations. Continuous paths between them remain uncertain.

**Proposals.** Low-rank adaptation (LoRA), a loss for spatial and temporal behaviour, a route matrix and using flow matching for path completion or prediction are options under discussion. No architecture, objective, pilot or new evaluation protocol has been adopted. The [design note](style-transfer.md) keeps these options separate from the decision.

### 2026-12-17 — Four-building result and next decision

Keep the frozen run as the exploratory baseline and do not advance a claim of successful transfer. The [paired differences](../experiments/v2/results/primary.csv) favor Individual by 0.0621 bits on motif JSD, 1.18 minutes on dwell and 7.39 minutes on occupancy. Only FENS and FASS improved on occupancy. Removing FASS changes the pooled occupancy advantage to −2.97 minutes. Only CP passed both activity limits in every fold, and Individual lost on dwell and occupancy there. The [bootstrap diagnostic](../experiments/v2/results/draw-support.csv) explains the four missing motif draws. Keep the registered sample size and thresholds unchanged.

**Proposal for the next development cycle.** Use October training data and November 7 development data to distinguish which routines survive masking from where the binder assigns their anonymous locations. A uniform activity multiplier would worsen the CP overshoot in some folds. Keep the November 14 and 21 results as a historical comparison. The scene and UPC transfer remain deferred pending a separate scope decision. No new model or validation protocol has been agreed.

### 2026-12-17 — Retain masked Individual and freeze v2

The [exact trace](../experiments/v2/trace.md) found that 10,190 of 10,193 assigned crossings survived simulated observation. Only 25 of 259,571 sampled campus handoffs failed to bind in the two seed-17 runs. The [oracle](../experiments/v2/oracle.md) raised device-minute coverage from 49.1% to 81.2% and window coverage from 29.2% to 61.4%. Occupancy timing worsened by 2.96 minutes. The diagnostic needs October FENS histories and cannot serve as a target-blind correction. Retain the current generator and both volume requirements.

For this exploratory run the [v2 rule](../experiments/v2/decisions.md) replaces v1's Group versus B4 primary contrast. Require three positive pooled lower 95% bounds and positive means in at least three buildings per metric. Both five-seed volume ratios must pass in every fold. Require all four buildings, all 16 folds, all primary pairs and all 1,000 pooled draws. Use a common primary JSD count and six matched October controls. This choice follows the sample-size effect in the measurement replay and prevents favorable aggregate scores from hiding missing folds. The 12 v1 prediction records remain separate. Group coordination remains descriptive.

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

**Volume diagnosis.** Individual reproduced 59.2% of windows entirely inside FENS and 20.7% of windows with stops on both sides of the boundary. The latter account for 87.2% of the missing windows. The subsequent [transition trace](../experiments/v2/trace.md) found very little loss during Wi-Fi observation. The relative contributions of masking and location choice remain unresolved.

**Exploratory sample-size check.** Across 200 subsamples without replacement at 33,987 windows per distribution, Individual scored 0.0863 bits versus 0.1490 for B2. The real-to-real reference rose from 0.0128 to 0.0289 bits, bringing Individual's ratio from 6.12× to 2.99×. The [16 December replay](../experiments/measurements/implementation-report.md) reproduced these rounded values and added paired device intervals. The [four-building comparison](../experiments/v2/results/primary.csv) used a smaller common sample of 7,362 windows.

[Pilot results by method and seed](../experiments/e1/results/m4-cells.csv) · [Within-building and crossing counts](../experiments/e1/results/m4-metrics.csv) · [Original E1 decisions](../experiments/e1/decisions.md) · [E2 stability report](../experiments/e2/implementation-report.md)

The group layer produced more detected tracks, with larger discrepancies in group size and lifetime. Its group motif JSD advantage nearly disappeared when sample sizes were matched. The literature review in the local `research/` folder connects these findings to proposed FENS tests for group detection and shared events on individual schedules. [Local literature review](../research/group-behavior-extraction-and-modeling.md)

## Questions after registration

- E2's two-week design and historical sampling rule remain exploratory given the limited controls and bootstrap bias. They do not define E1's reference.
- Can training outside the region alone distinguish missing routine types from mistakes in assigning locations to anonymous slots?
