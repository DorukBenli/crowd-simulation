# E1 implementation plan for Neon

Sabancı University · 13 December 2026 · branch `behavior-generation` · baseline `84a5252`

**Planning handoff.** No E1 code, fitted models, outcome tables or protocol lock exist in this handoff. The [task board](tasks.yaml) contains future verification commands. Run them as you implement their entry points. All paths in prose are relative to the repository root unless specified.

## 1. The experiment to implement

Can routines learned outside one Sabancı building reproduce observed movement patterns involving that building in a different device population and a later week? Does explicitly coordinating group members improve the group behavior that the Wi-Fi detector recovers? Does retaining duration dependence help when locations stay fixed?

Use the scoped E1 agreement below. The older `behaviour-retargeting-todo.md` and the local v3 plan, sections 7.1–7.3, explain the motivation. Their additional gates and experiments are outside this assignment. Preserve E2 as a finished, separate experiment. The user's latest direction takes precedence over older documents.

**Agreed design**

- One campus, four building folds, both device directions, three fitting weeks, a FENS development week and two later evaluation weeks. Remove region R from source behavior before learning anything. Bind to the **entire** scene, including R. Observe the full campus, then score events involving R.
- Six methods only. B1 random typed destinations, B2 Markov with backoff, B4 calibrated timetable, Ours-Individual, Ours-Group, Ours-Shuffled. Use a budget of five paired seeds for each scientific cell. No oracle of any kind, gap-closed score, oracle gate, extra baselines, cross-campus transfer, identity linking, physical animation, video, surveys or paper writing. No column generation in M0–M5. M6 is deferred.
- The 25% run checks software and sampling sensitivity. Use 100% of each arm for M4 scientific comparisons and M5. Full arm density still represents a device partition. Neither a full human population nor verified social relationships are observed.
- Primary comparison is Ours-Group versus B4 on motif-shape Jensen–Shannon divergence (JSD). Keep the independent group and timing questions visible. A good individual shape result alone cannot establish that coordination helped.
- Scientific failure is a valid result. Keep weak buildings, failed draws, empty predictions, unknown types, excess capacity use and missing support in the accounting. Never expand or retune the study to rescue a claim.

**Proposed engineering and analysis defaults.** The [draft configuration](configs/protocol-draft.json) and the specific choices below fill gaps in the discussion. In particular, the exact seed list, eligibility floor, proxy scene, sensor assumptions, weighting, intervals, volume guardrails and decision rule are proposals. Validate them on fixtures and M4. Write the initial decision rule before M4, record every change and freeze the final version before inspecting M5 comparisons. No approval workflow or external communication is part of this task. Earlier E2 and planning work already examined some of these weeks. Call M5 a locked exploratory replication within Sabancı. Do not claim a previously untouched confirmatory dataset.

## 2. Repository map and boundaries

| Read first | Reuse | Watch for |
|---|---|---|
| `experiments/e2/{plan.md,decisions.md,implementation-report.md,configs/e2.json}` | Corrected time basis, split, detector and conventions | E2 compares observed histories. Its aggregate distances cannot substitute for E1 region-specific references. |
| `experiments/e2/{extract.py,tracking.py,audit.py,verify.py}` | Staging checks, streamed exact pairs, deterministic ordering, registry pattern | These entry points can write E2 files. Build E1 entry points with their own roots. |
| `implementation/crowd-simulation-group-graph/` | `week_trial.py`, `place_map.py`, `build_graph.py`, `cohorts.py`, `episodes.py`, `groups.py`, `segments.py`, `motifs.py` | Several scripts import sibling modules by bare name. Use one scoped import adapter as in E2. Avoid an E1 file named `groups.py` on that search path. |
| `crowd_simulation/retarget/` | `motif_library.occurrences`, `handoff_interval`, `binding.py`, `group_binding.py`, `binding_benchmark.py`, `schedule_baselines.py`, `timetable_baseline.py` | Legacy vocabulary and outdoor fixture assumptions differ. Existing roster binding permits losses. Existing individual allocation can change template counts. |
| Same package | `observe/sabanci.py`, `pilot_metrics.py`, `timing.py`, `timing_shuffle.py`, `evaluation.py` | Respect minutes versus seconds. AP codes used for group detection must be common across agents. E2 group sequence scoring used a different support policy. |

### 2.1 File layout to create incrementally

~~~text
experiments/e1/
  README.md  plan.md  tasks.yaml  configs/protocol-draft.json    # handed over
  __init__.py  __main__.py  tracking.py  contracts.py  sources.py
  sabanci_scene.py  masking.py  extraction.py  train.py
  formation.py  population.py  calibration.py
  candidates.py  allocation.py  benchmark.py
  baselines.py  timing_control.py  observation.py
  metrics.py  references.py  uncertainty.py
  runner.py  freeze.py  verify.py
  tests/  configs/  results/  registry.jsonl
  decisions.md  status.md  blockers.yaml  evidence-ledger.md  implementation-report.md
output/e1/                         # ignored, private
  cache/<input-hash>/              # scene inputs, masked states, empirical tables
  runs/<run-id>/<cell-id>/         # schedules, simulated observations, features, failures
  locks/<protocol-hash>/           # local input fingerprints and full manifests
~~~

Start compact. These are responsibilities and suggested filenames. Keep the CLI and artifact contracts stable if you combine modules. Use Python and `unittest` as E2 does, NumPy and SciPy including `scipy.optimize.milp` with HiGHS. No separate `highspy` dependency is required for the proposed first implementation. Run locally. Read-only access to E2. Prefer E1 adapters. If shared graph functions need changes, add optional barrier arguments defaulting to old behavior, preserve public signatures and prove parity with barriers absent.

Never commit member keys, intermediate device-level counts tied to a key, individual schedules, episode samples, session paths containing private identifiers, secrets, raw error dumps or any device-level cache. Avoid raw identifiers in tracebacks and registry entries. Keep local hashes for sensitive inputs. Share aggregate counts, protocol, tests, decisions and sanitized diagnostics. No uploads, branch operations, pushes or automatic e-mails.

