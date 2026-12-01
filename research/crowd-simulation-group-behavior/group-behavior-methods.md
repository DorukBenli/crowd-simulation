# Group behavior from the Sabanci Wi-Fi sessions

Prepared 14 October 2026. Input: [the supplied paper summaries](../wifi-session-driven-crowd-simulation-and-animation-paper-summaries.md) and `1617Güz_SabanciWifiLogs.csv`.

## Recommendation

Build a **temporal graph of candidate device groups**, based on repeated co-presence and synchronized router transitions. Convert selected group episodes into an event plan, then generate plausible movement and animation. Start with interpretable rules and a small mapped campus area; use learned generative models only after the inferred constraints have survived validation.

The strongest combination from the existing reading list is: **CrowdTelescope-inspired trace features → a Gen-C-inspired event representation → shared route planning inspired by TextCrowd → group cohesion inspired by Trace and Pace**. CrowdMoGen and multi-character interaction synthesis are optional ways to enrich explicitly authored activities.

This is a proposed integration, not a replication of any one paper or a demonstrated new contribution. The CSV contains device associations, not measured social relationships, physical trajectories, or activities. Its defensible outputs are *candidate co-presence/co-movement groups* and *simulations consistent with selected observations*. Calling these friendship groups, conversations, or reconstructed human motion would require additional evidence.

The original deliverable contained only an aggregate audit. A compact graph-extraction pilot is now implemented in [implementation/crowd-simulation-group-graph](../../implementation/crowd-simulation-group-graph/README.md), using 7–13 November 2016. It adapts the proposal to AP-level evidence and introduces literature-defined behavior categories following the professor's feedback. See its README for exact implemented rules and deviations; the design below remains the broader proposal. Model training and animation have not been run. See also [the data audit](data-audit.md) and [machine-readable profile](data-profile.json).

## 1. Six papers and the group methods to extract

Paper IDs retain their meaning in the original summaries. “Verified” below describes source inspection, not validation on this CSV. Full-text method/result/discussion sections were inspected for P5, P6, P7, and P9. Access for P1 and P4 was partial and is identified explicitly.

### P1. CrowdTelescope — compare traces at multiple resolutions

