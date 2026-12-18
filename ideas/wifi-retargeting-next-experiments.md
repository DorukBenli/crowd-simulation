# Can the missing journeys be recovered?

**Two research proposals for Wi-Fi behaviour retargeting · 18 December 2026 · SIGGRAPH Asia 2027**

Start with a question that could change what the team builds next. **If we kept every sampled day exactly as it is, could any legal placement of those visits reproduce the missing trips?** An answer would separate a shortage of suitable routines from a failure to find or select the right locations. A second project asks how much confidence an animator should place in a crowd that already matches the measurements.

| Rank | Project | Novelty assessment | First decision |
| --- | --- | --- | --- |
| 1 | [Can placement alone recover the missing journeys?](#1-can-placement-alone-recover-the-missing-journeys) | Promising | Test the attainable counts for the current FENS days before changing the generator. |
| 2 | [Can two crowds look identical to Wi-Fi and react differently to a queue?](#2-can-two-crowds-look-identical-to-wi-fi-and-react-differently-to-a-queue) | Promising, conditional on scene work | Test an exact pair of indistinguishable baseline runs and a fixed slowdown on synthetic data. |

Both are proposals. The [decision log](../project/status.md) retains version 2 as the exploratory baseline. No decision, evaluation setting or model has changed. The numerical thresholds proposed below are screening rules for discussion. They do not amend the registered evaluation.

## Research context

The [project report](../project/implementation-report.md) describes the full pipeline, from Wi-Fi sessions to typed routines and a simulator that assigns their anonymous locations. A motif window is a stretch of two to four consecutive stops. A crossing window contains stops both inside and outside the target building. One boundary transition can appear in several windows.

The [four-building evaluation](../experiments/v2/implementation-report.md) completed 480 cases. Individual reproduced the mix of motifs more closely than B2 Markov in all four buildings, yet it missed the minimum window volume in 12 of 16 folds. Crossing windows accounted for 82.4-88.0% of the missing windows in FENS, FASS and UM. CP had an overall surplus. The [development trace](../experiments/v2/trace.md) preserved 10,190 of 10,193 assigned FENS crossings through observation in two runs. The [historical-data diagnostic](../experiments/v2/oracle.md) improved volume but worsened occupancy timing.

### A new check on the development data

Fewer devices visiting FENS could by itself explain a large shortfall in visits. I separated the number of active device-days from the activity on each of those days. These are descriptive calculations from the [ten existing masked Individual cases](../experiments/v2/results/volume.csv) for 7 November 2016. A device-day counts one device observed in the target on one day.

| Simulated as a percentage of observed | Train A, score B | Train B, score A | Mean |
| --- | ---: | ---: | ---: |
| Active device-days | 47.1% | 48.1% | **47.6%** |
| Device-minutes per active device-day | 103.0% | 103.2% | **103.1%** |
| Internal windows per active device-day | 122.0% | 126.5% | **124.2%** |
| Crossing windows per active device-day | 42.9% | 44.0% | **43.5%** |

For each case, divide the simulated count by the observed count. For each of the last three rows, divide that ratio by the case's active device-day ratio before averaging. Each direction has five equally weighted seeds. Across all ten cases the crossing rate ranged from 42.0% to 44.8% of observed. Both denominators refer to activity in FENS. Windows retain stops outside it.

**Implication.** The simulation reaches fewer device-days. On the days it reaches, time in the building is close to the observed mean, internal sequences are already frequent and crossing sequences remain scarce. Multiplying the population by a constant leaves those rates unchanged in the absence of interactions. The populations differ, so these ratios cannot identify which individual behaviour changed or why.

### Could window overlap explain the crossing deficit?

For seed 17 only, I summed both directions in the [transition trace](../experiments/v2/results/transitions.csv) and the [FENS volume table](../experiments/v2/results/volume.csv). I counted incoming and outgoing transitions after detection. These totals describe different device populations on the same development week.

| Source | Boundary transitions | Crossing windows | Windows per transition |
| --- | ---: | ---: | ---: |
| Simulated Individual | 10,190 | 39,339 | 3.86 |
| Observed devices | 50,485 | 192,276 | 3.81 |

The simulation produced 20.2% of observed boundary transitions and 20.5% of observed crossing windows. In these two runs, the large deficit is already visible when each change of side counts once. The ratios above describe totals. A window can contain several transitions.

There is also a simple check on any proposed remedy. Within a continuous span, one boundary transition can occur in at most one two-stop window, two three-stop windows and three four-stop windows. Every crossing window contains at least one such transition, and each transition supplies a two-stop window. If H counts transitions and C counts crossing windows at the same stage, **H ≤ C ≤ 6H**. This follows from the [window enumerator](../crowd_simulation/retarget/motif_library.py) and [regional scorer](../experiments/e1/metrics.py). I also checked all 8,188 binary inside/outside sequences of lengths 2 through 12.

With 10,190 detected transitions, even the most favourable overlap permits at most 61,140 crossing windows, or 31.8% of the observed total. Reproducing all 192,276 would require at least 32,046 transitions. This is a necessary condition for exact count recovery in the pooled example. It is neither a new acceptance threshold nor a bound on how many crossings a different placement could create.

### Scope and evidence

Use the weeks starting 17, 24 and 31 October 2016 for fitting. Use 7 November for FENS development with the same two device directions. The weeks starting 14 and 21 November have already been examined. Reserve them for historical comparisons. The [measurement replay](../experiments/measurements/implementation-report.md) documents sample-size effects. [Weekly stability](../experiments/e2/implementation-report.md) shows why a real-week reference depends on its construction. Keep private records and individual schedules local.

The project has a CPU implementation, a location search, a linear and integer optimizer, an observation model and a synthetic [noon release](../reports/behaviour-retargeting.md#corrected-campus-noon-release). The second project would require a decision to reopen scene work. Neither proposal depends on a new campus, a GPU or a human study for the pilot.

## Research opportunities

| Opportunity | Classification | Evidence and remaining uncertainty |
| --- | --- | --- |
| Distinguish missing routines from choices among places | Explicit project gap | The [masking review](../research/routine-masking-and-location-assignment.md) proposes changing the binder with routines fixed. Nomad and SeMoFlow already separate representations and destinations [1, 2]. The team still needs a way to tell when no tested binder could have succeeded. |
| Measure which combinations of counts are possible | Inferred gap | The conditional rates above point in opposite directions. OASIS and Mitomi et al. optimize schedules and placements [3, 4]. Li et al. show calibrated counts can hide incorrect demand [5]. Whether the same assignment can satisfy all campus counts is unknown. |
| Find what observation leaves ambiguous after an edit | Cross-disciplinary opportunity | Wi-Fi filtering changes extracted flows [6]. Hidden behaviour is harder to recover in richer simulations [7, 8]. Work on counterfactual bounds [13] motivates looking for different executions consistent with identical measurements. |
| Separate shared activity from accidental overlap | Explicit project gap | The [group review](../research/group-behavior-extraction-and-modeling.md) already proposes matched events, participant permutations and detector tests. Gen-C and temporal network controls [9, 11, 12] weaken the case for a separate paper on shuffling. Use fixed rosters in the second project. |

## Supplemental literature

The [supplemental review](../research/wifi-retargeting-feasibility-and-crowd-edits.md) compares 13 papers and records the search, quantitative results and limitations. Three findings changed the shortlist. Separating schedules from places is established [1-4]. Matching aggregate counts can mislead about latent demand [5, 7]. Steering a crowd and comparing simulated group graphs are established too [9, 10]. The proposals below ask what is **attainable** and what remains **ambiguous**. Neither distinction establishes novelty on its own.

The [SIGGRAPH Asia 2026 technical papers guidance](https://asia.siggraph.org/2026/submissions/technical-papers/) includes animation and simulation. I use that edition as a guide to venue fit. These are research proposals for the team's 2027 target. The strongest graphics evidence would show the same routine or the same measured crowd giving rise to visibly different executable outcomes.

## Proposed ideas

### 1. Can placement alone recover the missing journeys?

**Research question.** With the sampled routines, time intervals, number of agents and permitted scene fixed, what combinations of internal windows, crossing windows, active device-days and minutes can the simulator produce?

**Motivation and gap.** A search may find a crossing for every transition in isolation, even though the choices conflict. Consider a classroom, a café and a return to the same classroom. For the two adjacent pairs, the possible counts of (crossing, internal) are (2, 0), (0, 2) and (0, 0). No placement yields (1, 1). This follows by enumerating the four inside/outside assignments of the two locations. Shared locations and limited capacity introduce more conflicts across a population.

**Hypothesis.** On the FENS development data, the current search or ranking excludes useful placements. A different assignment of those same days can recover a material share of missing crossing windows without reducing internal activity or increasing excess demand. The alternative is equally useful. Some combinations may be impossible even with an ideal ranking.

**Proposed contribution.** Produce either an executable schedule showing that a requested combination is possible, a valid upper bound ruling it out under stated assumptions, or an explicit unresolved result. Explain which constraint limited each change. Pair this diagnostic with a placement rule that uses only training information. The scientific result is the ability to tell when a change in assignment can work and to verify that diagnosis on examples with known causes.

#### Methodology

1. **Freeze the offers.** Save the sampled days before [assignment](../experiments/e1/allocation.py) using the existing [trace](../experiments/v2/trace.py). Preserve all time intervals, gaps, type labels, returns, scene data, detector settings and random seeds. Keep empty candidate lists visible. A day with no valid assignment gets an explicit unserved state. Disallow extra dropped days as a way to satisfy a constraint.
2. **Count whole assignments.** For each complete placement of one agent-day, store incoming and outgoing transitions, crossing windows, internal windows, minutes, an active-day indicator and load per zone per quarter-hour. Count overlapping windows on full spans using [the existing definitions](../experiments/e1/metrics.py). Choose exactly one placement per agent-day, with shared capacity constraints across all agents on the same date. Preserve the original rules for travel, repeated locations and distinct slots. Record all excess load against the original proxy capacities.
3. **Find the trade-off.** Maximize crossing windows while varying the minimum internal count and constraining minutes, active days, unserved days and excess load. An integer solution is a concrete example. A linear relaxation over the same choices gives an upper bound **only for that candidate list**. Repeat with larger, nested lists. Retain every original candidate when expanding. The current [search](../experiments/e1/candidates.py) already diversifies buildings, so adding another shortlist alone is a weak claim.
4. **Check beyond the shortlist.** On small scenes enumerate every legal placement and compare it with the optimizer. For larger scenes, relax each distinct slot to an inside/outside flag, retain return identities and types, and allow all flags that could correspond to a physical assignment. Drop travel and capacity restrictions only to enlarge this set. Count windows jointly for each resulting day. A proven optimum or valid solver upper bound in this larger set can rule out a target for those fixed days. A feasible point in this relaxation cannot establish physical feasibility. Report timeouts, optimality gaps and the difference between this bound and the best executable solution.
5. **Respect observation.** The simple slot bound concerns assigned stops. It applies to detected windows only if the mapping is proved to preserve the relevant counts. Otherwise report it before detection only. Reapply the full [Wi-Fi adapter](../experiments/e1/observation.py) and detector to every chosen schedule. For an exact small test, enumerate detected outcomes with fixed random choices. Check the influence of gaps, merging and alternative access points.
6. **Separate diagnosis from prediction.** Only the development scorer compares attainable counts with FENS observations. Label any placement selected using these observations as an oracle. For a deployable rule, hide one additional source building at a time in October. Learn how to rank feasible placements using source type pairs, hour, return status, available zones and travel tiers. Fit no weights, count targets or stopping criteria from hidden FENS histories. Freeze the rule before the paired November development comparison.

#### Closest related work and novelty assessment

**Promising.** Nomad [1] learns relative transitions and SeMoFlow [2] grounds a semantic plan. OASIS [3] generates constrained alternatives and Mitomi et al. [4] optimize allocation for travel times. Those methods make a two-stage architecture or another destination cost a weak contribution. The narrower distinction is an auditable test of **joint attainability under a fixed schedule**, with separate evidence for failures of supply, search and ranking. An optimizer's restricted optimum alone would be incremental.

#### Experimental design

| Component | Proposed test |
| --- | --- |
| Known causes | Plant three faults separately in small scenes. Remove compatible routines, remove good candidates from search, or assign bad costs to feasible candidates. Include an unmodified control, combined faults and examples whose cause is ambiguous. |
| Comparison methods | Original Individual at width 50, wider search with unchanged costs, uniform feasible assignment, a travel-time recursion adapted from [4] and a source-only relative transition score inspired by [1]. Also show B2 and B4 for historical comparison. They change the schedules and cannot isolate placement. |
| Ablations | Vary search width with scoring fixed, then scoring with the candidate lists fixed. Remove return constraints or capacity costs one at a time for diagnosis. Keep unmasked history in a separate diagnostic. Test alternative travel tiers and explain changes in feasibility. |
| Outcomes | Report achievable and upper counts, normalized gap between the two, fraction of planted faults correctly localized, runtime, unserved days, overflow and all four activity totals. Score the final observation with equal-count motif divergence, dwell and occupancy distances. |
| Uncertainty | Pair seeds 17, 43, 73, 101 and 137 within each direction. Keep each simulated population intact. Resample real devices within each arm, report both directions and count unsupported draws. Shared weeks and overlapping motifs limit generalization. |

**Proposed success and falsification rules.** For the diagnostic, require correct inclusion of every known feasible solution on exhaustive fixtures, zero false impossibility claims and at least 90% correct classification on held-out single-fault fixtures, counting abstentions as misses. Use at least 20 fixtures per fault for this larger check. A bound that never narrows the choice of next experiment has little practical value.

For the transfer hypothesis, compute recovery separately for boundary transitions and crossing windows. In each direction, average the full detected counts over the five paired seeds. Divide the gain over the original by the original shortfall relative to observations. Where a shortfall is absent, report the raw difference and require no worsening in absolute error.

Require at least 25% recovery on both counts in each direction, no more than 5% loss of internal windows, no increase in unserved days or total overflow and no worsening of absolute errors in minutes or active days. Require each mean distance to increase by no more than 5% relative to the original. Match the number of windows for motif divergence and use full counts for dwell and occupancy. Report raw values alongside each decision. These thresholds screen for a useful change. The original volume criteria still apply to any later transfer claim.

If a valid upper bound lies below the required target at the same measurement stage, reject a placement-only fix under those assumptions. If a target-informed placement works but the source-only rule fails, the unresolved problem is predicting the right allocation. If only the restricted search fails, the cause remains open.

#### Requirements and minimal pilot

Use the existing Python, SciPy and HiGHS tools on the local Windows machine. No new data collection is needed. Start with one CPU worker and explicit time and memory caps. The [previous benchmark](../experiments/e1/results/binding-benchmark.json) tests assignment at several scales. It does not establish the cost of exhaustive search.

**First pilot.** Enumerate the two-slot example and a small population with known conflicting assignments. Next replay FENS seed 17 in both directions for a single weekday. Compare width 50, its union with width 200 and the relaxed bound on exactly the same offers. Report the daily scope. Move to the full week and five seeds only if at least one test yields an interpretable constraint or a substantially better feasible schedule.

#### Limitations and reviewer criticisms

The strongest objection is that the result may characterize the beam search and the assumed eight-minute travel time more than campus behaviour. A reviewer could also ask whether knowing the right count makes the problem trivial. Show both the unrestricted small-scene answer and the restricted answer, vary travel assumptions, and keep the target-informed calculation out of the predictive model. If the relaxed bound is loose and the executable placements remain poor, report uncertainty about the cause.

#### Evaluation scores and overall assessment

| Dimension | Score out of 5 | Reason |
| --- | ---: | --- |
| Novelty | 4 | Existing optimizers overlap. Distinguishing impossibility from search failure for linked windows is the narrower contribution to verify. |
| Significance | 5 | The result directly determines whether to change routine supply or spatial assignment. |
| Methodological rigor | 4 | Exact examples and known faults test attribution. The full-campus upper bound may be loose. |
| Feasibility | 4 | Current code exposes offers and assignments. Exhaustive checking is practical only for small scenes. |
| Testability | 5 | A legal assignment disproves an impossibility claim. Known fixtures and paired outcomes can reject the proposed rule. |

**Overall.** Start here. For graphics, show an executable pair of schedules on the same layout and visualize which repeated locations or capacity conflicts prevent a requested edit. A table of campus counts alone would offer a weaker graphics contribution.

### 2. Can two crowds look identical to Wi-Fi and react differently to a queue?

**Research question.** If two executions produce exactly the same five-minute device records before a change, how differently can the same people respond to slower service? Which additional observation would best predict the lost time together?

**Motivation and gap.** The synthetic [noon demonstration](../reports/behaviour-retargeting.md#one-route-prediction-per-walking-group) preserved visit order for all 24 walkers but retained 91.7% of planned time together. The [group diagnostics](../experiments/v2/results/coordination.csv) supported timing comparison in only 47 of 80 pairs. These results concern different systems. Together they motivate asking what the observation process can tell an animator about the consequences of editing a scene.

**Hypothesis.** With fixed meeting rosters, subtle differences in arrival order that five-minute sensing cannot resolve will produce materially different losses of shared time after a bottleneck changes. An additional measurement of entry order or short-interval counts will reduce the range of plausible outcomes more than another aggregate head count of equal cost.

**Proposed contribution.** A tool for crowd animation that returns two playable versions of the same measured scene. It shows the range of consequences supported by the available evidence, highlights the people responsible for the difference and recommends which measurement to add. The contribution depends on the size and regularity of the effect and the value of measurement selection. The mere existence of hidden timing is unsurprising.

#### A small example checked for this report

Two people plan to meet from second 300 to second 900. A single entrance serves people in arrival order. With eight seconds of service, both versions put each person in the first five-minute admission bin. Both allow the full 600-second meeting. Slow service takes 32 seconds.

| Version | Arrival seconds | Ordinary admissions | Slow admissions | Shared seconds after edit |
| --- | --- | --- | --- | ---: |
| Earlier | 230, 240 | 238, 248 | 262, 294 | 600 |
| Later | 260, 270 | 268, 278 | 292, 324 | 576 |

Each admission occurs one service duration after the later of arrival or previous admission. The meeting starts when both people are admitted, no earlier than second 300. The difference is 24 seconds. This arithmetic uses a simple admission bin. It does not establish equality under the project's Wi-Fi detector or show how frequent such cases are.

#### Methodology

1. Use the existing [noon executor](../crowd_simulation/retarget/noon_simulation.py) on synthetic schedules. Keep identities, meeting rosters, destinations, event windows, service policy and controller identical. Begin with one route geometry and vary only feasible departure times or walking speeds within predeclared ranges. Keep hard class release times fixed. Check what the executor actually uses for shared parties.
2. Build and test an explicit adapter from continuous tracks to five-minute sessions using fixed synthetic access point mappings, observed gaps and a documented rounding rule. This is new work. The E1 observer starts from scheduled stays and cannot by itself verify a continuous execution.
3. Group nominal runs by the full ordered record of device, date, five-minute bin and access point, including unknowns. Check exact equality after matching hashes. Require equal planned intervals and equal nominal retained meeting time within one second. Keep approximate matches in a separate sensitivity analysis. Report the fraction of generated scenes with any eligible alternative.
4. For each matched class, apply the identical slowdown over the same clock interval. Hold all random choices common within a pair. Compute each run's loss in the fraction of planned time that all members spent together. Find the two runs with the largest difference in loss. Display both at a shared playback time, including queue entry, admission and missed overlap. Test a no-change replay to detect spurious differences.
5. On training scenes only, compare extra observations such as 30-second arrival counts, entry order at a bottleneck and an additional zone count. Equalize the number of time samples and report information volume or a fixed bit budget. Choose the observation that most reduces uncertainty in the edit's outcome. On disjoint scenes, give the method just the measured value from one hidden reference run and recompute the range over alternatives.

#### Closest related work and novelty assessment

**Promising.** MAS-Bench [7] compares observed and hidden errors. Bayesian crowd forecasting [8] quantifies uncertainty. Gen-C [9] generates high-level interactions and Ctrl-CWM [10] steers trajectories. Zhang et al. [13] establish that partial identification and bounds are existing ideas. The narrower opportunity is to construct **the same baseline sensor record, fixed meeting obligations and conflicting responses to one scene edit**, then test which affordable new observation removes the ambiguity. Finding two examples gives a lower bound on the possible spread. Only exhaustive search over an explicit finite family can establish its full range.

#### Experimental design

| Component | Proposed test |
| --- | --- |
| Data | Use synthetic noon schedules and the existing campus walkmesh. Begin with two pairs, then 12, 24, 48 and 96 walkers if supported. Separate calibration and test seeds. Hold out a service interval or entrance configuration. |
| Controls and baselines | Compare ordinary execution, random feasible timing perturbations, equal-budget search for extreme pairs, and an ensemble weighted by the likelihood of the observations. Compare a random extra measurement, the busiest entrance and selection by expected reduction in spread. |
| Ablations | Vary time resolution, service duration and controller independently. Fix routes before allowing route changes. Compare shared and separate walks with the same rosters. Run with no slowdown and with exact arrival times available. |
| Outcomes | Report exact-match yield, median and upper-tail spread in lost shared time, missed meetings, queue peaks, lateness, run time, interval width and coverage of withheld outcomes. Give both unconditional yield and spread conditional on finding matches. |
| Uncertainty | Treat a complete generated scenario as the unit. Pair methods within it. Bootstrap scenario seeds, keeping all walkers and alternatives together. Test sensitivity to plausible speed ranges and clock offsets. |

**Proposed success and falsification rules.** In a larger evaluation, fix the number of alternatives per scene before comparing search methods. Use at least 30 independent base scenarios per tested load. Require at least one exact matched pair in half of all base scenarios and a median spread of at least five percentage points among qualifying scenes at two loads. Require a 25% reduction in median spread relative to the stronger of the busiest-entrance and random controls, at equal cost, with at least 90% empirical coverage of hidden executions. Estimate uncertainty on all three criteria. Refine these provisional targets on development scenes before freezing the larger test.

If the spread disappears under exact matching or realistic clock and speed limits, reject the claim that the ambiguity is consequential in that setting. If the same sensor wins regardless of the edit, a learned selection policy adds little. If narrowing the interval discards the correct answer, it has failed. Never include the hidden reference rollout itself in a sampled ensemble used to measure predictive coverage.

#### Requirements and minimal pilot

The synthetic executor, Python and a local CPU suffice for initial search. Use the graph planner first. The project needs the observation adapter and synchronized visualization. Existing authored geometry and service rates support simulation experiments only. Testing real choices would require additional timed observations and separate authorization.

**First pilot, conditional on reopening scene work.** Construct a two-pair fixture. Give each of four agents three allowed speed choices with fixed departures and routes. Enumerate at most 81 combinations per condition. Deduplicate identical realized tracks because shared parties may use the slowest speed. Check nominal and slowed service, then test whether recording arrival order resolves a disagreement. Stop if the exact detector admits no alternative or if all feasible alternatives agree. That outcome limits the fixture and does not settle the broader question.

#### Limitations and reviewer criticisms

The strongest objection is that deliberately choosing extreme runs exaggerates a rare timing artifact. A reviewer may also point out that a change in who attends a meeting can change the scoring rule itself. Fix the roster and planned windows, report ordinary random pairs alongside extremes and measure the fraction of plausible scenes affected. Validate the observation adapter against hand-labelled synthetic tracks. A result confined to a contrived clock boundary should stay a demonstration.

#### Evaluation scores and overall assessment

| Dimension | Score out of 5 | Reason |
| --- | ---: | --- |
| Novelty | 4 | Control and uncertainty are established. Exact observational matches paired with edit-specific evidence selection remain a promising distinction. |
| Significance | 4 | The experiment could show when a visually convincing crowd gives misleading guidance about a scene edit. |
| Methodological rigor | 4 | Fixed rosters, identical observations and hidden outcomes support a controlled test. The evidence is synthetic. |
| Feasibility | 3 | The executor exists. Continuous sensing and paired playback need work, and scene work is deferred. |
| Testability | 5 | Small discrete fixtures are enumerable. Exact match yield, spread, coverage and null edits can all disprove the premise. |

**Overall.** This is the stronger visual demonstration for SIGGRAPH Asia. It ranks second because it addresses a separate execution question and requires new integration before the team knows whether the observed effect is large enough.

## Rejected ideas

| Candidate | Assessment | Reason |
| --- | --- | --- |
| Separate a routine planner from a location model | Insufficient | Nomad, SeMoFlow and OASIS [1-3] already address closely related decompositions or joint decisions. |
| Add a larger search beam or a travel penalty | Incremental | The current code already diversifies candidate buildings. Existing allocation methods optimize travel consistency [4]. Keep these as controls in Idea 1. |
| Multiply all activity by the same factor | Insufficient | It cannot repair the conditional rate imbalance in the simple scaling case. CP also has a surplus in the historical results. |
| Generate groups by linking schedules or permute participants | Incremental | Gen-C and session or network randomization [9, 11, 12] overlap. The existing group review already proposes matched controls. Use them for validation. |
| Match target counts and claim successful transfer | Insufficient | This uses information withheld in the actual task. The controlled recovery study [5] also shows why good count fit alone is weak evidence. |
| Change the matched sample size until all bootstrap draws pass | Insufficient | This changes the historical criterion after seeing outcomes. It leaves the separate volume and occupancy failures intact. |

## Ranked recommendations

**1. Can placement alone recover the missing journeys?** Start with the small exact problem, then replay the two seed-17 FENS cases. If a better schedule exists in the original list, investigate ranking. If it appears only with more choices, investigate search. If a valid upper bound rules out the requested counts, investigate masking, routine supply and scene assumptions. If the bounds remain wide, improve the diagnostic before training a larger model.

**2. Can two crowds look identical to Wi-Fi and react differently to a queue?** Keep the two-pair test as an independent proposal for the next scene discussion. Pursue it if the team wants a graphics contribution about editing measured crowds and exact baseline matches survive the observation adapter.

The ranking reflects the project's current scope. The first idea can rule out the wrong intervention in the existing pipeline. The second has a clearer visual outcome but cannot resolve the cause of the current building deficit. Neither result would demonstrate independent transfer on the already inspected November weeks.

## References

The [supplemental review](../research/wifi-retargeting-feasibility-and-crowd-edits.md) gives methods, datasets, numerical results and limitations. The links below also work independently of the local research folder.

1. Y. Wang et al., [Relative Transitions, Not Absolute Destinations](https://arxiv.org/abs/2610.02033), preprint, 2026.
2. Z. Wang et al., [Plan-to-Synthesis: Cross-City Human Mobility Generation via Semantic Latent Flow Matching](https://arxiv.org/abs/2609.32732), preprint, 2026.
3. J. Pougala, T. Hillel and M. Bierlaire, [OASIS](https://doi.org/10.1016/j.trc.2023.104291), Transportation Research Part C, 2023.
4. T. Mitomi et al., [Generating Realistic Individual Activity Schedules via Activity Location Allocation Based on Simulated Travel Times](https://arxiv.org/abs/2606.24566), COSIT poster author version, 2026.
5. Y. Li, S. Chen and Y. Jin, [Calibrating demand models versus adjusting OD matrices with traffic counts](https://arxiv.org/abs/2611.09678), preprint, 2026.
6. C. Chen et al., [Animating the Crowd Mirage](https://doi.org/10.1145/3699792), ACM IMWUT, 2024.
7. S. Shigenaka et al., [MAS-Bench](https://doi.org/10.1007/s42001-024-00302-6), Journal of Computational Social Science, 2024.
8. F. Makinoshima, T. Takahashi and Y. Oishi, [Bayesian Behavioural Model Estimation for Live Crowd Simulation](https://www.ifaamas.org/Proceedings/aamas2024/pdfs/p1355.pdf), AAMAS, 2024.
9. A. Panayiotou, P. Charalambous and I. Karamouzas, [Gen-C: Populating Virtual Worlds with Generative Crowds](https://arxiv.org/abs/2504.01924), I3D, 2026.
10. J. Lee et al., [Controllable Crowd Generation through World-Model Planning](https://arxiv.org/abs/2610.09438), preprint, 2026.
11. B. Thomas et al., [Diffusion in Colocation Contact Networks](https://doi.org/10.1371/journal.pone.0152624), PLOS ONE, 2016. Foundational control.
12. G. Cencetti and A. Barrat, [Generating surrogate temporal networks from mesoscale building blocks](https://doi.org/10.1038/s42005-025-02075-4), Communications Physics, 2025.
13. J. Zhang, J. Tian and E. Bareinboim, [Partial Counterfactual Identification from Observational and Experimental Data](https://proceedings.mlr.press/v162/zhang22ab), ICML, 2022.