### 2.2 Stable records and units

Use typed records or validated dictionaries. Store schema version, input lineage and units in each file header or its manifest. Suggested minimum fields follow.

| Record | Required fields and invariants |
|---|---|
| Fold | `stage, region, train_arm, eval_arm, train_weeks, eval_week, density, seed`. One method-independent fold ID. Add method to form a cell ID. |
| Scene zone | `zone_id, building, type, ap_ids, capacity[96], provenance` plus directed `travel_minutes[from][to]`. Keep original AP → place → zone → building mapping. |
| Stay | `device, week, start_bin, end_bin, ap/place/zone, type, left_reason, right_reason, span_id`. Reasons include observed, ordinary gap, mask, day boundary and week boundary. |
| Episode | `episode_id, week, start_bin, end_bin, start_reason, end_reason, roles, segments, membership_events, member_context`. Local role → private key map only for fitting and audit. Capture active intervals in memory from the track’s per-bin rosters before segmentation discards short appearances. |
| Offer | `demand_id, synthetic_id, day, visit_id, slot, type, start_min, end_min, handoff_bounds, group_event_id?, role?, anchor_ids?`. Immutable before spatial assignment. |
| Binding | `demand_id, visit_id, zone, cost_parts, candidate_id, status, reason, overflow_bins`. Include explicit rows for unserved demand. |
| Scored row | Cell ID, slice, metric, unit, value or null, null reason, real/synthetic support, coverage, out-of-vocabulary mass, reference value, ratio, provenance. |

Use local Monday-based half-open intervals, 2,016 five-minute bins per week, 288 per day, 96 quarter-hours per day for capacity. Convert once at boundaries. Do not add a second time-zone correction to staged data. Split daily views at midnight, retain the parent event and continuation flag. Count an original group initiation once across midnight. Reserve continuing participants and capacity on both days. A week edge censors continuation.

## 3. M0 — data contract, scene and spatial isolation

### 3.1 Preflight and split

1. Start from `output/e2/source.json`, `extraction.json`, `places.csv` and `{A,B}-YYYY-MM-DD-sessions.jsonl.gz`. A session row is `[pseudonymous_key, [[start_min,end_min,ap_name],...]]`. Check the six ordered Mondays, provenance, zero intersection of device sets, place hash and relevant staged hashes. Restrict preflight on future files to manifest/hash checks. Do not run the E2 experiment or rewrite its registry as a side effect. Fit code gets no handle to future or evaluation records. Run overlap checks inside a separate audit process. If an input is missing, diagnose and use the existing corrected staging logic with a private E1 destination. Never regenerate E2 in place.
2. Use `identity.partition` as already applied at staging. Rehashing pseudonyms to split again changes the experiment. Full source activity defines neither evaluation input nor access to the hidden region. At 25% use one deterministic decision per device over all its weeks in an arm, before any extraction. For the prior diagnostic use `sha256((str(seed)+":"+key).encode()).digest()[0] < 64`. Never thin exported group rosters.
3. Only weeks starting 17, 24 and 31 October 2016 may feed fitting. Use FENS on 7 November for M4. Use FENS, FASS, UM and CP on 14 and 21 November for M5. Keep fitting weeks fixed in M5. Run A→B and B→A independently. Swapping reverses the data allowed into fitting. Do not pool arms for dictionaries derived from behavior, rates, capacities, AP popularity or baseline training.
4. Isolate three processes or object interfaces. `fit(masked_source, static_scene, fit_config)`, `predict(fit_bundle, scene, calendar, seed)` and `score(sealed_prediction, evaluation_view, frozen_support)`. The first two never receive real target volume, target occupancy, target histories, reference distances or evaluation arm daily budgets. Hash predictions before opening outcome features. Even a target-derived normalizer is leakage.
5. Eligibility is a one-way scoring-side count. Proposed floor is 500 distinct active (device, date) pairs with at least one retained bin in R per evaluation arm, region and week at full density. Publish counts and exclusions separately. At 25% smoke tests skip this gate. Do not replace a sparse or difficult region after seeing distances. Missing strata limit the claim. No automatic wing, floor or fifth region.

### 3.2 Scene construction

- Parse the name-based place map and drop `rule=off_campus`. Validate 609 AP rows, 13 exclusions, 596 eligible APs, 194 eligible zones and 105 multi-AP zones for this snapshot. Each eligible zone has one building and type. Expected zone counts are FENS 39, FASS 24, UM 8, CP 4. Keep `LC_*` mapped to UM and retain `unknown`, including 127 eligible APs. The other types are `classroom, office, cafe, library, residence, circulation`. Validate rather than force counts if data change.
- All static zones, including R, are available for binding. Separate the small E1 scene validator from `campus_scene.validate`, which expects metre coordinates, floors and a legacy set of types. Do not fabricate polygons, floors, indoor distances, timetable measurements or official capacities.
- Where validated independent metadata exist, record source, date, unit and conversion to the modeled arm. Otherwise use an explicit **proxy**. Proposed travel minutes are 0 within the same zone, 2 across zones in one building and 8 across buildings. Equal type alone never implies zero travel. Label these as assumptions. Keep timetable boundaries in the draft config, with weekdays and weekends distinguished. Record every lookup fallback.
- Proposed capacity fallback is a single type-based budget per AP for the whole scene. On the masked training arm measure unique devices per zone and quarter-hour, divided by the zone's static AP count. Pool within type across source zones and dates, then take the 95th percentile of nonzero values. Back off to all source types if empty. Multiply by each zone's AP count, round up, minimum one, and use the same value in all 96 bins. This avoids learning a target time profile. If using that density's training records the estimate already reflects sampling. Scale an independent full-arm capacity by q only once. Track occupied bins, slack and violations. A binding capacity is a model budget, never a building safety limit.

### 3.3 Implement the barrier before fitting anything

