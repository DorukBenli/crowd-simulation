# Improvement plan: Wi-Fi episodes, routines, and campus-role hypotheses

Prepared **18 October 2026**. The user confirmed **Wi-Fi logs only for now**. This is a research and implementation plan; the proposed models have not been trained or evaluated. See the [nine-paper literature review](../wifi-campus-role-intent-inference.md) for sources, results, and access limitations.

## 1. The proposed improvement

Extend the existing group detector with a **routine inference layer**. Start with interpretable duration/recurrence rules and mixed routine profiles, then compare a hidden semi-Markov model (HSMM). Store observations and their inferred relationships in a small temporal knowledge graph. Use the results for next-AP/event prediction and plausible campus activity schedules.

The first release should answer questions such as:

- Which devices repeatedly participate in scheduled-looking gatherings?
- Which gatherings have similar participants across weeks, even without synchronized movement?
- Which histories have a stable daytime anchor, an overnight anchor, or a repeated multi-AP circuit?
- Which devices regularly appear across otherwise different event cohorts?
- Does this structure improve prediction of subsequent observed AP associations?
- Which role interpretations are compatible with the evidence, and what remains unresolved?

**Do not make named occupation classification the only success criterion.** With the current data, useful routines can be learned and tested even when student, lecturer, and staff interpretations cannot be distinguished. Named roles can appear as explicitly unvalidated hypotheses, with alternatives and no invented probability of correctness.

```mermaid
flowchart LR
    A[Wi-Fi sessions] --> B[Intervals and observation quality]
    B --> C[Device episodes]
    B --> D[AP gathering episodes]
    C --> E[Recurring routines]
    D --> E
    E --> F[Temporal evidence graph]
    F --> G[Role hypotheses and alternatives]
    E --> H[Next AP and event forecasts]
    E --> I[Empirical schedules for simulation]
    J[Future map, timetable, verified labels] -.-> F
    J -.-> G
```

## 2. What to retain and what to change

The [current implementation](../../implementation/crowd-simulation-group-graph/README.md) provides useful preprocessing, five-minute states, synchronized-transition evidence, group snapshots, and explanations of uncertain windows. Its first-week results are descriptive, not accuracy measurements.

| Current behavior | Consequence for this task | Proposed extension |
| --- | --- | --- |
| Candidate pairs require matched handoffs | Stationary-only lecture cohorts are absent | Detect AP event episodes independently of pair movement |
| Classification uses nonoverlapping 30-minute windows | Short breaks and mixed phases are obscured | Infer event boundaries at minute/five-minute resolution; aggregate afterward |
| Groups use conservative complete-link partitioning | Useful small companion candidates, but unsuitable for a whole lecture cohort | Add device–event membership with overlapping cohorts |
| Tracks restart each week | A long-term routine is not represented | Retain a separate cross-week routine/event-family layer |
| Selected cases are exported for review | `analysis.json` is not a complete training dataset | Build features from the staged intervals/states, not only selected cases |
| Short AP runs are suppressed | Genuine short departures can be removed | Keep both unsmoothed and stable-state evidence; compare results |
| Missing-end rows are excluded from durations | Some arrival evidence is lost downstream | Preserve arrival-only records separately without inventing dwell time |
| Numeric AP IDs are assigned during loading | IDs are local to their export/week | Create a stable global AP key from exact router identity |

Reuse the parser in [profile_sessions.py](../../implementation/crowd-simulation-group-graph/profile_sessions.py), interval/state logic in [build_graph.py](../../implementation/crowd-simulation-group-graph/build_graph.py), and file-based partitioning in [export_dataset.py](../../implementation/crowd-simulation-group-graph/export_dataset.py). Keep the current detector as the comparison baseline. Add a separate routine taxonomy; the existing standing/walking/merging/dispersing proxy vocabulary describes a different level of behavior.