**Shiyu Zhang, Bangchao Deng, Dingqi Yang; 2023.** The relevant mechanism compares device traces using intersection/union features at building, floor, and AP levels and several time resolutions. A CNN classifies pairs as belonging to the same user. Its target is common ownership, not companionship. The reported balanced-pair accuracy of 90.37% therefore cannot be used as a social-group detection accuracy. Reading basis here: supplied summaries plus indexed primary-source method/Table 2 passages; direct full-text retrieval was blocked. [Primary article](https://pmc.ncbi.nlm.nih.gov/articles/PMC9742642/).

**Proposed transfer:** retain multi-resolution overlap features as interpretable evidence, replacing the ownership objective with a cautiously labeled co-movement score. Start at AP level; add verified spatial hierarchies later. Do not merge device identities using this score. Two phones moving together and a phone/laptop owned by one person are observationally confounded, and the CSV has no account labels to resolve that ambiguity.

### P4. TextCrowd — a common navigation field for a group

**Xuebo Ji, Zherong Pan, Xifeng Gao, Jia Pan; 2024.** An LLM canonicalizes a script into instructions for groups. Conditional diffusion generates initial/final agent distributions and guiding velocity fields; an RVO simulator handles local agent movement. The reusable idea is a common navigation plan shared by many agents. Reading basis here: verified author project overview and pipeline, plus supplied paper summary; PDF retrieval exceeded the browser size limit. Numerical evaluation claims were not independently rechecked. [Author project](https://mlzg.github.io/Publications/Sig24_TextCrowd/).

**Proposed transfer:** create structured route requests from inferred origin, destination, group size, and timing windows. Begin with a map-based route or flow field instead of training diffusion. A shared destination does not by itself keep companions together, so add an explicit cohesion mechanism. Producing Wi-Fi-conditioned fields would be a new adapter, not an existing feature established by the paper.

### P5. CrowdMoGen — assign activities, then react to events

**Yukang Cao and colleagues; revised manuscript 2025, journal version 2026.** Its planner assigns activities, group layouts, and joint controls, then modifies plans in response to specified events. It provides six response families: following, avoiding, queuing, encircling, passing, and random movement. A controlled diffusion transformer synthesizes body motion. HumanML3D/KIT-ML experiments evaluate motion quality and control, not detection of those activities in Wi-Fi logs. Full-text sections 3–5 inspected. [Author manuscript](https://arxiv.org/html/2407.06188v2).

**Proposed transfer:** use these response families as optional animation templates after an event is supplied independently. A coordinated AP departure can support a candidate departure episode, but does not tell us whether people followed a leader or reacted to a disturbance. Queue order, circle formations, and joint controls must come from scenario design or extra observations. Keep such generated semantics separate from log evidence.

### P6. Gen-C — represent group behavior as events and relationships

**Andreas Panayiotou, Panayiotis Charalambous, Ioannis Karamouzas; manuscript v4, 2026.** Gen-C constructs time-expanded scenario graphs: nodes encode an agent's action and location; sequence edges link its timeline; share edges connect interacting agents. LLM-created examples train two conditional graph autoencoders for connectivity and features. Its campus/station evaluations mainly measure agreement with synthetic scenarios; a limited station-video comparison is a grounding check. Full-text sections 3–8 inspected. [Author manuscript](https://arxiv.org/html/2504.01924v4).

**Proposed transfer:** use an event-graph schema before using the learned generator. Store observed associations, inferred group membership, and generated actions with separate provenance. Replace unavailable action labels with neutral evidence states such as `shared_presence` and `joint_transition_candidate`; never equate them with Gen-C's observed interactions. Maintain group formation, continuation, merge, split, and termination events. Learning an analogous model requires curated or synthetic event graphs and an explicit account of their biases.

### P7. Trace and Pace — an explicit group-cohesion control

**Davis Rempe and colleagues; 2023.** TRACE generates trajectories under guidance objectives; PACER follows them with physics-based humanoids. Its social-group guidance fixes a leader against that guidance and penalizes deviation from a desired distance to a selected groupmate. Usually that groupmate is the nearest; a cohesion parameter sometimes selects another member. Appendix A.2.2, Eq. 21 gives the loss; experiments demonstrate group travel and trajectory control, with sampling costs and competing objectives remaining limitations. [Full text and supplement](https://arxiv.org/html/2304.01893).

**Proposed transfer:** when a group is chosen for simulation, introduce an explicit preferred-spacing term rather than assuming avoidance maintains cohesion. In notation adapted to planar positions, the paper's mechanism is `(||p_i(t)-p_psi(i)(t)|| - d_social)^2`. Wi-Fi does not determine the leader, metric spacing, or initial motion history. Those are simulation parameters; vary them and report sensitivity. A procedural controller can test this design before adopting diffusion or PACER.

### P9. Large-Scale Multi-Character Interaction Synthesis — change interaction partners

**Ziyi Chang, He Wang, George Alex Koulieris, Hubert P. H. Shum; 2025.** The method divides a crowd into pairs, generates motion segments using a pretrained two-character diffusion model, and learns regrouping through reinforcement learning. The implemented planning neighborhood contains four characters. Sequential conditioning and guidance encourage coherent motion and separation. Dance/boxing results support interaction synthesis; pairwise decomposition and dependence on the pretrained model limit generality. Full-text sections 3–5 inspected. [Author manuscript](https://arxiv.org/html/2505.14087v1).

**Proposed transfer:** use partner transitions only when an interaction scene has been explicitly chosen. A candidate group split could trigger a change in the synthetic cast or navigation plan; it cannot identify who shook hands, danced, or boxed. This is a later animation module, not the first method for extracting campus groups.

### Other papers in the supplied list

Based on the supplied summaries: P2 motivates preprocessing and AP-switching checks, but remains abstract/preview-only. P8 offers aggregate behavioral calibration, not relationship labels. P11 requires motion histories that this CSV lacks. P10/P12/P13/P14 address downstream control, completion, collision correction, or motion selection. P3 uses a different Wi-Fi observation process; P15 needs CSI. None closes the missing social-group ground-truth gap.

## 2. What “group behavior” means with these columns

| Output | Evidence available in the CSV | Interpretation to retain |
| --- | --- | --- |
| Co-presence episode | Distinct device IDs share an AP over overlapping intervals | Same association area; physical proximity unresolved |
| Candidate co-movement | Similar ordered AP changes with close timing | Joint travel is a hypothesis; roaming may explain it |
| Recurrent cohort | Similar pair patterns on several days | Repeated association; schedules/common ownership may explain it |
| Group formation/split | Stable candidate membership appears/changes over time | Inferred episode boundary; logging gaps can imitate it |
| Group waiting or walking | Selected episode plus a map and animation plan | Generated enactment, not an observed action label |
| Conversation, friendship, leadership, queue order | Not available | Needs independent labels or explicit scenario authoring |

Use `router_name` as a categorical sensor identifier, timestamps as association boundaries, and `device_id` as a provisional trace key. `kbps` is not motion speed: zero traffic does not justify dropping a session. `os` is useful for diagnostics of observation bias, not behavior or personality assignment. Do not treat the suffix `@-` as a campus zone shared by all such routers.

## 3. Proposed extraction pipeline

All rules and equations in this section are our proposed baseline. Their parameters have not been validated on Sabanci data.

### 3.1 Clean sessions and preserve ambiguity

1. Parse the observed English, Turkish, and encoding-damaged Turkish time markers using the explicit mapping in `profile_sessions.py`. Preserve minute resolution and the original value. Verify timezone and logging semantics before aligning with timetables or external events.
2. Quarantine invalid and negative intervals. Treat `-` disconnects as right-censored: keep arrival evidence, but exclude them from primary overlap-duration calculations. Compare a separately flagged bounded-imputation variant later.
3. Remove exact duplicates before inference, and count what was removed. Sort by device and time; input file order is unsuitable for movement inference.
4. Union overlapping intervals at the same AP for a device. For conflicting APs, keep an ambiguity mask or a distribution over locations. Never count one device twice in a time bin or invent an arbitrary sequential path through simultaneous associations.
5. Analyze long intervals and frequent short reconnects. An initial sensitivity study can compare no duration cap with 4-hour and 24-hour caps; these are experimental choices, not known timeout values. Avoid interpreting long associations as continuous physical presence.
6. Work at AP level until an AP-to-zone table is verified. Then collapse handoffs inside the same mapped coverage region. Keep an `unknown` state during gaps; absence from the log is not evidence of leaving campus.
7. Compare 1-, 5-, and 10-minute grids. For a pilot, use 5 minutes, with a bin known only when a cleaned unambiguous interval covers at least half of it. Preserve the coverage fraction for sensitivity analysis. A second-resolution reconstruction is unsupported.

Store `device_key, start, end, ap_id, zone_id, quality_flags, coverage_fraction`. Maintain observations and exclusions separately so every inference can be traced to the cleaning policy.

### 3.2 Generate candidates without all-pairs comparison

Create an inverted index from `(AP or verified zone, time bin)` to distinct devices. Only pairs that actually overlap become co-presence candidates. Use an interval sweep or day partitions with boundary carryover; do not materialize every possible campus-wide pair.

Large lectures, cafeterias, and residence halls can still make candidate generation quadratic within a bin. Track candidate counts, cache repeated membership sets, and prioritize pairs that share a transition between zones. If a pilot caps candidate counts, disclose which dense bins were excluded and their coverage. A transition-only candidate filter is appropriate for the *co-movement* task but would miss stationary groups; keep the stationary cohort analysis separate.

### 3.3 Compute interpretable pair features

For device `i` and bin `t`, let `z_i(t)` be a known unambiguous location. Let `O_ij` be bins where both devices have known locations, `M_ij` the subset with matching locations, and `n(z,t)` the number of distinct observed devices there. Define:

```text
q(z,t) = 1 / log(2 + n(z,t))
weighted_overlap(i,j) =
    sum[t in M_ij] q(z_i(t),t)
    / sum[t in O_ij] (q(z_i(t),t) + q(z_j(t),t))/2
```

This lies in `[0,1]` when the denominator is positive and reduces the influence of heavily occupied locations. An empty denominator means *insufficient evidence*, not zero similarity. Require minimum observed duration and report how much time was jointly observable. A pair that overlaps once for five minutes should not outrank a well-observed pair just because its ratio is one.

Create ordered transitions `(zone_a, zone_b, time_window)` only across consecutive known states with acceptable gaps and no unresolved overlap. Match transitions between devices one-to-one with the same direction and midpoint difference at most `delta`, initially 5 minutes; repeat at 1 and 10 minutes. Count matched transitions `m` and define `transition_similarity = 2m/(n_i+n_j)` over the jointly covered episode. If neither has transitions, mark this feature missing and classify only as co-presence.

Add a recurrence feature: days with qualifying pair evidence divided by days with sufficient joint coverage. Estimate recurrence on past days only when making a predictive claim. Keep arrival/departure synchrony, distinct shared destinations, observed coverage, and long-session fraction as diagnostic features. Arrival/departure times are log events, not exact physical arrival/departure times.

For ranking co-movement candidates, start with `score = 0.4*weighted_overlap + 0.4*transition_similarity + 0.2*recurrence`. Require at least 15 minutes of shared association and at least two matched transitions within the chosen daily observation window as a deliberately conservative pilot variant. Test less restrictive variants because this rule misses one-leg companions. Recurrence-free transient episodes get a separately reported variant, with weights renormalized over available features. Scores are heuristic rankings, **not calibrated probabilities**.

These thresholds and weights are starting points, not paper settings or measured findings. Inspect feature distributions on development days before choosing the fixed test configuration.

### 3.4 Separate companions, repeated routines, and common ownership

Run two analyses: short episodes for transient co-movement, and multi-day recurrence for persistent device cohorts. Do not require multi-day recurrence for every group. Flag near-identical device traces as `ownership_or_companion_ambiguous`; retain both IDs in the evidence layer and evaluate simulation results both with and without such edges.

Compare candidates with occupancy-, time-, and routine-matched control pairs. For persistent cohorts, independently permute device labels within each day to preserve within-day trajectories and exact location counts while breaking cross-day pair identity; this tests recurrence only. Merely permuting IDs once for the whole dataset changes names and provides no useful null. For within-day episodes, compare against pairs matched on attendance/zone schedule but without matched transitions. These controls reduce particular confounds; they do not establish friendship or ownership.

### 3.5 Build groups that can form and split

Build a weighted device graph inside a sliding window, initially 30 minutes with a 5-minute step. A long-term pair score is supporting evidence; require recent joint evidence to activate an edge. Use a conservative deterministic complete-link merge as the first baseline: merge two clusters only when all cross-cluster pair scores pass the threshold and have sufficient recent coverage. This prevents a chain `A–B–C` from automatically declaring `A` and `C` companions. Missing edges prevent merges in this conservative variant; measure the resulting recall loss.

Choose the threshold from development data and matched controls, or from independent labels if available. Do not translate a null-tail threshold into a guaranteed false-discovery rate. For a later graph-community variant, compare clustering stability and audit large clusters rather than assuming a detected community is a social unit.

Match group sets between consecutive windows using membership Jaccard similarity and deterministic maximum-weight one-to-one matching. A proposed continuation threshold is 0.5. Record secondary overlaps for merge/split events without assigning one old identity to several continuing groups. Use two-window confirmation for creation/termination; if members become unobserved, mark a censored boundary rather than a confirmed split. Offline smoothing uses future data and must not be described as online detection.

Export group size, members, start/end intervals, supported locations/transitions, evidence score, coverage, ambiguity flags, and provenance. Group IDs identify inferred episodes, not permanent social relationships.

## 4. From inferred groups to behavior and animation

```mermaid
flowchart LR
    A[Association sessions] --> B[Clean intervals and uncertainty]
    B --> C[Pair evidence and temporal groups]
    C --> D[Event graph with provenance]
    M[Verified coverage map and walkable geometry] --> D
    D --> E[Shared routes and group cohesion]
    E --> F[Locomotion and optional interactions]
    F --> G[Observation consistency and motion checks]
```

### 4.1 A practical event contract

Keep event facts and creative choices separate. A synthetic example of a proposed record is:

```json
{
  "group_episode_id": "example_only_001",
  "members": ["synthetic_A", "synthetic_B"],
  "evidence_state": "joint_transition_candidate",
  "origin_zone": "mapped_zone_A",
  "destination_zone": "mapped_zone_B",
  "time_window_minutes": [0, 15],
  "evidence_score": 0.72,
  "score_is_probability": false,
  "observation_quality": "partial",
  "generated_action": "walk_together",
  "action_source": "simulation_template",
  "leader_source": "synthetic_choice",
  "spatial_precision": "coverage_region"
}
```

Use neutral evidence states (`shared_presence`, `joint_transition_candidate`, `membership_change_candidate`, `unknown`) and a separate generated vocabulary (`walk_together`, `wait`, `disperse`). Add `talk`, `queue`, or event responses only as authored hypotheses. Export `group_episodes.csv`, `group_members.csv`, and `events.jsonl` in a future implementation; they have **not** been produced here.

### 4.2 Convert areas into physically feasible constraints

A useful map must provide AP coverage regions, building/floor assignments, walkable surfaces, entrances, stairs, and travel connections. Router coordinates alone are insufficient; a device can move within coverage while remaining connected. Router names are hints to verify, not a source of metric geometry.

Treat AP observations as soft region/time constraints. Sample feasible positions inside mapped coverage intersected with walkable space, then choose a shared route. An immediate AP handoff does not imply zero travel time. If two regions are too far apart for the available interval, flag the constraint conflict and widen an explicitly recorded uncertainty window or omit that segment. Do not teleport agents or secretly change observation times. Before a map exists, render an abstract AP/zone graph rather than presenting a metrically accurate campus reconstruction.

### 4.3 Minimal movement controller

Use a map-based path planner for a group route, a group reference point or synthetic leader, and individual avoidance. Add a soft formation term to each preferred velocity:

```text
preferred_velocity_i = route_velocity_i
                       + k_group * (group_reference + formation_offset_i - position_i)
```

Then run collision avoidance and enforce speed/acceleration limits. This is our procedural baseline, not a reproduction of any paper's controller. Relax formation offsets at bottlenecks, allow temporary separation, and recover cohesion when space permits. A meeting-looking circle or side-by-side formation is a generated design choice.

For an optimization or diffusion variant, combine region/time consistency, obstacle/agent avoidance, smoothness, and a confidence-weighted preferred-spacing objective. Use inferred membership only to activate the latter; unknown or censored groups should not force agents together indefinitely. Generated movement histories may initialize learned planners, but must be labeled synthetic. Full-body animation can begin with existing walking/idle clips; evaluate foot sliding and body intersections separately from route quality.

## 5. How to determine whether this works

Separate **inference correctness**, **observation agreement**, and **visual plausibility**. One cannot substitute for the others.

| Question | Comparison | Measurement and decisive failure |
| --- | --- | --- |
| Does transition evidence help identify companions? | Same-AP overlap baseline vs overlap + synchronized transitions; same candidate pool | With independent companion labels: pair precision/recall or PR-AUC on held-out episodes. Without labels: only matched-control separation and stability; no accuracy claim. Fail if improvement disappears after routine matching. |
| Are persistent cohorts more than shared schedules? | Recurrence model vs day-wise identity permutations and matched routines | Excess recurrence across held-out days, stratified by observation coverage. Fail if the effect is explained by controls or near-identical-device ambiguity. |
| Are group episodes robust? | Main cleaning/window settings vs timestamp jitter, random session loss, duration caps, AP/zone aggregation | Membership Jaccard, event-boundary changes, group-size/lifetime distributions, retained coverage. Fail if minor changes create very different groups. Stability alone is not correctness. |
| Does grouping improve simulation? | Independent agents vs matched group agents, with identical counts, map, destinations, time windows, and seeds | Group separation duration, collision rate, acceleration/speed violations, and held-out association consistency. Fail if cohesion improves only by worsening physical plausibility or observation agreement. |
| Are generated actions realistic? | Neutral walk/idle version vs optional activity planner | Independent scene annotations or blinded human judgments; do not label against Wi-Fi-derived pseudo-actions. Fail if only the generator's own evaluator prefers them. |

For a pilot, select a contiguous well-covered week using the date histogram, followed by separate validation and test weeks. For the main study use chronological blocks (for example 60/20/20 by days), with a boundary exclusion at least as long as the maximum feature window. Keep each recurrent group/person cluster within one split for a separate unseen-group evaluation where independent identity labels make that possible. Same-device chronological testing is allowed for a forecasting question but does not demonstrate unseen-person generalization.

Tune cleaning, candidate generation, score weights, and clustering thresholds only on development data. Hold out observations before generating simulation constraints if evaluating their prediction; matching input observations is merely a consistency check. To compare simulation with AP logs, apply an explicit coverage/connection observation model to simulated agents. Do not directly compare agent positions or counts of people to raw session rows.

Use paired day/scenario comparisons and day/week block bootstrap intervals, with multiple simulation seeds per scenario. Devices and overlapping windows are dependent and are not millions of independent test samples. Report abstentions, discarded durations, ambiguous IDs, and excluded busy bins. Synthetic groups with known membership and simulated Wi-Fi handoffs can test the pipeline mechanically; they do not validate real campus social inference.

## 6. Implementation order and stopping points

1. **Data audit — completed here.** Reproducible aggregate scan and explicit timestamp handling, without extra packages. Interval union, deduplication, candidate extraction, and ownership checks remain to implement.
2. **Inference pilot.** Pick one well-covered week, clean device timelines, extract both overlap-only and transition-aware candidates, inspect controls, and export evidence graphs. Stop or narrow the claim to co-presence if routine controls explain the apparent groups. No GPU or LLM is needed for this stage.
3. **Map and episode validation.** Obtain a verified AP coverage/zone map and a small independently labeled sample if social-group accuracy is the intended claim. Without those, continue only with categorical location analysis and candidate-group language.
4. **Minimal simulation.** Use a mapped subarea, event records, procedural routes, cohesion, avoidance, and existing animation clips. Preserve multiple plausible realizations for uncertain traces. Compare with independent agents under the same constraints.
5. **Optional learned generation.** Evaluate a Gen-C-like generator or TextCrowd/TRACE adapter only when the simpler baseline's limitations are measurable. Add authored CrowdMoGen-style events or partner interactions if they serve the chosen scenario; do not deploy all six systems together by default.

For scalability, partition cleaned sessions by device/day, carrying sessions across day boundaries. An embedded database or columnar tool may help with sorting and candidate joins, but should be selected after measuring the pilot. No dependencies were installed for this work. If future stages require packages, create `venv` in this folder first and install through its Python executable; never install into the global interpreter.

The missing inputs that most affect the next stage are a verified AP/coverage map, logging timeout/timezone information, evidence that IDs persist over time, and independent group/ownership labels. Without them, a useful first result is still possible: a reproducible, uncertainty-aware analysis of **device co-presence and candidate co-movement**, followed by clearly labeled synthetic group behavior.