Write `tests/test_spatial_masking.py` first. In the source arm derive **only** a per-device barrier bitmap from the union of minutes associated with R. Mark every bin touched by an in-R interval, including mixed, conflicting and one-bin cases, before majority selection and short-run suppression can erase evidence of a break. Remove R sessions, clip remaining intervals at the barrier bins and apply the corrected `make_states` rules. Overlay `MASKED=-2`, keep ordinary `UNKNOWN=-1`. Rebuild the known and per-AP masks, stable runs and transitions. An equivalent implementation inside `make_states` can impose barriers before run suppression. Drop devices with no usable source bins from training budgets. Never feed barrier times, hidden AP identity, absence durations or hidden counts as demand features. Boundaries are used for censoring only.

| Layer | Required behavior |
|---|---|
| Individual days | Break contiguous spans on gaps, masks or midnight. Censor the preceding end and following start. Never merge identical places across a break or sample a cross-break transition. |
| Cohorts | Flush `cohorts.stays` immediately at a mask. Recompute events and anchors within fold, arm and chronology. Maximum three same-arm weeks including current. |
| Pair episodes | In `pair_episodes` also check the intervening bitmask against either device's barrier. The current `apart` predicate alone misses it. Stop `pair_edge` and both scan loops of `presence_edge`. Mark masked edges censored. No same-origin/destination, synchrony, bridged-gap or movement bonus through the mask. |
| Group tracking | Break continuity across a masked interval for an involved roster member even when Jaccard permits linking. Do not delete unrelated groups at the same time. Prevent split/merge inheritance through barriers. Propagate edge reasons before `segments.runs` can absorb a short interruption. |
| Exposure and templates | No masked hours, slots, before/after look-through, invented formations, joins or terminations. Remove cross-mask examples from next-step and timing samples. Preserve censored evidence separately. |

Run exact pair extraction through the `v4-direct` path with global AP equality, crowd evidence, group assembly, tracking and zone segmentation in that order. Precomputed E2 days and tracks are unsuitable for training a masked fold. They may serve as unmasked audit controls. Recompute support, cohorts, occupancy and individual tables for every source arm, region and density. For the thinned pilot include the sampling seed. Keep rank order stable as in E2.

**M0 acceptance.** Test café → R → café and café → R → library with one-bin, two-bin, mixed-minute and simultaneous-AP interruptions. Test only one member masked, a bystander, a continuing unrelated group, an ordinary gap, a week edge and a mask-only device. Verify ordinary unknowns retain their original detector behavior. Changing target APs or multiplicity inside a fixed barrier bitmap leaves the training bundle unchanged. Changing evaluation histories cannot change predictions. A changed barrier footprint can legitimately change censoring. With no barriers, reproduce the corresponding E2 states and canonical group records on a fixture and at least one real training week. Verify E2 tests and graph tests after touching shared code.

## 4. M1 — learn and generate a weekly population

### 4.1 Fit one fold bundle

For each (training arm, R, density, sampling seed if thinned), create an immutable bundle with a manifest. Full-density fitting must be reusable across simulation seeds and evaluation weeks. Include source device-day counts and day-of-week activity masks, complete/partial daily templates, individual motif counts, group vocabulary, joint samples, member histories, backoff tables, exposure, hourly type targets, source-derived scene priors and baseline fits. No original devices in the public representation. Use anonymous within-day slots and roles. Never copy an observed campus location assignment into a generated schedule.

1. Build **individual** templates from all masked active days, with separate participating and nonparticipating pools for completion. Keep gap boundaries, time, type, repeated-slot pattern and censor flags. Use place-level individual windows of 2–4 contiguous stops as in E2. Distinguish anonymous place slots from zone slots used for group anchors. When different place slots map to the same multi-AP zone, preserve their distinct subplace constraint or explicitly record it as infeasible. Use actual eligible place IDs under each bound zone. Repeat visits to a slot must reuse its place.
2. Keep two distinct group products. The existing structural window miner gives **support**, using 1–4 segments with coordinated evidence, ≥20 roster-days, ≥5 devices and ≥3 dates. A roster-day is a distinct represented set on one calendar date. Verify canonical ordering, repeat slots and the large-group size convention with `motifs.describe`. The **generation table** gets at most one initiation per original track. Never use the sum of prefix-window formation rates. Sliding-window reservoirs contain non-start examples.
3. Record four start reasons with mask precedence. Use observed formations only with actual formation evidence and matching eligible exposure. Reserve initial state for groups already present at the observation boundary. A calendar midnight inside the week is not a new observation boundary. Preserve ordinary unobserved onsets throughout the day as a separate sampled observation process, by time and day class, without treating them as observed formations. Mask-adjacent fragments cannot initiate groups. Unknown ends are censored, never spontaneous terminations. Keep count reconciliations by reason, track class and length.
4. Let `c = (first type, hour band, weekday/weekend)`. Use [00,06), [06,09), [09,12), [12,15), [15,18), [18,24). Compute `H(c) = eligible known device-bins × 5/60` hours. Match `groups.exposure` by excluding week bins 0–2 for observed starts and their exposure. If a barrier leaves inadequate lookback, exclude the corresponding at-risk bins consistently. Fit `lambda(c) = 100 × unique eligible observed starts / H(c)`. Estimate boundary groups per active device at week start and ordinary unobserved groups separately per relevant active device-day. Log denominators, zero cells and backoff. Never divide by zero.
5. For each start use one supported complete key, or one tail outcome. Compute complete-key support on full eligible episodes separately from the sliding-window support. In the tail, take the longest supported prefix starting at segment zero, then sample continuation versus termination only where its outcome is observable. Back off from type/band/day class to type/day class to type. For >4 segments use up to four for the key, mark truncation and retain the actual continuation in the schedule if supported. If no prefix is supported, use a pooled source-only fallback by type and represented size or log unserved mass. Never create a second initiation from a continuation. Track fallback and truncation mass. Do not export rare original rosters.
6. Sample durations, inter-segment gaps, per-segment role sets, relative join/leave times and before/after context together from eligible **start** examples of the sampled outcome. Draw start time once. Use restricted source survival or a compatible complete donor for missing durations, documenting censor and fallback counts. Never train a duration law by treating a censored endpoint as a completed stay. Keep the exact role sets for scheduling even when the key encodes `6+`. Keep raw track membership separate from the ≥50% segment representation.

