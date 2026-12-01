# A behavioral simulation engine from Wi-Fi routines and group evidence

**22 October 2026 — Research proposal and implementation method**

**Decision: GO for a pilot that generates observable campus schedules and group patterns.** Confidence is moderate: the input representation and proposed comparisons are feasible, but the generator has not been implemented or evaluated. Identifying real professors or students from unlabeled devices is a separate, unvalidated task. Collision avoidance, locomotion, and rendering remain in the user's movement engine.

The proposed engine learns **where agents tend to go, when they go, how long they remain, and when their plans become coordinated**. It produces structured action requests such as “go to zone B, remain there for a sampled duration, join this shared event, then continue alone.” Your current graph supplies group evidence; the underlying device histories supply individual routines. Optional role information conditions the schedules when its provenance is known.

The recommended first model is a **time-conditioned semi-Markov schedule generator with a shared-event scheduler**. In plain language: learn the next destination and the likelihood of leaving as a function of time already spent there; coordinate selected agents through shared stays or trips. Start with statistical estimates, then compare an encoder-based model and a bounded LLM planner against that baseline.

The accompanying [literature review](../../wifi-role-conditioned-simulation-literature.md) examines eleven papers, including exact results and limitations. Ten had full methods/results available; one direct campus precedent was accessible only as an abstract. This proposal describes new work, not completed simulation results.

## 1 What this would let you do

There are three useful operating modes, each with a different claim:

| Mode | Inputs to the engine | Output and legitimate interpretation |
| --- | --- | --- |
| Observed replay | A selected historical day and its observations | Replay known associations and group changes; mark gaps and any interpolated movement |
| Synthetic day | A fitted model, target population, calendar, and random seed | New agent schedules with measurable similarity to the observed population |
| Scenario simulation | Synthetic day plus explicit changes such as a room closure or class time | Conditional outcomes under the supplied behavioral assumptions; not automatically a causal forecast |

The useful result is a population with coherent individual days. A group is an association among persistent agents, not a new population that appears whenever another snapshot is encountered.

**Illustrative enriched scenario, not an extracted device history:**

| Time | Synthetic agent A | Synthetic agent B | Shared structure |
| --- | --- | --- | --- |
| 08:45 | Arrives at an entrance zone | Already in a library zone | Separate activities |
| 09:00–10:00 | Participates in a scheduled class | Participates in the same class | A common appointment aligns destination and time |
| After 10:00 | Travels toward a common area | Travels with A | A shared-trip event coordinates departure and destination |
| On arrival | Remains with B for a sampled stay | Remains with A | A shared stay begins after actual arrival |
| Later | Continues to another zone | Remains in the common area | Membership changes without destroying either agent |

Calling this a class requires a supplied classroom mapping and timetable. Without them, the corresponding output is “shared stay at zone X, activity unknown.” Student or instructor personas in this example would be scenario assignments, not conclusions about observed devices.

## 2 What the existing project contributes

**[Input]** The established implementation supplies five-minute filtered AP histories, two alternative group detectors, half-hour group snapshots, and continuation/membership-change/merging/dispersing links. Standing, walking, and unclassified are operational Wi-Fi proxies. The [existing methodology comparison](../../../implementation/crowd-simulation-group-graph/METHODOLOGY_COMPARISON_AND_ROADMAP.md) defines that structure and records the completed dataset results.

Use the full saved histories, including devices that never enter a detected group. The current HTML embeds histories for grouped devices and is an inspection tool; it is not the full population input for this engine. Do not sum all group snapshots to obtain a crowd size.

Keep movement and recurrence as separate experimental variants. Combining them requires an explicit reconciliation experiment; they are not independent populations. Preserve the current graph and attach its IDs as evidence references in new simulation artifacts. Generated observations can later be passed through the same detector and exported in the same group-snapshot format.

| Information | Available or assumed status | Consequence |
| --- | --- | --- |
| AP association, known/unknown bins, device IDs | Existing evidence | Supports categorical destination/stay proxies |
| Group roster and behavior evidence | Existing, detector-dependent | Supports candidate coordination templates |
| Exact room and travel route | Not established by the graph | Needs an AP-to-zone map and movement-engine adapter |
| Student/professor identity | Not established | Needs independent labels or explicit scenario assignment |
| Purpose such as teaching, studying, eating | Not established by standing/walking | Optional semantic enrichment with separate evidence |
| Distinct people and total campus headcount | Not established by distinct devices | Use device-proxy agents, verified ownership, or an externally specified synthetic population |
| Campus entry/exit during silence | Not established | Model observation loss separately from physical absence |

