# Behaviour retargeting research TODO

The first experimental milestone is a one-building Sabancı pilot. Learn routines from other buildings, assign them to the held-out building, and compare the result with a calibrated timetable and a model that had access to that building’s training data. Build toward that comparison on the validation week before spending time on crowd rendering.

The sections follow the twelve work items in §6 of the *Behaviour Retargeting Research Plan v2*. The *Technical Implementation Specification* supplies algorithms and tests. The [project report](reports/behaviour-retargeting.md) records the findings and experiment results. Numbers described as proposed targets need to be fixed in the pre-registration. The [undergraduate research assignment](student-pilot-brief.md) starts with Gen-C and asks for a source-checked comparison of visual and quantitative evidence.

## Starting point in the Wi-Fi folder

**Implementation audit, 7 December 2026.** The corrected-campus noon milestone runs end to end on synthetic routines. This pass completed 22 existing checklist entries. The [project report](reports/behaviour-retargeting.md#corrected-campus-noon-release) records the measured results and remaining empirical questions. The [run guide](crowd_simulation/retarget/README.md#run-the-corrected-campus-noon-release) rebuilds the outputs.

| Existing asset | Where to pick up the work |
| --- | --- |
| Raw input and six-week experiment | The Sabancı CSV is in [data/](data/). The saved extraction spans 22 weekly directories. The [pipeline configuration](pipeline/behavior-library/config.json) selects four training weeks beginning 17 October 2016 and two later weeks beginning 14 November. |
| Group detection | The [graph implementation](implementation/crowd-simulation-group-graph/README.md) covers five-minute device states, coordinated movement and recurring co-presence. The eight authored group operations and their membership rules live in the [social behaviour library](implementation/social-behavior-library/README.md). |
| Routes and replay | The [pipeline](pipeline/behavior-library/README.md) produced 90 base movement assets and a final campus catalog of 114 routes across 42 places. The [saved results](reports/behaviour-retargeting.md#earlier-pipeline-results) cover route recurrence and schematic replay. Devices could recur across the original split. |
| Previous work | [Research notes](research/), [reports](reports/) and the [earlier implementation checklist](pipeline/behavior-library/TODO.md) document the existing pipeline and its tests. Use them as references when extending the code. |

**Working order.** Start WI-0 and WI-1 together. After data-use confirmation, WI-2 feeds WI-3 while WI-4 can proceed on scene descriptions. Develop WI-8 alongside the library, then use WI-3, WI-4 and WI-8 for the WI-5/WI-6 pilot. WI-9 covers several experiments: E1–E3 can use schematic replay. E4 requires the WI-7 navigation system, and E5 requires its renderer.

## WI-0 · Literature sweep and novelty confirmation

Completed 28 November 2026. The [literature review](reports/behaviour-retargeting.md#literature-evidence) and [search record](reports/behaviour-retargeting.md#search-and-screening-record) document the revised novelty claim and the sources screened.

- [x] Log searches from 2005 onward across the graphics, mobility and ubiquitous-computing venues named in the plan. Record queries, dates, inclusion decisions and backward/forward citations from the closest papers.
- [x] Read **Nomad** in full. Record its transition representation, which target inputs it needs, whether it tests indoor or campus scenes, and whether code is available for baseline B5.
- [x] Read **Pouke et al.** and finish **CrowdMirage**. For each, identify the source and target sites, whether transfer was tested against held-out observations, and what the virtual pedestrians or visualisations actually represent.
- [x] Compare Zhang et al.’s occupancy constraints with the proposed solver. Check Roglà and Jorgensen for agenda structure and real-schedule validation, CrowdES for the scope of geographic generalisation, and Smyth et al. for terminology and publication details.
- [x] Complete the plan’s close-reading set for Gen-C, Jorgensen & Lamarche, Normoyle et al., Santos et al. and MoveSim. Save a page or section reference for each finding used in the paper.
- [x] Update one evidence matrix with sensing source, time scale, group events, target data used, transfer constraints, output, held-out evaluation and code availability. Mark anything the paper leaves unknown.
- [x] Set up weekly topic and author checks for Nomad, CrowdMirage and Gen-C. The [local watch](research/wi-0-watch/README.md) runs Mondays at 09:00 Istanbul time. Review new hits for changes to the claim or baseline choice.

**Outcome.** Continue with the constrained-binding and timing-fidelity hypotheses. Prior work already covers motion retargeting, constrained schedule reuse and wireless-driven campus avatars. E1 and E4 must supply the distinguishing empirical evidence.

## WI-1 · Data governance, ethics and licences

**Status, 2 December 2026.** The [governance record](research/wi-1/governance.md) documents the 2021 study, local identifier handling, access review, proposed retention and outstanding institutional decisions. WI-3 has been exercised on synthetic histories. The custodian's decision on the historical export and its aggregate outputs is still open.

- [ ] Inventory raw association fields, device histories, day templates, aggregated motifs, scene metadata and proposed public outputs. Record who can access each and how long it is retained.
- [ ] Obtain the original Sabancı approval and a written decision on secondary research use and publication of aggregate assets. Request an amendment if the proposed use falls outside its scope.
- [ ] Verify how device identifiers were pseudonymised and how keys are handled. If re-keying is needed, carry it out in the restricted data environment and document the migration.
- [x] Check the actual UPC Mendeley/Zenodo data records and the I-BLEND figshare record. Record reuse terms, redistribution terms and attribution alongside licences for maps, software, characters and motion assets. [Licence and attribution register](research/wi-1/licences.md)
- [x] Build an export validator for aggregate motifs. Require at least 20 device-days, five devices and three dates. Reject device IDs, access-point IDs, timestamps finer than five minutes and individual day templates. Test each rejection on a small fixture and run the validator in CI. [File validator](crowd_simulation/retarget/validate_motif_export.py) · [Push and PR workflow](.github/workflows/wi3-motifs.yml). The workflow commands passed locally. A hosted run awaits a push or pull request.
- [x] Draft the ethics and data-availability statement. Describe the support floor, the treatment of uncertain group labels, and which outputs require restricted data to reproduce. [Draft statement](research/wi-1/governance.md#draft-ethics-and-data-availability-statement)
- [x] Prepare the separate E5 human-subjects application, including stimuli, consent, recruitment and response handling. [Application draft and participant materials](research/wi-1/e5-application.md)
- [ ] Obtain E5 approval before recruiting pilot or main-study participants. The application requires the investigator's details and institutional submission. Track the signed decision through WI-10.

**Done when** the data-use decision is documented, the licence register covers the intended uses and the export validator passes its tests. Track the separate study approval through WI-10.

## WI-2 · Identity resolution and sensor characterisation

Start from the saved five-minute states and the existing [co-presence detector](implementation/crowd-simulation-group-graph/recurrence_graph.py).

- [x] Build training-only pair statistics for jointly known bins, same/different APs, co-observed dates and matched handoffs. The [sparse evidence calculation](crowd_simulation/retarget/link_evidence.py) counts all fitting weeks for each candidate and requires at least one matched handoff.
- [x] Implement the default thresholds and cap each group at three devices. Require all pairs in the group to qualify, retain singletons, and treat conflicting simultaneous locations as unknown. [Grouping and consensus](crowd_simulation/retarget/link_groups.py)
- [x] Fit, save and verify a deterministic device-to-proxy mapping, merge weekly histories on read, and assign whole groups to A or B. Two inferred pairs crossed the original split. Both stay together after fitting. [Fitted map and dataset adapter](crowd_simulation/retarget/identity.py)
- [x] Fit device behaviour profiles from closed-session duration, handoff frequency, night activity and daily AP diversity. Compare two to four clusters, retain uncertain and insufficient-history cases, and measure each profile's share of subsequent stable AP changes. Hardware labels and walking truth remain unverified. [Device profile experiment](reports/behaviour-retargeting.md#device-profiles-and-later-movement)
- [x] Inject jittered duplicates for 5% of devices and measure precision/recall across ten seeds. Test sleeping and stationary devices, co-located colleagues, identical travelling companions and clock shifts. Overall recall was 0.84 against the proposed 0.95 criterion. [Benchmark](crowd_simulation/retarget/tests/test_link_benchmark.py)
- [ ] Re-run both group detectors before and after merging. Vary the co-location, apart-time and overlap thresholds. Tabulate changes in group counts, sizes and lifetimes, and flag short-lived, high-activity identities.
- [ ] Compare the walking-group size distribution with the plan’s field observations and zero-truncated Poisson check. Report this as a plausibility check, and carry the threshold sensitivity forward to the E1 result.

**Done when** the merged histories and sensor report are versioned, planted-pair precision and recall are each at least 0.95, and group statistics remain stable under the documented threshold changes. If they vary materially, report the affected groups and carry that uncertainty into E1.

**Status.** The reproducible split is available for sensitivity analysis. All 27 link-threshold settings ran, and both original group detectors ran before and after on a deliberately small first-week sample. The behaviour profiles have a training silhouette of 0.320. Campus-wide detector sensitivity, hardware validation and the planted-pair recall criterion remain open. [Measured results](reports/behaviour-retargeting.md#device-linking-and-split)

## WI-3 · Freeze the second-generation motif library

Extend the [existing miner](implementation/social-behavior-library/social_behaviors/pattern_data.py) and [asset builder](implementation/social-behavior-library/social_behaviors/pattern_assets.py). The first catalog selected 114 routes. WI-3 needs libraries that can be rebuilt independently for every evaluation fold.

**Status, 2 December 2026.** The [WI-3 runner](crowd_simulation/retarget/README.md#freeze-a-wi-3-motif-library) reproduces all five synthetic libraries for one held-out building, including the WI-2 merge, both group detectors and the aggregate export validator. The [synthetic results](reports/behaviour-retargeting.md#wi-3-synthetic-library-freeze) give counts and timing coverage by fold and place type. Applying the mapping, building the campus libraries, and reporting Sabancı coverage remain pending the WI-1 data-use decision.

- [ ] Fix the shared place-type vocabulary with WI-4. Map Sabancı places to it, record ambiguous assignments as “other”, and report their share.
- [x] Convert merged states to stays. Collapse access points belonging to the same place. Preserve unknown intervals, day boundaries and left/right censor flags.
- [x] Mine contiguous two- to four-stay motifs keyed by slot pattern and place types. Preserve return visits such as A → B → A. Remove the old per-length selection cap and apply the support floor from WI-1.
- [x] Store up to 128 complete joint timing samples per motif, including duration vectors, start minute, weekday, censor flags and inter-stay gaps. Resample whole vectors to retain correlations.
- [x] Estimate censor-aware dwell distributions and weekday-conditioned start times. Encode each handoff gap as an interval consistent with five-minute observations and test the interval logic on adjacent and missing bins.
- [ ] Build one training library per population partition and held-out region. Preserve breaks when a masked region is removed so two surrounding stays cannot become a fabricated transition.
- [ ] Build the in-region training library for the E1 oracle and the full training-only library for E3. Export internal whole-day templates for WI-5 and keep a separate aggregate-motif export for release.
- [ ] Re-run the two group detectors on merged histories. Attach roster, time window, anchor place and member motif references to each derived event. Record which operation labels come from authored rules.
- [ ] Add tests for excluded places, identities, dates, sequence continuity and release floors. Rebuild twice with the same seed and compare hashes. Publish internal counts and timing coverage by fold and place type.

**Done when** every library has an input, code and configuration hash, reproduces from its designated training slice, and passes the leakage and boundary tests.

## WI-4 · Build scene descriptions for the three campuses

**7 December evidence.** The [scene schema and validator](crowd_simulation/retarget/campus_scene.py) cover metre geometry, typed regions, floors, capacity in 96 quarter-hours, travel times, timetable boundaries and field provenance. The [UPC converter](crowd_simulation/retarget/upc_scene.py) verified 247 polygons and preserved every AP clock. Three fully annotated campus descriptors, indoor measurements and the external calendars remain open.

Use the [Sabancı place resolver](implementation/social-behavior-library/social_behaviors/campus_places.py) for names and aliases. The current schematic map needs measured or documented geometry before it can supply walking times.

The [existing 3D model and map inventory](reports/behaviour-retargeting.md#campus-scene-inventory) identifies the available campus exterior, labelled buildings and the missing indoor measurements.

- [x] Define a common scene schema for regions, place types, building/floor, geometry, capacity over time, travel-time matrix and timetable. Record the source of each field.
- [ ] Verify Sabancı room names and access-point aliases against plans. Digitise room regions and connect doors, stairs and outdoor paths. Record unmapped or ambiguous rooms.
- [x] Extract grey paving inside the campus boundary from the 2022 Sabancı site plan and use it for outdoor point-to-point routing up to the Main Gate (9). [Walkway map](reports/campus-walkways.html)
- [ ] For the live pilot, survey the two outdoor branches between the Information Center and FENS. Pair timestamped, independently verified walks with controller event and arrival times, including stationary and missing-observation periods. Check AP-to-segment coverage and compare against the prior-only route probabilities. For the indoor extension, reconcile the 2020 FASS annex and 2025 reconstruction with the relevant deployment date. [Map, prototype and validation design](reports/behaviour-retargeting.md#real-time-movement-and-2d-trajectories)
- [ ] Compute floor-aware walking times for Sabancı. Vary speed and vertical traversal penalties, then compare the ordering of predicted travel times with well-supported training-period handoff gaps.
- [ ] Encode the autumn 2016 teaching slots from the timetable. If unavailable, infer boundaries from training-week classroom occupancy and record the fallback.
- [x] Convert UPC’s per-floor coverage rasters into access-point polygons. Verify that polygon areas reproduce the source cell counts and preserve the original irregular observation timestamps.
- [ ] Have two annotators independently label the functions of UPC’s 24 buildings and mixed-use floors. Record initial agreement, disagreements and adjudicated labels.
- [ ] Map the seven IIIT-Delhi buildings to the common types, connect their entrances with walking paths, and use the institute calendar to select one semester. Set teaching-week and holiday rules for both external campuses.
- [ ] Collect public room capacities. Resolve the plan’s maximum-count fallback versus the spec’s 95th-percentile UPC fallback before fitting. Identify any target-derived capacity in the transfer protocol and restrict estimates to the designated calibration period.
- [ ] Validate every scene for missing types, unusable capacities, disconnected region pairs and timetable units. Version the three descriptors and the annotation protocol.

**Done when** all three descriptors pass validation and independent UPC annotation meets the proposed Cohen’s κ threshold of 0.8. If agreement falls short, revise the labelling instructions, repeat independent annotation and report both rounds.

## WI-5 · Build and validate the constrained binding solver

**7 December evidence for WI-5.** All nine implementation and synthetic benchmark tasks have runnable code. The 24-person planted case recovered 100% of visits, versus 66.7% without travel cost and 83.3% without capacity. The largest replicated scene revealed beam sensitivity and lower recovery. The solver offers hierarchy, source dwell and source-transition costs. Its handoff likelihood uses an authored measurement-error scale. The hypothesis about real transfer remains open. [Fold runner](crowd_simulation/retarget/bind_days.py) · [Benchmarks](reports/behaviour-retargeting.md#binding-and-synthetic-transfer)

Use the slot representation and replay interface in the [asset builder](implementation/social-behavior-library/social_behaviors/pattern_assets.py). The new solver must choose destinations for a population whose routines compete for the same rooms at the same times.

- [x] Implement two assignment inputs. The primary input is a whole-day template with repeated-place identities. The comparison assembles a day by chaining short motifs. Emit both in the same bound-schedule format.
- [x] Define the semantic substitution cost. Compare the authored type hierarchy with the source-data alternatives in the documents (type transitions and differences in dwell distributions). Fit costs on source training data.
- [x] Generate candidate assignments per template with beam search. Enforce that repeated slots use the same region and distinct slots use different regions. Score candidate walks using the handoff-gap likelihood from WI-3.
- [x] Precompute occupancy by region and time for each candidate. Build the time-indexed integer program in HiGHS with population demand, a penalty for capacity overflow and a term controlling changes to the source mix of day plans.
- [x] Implement the timetable warp from source teaching slots to target slots. Add switches to disable the warp and to fix the template mixture so their effects can be measured independently.
- [x] Implement a greedy assignment, an LP relaxation with rounding and capacity repair, and a Lagrangian solver. Return the same bindings, schedules, feasibility statistics and runtime measurements for each.
- [x] Bind members of a shared group event to compatible regions and times. Test repeated meetings and overlapping rosters. Count events dropped because members are missing.
- [x] Build a synthetic campus with a known assignment. Test recovery, capacity feasibility and same-seed determinism. Remove travel cost and capacity cost separately, then run semantic-only and random type-consistent assignment.
- [x] Benchmark solver runtime, beam width, optimality gaps and overflow as the population and scene grow. Write up the single-slot transportation special case and report any broader complexity result only if proved.

**Done when** a solver library and benchmark report exist, the full solver recovers over 90% of planted slot types in the spec’s test, and recovery drops when travel time or capacity is removed. E1 then tests the research plan’s criterion that the full solver significantly outperforms the preregistered ablations.

## WI-6 · Implement the baselines and reference models

**7 December evidence.** B1, both B2 orders, B4, G1 and G2 emit observer-ready schedule rows. B4 fits weights over four authored occupant roles and timetable variants using source hourly occupancy. The [synthetic E1 rehearsal](crowd_simulation/retarget/synthetic_transfer.py) runs both population swaps. The [E3 weekday oracle](crowd_simulation/retarget/weekday_oracle.py) passes irregular UPC and ten-minute IIIT fixtures. Historical E1, E3 teaching-week evaluation, the remaining competitors and common-budget fitting logs remain outstanding.

Start with B4 and the E1 oracle for the pilot. Existing [transition evaluation](implementation/social-behavior-library/social_behaviors/pattern_eval.py) can supply checks for B2.

The [classical and neural gravity models](crowd_simulation/retarget/gravity_baseline.py) also run on synthetic flows and preserve supplied origin totals. The B6 item below retains the empirical OD evaluation.

- [ ] Define a shared schedule schema, scene input, seed interface and scoring path. Give each generator the inputs permitted for its condition. Give flow-only methods an origin–destination output.
- [x] **B4, calibrated timetable.** Build the LBNL-style occupant-type × space-type generator. Sample arrivals, classes, lunch, meetings and departures. Fit its parameters to hourly occupancy in the training data.
- [ ] **E1 oracle.** Run the proposed method with a library trained on partition A *inside* the held-out region during training weeks. Verify that evaluation still uses partition B in later weeks, and reverse the roles for the swap.
- [x] **B1, random destinations.** Sample type-consistent goals, arrivals and dwell durations from the source training distributions. Check generated schedules for valid region types and time order.
- [x] **B2, Markov schedules.** Adapt the existing first- and second-order transition counts to place types. Add backoff for unseen contexts and sample dwell times independently by type.
- [ ] **B3, LLM agendas.** Build prompts from the scene, timetable, weekday and role. Implement the proposed open-weight and API variants, fix model versions and seeds, validate JSON and travel feasibility, and record repairs and dropped agendas.
- [ ] **B5, Nomad-style transfer.** Use the WI-0 code-availability finding to choose a released implementation or a documented adaptation. Fit relative transitions on source data and ground them on the target with exploration and return.
- [ ] **B6, gravity models.** Fit gravity and deep-gravity origin–destination models. Evaluate them on flow metrics where real origin–destination counts exist. Record their eligibility separately when selecting a best baseline for each metric.
- [ ] **E3 oracle.** Fit the weekday occupancy profile for each UPC access point and each IIIT building on the first half of target teaching weeks. Score the second half using the target’s observation operator.
- [ ] Implement the common fitting runner for the proposed method and competitors. Use weeks 1–3 for fitting and week 4 outside the held-out region for validation. Freeze a common budget (the spec proposes 200 trials per method per fold) and save seeds, validation curves, selected parameters and failed runs.

**Done when** each applicable comparison runs from a saved configuration, each oracle’s extra information is explicit, and the fitting logs demonstrate equal budgets and access to the permitted data.

## WI-7 · Compile schedules into timing-preserving crowd animation

**7 December evidence.** The outdoor compiler, three dwell rules and quantile rendezvous have delayed-arrival, group-window, prefix-preservation and deterministic replay tests. The travel table uses length and released population as a density proxy. Held-out seeds met the one-percentage-point calibration tolerance in 11 of 24 conditions. Blender is the verified pilot renderer. A 3,000-agent synthetic day from 06:00 to 15:05 took 4.19 seconds with graph routing and 21.99 seconds with flow. The full physical throughput test still requires local avoidance and corridor and crossing tests. Indoor Recast/Detour links, formations, measured local densities and production playback remain open. [Timing results](reports/behaviour-retargeting.md#comparison-across-populations-and-timing-controllers)

Use the current [campus schedule compiler](implementation/social-behavior-library/social_behaviors/campus_assets.py) as a reference for event order and the [group planner](implementation/social-behavior-library/social_behaviors/planner.py) for roster changes. Full navigation work follows the routine-transfer decision in WI-9.

- [x] Pilot endpoint-conditioned diffusion on measured public paths and compare projected proposals with a graph planner on the same two-agent schedules. At the campus fork both deadline-aware planners met 139 of 192 appointments on CPU and on the Colab L4. [Experiment and limits](reports/behaviour-retargeting.md#wi-7-diffusion-pilot)
- [x] Fine-tune the trajectory model on the approved campus walkways up to Gate 9. Verify every segment on held-out trips and expose sample routes in the campus map. All 512 executed walks stayed on the paving. [Campus-wide model and checks](reports/behaviour-retargeting.md#campus-wide-map-conditioned-diffusion)

- [x] Define the schedule-to-trajectory contract. Log planned and realised arrival, departure, region, route position, group roster and event window so E4 can compare them directly.
- [ ] Build the deterministic headless navigation core with Recast/Detour and reciprocal collision avoidance. Connect indoor and outdoor navigation with doors and floor-change links. Use timers for agents staying inside rooms.
- [ ] Implement meet, socialise, join, leave, split, merge, walk together and disperse. Test roster transitions, rendezvous windows and walking formations under congestion. Shared routing now runs for co-departing roster members, with individual admissions and separate onward routes when clocks or destinations diverge. [Group prediction results](reports/behaviour-retargeting.md#one-route-prediction-per-walking-group)
- [x] Reconcile the controller lists before freezing E4. The plan proposes slack absorption, pre-compensation and online quantile coupling. The spec proposes arrival-anchored dwell with travel-time budgets and makes pre-compensation optional. Record which mechanisms will be compared and why.
- [x] Implement a naïve scheduled clock and the agreed alternatives behind one interface. Create a delayed-arrival fixture that distinguishes each controller’s behaviour. The written naïve and slack rules coincide when planned end equals planned start plus sampled dwell and clipping is identical.
- [ ] For the proposed arrival-anchored controller, estimate travel-time quantiles by leg length and density. Validate the fraction of late arrivals on separate pilot runs, log waiting near anchored events, and write down the assumptions behind the timing bound.
- [ ] Test zero-noise dwell preservation, deterministic trajectory hashes, circle crossings, corridor traffic and full-day throughput. Benchmark the spec’s proposed target of roughly 3,000 agents in 30 minutes on one server node.
- [ ] Choose Unreal or Unity for playback. Import the headless trajectories, add locomotion, idle clips and level of detail, and verify that the renderer keeps route order and group events at their recorded times.

**Done when** a saved scene produces a reproducible simulated day and rendered replay. H4 requires E4 to show per-motif dwell distance within the real-week noise floor and zero route-order and roster violations for the selected controller.

## WI-8 · Build the common evaluation and freeze the protocol

Start this while WI-3 and WI-4 are taking shape. The tests and pre-registration must be ready before confirmatory access to the held-out data.

- [x] Build the Sabancı observation operator. Map simulated stays to access points and apply the existing five-minute binning, minimum coverage, conflict and short-run rules. Verified on synthetic weekly states using the [Sabancı operator](crowd_simulation/retarget/observe/sabanci.py) and [hand-computed fixtures](crowd_simulation/retarget/tests/test_sabanci.py).
- [x] Build the UPC and IIIT-Delhi observation operators. UPC samples each coverage cell on its own irregular clock. IIIT takes each building’s maximum across ten minute readings. Verified with [boundary and counting fixtures](crowd_simulation/retarget/tests/test_aggregate.py). The [usage guide](crowd_simulation/retarget/README.md) covers both operators and the campus replay adapter.
- [x] Run a middle-stop timing-shuffle control on linked and independent synthetic routines and on a training-selected Sabancı route in the validation week. Compare joint and per-stop distances, check ordinary training-week variation, and run a paired synthetic doorway replay. [Findings and reproduction commands](reports/behaviour-retargeting.md#timing-pilot)
- [x] Extend the control to every training-eligible exact three-stop route on the fitted proxy split. Of 488 routes, 79 had enough validation observations, and 35 of those scored better with intact timing. [Coverage and all-route results](reports/behaviour-retargeting.md#all-eligible-three-stop-routes)
- [x] Implement sequence and flow metrics for motif shapes, daily distinct places, popularity ranks and overlap of origin–destination counts. Implement dwell Wasserstein distance with censoring, sliced Wasserstein distance for joint durations, and group size and lifetime distances.
- [x] Implement occupancy-profile distance, normalised error and peak-time error. Fix units, smoothing, shared supports and seeds. Check identical inputs, disjoint supports and the uncensored limit against known answers.
- [x] Implement the fraction of the best-baseline-to-oracle gap closed, **G**. The [pilot scorer](crowd_simulation/retarget/pilot_score.py) selects the eligible baseline per metric using validation distances. It reports undefined counts and leaves the exploratory four-metric composite empty if any component is unestimable. [Scoring tests](crowd_simulation/retarget/tests/test_pilot_score.py)
- [ ] Implement real-week noise floors by metric, region and motif as applicable. Bootstrap whole pseudo-person histories for Sabancı and report simulation-seed variability separately. Define uncertainty for aggregate-only targets in terms of their observable units.
- [ ] Freeze the E1 primary composite of motif-shape divergence, censor-aware dwell distance, origin–destination distance and occupancy distance. Record eligible fold counts, the proposed minimum of 500 test-week device-days per evaluated partition/region, exclusions and the decision threshold.
- [ ] Pre-register H1–H5, population swaps, ablations, fitting budgets, seeds, primary comparisons, multiple-testing correction, E3 calibration and E5 pilot/main-study rules. Specify which fold-eligibility counts can be checked before unblinding.
- [ ] Version the metrics and synthetic fixtures. Extend the [pipeline’s manifest checks](pipeline/behavior-library/run.py) to record input, configuration and code hashes. Tag the frozen protocol and verify that a confirmatory run refers to that version.

**Done when** the metric and sensor fixtures pass, each method is scored through the same implementation, and the pre-registration hash predates confirmatory E1/E3 evaluation.

The [four pilot metrics](crowd_simulation/retarget/pilot_metrics.py) cover motif-shape divergence, right-censored dwell distance, directed origin–destination flow and occupancy timing. The [additional metrics](crowd_simulation/retarget/evaluation.py) now cover distinct-place counts, matched-place Kendall τ-b, rank-frequency JSD, group size and lifetime W1, occupancy NRMSE and 15-minute-smoothed peak error. Whole-history bootstrap and week-pair noise-floor calculations have analytic tests. Fold-specific supports, noise floors and uncertainty estimates still need to be established for the empirical protocol.

## WI-9 · Run E1–E4 and make the research decision

**Validation-week pilot**

The 7 December FENS rehearsal produced 56 synthetic validation identity-days per swap. The four-component G was undefined in both because the occupancy oracle lost to the timetable. The outdoor physical sweep ran 240 conditions using 12–96 agents and five seeds. The separate quantile audit used disjoint fitting and validation seeds. The items below track the empirical experiments. [Results](reports/behaviour-retargeting.md#corrected-campus-noon-release)

- [ ] Pick the best-covered eligible Sabancı building using the agreed eligibility rule. On the validation week, compare the full binder, B4 and the in-region oracle. Save the three distances, denominator, G and a per-place-type breakdown.
- [ ] Inspect the largest errors in place typing, candidate assignments and template mix. The spec proposes positive pilot G before expanding the run. Record how an undefined or nonpositive pilot result was handled and freeze changes before confirmatory testing.

**E2 and E1 · How stable are routines, and do they transfer within Sabancı?**

- [x] Run E2 with rolling training windows of three, four and five weeks, evaluating the following week on disjoint device IDs. Both A/B directions and 20 historical controls are complete. [Stability curve, uncertainty and device-level limits](research/e2-rolling-stability/implementation-report.md)
- [ ] Run E1 for each eligible held-out building, wing or floor. Mine A outside the region, evaluate on B inside it, and swap A/B. Use the same region, evaluation population and observations for all applicable comparisons.
- [ ] Execute the full solver, chained-motif variant, term-removal ablations, B1–B6 where applicable, and the oracle. Use the frozen fitting budget and seed list (the spec proposes five seeds per method and fold).
- [ ] Report G and confidence intervals pooled, per fold and per place type. Include coverage, metric-level results, bootstrap intervals, seed spread and the effect of identity-resolution thresholds. Record whether removing capacity or travel time weakens the result.

**E3 · Do occupancy patterns transfer to the external campuses?**

- [ ] Run the frozen Sabancı model separately at UPC and IIIT-Delhi with their own geometry and calendars. Compare direct transfer with a condition that fits one scale factor per place type on the first target teaching week.
- [ ] Score methods and the weekday oracle on common held-out teaching weeks using each campus’s measured counts. Plot real and simulated occupancy curves, report each campus’s noise floor, and test sensitivity to building labels, device scale and source–target similarity.

**E4 · What happens to timing when agents physically travel?**

- [ ] Run the agreed controllers on the same Sabancı schedules at 0.5×, 1×, 2× and 4× population. For the quantile-budget controller, test the specified travel quantiles (0.8, 0.9 and 0.95).
- [ ] Compare realised and sampled durations by motif against its real-week noise floor. Count route-order, roster and event-window violations. Plot lateness, waiting and start-time drift by density. Report collisions, foot sliding and frame time in the supplement.

**Decision and outputs**

- [ ] Apply the preregistered E1 rule. The plan proposes pooled G ≥ 0.5, a bootstrap lower bound above zero and better performance than B4. Record whether E3 beats B3 and B4 on at least one external campus and whether E4 supports H4.
- [ ] Produce fold-level result tables, figures and a decision note covering positive, null, negative and undefined results. If transfer works only for particular place types, narrow the claim accordingly. If E1 misses the primary criterion, use the plan’s SCA/TVCG fallback when deciding how to write up the outcome.

**Done when** every preregistered analysis is accounted for and each result can be traced to its fold, input version, seed and method.

## WI-10 · Run the perceptual study E5

**7 December evidence.** The [offline instrument](crowd_simulation/retarget/perception_trials.py) builds matched, blinded sessions and a separate scoring key. Software fixtures tested independent takes, attention, order and the exported response-to-condition join. Participant sessions await approval.

- [ ] Confirm WI-1 human-subjects approval. Define five stimulus conditions: two held-out real weeks, retargeted routines, LLM schedules (B3) and timetable schedules (B4).
- [ ] Render each condition through the same navigation, characters, camera paths and lighting. Prepare six wide time-lapse clips and six individual or group follow-shots per condition, with matching encoding and no identifying labels.
- [x] Build the ABX discrimination task, where viewers match a clip X to A or B. Include a real-week versus real-week control so the experiment measures how distinguishable two genuine weeks already are.
- [x] Build a separate two-alternative “which is real?” task and a seven-point believability rating. Counterbalance presentation order, add attention checks and test that the response log identifies the clip and condition correctly.
- [ ] Pilot the study (the spec suggests around 20 participants). Use pilot data to choose the equivalence margin and power the main study. Freeze the sample size, exclusions and analysis rules before main recruitment.
- [ ] Recruit naïve viewers and crowd/animation experts. Record Sabancı familiarity, apply the prespecified exclusions and track the eligible sample in each group.
- [ ] Analyse discrimination separately from identification and ratings. Fit the planned mixed-effects model with participant and clip effects. Test whether the discrimination difference between real–retargeted and real–real falls inside the equivalence margin.
- [ ] Archive the approved protocol, stimulus manifest, analysis code, sample accounting and effect intervals. State whether the equivalence test supports H5.

**Done when** the planned sample has been reached, the preregistered analyses have been reported, and the study materials reproduce the figures and tables.

## WI-11 · Write the paper, produce the video and package the release

- [x] Build a claim-to-evidence table. Link each proposed abstract and contribution claim to an experiment, figure, table or proved proposition. Narrow claims that lack supporting evidence.
- [ ] Draft the representation, constrained binding, timing-preserving compilation and evaluation sections. Explain what can be inferred from five-minute device observations and what the aggregate external counts can establish.
- [ ] Assemble the supplement with full metric definitions, annotation agreement, split manifests, per-fold and per-type results, baseline fitting curves, solver runtimes, sensitivity analyses and negative results.
- [ ] Produce the video: a day-long time-lapse, an individual follow-shot, a group event, a matched real replay versus retargeted comparison, and a solver ablation. Label game-level or other unmeasured demonstrations as qualitative.
- [ ] Package the releasable aggregate motifs, solver, metrics, experiment configurations and permitted UPC/IIIT scene descriptors with attribution. Apply WI-1’s validator to the release bundle and document which results require restricted Sabancı data.
- [ ] Reproduce a public example from the release package in a clean environment. Check that the paper, supplement and video cite the same result versions, then assemble the submission for the venue selected after WI-9.

**Done when** every abstract claim has supporting evidence and the paper, supplement, video and tested release package are ready for submission.