**Toy acceptance.** A supported three-segment event with three supported prefixes contributes one formation, one sampled outcome and three scheduled segments. A masked continuation contributes none. Repeated roster-days do not increase unique support. Show that every conditional probability table sums to one within numerical tolerance. Zero prefix overcount does not imply a fixed Poisson realization.

### 4.2 Generate, pack and complete

Use a single shared weekly demand specification for all six methods within a fold and seed. Proposed default is to sample intact seven-day activity masks of source devices with any visible activity, drawing the rounded mean source active devices per week from the three training weeks. Each synthetic ID keeps its weekly mask. The resulting daily counts `N_d` are exact offered budgets. Report the known blind spot of devices observed exclusively inside R. Never borrow the evaluation arm's total or correct predicted volume with held-out counts.

~~~text
for each local day d, with overnight reservations already charged:
    scale source type × band exposure per active day by N_d
    draw counts with mean lambda(c) * offered_hours(c,d) / 100
    add separately drawn ordinary unobserved starts and any initial state
    sample exactly one structure and joint timing record per start
    construct role intervals and allocate them to distinct, available agents
    complete open intervals around anchors, then draw residual solo schedules
    audit population, represented roles, shape, exposure and residual occupancy
~~~

- Estimate the fraction of **unique represented** participants and the groups-per-participant distribution anew by fold and day class. Report the tracked version separately. With S required distinct episode-role assignments, target approximately `round(rho_d × N_d)` participants. Reconcile integer quotas to sum to S, respecting at least one group per participant, active-day masks and already reserved roles. For S=0 use zero participants. Bound participant counts by S and `N_d`. At least the peak simultaneous roles must fit. Treat true infeasibility as a recorded outcome.
- Pack in chronological order, breaking ties by constraint difficulty and seeded priority. Reserve only the active intervals of each role. This leaves time free before a late join or after an early departure. One role per device within an event, no contradictory overlap, same individual on role re-entry. Favor compatible previous/next context. For tight transitions require some reachable candidate pair. Verify actual locations in M2. Do not assume a universal 10-minute buffer or automatic feasibility after 20 minutes.
- Try quota transfers, local swaps and promotions from idle solo agents before resampling. Reconcile remaining quotas after each change. Preserve the original requested demand as the audit denominator. Bound resampling to three repair passes per affected day by default. Never add devices, discard members to make a group fit or replace the entire seed. Report promotions, rejected draws and unserved roles.
- Fill prefix, inter-group and suffix windows with masked source fragments matched by window time, boundary types and day class. Exclude other coordinated intervals from the completion pool. Keep gaps when no compatible fragment exists. Permit only documented clipping with censoring. Generate the remaining agents from nonparticipating days. If a device has no resulting observable stay, keep it in the offered count. Track pre- and post-observation activity separately.
- Build a type × hour grid in device-minutes per offered day. Let G be fixed group load, T the training target at this budget and C the fragment/solo design matrix. Log `max(G−T,0)` first. Fit nonnegative weights against `max(T−G,0)` with per-pool count constraints or normalized probabilities and resample once. Recheck the realized grid. Weights cannot remove fixed group excess. Use bounded source-only resampling for excesses, then preserve residual error. No fitting to R. Log changes in event mix. Report error before/after, timing W1, absolute volume and NRMSE with an explicit denominator.
- Reconcile requested → sampled → schedulable → bound → observed counts. Require exact population accounting and zero overlapping assignments. For participant and formation counts log relative deviation from the expected value and across-seed dispersion. Use the earlier ±3% idea as a warning, never a per-seed rejection criterion. A zero expectation needs an absolute count. The 51.7% and 2.14 numbers from unmasked data are diagnostic only.

## 5. M2 — bind coupled schedules

### 5.1 Candidate generation

Implement a pure candidate builder taking a template, pinned endpoints, scene, seeded tie ranks and optional congestion costs. Preserve all slot identities across the day, including slots referenced by multiple fragments. Bind group slots to zones and resolve AP/place subassignments under them. Separate the identity of an individual's slot from that of another individual. Enforce repeated-slot identity and distinct-slot injectivity at the intended level.

- Filter by compatible type first. Start with exact matches for all seven types, including unknown matched to unknown. Any substitution policy must be explicit, common across methods and frozen. Record where unsupported types or scarce slots cause infeasibility.
- Replace alphabetical `sorted(... )[:10]` truncation. Stratify over eligible buildings, reserving at least one candidate per compatible building when the beam permits. Rotate oversubscribed strata with logged seeded ranks. Use stable opaque scene indices or a carried permutation, independent of display labels. Keep diversity through pruning. Test both the input shortlist and the final bank. Never give R a bonus.
- Expand slots in visit order at beam width 50, charging a transition once when its endpoints are known. Use the existing interval likelihood for observed handoffs with `sigma=2.5` minutes. Reject times outside the upper observation envelope plus `3 sigma`, recording that slack explicitly. Do not invent an observed handoff through an unknown gap. For fixed anchor endpoints ensure the intervening itinerary fits the actual available time with the declared observation tolerance. Distinguish point-clock violations from violations beyond the envelope.
- First run a sparse provisional allocation. Mark bins over 85% of capacity. Rebuild affected banks once using a surcharge proportional to threatened member-bin load. Union and deduplicate both banks, preserving legal diverse alternatives. Log bank size, unique building coverage, reason codes and the cost decomposition. No iterative pricing loop.

### 5.2 Two-phase assignment

**Phase A, group anchors.** For episode e and candidate b choose binary `x[e,b]` with sum over b equal to one. All represented active roles inherit the bound zone for the corresponding segment. Compute cell coefficients from unique (synthetic device, zone, quarter-hour) presences. Account for partial role intervals. For consecutive assignments of the same device forbid incompatible candidate pairs, including between groups. Use lazy local conflict checks and re-solve if necessary. A failed episode is an explicit whole-episode failure. Do not introduce a drop-one-member shortcut.