The [existing audit](data-audit.md) measured **9,036,763 records**, **68,114 device IDs**, and **613 routers**. Median records per device is only **3**, and **20,630 IDs have one record**. Median raw session length is **11 minutes**. Consequently, observation eligibility and reassociation artifacts must be checked before interpreting a duration peak as a lecture schedule. These are previously measured statistics; this research did not rerun the CSV scan.

## 3. Define the outputs before choosing the model

Use four distinct fields rather than one universal behavior label:

1. `observation_pattern`: what the logs show, such as stable association or repeated AP return.
2. `routine_profile`: longer-term pattern, such as scheduled-block participant.
3. `role_hypotheses`: possible campus roles with supporting and conflicting evidence.
4. `next_observation_forecast`: a distribution over subsequent APs/events, evaluated against future logs.

Unknown observation, conflicting observation, uncertain routine, and ambiguous role are different states. Do not collapse all four into a generic `unclassified` bucket.

| Desired interpretation | Evidence to investigate | Output supported now | Important alternatives |
| --- | --- | --- | --- |
| Student | Repeated block-shaped participation, common event cohort, multiple daily event locations | Scheduled-block participant; student-compatible hypothesis | Instructor, teaching assistant, training participant, staff meeting attendee |
| Student group | Recurring shared event membership and/or coordinated transitions | Recurrent attendance cohort; separate co-movement subgroup | Common schedule, same owner carrying devices; friendship unknown |
| Dorm resident | Repeated overnight presence at a stable AP set | Overnight-anchor routine | Shift worker, resident staff, device left behind; dorm geography unknown |
| University employee | Repeated long daytime stays, stable anchor and arrival/departure rhythm | Regular daytime-anchor routine | Research student, lab participant, library user |
| Lecturer/professor | Stable anchor plus participation in several distinct recurring cohorts | Cross-cohort participant with an anchor; teaching-compatible hypothesis | TA, student with varied classes, administrator, technician |
| Cleaning/service staff | Repeated short visits across APs, sometimes following gathering endings | Repeated-circuit or post-event-visit routine | Security, maintenance, deliveries, AV support, ordinary movement or roaming |

Residence, affiliation, employment, and episode participation should be separate axes. A student can work for the university. A professor can have no visible classroom visits. Missing dorm evidence does not make someone a commuter, and missing teaching evidence does not make them nonacademic staff.

AP names may contain hints, but the primary experiment treats APs as categorical sensors. If router-name heuristics are explored, report them as a separate unverified-context experiment; never turn `@-` into a shared zone. A learned AP cluster is a statistical association cluster until geography is supplied.

## 4. Pipeline that works with logs alone

### Stage A: reconstruct observations and quantify eligibility

Persist cleaned intervals with original minute boundaries, stable AP keys, source references, and explicit missingness/censoring flags. Union overlapping same-AP intervals and preserve conflicting-AP observations as ambiguous. Retain zero-traffic rows. Do not treat `kbps` as speed or `os` as a role feature.

Maintain two views: exact valid association intervals and the existing five-minute stable-state representation. Add optional one- and ten-minute views for sensitivity checks. Missing disconnects contribute arrival evidence only in the first baseline. In particular, a missing end does not establish continued presence until the next connection. Preserve censoring at day/week boundaries when calculating duration distributions.

Compute observed minutes, active days, observed weeks, gap lengths, conflicts, and interval-length distributions per device. Report eligibility separately for episode, daily-routine, and cross-week tasks. A provisional cross-week eligibility rule is **at least six observed days across at least three weeks**, with sufficient observed time in each relevant event; compare less and more restrictive rules on development data. This is a starting parameter, not a validated threshold. Keep sparse histories in descriptive counts and abstain on unsupported recurrence.

The recorded timezone and logger timeout behavior remain unverified. Start with recorded clock time; call derived features `recorded_overnight_presence`, for example, until local-time interpretation is established. Monitor aggregate data gaps and apparent AP changes over the semester.

### Stage B: discover AP-level gatherings and temporal motifs