An AP-to-zone map is a separate lookup, and the movement engine has its own spatial map. Existing temporal group edges retain their current meaning; they never become walking routes.

## 3 What the research changes in the design

The literature supports the overall direction while narrowing what can be claimed:

| Finding | Design implication |
| --- | --- |
| Campus Wi-Fi has already been used to generate activity plans | Build on an established task; do not claim the whole idea is new. [R1](https://ink.library.smu.edu.sg/cis_research/607/) |
| Arrival/destination/duration simulation has a direct campus precedent | Start with an interpretable event model. [R2](https://journals.sagepub.com/doi/10.1177/23998083251343715) |
| Role categories can originate in authentication records | Audit role provenance before training a role predictor. [R3](https://nczakaria.github.io/paper/TSAS21_covid.pdf) |
| Attendance can coexist with absent Wi-Fi records | Treat connectivity loss as a measurement issue. [R4](https://link.springer.com/article/10.1140/epjds/s13688-023-00398-2) |
| Duration-aware statistical models and neural schedule models exist | Compare both with conditional schedule resampling. [R5](https://arxiv.org/html/2509.18414v1), [R6](https://arxiv.org/html/2501.10221v2) |
| Attribute-conditioned Transformers are established | Role conditioning is a testable input choice, not itself a novelty claim. [R7](https://arxiv.org/html/2405.17468v3) |
| Categorical diffusion and history-grounded LLMs have different input requirements | Add them only with comparable information and explicit transfer limits. [R8](https://arxiv.org/html/2607.08357v1), [R9](https://proceedings.neurips.cc/paper_files/paper/2024/file/e142fd2b70f10db2543c64bca1417de8-Paper-Conference.pdf) |
| Next-location prediction and encounter generation are distinct tasks | Evaluate full schedules and joint behavior, not only next-step accuracy. [R10](https://aclanthology.org/2025.naacl-long.61.pdf), [R11](https://arxiv.org/html/2610.17672v1) |

**[Proposal]** The smallest useful research question is whether a group-aware generator fitted to uncertain AP observations reproduces future collective patterns better than independent routines, while retaining individual schedule fidelity. A second question is whether independently validated roles add useful information beyond neutral behavior profiles. A limited literature search does not establish novelty for this combination.

## 4 Proposed architecture

```mermaid
flowchart TD
    H[Saved device histories] --> E[Observed episodes and uncertainty]
    G[Existing group snapshots] --> J[Shared event templates]
    E --> P[Routine profiles]
    L[Optional verified roles and place context] --> P
    E --> M[Duration and destination model]
    P --> M
    J --> S[Joint schedule generator]
    M --> S
    C[Calendar and scenario constraints] --> S
    S --> V[Schedule validation]
    V --> A[Behavior action interface]
    A --> X[User movement engine]
    X --> F[Actual arrival and failure feedback]
    F --> S
```

This is a processing diagram, not a replacement data graph. The modules below can be implemented independently and tested before integration.

### 4.1 Build observed episodes with explicit uncertainty

For device `d` and five-minute bin `t`, retain `ap_id`, the known/unknown mask, and references to source observations. If a verified map exists, add a zone ID and the mapping version. Otherwise the AP itself remains a categorical observation state.

Construct maximal uninterrupted runs of compatible known observations. Store arrival/departure brackets, known coverage, boundary flags, and the observation resolution. Keep the source sequence as well as the compressed events.

Apply these rules:

1. A missing interval ends reliable continuous evidence. Reappearing at the same AP does not prove the device stayed there throughout.
2. A run already in progress at the start of a day/week has an unknown initial age. Do not treat its visible duration as its full stay.
3. A run ending at a gap or data boundary is censored. Do not count that endpoint as a known physical departure.
4. A gap between different APs does not establish a direct trip or its duration; intermediate stops may be unseen.
5. Network handoffs are observations. Consolidate APs into one physical zone only through a supported mapping, with sensitivity checks for the cleaning rules.
6. A half-hour group label does not establish continuous membership at every five-minute bin. Retain its coarse window and inspect actual all-member support within it.

The minimum model estimates **observed AP/zone stays and transitions**. Physical occupancy and activity interpretation require additional measurement evidence. Treating every observation interval as physical ground truth would make the generator precise about the wrong target.

### 4.2 Learn routine profiles before semantic roles

For each device, use training history to summarize time-of-week presence, arrival regularity, dominant-location share, destination diversity, observed stay distributions, return patterns, group participation, and observation coverage. Include coverage explicitly so weakly observed devices are not automatically classified as irregular visitors.

Fit a small number of stable behavior clusters, selecting complexity on validation data. Name them descriptively: “regular daytime anchor,” “repeated multi-zone schedule,” “evening presence,” or “sparse observations.” A device can have several routine components. These are useful simulation profiles even when occupation is unknown.

Do not rename a cluster “professor” because its members have one dominant AP. Students, researchers, administrators, and unattended devices can have similar visible patterns.

### 4.3 Handle roles in three distinct ways

| Role source | Method | Permitted claim |
| --- | --- | --- |
| Independently verified category | Use a time-valid category associated with a verified owner | Role-conditioned behavior for that category |
| Prediction from a labeled sample | Train a classifier, calibrate and evaluate on separate people/times | Probabilistic role hypotheses with measured error and abstention |
| Synthetic persona assignment | Sample supplied population proportions or user-defined scenario roles | Behavior of assumed students/professors in the scenario |

**The third option already enables role-based simulation.** It does not require declaring that real device D belongs to a professor. For example, an assumed student persona can receive a supplied class schedule and a sampled routine compatible with that schedule. Whether this reproduces real students must be tested separately.

For predictive role analysis, start with a coarse, independently labeled distinction if that is all the records support. A staff/faculty category does not establish professor status. Fine labels require corresponding ground truth. Student and teaching roles can overlap, particularly for teaching assistants; model affiliation and current activity separately.

**Concrete classifier experiment:** compare a majority prior, multinomial logistic regression, and a small boosted-tree model on the routine features. Use person-disjoint training/validation/test labels and a later-period stability test. Include difficult alternatives such as postgraduate researchers, teaching assistants, administrative staff, and irregular students. Verified roles are targets, not features at prediction time.

Choose an abstention threshold from validation precision/coverage tradeoffs, then freeze it. Report macro-F1, per-role precision/recall, confusion matrices, Brier score, and the fraction left unresolved. Without independent labels, do not manufacture calibrated role probabilities; retain neutral profiles and explicit scenario assumptions.

In generation, sample a role/profile once per agent or scenario draw and retain it consistently. Do not independently resample an occupation at every destination. If several role hypotheses are plausible, propagate them across multiple scenario runs and report how much the results change.

### 4.4 Separate activity purpose from motion and place

Use three channels:

- **Place:** AP or supported zone.
- **Behavior:** stationary, transitioning, coordinated travel, or unresolved, with source/proxy status.
- **Activity:** an optional purpose such as class participation or office work.

Location function can restrict candidate activities, but a classroom visit alone does not distinguish attending from teaching. Verified timetables, participation records, room functions, or a small diary study can supply activity evidence. Without them, the activity channel stays unknown while the place/duration model remains usable.

An optional activity model can predict `p(activity | zone, time, role, history)` using independently labeled examples. Training it from self-generated stories and evaluating against those same stories would test internal consistency rather than reality.

## 5 The first schedule generator

### 5.1 State and conditioning variables

Let `Z` be the current categorical destination, `D` its elapsed stay in five-minute units, and `c` the available context: time of day, weekday, training-derived routine profile, optional role, and supplied calendar information.

The initial implementation learns:

- An initial destination distribution for a declared observation/scenario window.
- A **leaving probability** `h_Z(D | c)` for each elapsed-duration/context combination.
- A **next-destination distribution** `π(Z_next | Z, c, recent history)` conditional on leaving.
- An optional activity distribution when labels support it.

The model can distinguish “just arrived” from “has been here for a long time.” This directly answers the user's question of what an agent does next and when.

For a completed stay of `k` bins:

\[
S_Z(k\mid c)=\prod_{j=1}^{k}[1-h_Z(j\mid c)],\qquad
f_Z(k\mid c)=S_Z(k-1\mid c)h_Z(k\mid c).
\]

The context may change with clock time inside this product. A simple first implementation pools sparse estimates toward broader time/day/profile categories. Do not allocate a separate unconstrained parameter set for every device, AP, weekday, minute, and role.

For an initial discrete estimator, let `E_x` count supported exits and `R_x` count observable at-risk bins in context cell `x`. Use `h_hat(x) = (E_x + κ h_parent(x)) / (R_x + κ)`. Estimate destination probabilities similarly from supported transition counts with a broader destination distribution as the prior; exclude the current state from this leaving-conditioned router. Select context granularity and pooling strengths on validation data. These count formulas apply to known risk/exit bins; interval uncertainty and unknown initial age require the likelihood treatment below rather than fabricated counts.

### 5.2 Fit censored observations correctly

For a completed observable stay with a supported next destination, use `f_Z(k | c) × π(Z_next | ...)`. For a right-censored stay observed through bin `k`, use `S_Z(k | c)`. For a departure bracket `(L,U]`, use the sum of the relevant duration probabilities inside that bracket; include a next-destination factor only when the observation supports a direct transition.

If the arrival time is uncertain, integrate its possible age or exclude that spell from the initial completed-duration fit. Report how much evidence is excluded. Long gaps require a missing-data model; they cannot be converted into completed stays or direct transitions merely to enlarge the training set.

These likelihoods rely on a declared censoring model. Connectivity loss may depend on activity or device behavior, so noninformative censoring is an assumption to test. The initial claim remains about observed schedules; a stronger physical-stay model needs independent calibration of the measurement process.

### 5.3 Generate a day

Supply the simulated active period and population from an explicit scenario or independently calibrated arrival model. First and last network observations can describe observed availability, but do not automatically define campus entry and exit.

For each agent, sample an initial state, then repeatedly decide whether to remain or leave. On leaving, sample a destination compatible with the available context and reservations. Bound the schedule by its declared horizon. Arrival times, transition gaps, and stays are distinct fields; do not absorb unknown travel time into a measured dwell duration.

For a physical run, the user's engine supplies feasible destination zones and estimated travel times. For an AP-only prototype, emit abstract destination transitions with travel time unresolved or scenario-supplied. A proposed transition must not silently become a zero-time physical teleport.

The generator produces complete **synthetic** schedules under declared assumptions. Historical reconstruction can legitimately remain partial. Those modes must not share an accuracy claim.

## 6 Add group behavior through shared events

Independent schedules can reproduce popular places while rarely placing the right agents there together. The group module coordinates selected plans explicitly. Its inputs are training-period group evidence and supporting histories, not held-out group snapshots.

### 6.1 Build three types of templates

| Template | Evidence to retain | Generated behavior |
| --- | --- | --- |
| Shared stay | Roster, supported common AP/zone, time window, observed overlap, uncertainty | Reserve a common destination and overlapping participation |
| Shared transition | Accepted coordinated-handoff evidence and compatible destination observations | Coordinate a departure window and destination sequence |
| Membership change | Predecessor/successor rosters, added/removed members, supporting observations | Change participation while preserving each agent's individual continuation |

Group IDs are within-week tracks, not permanent social identities. If recurring cohorts are needed, estimate them from training roster overlap with an explicitly evaluated matching rule. Never infer persistent identity simply because two track IDs look similar.

For a walking snapshot lacking a supported destination sequence, retain an unresolved travel event or sample a destination from the model and mark it generated. Do not turn every walking label into a stationary meeting. Likewise, missing snapshots alone do not establish dispersal.

### 6.2 Schedule compatible events

Start with a transparent sampler of observed template patterns, including uncertainty about duration. Estimate time-of-week frequencies, roster sizes, repetition, and participation from the training period. Because membership changes may be sparse, use pooled estimates and report uncertainty before considering a high-capacity event model.

For a continuing population, sample known training-supported cohorts. For entirely synthetic agents, assign cohort membership using sampled profile/size patterns; evaluate identity-free group statistics rather than pretending that synthetic IDs match real people.

Each shared event has:

`event_id, kind, participants, destination(s), start_window, duration_policy, membership_changes, flexibility, evidence_status`.

Reserve fixed externally supplied appointments first, then sample flexible group events. Reject or revise an event when a participant already has an incompatible reservation. Fill remaining intervals with the individual model. In the initial prototype, allow one active group per agent at a time, matching the current graph's partition semantics.

A shared stay starts only when its participation condition is met at the destination. Set a finite lateness/timeout policy. An agent who misses it can continue independently. On leaving a group, the same agent samples or resumes its next destination.

### 6.3 Constraint checking and repair

Always check valid IDs, increasing times, positive stays, one incompatible activity at a time, consistent memberships, and the day boundary. When supplied, also check travel feasibility, opening times, timetable commitments, and capacity. Missing capacity or routing data means those checks are unavailable, not passed.

Apply the same checks to every model and baseline. Record rejection rate, changed fields, dropped events, and the distributional change caused by repair. Bound retries; return an explicit unresolved-plan result if no feasible candidate exists. Never conceal a failed schedule by deleting its agent from the evaluation.

```text
fit only on training observations and training-derived group evidence
for each synthetic day:
    create persistent agents and fixed profile/role assignments
    reserve supplied hard appointments
    propose shared-stay and shared-transition events
    accept or revise participant reservations under known constraints
    sample individual destinations and durations between reservations
    validate schedules and record every repair or failure
    emit action intents to the movement engine
    on actual arrival, delay, or failure: update only the affected future plan
```

## 7 Interface to your simulation engine

The behavioral engine owns choices and timing. Your movement engine owns pathfinding, collision avoidance, speed realization, and coordinates. The interface can remain small:

| Direction | Message | Meaning |
| --- | --- | --- |
| Behavior → movement | `MOVE_TO(agent, zone, arrival_window, group_event)` | Attempt a destination; coordinate with an event if present |
| Movement → behavior | `ARRIVED(agent, zone, actual_time)` | Begin the relevant stay or appointment logic |
| Behavior → movement | `STAY(agent, zone, end_policy)` | Remain until a duration expires or a fixed appointment ends |
| Behavior → movement | `JOIN_EVENT` / `LEAVE_EVENT` | Update coordination state without spawning/removing the individual |
| Movement → behavior | `UNREACHABLE`, `DELAYED`, `CAPACITY_BLOCKED` | Replan, postpone, or abandon the affected future activity |
| Behavior → movement | `END_SCENARIO_PARTICIPATION` | Explicit scenario termination, distinct from a Wi-Fi observation gap |

A flexible stay's clock starts at actual arrival. A fixed class may retain its scheduled end despite late arrival. Define these policies separately; otherwise congestion can make the behavioral model execute impossible or silently shifted plans.

**Illustrative action record, with invented synthetic IDs and assumed semantics:**

```json
{
  "agent_id": "synthetic_001",
  "identity_basis": "synthetic_persona",
  "profile_id": "routine_03",
  "role": {
    "value": "student",
    "source": "scenario_assumption",
    "calibrated_probability": null
  },
  "intent": "MOVE_TO",
  "destination_zone": "zone_classroom_B",
  "activity": "class_participation",
  "activity_source": "supplied_scenario_timetable",
  "arrival_window": ["09:00", "09:05"],
  "stay_policy": {"type": "fixed_end", "end": "10:00"},
  "group_event_id": "event_017",
  "if_late": "join_if_event_active",
  "if_unreachable": "request_replan",
  "source_snapshot_ids": [],
  "generation_mode": "synthetic_scenario"
}
```

The adapter must map `zone_classroom_B` to your actual spatial target. Retain both planned and realized event logs so behavioral errors and execution delays can be analyzed separately.

## 8 Where encoders and LLMs fit

| Candidate | Proposed job | Evaluation requirement |
| --- | --- | --- |
| Statistical semi-Markov model | First duration/destination generator | Beat or complement conditional day resampling |
| GRU or small Transformer encoder | Represent recent AP/time/missingness history; predict next destination and duration hazard | Improve held-out joint schedules under identical inputs |
| Duration-aware VAE | Generate diverse event sequences | Match destination/time/duration fidelity and avoid excessive training-day replay |
| Discrete diffusion | Complete a partially specified daily event sequence | Match conditioning, length priors, and repair rules across competitors |
| LLM with retrieved evidence | Propose structured schedules or convert supplied scenario changes to constraints | Add measurable benefit over the same scheduler without the LLM |

The encoder input should include categorical AP/zone embeddings, elapsed-time features, an observation mask, and time since the previous known observation. The output can have separate destination and duration heads. Optional semantic activity and role heads need appropriate labels. Keep the group scheduler outside the first encoder experiment so the effects remain identifiable.

An LLM should see only the relevant structured history, allowed destinations, calendar, and explicitly sourced role information. Require schema-valid output and evidence references for explanations. Narratives such as “went there to teach” are not training targets unless independently supported. Cache routine summaries, limit retries and tokens, and measure cost per generated agent-day before scaling.

The initial statistical model and shared-event module can run without an LLM. LLM and encoder comparisons become meaningful after the same data contract, constraints, and evaluation are in place.

## 9 Research questions and decisive experiments

All hypotheses below are proposed, not observed results.

| Question and hypothesis | Controlled comparison | Primary endpoint | Unit and falsifying outcome |
| --- | --- | --- | --- |
| RQ1/H1: explicit duration conditioning improves event modeling | Time-conditioned Markov versus semi-Markov; same state/context vocabulary | Mean held-out event NLL, using applicable censoring likelihood | Device-day, clustered by device/week; no reliable reduction falsifies H1 |
| RQ2/H2: shared events improve collective fidelity | Same semi-Markov generator with versus without coordination | Week-level JSD of fixed bins of group size × observed shared duration × start-time band × AP/zone | Paired weeks and simulation seeds; no improvement, or improvement with material individual-fidelity loss, fails H2 |
| RQ3/H3: roles add information beyond routines | Routine profile only versus profile plus verified/predicted role; shuffled roles as a negative control | Held-out event NLL on independently labeled people | Person-disjoint labels and future periods; no gain over profile-only/shuffled roles fails H3 |

H2's joint bins, overflow categories, and handling of zero observations must be fixed from training/validation before testing. A role classifier's macro-F1 is a separate endpoint from the usefulness of role conditioning. If labels are unavailable, H3 is deferred; assumed personas can still be studied as scenario sensitivity, without role-accuracy claims.

### 9.1 Data and splits

Use the retained full local dataset for a campus pilot. Do not assume the data used by a published paper are downloadable: some are restricted and others lack verified release information. Public time-use/travel surveys may support auxiliary model comparisons, but cannot validate campus roles or AP semantics.

Split time **before** estimating routine profiles, recurring cohorts, observation models, vocabularies, duration distributions, or event templates. A candidate allocation is the first 14 calendar weeks for training, four for validation, and four for testing. Audit empty/partial weeks and calendar regimes before fixing that split; supplement it with rolling origins to reveal dependence on late-semester conditions. Do not silently move difficult weeks into training.

For future-week simulation, training-known people and cohorts may recur. That is the initial target. New-person and new-group claims need additional person/group-disjoint tests. When no verified owner mapping exists, a device-disjoint split cannot be called person-disjoint. Exclude mixed-fold groups from a strict unseen-group test rather than leaking companion information.

The existing detectors use retrospective daily/weekly screening. Full-period graph outputs cannot be supplied as forecasting features. Recompute conditioning evidence inside the permitted history cutoff. Held-out graph results can be retrospective evaluation targets, clearly named as such. A completion experiment that receives future appointments is a separate task from unconstrained future generation.

### 9.2 Baselines and information parity

1. Conditional whole-day bootstrap from training days, preserving each sampled day's order and durations.
2. Time-conditioned first-order destination Markov model.
3. Independent semi-Markov model with neutral routine profiles.
4. The same model with shared events, the primary treatment.
5. Group-day/template bootstrap, testing whether learning adds more than reusing observed coordination.
6. Later: an event encoder/VAE and a constrained LLM or EncounterMob-style comparator.

Use the same population size, calendar inputs, destination availability, role information, observation process, and feasibility validator. Any sequence-length prior supplied to one generator must also be available to competitors. Separate identity-conditioned generation from new-population generation; only the former can be scored against exact real participant IDs.

### 9.3 Measure both individual and collective behavior

Besides the primary endpoints, report:

- AP/zone occupancy error by time, with absolute errors and a fixed normalization so low-count zones do not dominate.
- Destination-transition distributions, destination-by-time distributions, and observed stay Wasserstein distance in minutes.
- Event counts, return patterns, schedule diversity, and nearest-training-day similarity.
- Co-presence time, group size/lifetime, recurring partner persistence, and join/leave frequencies under each detector separately.
- Invalid, rejected, repaired, and unfinished plans; appointment misses; runtime and memory per agent-day.
- With independent labels: role confusion/calibration and activity/visit correctness.

Do not make a synthetic day compete against one uniquely “correct” future day. Distributional generation has multiple valid outcomes. Proper predictive scores apply to a separately defined conditional prediction task. Also report metrics at actual state changes, since mostly-stationary sequences can produce high next-bin accuracy through persistence alone.

### 9.4 Match the measurement process

For comparisons against Wi-Fi, convert generated schedules into five-minute observations, then apply the same filtering and half-hour group extraction as the reference. Run this per detector. Compare latent intended schedules separately when independent physical evidence exists.

A random missing-bin mask captures only part of the observation process. Fit training-only connectivity patterns and, where supported, AP/zone emissions that represent coverage overlap, sticky association, and roaming. Test alternative plausible missingness mechanisms. Copying held-out device masks can leak future attendance patterns and is excluded from the primary generation evaluation.

Running the same detector on real and synthetic observations measures **detector-visible group fidelity**. It cannot establish true friendship, purposeful meetings, or actual attendance. Include a small independent diary/visit/attendance sample before making those claims.

### 9.5 Statistics and acceptance criteria

Use paired random seeds and identical scenario inputs. Start with ten generation seeds as a pilot design choice, then determine additional runs from measured Monte Carlo variability. Seeds are not independent human samples. Estimate uncertainty over held-out weeks for population/group metrics and over devices or verified people with repeated days for individual metrics; report the limited precision if only a few independent weeks are available.

Use paired hierarchical/block bootstrap intervals where sample size supports them, and show week-by-week results. Predeclare H2 as the main simulation claim; adjust secondary hypothesis tests if used for confirmatory conclusions. Count failed runs rather than silently discarding them. Do not claim power from millions of dependent five-minute records.

Before opening the test set, choose practical degradation tolerances for occupancy and stay fidelity using validation variability and the intended simulator use. H2 succeeds only if group fidelity improves beyond uncertainty while those tolerances hold. If bootstrap matches the complex model, retain bootstrap or narrow the contribution. No numerical improvement threshold has yet been established by this project.

## 10 Ablations and failure checks

| Test | What it detects |
| --- | --- |
| Disable group scheduling, keep everything else | Whether coordination itself contributes |
| Shuffle partners while preserving venue/time and size | Whether joint identities matter beyond occupancy |
| Remove role, shuffle role, use oracle verified role | Whether roles add signal and how prediction error affects it |
| Replace roles with neutral routine profiles | Whether semantic naming adds anything beyond observed routines |
| Remove elapsed duration conditioning | Whether stay-length structure drives improvement |
| Vary gap treatment and AP-to-zone mapping | Sensitivity to observation and spatial assumptions |
| Evaluate pre-repair and post-repair plans | Whether the validator creates apparent model gains |
| Exclude ambiguous device pairs and vary device/person scaling | Sensitivity to multiple devices per owner |
| Hold out calendar regimes, zones, people, and cohorts separately | Which generalization claims actually hold |
| Remove LLM or replace it with retrieved templates | Whether language modeling adds measurable value |

Increased population, new timetables, and closures are scenario tests. Plausible outputs do not identify causal behavioral responses to changes absent from the training evidence. Log the imposed response rules and vary them.

## 11 Reviewer objections and revisions

| Objection | Method revision | Decisive check |
| --- | --- | --- |
| AP observations do not identify physical activities or occupations | Base pilot predicts observable events; add independently labeled semantic channels later | Labeled visit/role holdout and observation-model sensitivity |
| Evaluating with the same detector is circular | Name the endpoint detector-visible fidelity and add independent validation for stronger claims | Compare against attendance/diaries; report both levels |
| Realistic occupancy can hide wrong group structure | Add a shared-event treatment and joint group endpoint | Matched independent baseline and shuffled partners |
| Better results may come from repair or extra context | Give every method identical constraints and inputs | Pre/post-repair metrics and context ablations |
| The proposed model is already known | Treat model families as baselines; test the sparse-observation/group adaptation | Beat day/group bootstrap and the closest feasible generator |

**Most serious weakness: semantic non-identifiability.** The same visible AP history can arise from several activities and roles. The initial concept of labeling every device with an occupation was therefore revised into three explicit role sources, an unknown activity channel, and a pilot whose success does not depend on recovering occupations.

The research also changed two implementation choices: duration boundaries must be censoring-aware, and group events must be coordinated at schedule level rather than inferred from coincidental independent plans. Execution feedback was added so delays cannot silently invalidate appointments.

Research was completed with three focused specialists and one adversarial follow-up. The existing session remained the lead; no Astra lead-model switch was performed. Specialist findings informed this proposal but did not constitute experimental validation. Recent preprints and the abstract-only campus paper retain their stated evidence limits.

## 12 Implementation roadmap and gates

### Phase A — Establish the event contract

Read saved states and group evidence into new derived files; leave the graph unchanged. Produce observed episodes, uncertainty flags, coverage summaries, and neutral routine profiles. Audit a stratified set of stays, transitions, gaps, and group changes. Add optional AP/zone and role tables only with explicit provenance.

**Gate:** every derived event is traceable to observations; no silent gap-to-departure conversion; one persistent identity per proxy agent. If the spatial map is absent, continue in categorical AP space and defer physical destination claims.

### Phase B — Run the cheap falsification pilot

Fit conditional day-bootstrap and independent semi-Markov generators. Add shared events to the same semi-Markov model. Use all eligible individuals within a coverage-audited pilot slice, including ungrouped ones; report slice exclusions. Hold out complete future periods and compare occupancy, durations, and group structure jointly.

**Gate:** reject the extra group mechanism if it has no reliable collective benefit, produces gains only through distorted occupancy, or loses its advantage after matching observation loss. This is the decisive experiment before a larger model.

### Phase C — Connect to the movement engine

Implement the action/feedback interface, shared-event lifecycle, and explicit late/unreachable policies. Measure planned versus realized schedules and the cost of recourse. Replay a few traceable cases before scaling to a synthetic day.

**Gate:** no duplicate agents or conflicting reservations; every failure and repair is recorded. The movement engine can reject a destination without corrupting other agents' identities or histories.

### Phase D — Evaluate roles and richer models

If verified labels exist, train and calibrate role predictors and test whether conditioning improves schedules beyond routine profiles. Otherwise expose role proportions as scenario assumptions. Compare an event encoder or VAE; introduce an LLM only for a specific unmet need such as constrained scenario editing.

**Gate:** role claims require independent accuracy/calibration evidence; the role-conditioned generator must improve on profile-only controls. Keep the simpler model when extra complexity adds no meaningful benefit.

### Phase E — Broaden validation

Test calendar shifts, alternate observation models, unknown zones, new people/cohorts, and population-scale changes. Add independent visit/activity evidence, document reproducible settings, and report negative findings.

**Gate:** broaden claims only to the populations, observation processes, and scenarios actually evaluated. A successful proxy-schedule pilot does not certify role recovery or behavioral response to arbitrary interventions.

## 13 Deliverables, resources, and remaining inputs

Proposed implementation artifacts are `observed_episodes`, `routine_profiles`, `role_evidence`, `shared_event_templates`, `model_parameters`, `agent_plans`, `execution_events`, and `evaluation_results`. Each needs a schema version, source fingerprint, training cutoff, configuration, random seed, and provenance fields. Reuse the existing graph IDs for references rather than introducing a new meaning for nodes or edges.

The first statistical pilot needs no large language model or GPU. Measure event-extraction throughput, peak memory, generation time per thousand agent-days, and scheduler rejection rates on a small slice before estimating total resources. Neural and LLM costs remain unmeasured; report them from the pilot rather than quoting unsupported hardware or timeline estimates.

Keep raw device histories and owner/role mappings local and access-limited. Use synthetic IDs in simulator exports. Authorized, independently labeled samples can support role/activity validation; an LLM-generated label cannot replace them. Avoid using individual role hypotheses for grading, employment, or access decisions. Similarity checks help detect replay but are not a guarantee of privacy.

Three inputs would most improve the method:

1. **An AP-to-building/zone mapping**, with optional room function and confidence.
2. **Time-valid role evidence or a small independently labeled sample**, if real student/professor inference is desired.
3. **The movement engine's destination and feedback contract**, including travel-time estimates and arrival/failure events.

None is needed to begin the categorical routine-generation pilot. The first two determine how far its outputs can be interpreted as physical activities and real institutional roles. Until then, the engine can produce traceable AP-level schedules and explicitly assumed role-based scenarios.

## 14 Inspected sources and reading order

For detailed methods, actual numerical results, publication status, access limits, and the five omitted candidates, see the [eleven-paper literature review](../../wifi-role-conditioned-simulation-literature.md). All R1–R11 citations above refer to sources retrieved in this research; R1 remains abstract-only.

For this project, read R2 for a direct campus schedule architecture, R5 for duration modeling, R11 for joint encounters, and R3–R4 for role provenance and observation limitations. Read R6–R10 when choosing learned-model comparisons. The existing [graph roadmap](../../../implementation/crowd-simulation-group-graph/METHODOLOGY_COMPARISON_AND_ROADMAP.md) remains the reference for current detector behavior, rather than a claim that this proposed engine already exists.