**Phase B, individual schedules.** Pin both boundary zones and times of anchored fragments. Allocate solo days and fragments against residual resources. With nonnegative overflow u, enforce `load[z,t] ≤ capacity[z,t] + u[z,t]`. Charge only once for a device touching the same cell across phase boundaries. One way is to reserve Phase A device-cell sets, then use binary occupancy indicators for repeated cells in a person's Phase B options. Reconstruct the complete schedule independently and recompute all loads. Track prior Phase A excess separately when residual capacity is clamped at zero. If anchor choices strand a fragment, allow a bounded local reassignment of affected group/leg choices, revalidating every member, then log infeasibility.

Minimize semantic and handoff costs plus overflow penalty. Fix offered templates for this pilot. Aggregate only exactly exchangeable options with identical timing, resource coefficients and dependency signatures. Grouping by a 15-minute start bucket alone can invalidate the roster. Use sparse matrices, daily blocks with pinned overnight reservations, cached candidate banks, bounded solver time and a common deterministic repair policy. At time limit keep only an independently validated feasible incumbent, with gap and status. Never report a repaired or greedy answer as optimal. Record failure if no valid allocation remains.

**M2 acceptance and scaling.** Start with a hand-solvable 24-agent fixture, a deliberately infeasible case, a simultaneous peak and an agent in successive groups. Test a repeat visit, a pinned prefix, joins/leaves, an AP subplace collision and a split across quarter-hour/day boundaries. Verify zero unexplained roster loss and zero incorrect co-location in feasible fixtures. Count whole unbound episodes in the denominator. Swap display names and permute input order while preserving physical IDs. The selected physical solution or tied objective and coverage must be invariant. Test that all three classroom buildings remain reachable on a simple compatible scene.

Benchmark planted cases at 24, 96, 384, approximately 750 and 3,000 active agents with beam 50. Add one representative full-density masked source day with repeated memberships. Save candidate generation, solve, repair, detector costs separately, peak memory, objective, solver gap, travel violations, overflow person-bins, recovery versus identifiable planted visits and all four membership counts. An exact tiny fixture must recover its known optimum. Larger recovery is measured and interpreted against fixture ambiguity. Prior 0.12-second throughput used individual G2. It establishes no runtime guarantee here. If scaling fails, profile bank construction, cache, split independent days and optimize sparse representations first. Never silently substitute a 25% scientific run.

## 6. M3 — matched methods and observation

### 6.1 Method definitions

Use the same source split, active masks, calendar, available types, observations, feasibility checks, capacity budgets and maximum solver effort. Distinguish the method's destination policy from common feasibility handling. Record any repairs that change a baseline. Never give a baseline the group generator's templates or an unmasked fit.

| Method | Fit and generate | Test that isolates its behavior |
|---|---|---|
| B1 | Sample starts, span sizes and type marginals from the masked arm. Draw types independently, sample restricted source dwell by type, give uniformly randomized type-consistent destination priorities. | On balanced toy data destination labels cannot change probabilities. No history-dependent type selection. |
| B2 | Use second-order type transitions with first-order then marginal backoff and independent dwell. Fit only within contiguous spans. Reset at gaps, midnight and masks. Use the same destination policy as B1. | A planted second-order dependency is recovered. Missing contexts back off. No transition crosses R. |
| B4 | Adapt `fit_timetable` to a seven-type library of authored weekday and weekend variants. Include residence, overnight, circulation, office, classroom, library, café and unknown exposure where applicable. Fit nonnegative mixture weights summing to one against outside-R type × hour device-minutes per active day. Use the same scene for destination feasibility. | Weights valid, all seven types representable, training RMSE and uniform-mixture comparator logged. Target poisoning leaves weights unchanged. |
| Ours-Individual | Draw whole uncoordinated day templates from **all** masked days including participants. Use the same budget and individual binder. Preserve slot repeats, censoring and timing. | A participating day can be sampled. No enforced joint membership. Compare pre-binding type, timing, length and activity distributions with Ours-Group. |
| Ours-Group | M1 synthesis and M2 coupled binding, intact joint timing. | Planned active roles share required zones. Never inject planned labels directly into evaluation. |
| Ours-Shuffled | Derive from the paired Ours-Group artifact. Change duration dependence only, following the procedure below. | Hash immutable bindings, roles, event identities and first starts before and after. |

**B4 implementation suggestion.** Extend the existing convex mixture code with active-time variants including dorm-only, dorm-to-academic returns, lunch, evening, circulation and short-visit patterns. Include explicit alternatives for a missing functional label. Report grid residuals by type and hour, unsupported cells and solver convergence. If a fitted optimum is worse than the uniform initialization, debug the fit. Do not select B4 by held-out error. Avoid the outdoor sample function's six-boundary restriction when using a richer agenda.

### 6.2 Timing control

For each eligible multi-segment event, keep its first start, slot order, bound places/zones, role sets, joins/leaves relative to segment boundaries and other events' fixed anchors. Draw durations independently for each position from compatible source marginals conditioned on motif/position, place type, original start band and weekday class. Back off to type/position and time class with logged support. Never borrow evaluation durations. Apply one shared duration per coordinated segment. Reconstruct subsequent times in order using the original intervening gaps. Holding every later start fixed while changing durations would create overlaps.

Use the same censoring and minimum-duration conventions for both arms of the contrast. Allow bounded redraws for feasibility. Do not call the binder again or silently revert to joint durations. Record redraws, infeasible rows, unchanged vectors, marginal drift and pair coverage. Keep immutable hash checks on paired offers. Report whole-schedule and matched-complete-subset outcomes separately. A large feasibility or marginal shift limits interpretation. Test a linked synthetic duration law and an independent one. A full-pipeline score compares detected distributions per key. It does not require matching a real device with a simulated one.

### 6.3 Observation and detector