For AP `a` and time bin `t`, define `O[a,t]` as the number of distinct devices with valid observed association evidence. This is connected-device presence, not physical occupancy. Build AP-specific weekday/time-of-day baselines using training dates only. Normalize for observation availability and retain raw counts alongside normalized values.

Detect candidate event boundaries through changes in `O[a,t]` and turnover of the associated-device set. Start with transparent piecewise-constant segmentation/change thresholds, then compare an offline change-point algorithm. Store intervals with elevated/stable presence, synchronized observed association changes, and repeated weekly timing. Leave high-traffic but poorly segmented APs unresolved.

For device `u` and event `e`, store two membership features:

\[
f_{ue}=\frac{\text{observed minutes at event AP during }e}{\text{duration of }e},\qquad
c_{ue}=\frac{\text{minutes with any usable device observation during }e}{\text{duration of }e}.
\]

Neither is attendance probability. A low `f` can reflect missing observations, another AP, or nonparticipation; the separate `c` prevents treating these as equivalent. Where feasible, estimate an event from other devices before scoring a particular device's membership.

Detect single blocks and block–departure–return motifs. Initially inspect broad ranges around the user's example: **40–65 minutes**, **5–20 minutes**, **40–65 minutes**. Compare these with unconstrained duration discovery and alternative durations. Do not train a model to discover only the expected 50–10–50 answer.

The decisive cases are:

| Observed sequence | Permitted interpretation |
| --- | --- |
| AP A for 50 min → AP B for 10 min → AP A for 50 min | Observed AP departure/return motif; lecture-break hypothesis remains unverified |
| AP A for 50 min → no usable evidence for 10 min → AP A for 50 min | Interrupted observation compatible with a break; no observed departure |
| AP A continuously for 110 min | Long association block; an internal break is unobserved |
| AP A for 50 min, recurring weekly | Single recurring block; do not require a second block |

A real break may occur inside one AP footprint. A handoff may occur without physical movement. At best the model recovers a mixture of network-observable patterns and activity hypotheses.

Before accepting motifs, compare raw session lengths with merged episode lengths and inspect whether common durations occur across unrelated APs and times. Global reconnect cycles can imitate human schedules.

### Stage C: infer recurring routines and cohorts

Construct device-day/week features from:

- Fractions of observed time in each AP and clock-time band; entropy and dominant anchors.
- Duration distributions, AP transitions, reversals, returns, and recurring route subsequences.
- Repeat event timing and membership over days/weeks, with coverage denominators.
- Number of distinct recurring event families and participant-set turnover between them.
- Existing co-movement evidence, plus co-presence outside inferred scheduled gatherings.

Compare three nonsemantic baselines: simple rules; clustering of normalized feature vectors; and **nonnegative matrix factorization (NMF)** or a mixture model that allows multiple routine components per device. Fit AP profiles and latent components on training data only. Use descriptive names based on observable features rather than labeling a cluster “professors.”

Build a sparse device–event bipartite graph. Match recurring event families using AP identity, weekday/start-time similarity, duration, and participant overlap; permit overlapping cohorts. One person can participate in multiple events and belong to several routine communities. Class attendance cohorts and co-movement subgroups remain separate relations.

Compare pair similarity before and after controlling for common event membership. Repeated co-presence solely inside one scheduled event is weaker evidence of companionship than repeated coordinated movement across contexts. No clique enumeration over the entire campus is required: index by AP/time, then recurring event memberships and sparse transition candidates.

### Stage D: test a duration-aware sequence model

Fit a small pooled HMM as a baseline, then an HSMM with an explicit duration distribution for each latent state. Candidate states initially represent observable configurations: sustained association, shared event participation, repeated AP switching, departure-and-return pattern, and background association. Missingness is an observation condition, not an asserted physical activity.

A proposed segment model is:

\[
p(z,d,x_{obs}\mid c,m)\propto
p(z_1)\prod_{k>1}p(z_k\mid z_{k-1},c_k)
\prod_k p(d_k\mid z_k,c_k)
\prod_{t:m_t=1}p(x_t\mid z_{seg(t)},c_t).
\]