1. Convert anonymous schedules into week-local AP intervals. Each zone has a static list of places and APs. Respect individual repeat-place constraints and group zone anchors. Select an eligible AP for the assigned place with source-estimated conditional weights if supported, otherwise a uniform static fallback. Do not choose a common AP simply because a group is planned. An explicit common subplace drawn as part of the location plan is permitted only if documented and distinguished from sensor noise. Keep the sensor blind to method and intended group labels.
2. Feed all agents through the same observation adapter, including B4. Simulated inputs are already derived from observed Wi-Fi templates. Preserve sampled holes, censoring and resolution. Use the source-observed clock convention and a declared AP persistence rule within a stay. Avoid applying a second uncalibrated dropout process to already gapped days. If simulating latent continuous intervals instead, estimate polling phase, missing-run lengths and AP persistence from the masked arm only. Select and freeze one path by M4. Document the approximation. Validate with an AP-session round trip and source-only summaries of short runs, known-bin fraction, AP switches, gaps, AP crowd sizes and detection yield. Keep the private raw real records unaltered.
3. Build **one common AP codebook** for all devices per week via `week_trial.encode`. `observe.sabanci.sabanci_states` produces per-agent codes internally and exports labels. Re-encode labels before pairing if using that helper. Run the same `make_states` coverage, conflict and two-bin suppression rules, exact pairs, crowd weighting, `v4-direct`, assembler, tracker and segmenter on real and synthetic inputs. No direct zone-only pair detection. No method-specific detector thresholds.
4. Keep scoring contexts symmetric. Proposed default for each independently simulated evaluation week is to reset any history-dependent cohort context on **both** sides for that week, including reference pairs. Recompute the real view accordingly. Source fitting can use the rolling three-week history. `v4-direct` has no recurrence bonus but scheduled segment labels can still change with anchors. Using three-week history for scoring instead requires comparable generated warm-up histories. Lock the choice. Do not reuse E2 tracks blindly.
5. Detect across the complete campus before filtering events by R. For each method report counts offered, bound, visible, recovered and extra detected. For synthetic recovery only, compare unordered co-present pairs by zone and five-minute bin, deduplicated within the bin. Report planned versus bound and bound versus redetected recall, detected-pair precision and denominators. Derive active membership from actual roster bins when available. Keep these internal diagnostics separate from comparison to real distributions. There are no independent human labels.

## 7. M3 — scoring contract and decision rule

### 7.1 Extraction and support

- Primary unit is the **individual typed repeated-place motif**, following the existing E2 use of “motif-shape JSD”. E.g. classroom L0 → circulation L1 → classroom L0 differs from ending at L2. Enumerate every contiguous 2–4-stop window with `motif_library.occurrences`. Include once if any stop lies in R. Never clip first, which destroys boundary transitions. Label all-in-R versus crossing. For place-type slices use the first in-R stop. Dwell and occupancy use only time/stays inside R.
- Group sequences are a separate outcome. Include one coordinated track touching R once. Keep up to four zone segments with their slot identities, types and canonical presence pattern, recording the fraction truncated. For longer tracks choose the earliest length-four contiguous block containing the first in-R segment, fitting the block inside the track. The support library comes from outside-R structural windows. Report the all-in-R/crossing split, group size, observed starts, durations with censoring, joins/leaves and multi-segment support. Count detections per 100 active in-R device-days alongside raw counts.
- Build one vocabulary per training arm, building and density from all masked training windows only. Proposed individual support is every observed training key. Group support uses the established structural export floor. Append an explicit `__OOV__` bin. Map unseen keys into it. Use exactly this same mapping for every method, real comparison and historical reference. Never adapt support to a method or target. Show out-of-vocabulary mass on both sides and mass on supported multi-segment keys. Empty raw distributions remain undefined before any smoothing.

### 7.2 Metrics to implement

| Metric | Exact convention |
|---|---|
| Primary shape JSD | `pilot_metrics.motif_shape_jsd`, base 2, fixed support, smoothing 1e-6 after normalization. Return divergence in bits. Square-root distance would change the estimand. Return null with reason if either side has zero mass. |
| Group shape JSD | Same mapping discipline, unsmoothed on the group vocabulary plus OOV. Compare Ours-Group and Ours-Individual explicitly. Include size W1 and restricted lifetime W1 with a declared common horizon. |
| Dwell W1 | Include in-R stays with observed starts. Retain context from outside R to determine the start and end. Unknown ends are right-censored. Integrate the absolute difference in Kaplan–Meier survival through 30 minutes overall and per type. Null for unidentified tails. |
| Occupancy W1 | Sum occupied device-bins in R by minute of day over seven days. Compare unit-mass profiles at `0,5,...,1435` minutes by linear-clock W1. Also report weekday/weekend, NRMSE divided by mean real occupancy, peak time and total device-minutes. |
| Volume and support | Real, simulated, absolute difference and ratio for unique active in-R device-days, in-R device-minutes, primary windows and detected groups. Record empty days and zero-support strata. A zero real denominator gives null. |
| Timing ablation | For each supported 2–4-segment group key compare vectors of fully observed durations in minutes using `timing.sliced_w1`, 128 fixed unit directions per dimension. Use the same directions for both methods. Use common keys with ≥5 complete observations on each side as a proposed diagnostic floor. Weight by real eligible count and report excluded mass and unmatched keys. |
| Additional checks | Report in/out/internal transitions and directed type-pair counts. Use CPC or `pilot_metrics.od_distance` with its direction labeled. Keep group size in devices and all duration distances in minutes. No composite or ratio to an oracle. |

### 7.3 Real-week reference, aggregation and uncertainty

Calculate references in the score-only process. For each (R, source-fitted vocabulary, density, slice, metric) use the three unequal week pairs among weeks 1–3, both cross-arm directions, giving six control distances. Use the real observations involving R in these controls only after predictions are sealed. These data must never enter a model, capacity, trigger for stopping a run, or baseline. Compute `D_real` as the median of the valid controls and save every pair and count. Flag incomplete controls. Return null for a ratio if the reference is zero, missing or the simulated distance is undefined. Show raw distances and `D_sim / D_real`. A ratio below one is descriptive. No equivalence claim. Do not import global E2 denominators.