Here `z` is the latent episode state, `d` its duration, `c` clock/event context, `m` the usable-observation mask, and `x` observed association features. This is our proposed model, not an equation copied from a Wi-Fi paper. For a genuinely right-censored episode, use the appropriate duration-survival contribution rather than treating the observed prefix as a completed duration. A missing disconnect alone does not establish that prefix length.

Learn broad duration distributions from development data and compare against a weak prior around the proposed class cadence. Do not use a hard 50-minute rule. Compare inference on complete high-coverage fragments with an experimental missingness-aware version; conditioned masking alone does not solve informative missingness.

Use pooled parameters first, with optional routine-specific components after sufficient data are available. Model posterior state probabilities describe uncertainty under the model; they do not provide calibrated occupational probabilities. For forecasting, filter using evidence available at prediction time. The existing detector uses full-day evidence, so its earlier snapshots cannot be used as causal forecasting features without recomputation.

### Stage E: add the temporal knowledge graph

Start with SQLite/structured tables plus a graph export; a graph database is optional. Store extracted episodes rather than expanding all nine million raw rows into triples. Every inference points back to the intervals and features that support it.

| Entity | Key fields |
| --- | --- |
| `DeviceTrace` | Pseudonymous ID, observation span, quality/eligibility |
| `AP` | Stable identity, verified semantics if later supplied |
| `Episode` | Bounds, censoring, observed pattern, supporting intervals |
| `EventFamily` | Recurrence definition, supporting event instances |
| `RoutineProfile` | Feature summary, learned component weights, stability |
| `RoleHypothesis` | Candidate role, alternatives, evidence, unresolved requirements |
| `Inference` | Method/version, parameters, training window, provenance, calibration status |

Relations include `observed_at`, `participates_in_candidate_event`, `recurs_as`, `precedes`, `returns_to`, `has_routine_component`, `supports_hypothesis`, and `contradicts_hypothesis`. Attach time validity and evidence status to relations. Keep observed facts, derived metrics, model outputs, and externally verified labels distinguishable.

Two example rules, explicitly proposed:

```text
repeated_block_participation(u) AND repeat_cohort(u)
    -> supports(u, scheduled_participant_routine)

repeated_anchor(u) AND several_distinct_event_cohorts(u)
    -> supports(u, teaching_compatible_hypothesis)
```

The second rule also needs alternatives such as TA, student, and support staff. Do not use `co_attends(u,v) -> same_role(u,v)`. Do not infer `dorm(AP)` from student hypotheses and then reuse that inferred dorm label as independent evidence that the same devices are students.

For the first version, show rule evidence and contradictions directly. Later compare a factor graph or PSL-style weighted constraints against the same evidence without relational inference. Neural PSL and a GNN are optional later experiments. Their weights need supervision or justified assumptions; unsupervised joint inference can reinforce its own mistakes.

### Stage F: produce role hypotheses and a useful downstream result

With logs alone, publish routine scores and ranked role compatibility, labeled **uncalibrated**. Use `probability: null` for role correctness. A support score may summarize feature agreement, but must not be displayed as “82% likely to be a lecturer.” Leave the list empty when evidence is too sparse or contradictory.

An illustrative output, not a finding about an actual device:

```json
{
  "trace_id": "example_only",
  "routine": "recurring_block_participant_with_overnight_anchor",
  "evidence": ["weekly_event_recurrence", "repeated_recorded_overnight_AP"],
  "role_hypotheses": ["student", "teaching_assistant", "resident_staff"],
  "role_probability": null,
  "calibration_status": "no_independent_role_labels",
  "unknowns": ["AP_function", "device_ownership", "actual_activity"],
  "interpretation_status": "hypothesis"
}
```

Make the behaviors useful immediately through **next observed AP/event prediction** and routine-conditioned synthetic schedules. The former has observable test targets; the latter can improve subsequent crowd simulation. If a simulation requires student/lecturer/service characters, assign those roles as scenario assumptions and keep them separate from inferred facts. Neither destination prediction nor realistic simulation establishes a person's subjective intent.