For the primary contrast use `delta_shape = JSD(B4,real) − JSD(Group,real)`. For coordination use `delta_group = groupJSD(Individual,real) − groupJSD(Group,real)`. For timing use `delta_time = slicedW1(Shuffled,real) − slicedW1(Group,real)`. Positive means the proposed method improved that measure. Pair on region, evaluation week, arm direction and simulation seed. Compute differences before aggregation. Mean over paired seeds, then weeks and directions within a building, then equal weight per building. Keep the fold table, also report median and sign counts. M4 never enters this average.

- Proposed uncertainty procedure is 1,000 paired whole-device multiplier or cluster resamples after detection, conditional on fitted models, chosen support, scene and realized detector. Give each real device one draw weight reused across weeks, regions and methods in every comparison where it appears in evaluation. Resample paired simulation seeds together for all methods. Keep the simulation seed's weekly population intact. Attribute one group event's total weight equally over its represented members. No independent resampling of stops, overlapping windows or person-pairs. Keep ratio references fixed and label this choice. Give separate per-seed spread and leave-one-building-out estimates.
- Validate paired differences on identical, independent and known-shift toy populations. Require identical-pair intervals at zero, sign reversal on swap, correct cluster multiplicities and deterministic replay. Inspect bootstrap centering and failure rates. Predeclare one interval procedure before M4, e.g. a basic paired interval `[2d−q.975, 2d−q.025]`. On synthetic calibration failure report descriptive intervals and label inferential support unresolved. Never choose the interval that favors a claim. Do not claim independent arm replications or uncertainty over training refits.
- Analytic tests include disjoint unsmoothed JSD = 1, identical JSD = 0, empty inputs = null, point-mass occupancy shifted by 15 minutes gives W1 = 15, doubled occupancy gives W1 = 0 and volume ratio = 2, uncensored point dwells at 10 and 20 give W1 = 10, zero noise floor gives null ratio, OOV mapping identical across baselines. Independently recompute one complete fold and the pooled contrast from saved sufficient statistics.

### 7.4 Proposed written rule for the pilot and later lock

Write `decisions.md` **before M4 scoring**. Include split, primary unit, support, control construction, formulae, missingness, volume and uncertainty rules. Record any change between the development and final versions with reason, date and evidence. Put the final hashed copy in `configs/`. The following is a concrete proposal for Neon to implement, subject to documented validation on M4.

1. Pilot readiness depends on correct execution, leakage isolation, paired outputs and reproducible accounting. A negative pilot alone does not cancel M5. A broken comparison must be corrected and rerun before locking.
2. Require a defined primary pair for every planned seed in each eligible fold to make an overall positive claim. Print failures and incomplete folds explicitly. Proposed descriptive volume safeguard for Ours-Group is a ratio in [0.5, 2.0] for each of in-R device-minutes and window counts, computed from the five-seed mean within each eligible region/week/direction. This broad tolerance is a proposed judgment call. Publish B4 and other methods' volume errors too. Show shape results even if the safeguard fails.
3. Report evidence of better shape only if the pooled primary interval lies above zero, at least three of the four planned buildings have positive mean deltas, all four are represented and the volume and audit safeguards hold. If a valid full comparison has nonpositive pooled delta, report no observed average advantage. Otherwise report mixed or inconclusive evidence with reasons. Keep undefined comparisons distinct from negative ones.
4. Group evidence requires a positive paired group contrast together with interpretable recovered group volume and supported motif mass. Report OOV, marginal demand differences and detection sensitivity. Do not attribute a shape win solely to coordination if the two generators also change individual marginals. Report timing separately and allow it to fail even when shape improves. These secondary analyses are descriptive. Do not claim solver superiority, human realism or proven group labels.

## 8. M4 and M5 execution

| Stage | Region × evaluation week | Direction × seeds × methods | Expected method-week rows |
|---|---|---|---:|
| M2 | Fixtures and one masked source day at both densities | Standalone benchmark | Separate |
| M4 smoke | FENS × W4 at 25% | 2 × 1 × 6 | 12 |
| M4 development | FENS × W4 at full arm density | 2 × 5 × 6 | 60 |
| M5 locked | FENS, FASS, UM, CP × W5 and W6 at full arm density | 2 × 5 × 6 | 480 |

Rows are opportunities, including explicit failure or exclusion records. Additional metrics and slices go in separate long tables. A method-week includes seven local days. The fixed M5 matrix gives 16 region/week/direction folds, 80 seed pairs for each contrast and 480 method-weeks. No pooling the smoke and scientific stages. Never treat 480 correlated rows as 480 independent observations.

### 8.1 Run order, budget and resumption

1. Execute T-001 through T-004 first. Establish a tiny end-to-end fixture as soon as the first generator and binder are available. Work in the dependency order in [tasks.yaml](tasks.yaml). Create the tests named there with the modules. The commands below describe the CLI to implement. They are not installed by this document.
2. Before scoring even the smoke run, persist the dated pilot decision rule and verify source/evaluation isolation. Generate and seal the predictions for a stage, then score. The smoke run tests both swaps and the six paths. Do not reuse it for primary estimates. Use M4 only for debugging, performance measurement and finalizing eligibility-independent defaults. Record the revision of each attempted run and the reason for any protocol change.
3. Once M4 passes the engineering checks, freeze `configs/prereg-e1-v1.json` and a SHA-256 manifest covering scientific code, dependencies, configurations, rule, expected cell list, support and scene hashes, authorized inputs, exclusion policy, random streams and reference recipe. Separate mutable logs and results from lock inputs. Allow M5 only with a matching lock. No Git tag or network operation is needed. If scientific code changes after inspection, keep the original run, version the amendment and label affected comparisons exploratory.
4. Run a dry enumeration of M5. Build each full-density source bundle once per direction and region, and reuse its immutable components. Use stable task-specific random streams derived by SHA-256 of the configured seed, stage, fold and component. Include method only for method-specific randomness. Pair activity masks, timing control, scoring perturbations and bootstrap draws by design. Do not rely on Python hash randomization, global RNG order or worker scheduling.
5. Use the measured first full method-week to estimate wall time and disk before the batch. For example 480 × 120 seconds would take 16 serial hours. Replace this hypothetical rate with the measured pilot throughput. Begin with one detector/solver job at a time. Record peak RSS, scratch bytes and per-stage times. Avoid CPU oversubscription. Bound each daily solver attempt initially at 600 seconds. On timeout save incumbent status and run a validated deterministic fallback under the same policy for all applicable methods. Estimate remaining storage from actual outputs. Keep compact sufficient statistics, manifests and reproducible seeds. Do not silently purge failed cases or change density.
6. Key caches by schema, code hash, stage, training arm, R, density, sampling decision, source fingerprint and fit config. Key predictions additionally by evaluation week, simulation seed and method. Key scores by prediction digest, observed features and metric lock. Refuse mismatched caches. Write atomically and publish the completion marker last. A resume skips only verified completed cells. Simulate interruption, wrong digest and a missing paired parent. Do not let evaluation-dependent hashes alter fitting randomness.
7. Append every attempt to `experiments/e1/registry.jsonl` with run ID, task, purpose, stage, parent, fold, seed, revision and code digest, input/config/lock digests, environment, timings, memory, solver status, output digests, sanitized error and terminal status. Retain cancelled/failed attempts. Update `status.md` and the task board from verified results. Record reproducible blockers and continue independent tasks. Preserve a negative result. Never mark a complete scientific stage from a dry run.

### 8.2 Proposed CLI, run from the repository root

~~~powershell
python -B -m experiments.e1 check --stage fit
python -B -m unittest discover -s experiments/e1/tests
python -B -m experiments.e1 fit --region FENS --train-arm A --density 1
python -B -m experiments.e1 benchmark --suite binding
python -B -m experiments.e1 audit --suite leakage
python -B -m experiments.e1 prepare --stage m4
python -B -m experiments.e1 run --stage smoke --resume
python -B -m experiments.e1 run --stage m4 --resume
python -B -m experiments.e1 verify --stage m4
python -B -m experiments.e1 freeze --name prereg-e1-v1
python -B -m experiments.e1 run --stage m5 --lock prereg-e1-v1 --dry-run
python -B -m experiments.e1 run --stage m5 --lock prereg-e1-v1 --resume
python -B -m experiments.e1 verify --stage m5 --independent
python -B -m experiments.e1 report --stage m5
~~~

`prepare` stores the dated rule and a pilot manifest. `run` separates prediction and scoring inside the stage. `verify` checks the Cartesian product and valid null semantics, disjointness, inputs, support, paired control hashes, artifact digests and recomputation. Dry-run must have no scoring side effects. Existing regression commands available today follow.

~~~powershell
python -B -m unittest discover -s experiments/e2/tests
python -B -m unittest discover -s implementation/crowd-simulation-group-graph -p "test_*.py"
python -B -m unittest discover -s crowd_simulation/retarget/tests -p "test_pilot*.py"
~~~

## 9. Evidence to deliver

- `results/cells.csv` with every method-week, including a reason on every missing outcome. `results/metrics.csv` with each slice, numerator, denominator, value, unit, paired reference, ratio and undefined reason. `results/contrasts.csv` with pair counts, fold, building and pooled deltas, intervals, seed spread and leave-one-building-out estimates. Keep M4 and M5 stage labels unambiguous.
- `results/audit.json` with split and poisoning checks, no-mask equivalence, scene counts and proxies, population ledger, source and bound marginals, all four membership layers, infeasibility, sensor checks, support and OOV, coverage, resource summaries and independent score differences. Keep only safe aggregates under version control.
- `implementation-report.md` with the question, baseline fits, exact commands, hashes, deviations, decision rule, raw distances, real-week variation, volume and shape together, limitations and negative results. Include a paired per-building contrast figure and a real versus predicted occupancy plot if useful. `evidence-ledger.md` maps each conclusion to its exact cells and audit. `status.md` identifies the next executable step if interrupted. No preprint required.
- Mark implementation complete only when the required methods have run, every planned row is accounted for, valid scores reproduce, engineering defects are addressed and the report reflects limitations. When failures prevent a valid comparison report partial or blocked, identify precisely which contrast remains unresolved and preserve independent results. An unfavorable valid contrast is complete work.

## 10. Previous diagnostics for debugging only

The following checks were made on the original unmasked E2 snapshot. They are smoke references, never fitting constants, eligibility thresholds or E1 findings.

| Observation | Why it matters |
|---|---|
| Arm A, W1–3 had 50,487 active device-days, 23,697 group tracks, 26,110 participating device-days by tracked roster and 55,978 tracked role assignments. | A fresh individual for every role would require 110.9% of the population. The tracked average was 2.14 groups per participating device-day. |
| 20,757 eligible observed starts versus 29,453 supported prefix counts in the earlier diagnostic. | Summing prefix intensities risks a 41.9% excess. Keep distinct initiation and support counters. |
| 2,868 left-censored starts, 58 at midnight, 2,150 from 06:00 to 20:00. 674 tracks crossed midnight. | Censoring is not a midnight indicator. Carry reservations across dates. |
| Of 29,868 same-device adjacent track pairs, 27,928 were nonoverlapping but only 24,029 had ten minutes of slack. | Use role-specific intervals and location-dependent feasibility. |
| 1,237 tracked memberships across 1,048 tracks had no segment meeting the presence threshold. | Report tracked, represented, bound and detector-recovered memberships separately. |
| Unmasked arm A W1–3 at full density had 167 supported structural windows by key, 143 multi-segment. At 25% after re-extraction with seeds 17, 43, 73 the ranges were 53–56 and 34–37. | Reduced density changes support and crowd evidence. These are counts of distinct keys. |
| Full arm B W4 had 1,452 tracks touching FENS. At 25%, the same three seeds gave 462–521 after re-detection. | Filtering old rosters is insufficient. These figures use the earlier E2 rolling history. A different declared scoring context may change labels. |

Start with the barrier fixtures and source contract. The first demonstration should show a one-bin hidden visit breaking the correct histories while leaving the ordinary unmasked pipeline unchanged.