An optional LLM should receive compact structured evidence and return constrained explanations with alternatives. Perform all counting and duration calculations in code. Its descriptions must cite evidence IDs and must preserve unknowns. There is no need to send raw device histories to an external model for the initial implementation.

## 5. Experiments and validation

### Experiments possible now

| Experiment | Comparison | Measurement and interpretation |
| --- | --- | --- |
| E1: observation resolution | Existing 30-minute snapshots vs episode boundaries; one/five/ten-minute observations | Boundary agreement on reviewed trace patterns; retained short motifs; coverage and runtime |
| E2: duration structure | Rules vs HMM vs HSMM | Held-out observation likelihood, future return-time error, stability under missingness; not lecture accuracy |
| E3: recurring cohorts | Existing movement-only groups vs additional device–event cohorts | Recovery of stationary association cohorts; future event-membership prediction conditional on observability |
| E4: representation | Raw routine features vs NMF/mixture features | Future next-AP log loss/top-k accuracy and component stability |
| E5: graph value | Same features without relational inference vs graph/soft constraints | Forecast gain, contradiction rate, sensitivity; the KG storage layer alone is not a learned baseline |
| E6: explanation | Deterministic evidence template vs optional LLM | Unsupported claims, correct durations/counts, preserved alternatives and unknowns |

Use most-frequent AP, time-of-week frequency, first-order transition, and same-weekday recurrence as inexpensive forecasting baselines. Score next **observed** association and report observation gaps. For event membership, a fully unobserved device-event pair is not a negative attendance label.

A proposed pilot acceptance target is at least **5% relative reduction in held-out next-AP negative log likelihood** over the strongest simple baseline, with uncertainty intervals across time blocks and no hidden reduction in eligible coverage. This is a project target, not a literature-backed expectation. Retain the simpler model if the extra complexity adds no reliable benefit. Forecast improvements justify a better routine model, not a role-identification claim.

Review approximately **200 stratified episodes** covering simple blocks, apparent breaks, continuous long stays, repeated circuits, overnight anchors, sparse traces, and conflicting observations. Annotate visible association patterns and whether the explanation is supported. Ideally use two independent reviewers and retain disagreements. These annotations validate extraction from logs; they do **not** establish lecture attendance, cleaning, or employment. Include random examples alongside interesting cases to avoid selecting only convincing narratives.

### Splits, leakage, and controls

- Reserve chronological development/validation/test blocks from sufficiently covered weeks; choose boundaries using coverage metadata before fitting motifs. The existing 7–13 November pilot has already been explored and should be development data.
- Estimate AP profiles, thresholds, normalization, event families, components, and weights on training/development data. Freeze them before testing.
- Features at cutoff `t` use only observations available by `t`. Window lengths of 7, 14, and 28 days are candidates; document warm-up and boundary exclusions. For retrospective block evaluation, purge at least the maximum feature lookback around split boundaries. For a separate deployment-style forecast, preceding training history may be used as history, never future labels.
- Report a same-device future-period evaluation and a separate held-out-device evaluation. The latter establishes unseen-device generalization, not unseen-person generalization unless ownership is known. Do not allow a test device's future edges into a supposedly inductive graph model.
- Randomly hold out contiguous observed spans to test reconstruction robustness, but do not call synthetic masking equivalent to natural missingness. Report both settings separately.
- Use day-specific device-ID permutations within observation-coverage strata to preserve AP/time occupancy while breaking persistent cross-day identity. This tests personal/cohort recurrence, not whether a gathering was a lecture.
- Compare co-movement with time/AP/event-matched controls to reduce common-timetable effects. Test duration motifs against reassociation cycles and unrelated APs. A single global ID permutation changes names and is not a useful null.
- Where the same device helps define an AP profile or gathering, use exclusion/cross-fitting when scoring it. Do not count multiple transformations of the same association history as independent evidence.

Bootstrap at device and week/block levels as appropriate; repeated snapshots are not independent samples. Report rare routines, sparse histories, denominator changes, and abstentions. Evaluate sensitivity to reconnect smoothing and session-duration caps, especially for overnight patterns.

### Validation requiring later evidence

To measure actual role performance, obtain an independently verified sample with device linkage and time-valid roles. Prefer a small stratified pilot covering students, teaching staff/TAs, administrative staff, and service staff, with mixed roles allowed. No fixed small sample guarantees reliable rare-class estimates; determine further sampling from class counts and interval widths.

Then compare supervised logistic/boosted-tree baselines with weak supervision and graph models using macro-F1, per-role precision/recall, PR-AUC, calibration, and risk-versus-coverage curves. Report confusion between lecturer/student/TA and cleaning/security/maintenance separately. Choose thresholds using validation labels, never the final test labels. If those roles remain indistinguishable, merge them into a broader supported category or abstain.

Historical AP/room mappings and 2016–17 timetables can validate event interpretation. A modern map or timetable cannot silently stand in for that historical context. If independent labels are unavailable, role accuracy and probability calibration remain unevaluated even after all log-only experiments succeed.

## 6. Implementation work packages

Proposed destination: `implementation/wifi-role-routines/`. These files and commands are **future work**, not existing runnable components. Use the current standard-library pipeline for staging; add a local virtual environment inside the new implementation directory only when learned-model dependencies are needed.

| Order | Work package and proposed files | Deliverable / exit condition |
| --- | --- | --- |
| 1 | `prepare_observations.py`, `schema.json` | Persistent intervals/quality tables, stable AP IDs, coverage/eligibility report; reconcile exclusions with the existing pipeline |
| 2 | `extract_episodes.py`, `discover_events.py` | Single blocks, departure/return motifs, AP gatherings; raw versus smoothed review including unknown gaps |
| 3 | `build_routines.py`, `discover_cohorts.py` | Rule features, routine mixtures, recurring event families, stationary-only cohorts, cross-week evidence |
| 4 | `sequence_models.py`, `evaluate.py` | Frequency/Markov/rule baselines plus HMM/HSMM under the same splits; forecasting and masking experiments |
| 5 | `evidence_graph.py`, `hypotheses.py` | Time-valid evidence graph, rule support/conflicts, uncalibrated role alternatives with explicit abstention |
| 6 | `viewer.html`, report exporter | Event/routine inspector and aggregate forecasts; traceable explanations and a comparison with the existing detector |
| Later | `weak_labels.py`, optional relational learner | Independently evaluated role classification once role evidence exists; only then consider richer GNN/LLM variants |

Work packages 1–3 are the first implementation milestone and require no auxiliary campus data. Package 4 tests whether the extracted behavior is useful. Packages 5–6 make interpretations inspectable. Labels and maps are an optional extension for the first milestone, but a prerequisite for independently validating named roles.

The viewer should expose an AP/time event timeline; a device's routine across weeks; candidate cohort membership with missing coverage; the observations behind each role hypothesis; alternatives; and explicit reasons for abstention. Display observed data separately from model-completed intervals. Add an aggregate view for routine prevalence and forecasts; default to pseudonymous traces rather than identity resolution.

The first experiment should be deliberately small: a well-observed development block, repeated block motifs, and stationary cohorts, followed by a held-out future block. If recurrence is too sparse or dominated by logging artifacts, finish with a documented observation-level result and adjust eligibility/model scope before adding occupational labels.

## 7. Why this order

The closest campus study establishes the value and limitations of association evidence, while duration models provide a mechanism for the proposed cadence. Graph methods provide a useful way to connect the resulting episodes; weak supervision and soft constraints become more valuable when their assumptions can be checked. The review's [source summaries](../wifi-campus-role-intent-inference.md#papers) distinguish these demonstrated results from our proposed transfers.

For the current data, the concrete improvement is **from isolated group snapshots to recurring, explainable activity patterns that improve observable forecasts**. A student/lecturer/staff hypothesis becomes one interpretation of that evidence, rather than the only output the system can produce.
