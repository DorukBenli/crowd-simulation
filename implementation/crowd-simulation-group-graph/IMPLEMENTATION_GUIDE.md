# Methodology for Inferring Crowd Groups, Behaviors, and Campus Role Hypotheses from Wi-Fi Logs

## 1. Research objective

The objective is to turn campus Wi-Fi association records into an interpretable description of collective activity: which devices exhibit coordinated behavior, how their groups change over time, which recurring activities appear in their histories, and which campus roles might be compatible with those activities.

The methodology follows an evidence hierarchy. We first establish what the network records show. We then identify relationships between device histories, assign group behavior categories, and consider longer-term interpretations. Every interpretation should remain connected to the observations that support it.

**Two group detectors are implemented: movement-supported grouping and recurring co-presence across weeks.** Both assign behavior proxies and preserve supporting evidence in a complete local file dataset. Semantic activity analysis and campus-role inference remain proposed extensions. Sections 5–9 explain the movement baseline and shared grouping rules; section 14 explains the added recurrence detector and retained graph.

| Question | Unit of analysis | Output | Current status |
| --- | --- | --- | --- |
| Where is a device observed in the network? | Device at a time | Access-point association state | Implemented |
| Which devices exhibit coordinated association patterns? | Device pair and group | Candidate group membership | Implemented |
| What is the group doing during an interval? | Group over 30 minutes | Standing, walking, or unresolved behavior | Implemented as Wi-Fi proxies |
| How does membership change? | Group across adjacent intervals | Continuation, merging, dispersing, or unresolved change | Implemented as Wi-Fi proxies |
| Which co-presence relationships recur? | Device pairs across days/weeks | Recurring AP-level cohorts, including stationary groups | Implemented; see section 14 |
| Which activities recur? | Device or cohort across days/weeks | Activity episodes and routine profiles | Proposed |
| Which campus roles are compatible with the history? | Device history | Role hypotheses and alternatives | Proposed |

A behavior category and a campus role answer different questions. A group may exhibit a walking pattern during one interval and a standing pattern during the next. A student or lecturer is a longer-term interpretation of an individual's affiliation. Group membership does not imply that every member has the same role.

## 2. What the observations represent

Each Wi-Fi record identifies a device, an access point, a connection time, and a disconnection time. It provides evidence that the device was associated with that access point during the recorded interval. Traffic rate and operating system are not used as indicators of movement or occupation.

An access point is a categorical location observation. Without a verified map, its coverage is not converted into a room, building function, coordinate, or distance. Likewise, a device identifier is an observed entity rather than a verified person: one person may carry several devices.

The central methodological assumption is that **shared associations and coordinated changes contain information about collective activity**. Repeatedly appearing at the same AP while making similar transitions is more informative than an isolated encounter at a busy AP. However, common timetables, network roaming, and common device ownership remain alternative explanations.

We therefore distinguish three levels of statement:

| Evidence level | Example |
| --- | --- |
| Recorded observation | Devices A and B are associated with AP-X during overlapping intervals |
| Derived pattern | A and B share APs and make two synchronized AP changes during the day |
| Interpretation | A and B may form a moving group; a recurring gathering may be class-like |

The first two levels can be checked against the logs. Establishing the physical or social meaning of the third requires independent evidence.

## 3. Overall methodological framework

```mermaid
flowchart TD
    A[Wi-Fi association observations] --> B[Usable device histories]
    B --> C[Shared presence and coordinated transitions]
    C --> D[Candidate groups]
    B --> R[Recurring co-presence across weeks]
    R --> D
    D --> E[Group behavior categories]
    E --> F[Membership continuity and change]
    B -. Proposed extension .-> G[Activity episodes and AP gatherings]
    G --> H[Recurring routines and cohorts]
    F -. Additional evidence .-> H
    H --> I[Role hypotheses with supporting evidence and alternatives]
```

The current analysis uses five-minute observations, daily pair evidence, and half-hour group descriptions. These time scales serve different purposes: short intervals retain changes in association, a day provides repeated evidence for a relationship, and a half-hour provides a common interval for comparing group behavior.

The proposed activity layer would identify event boundaries more flexibly. A ten-minute break should not disappear simply because it falls inside a half-hour reporting window.

## 4. Establishing usable device histories

### 4.1 Select interpretable association intervals

The first stage removes observations whose duration cannot be interpreted reliably. Missing or invalid disconnection times, nonpositive intervals, missing device/AP identifiers, and intervals longer than 24 hours are excluded from the current interval-based analysis. Exact duplicates are removed, and overlapping intervals at the same AP contribute only once.

The 24-hour limit is an initial methodological choice. It reduces the influence of unusually long associations but may also exclude valid prolonged presence. Its effect should be examined when studying overnight or residential routines. A missing end time does not justify assuming that the device remained connected until its next recorded session.

Sessions that cross a day or week boundary contribute their observed portion to each relevant interval. Time is interpreted as recorded; no verified local-time conversion is assumed.

### 4.2 Represent observation and uncertainty explicitly

Each device history is represented in five-minute intervals. A device receives an AP state when it has at least three minutes of unambiguous association with that AP in the interval. Conflicting simultaneous associations with different APs make the interval unknown.

Brief one-interval AP runs are suppressed. A retained run must cover at least two consecutive intervals. This reduces sensitivity to short roaming events while potentially removing some genuine short visits.

| Observation | Representation | Reason |
| --- | --- | --- |
| At least three unambiguous minutes at one AP | Known AP state | Sufficient evidence for the interval |
| Less than three minutes of usable evidence | Unknown | Insufficient temporal coverage |
| Simultaneous association with different APs | Unknown | Conflicting location evidence |
| Isolated five-minute AP state | Suppressed to unknown | Reduce brief association artifacts |

An unknown interval is not an absence label. It cannot by itself establish departure, a break, dispersal, or nonattendance.

The resulting durations are binned quantities. Three shared intervals are described as fifteen binned minutes; they need not represent fifteen uninterrupted minutes of original observations.

## 5. Identifying coordinated device pairs

### 5.1 Why begin with pairs?

Groups are built from relationships that can be inspected individually. For each pair, we ask whether its shared presence and association changes provide sufficient evidence of coordination. This prevents a single crowded AP from automatically producing a large group.

The movement baseline deliberately starts with movement-supported relationships. This favors companion-like coordination and excludes groups supported only by stationary co-presence. The separate recurrence detector in section 14 addresses repeated stationary co-presence. Neither detector establishes that a gathering is a lecture.

### 5.2 Define coordinated transitions

A directed transition connects two different APs through stable association runs, with no more than ten binned minutes between those runs. Two devices have a matched transition when they make the same directed AP change within five minutes of each other.

For example, AP-X → AP-Y matches another AP-X → AP-Y transition, but not AP-Y → AP-X. Matching is one-to-one for each pair and route, and is confined to the same recorded day.

Requiring repeated matched changes reduces reliance on one coincidental handoff. It does not establish that the devices followed the same physical path.

### 5.3 Combine shared presence and transition synchrony

For a pair of devices, define the daily overlap measure as:

\[
O = \frac{\text{intervals observed at the same AP}}
{\text{intervals in which both devices have usable observations}}.
\]

This measures how often their locations agree when both are observable. Unknown intervals are excluded from the denominator, rather than being interpreted as separation.

Define transition synchrony as:

\[
T = \frac{2M}{N_1+N_2},
\]

where \(M\) is the number of matched directed transitions and \(N_1,N_2\) are the devices' individual transition counts that day. The combined evidence score is:

\[
S = \frac{O+T}{2}.
\]

Overlap describes shared association; synchrony describes coordinated changes. Both are needed because prolonged co-presence can arise from a common destination, while one similar transition can be accidental.

### 5.4 Decide whether the pair qualifies

The current pair must satisfy every condition below on at least one day:

| Evidence requirement | Current threshold |
| --- | ---: |
| Matched directed transitions | At least two |
| Shared same-AP observation | At least fifteen binned minutes |
| Overlap measure \(O\) | At least 0.40 |
| Combined score \(S\) | At least 0.50 |

For example, nine shared intervals out of twelve jointly observed intervals give \(O=0.75\). Two matched transitions out of five total transitions across both devices give \(T=0.80\). Their score is \(S=0.775\), and their forty-five shared binned minutes satisfy the duration condition.

This pair qualifies as a candidate relationship. The score is not a 77.5% probability of friendship or group membership. The thresholds are initial heuristic settings, not learned or independently calibrated decision boundaries.

Support on multiple days is recorded as recurrence, but a single qualifying day is sufficient for the current detector. Near-identical device histories are also flagged as potentially compatible with common ownership; they are not automatically treated as different people.

## 6. Turning pair relationships into groups

Daily pair support is localized into nonoverlapping thirty-minute windows. A qualifying pair is active in a particular window only when it shares at least three five-minute intervals there.

A group is accepted only when **every pair of its members has an active relationship**. If A is related to B and B is related to C, the method does not assume that A and C belong together. A three-device group requires A–B, A–C, and B–C support.

This all-pair requirement limits the chaining effect through which a few intermediate devices could join a large crowd into one group. The current grouping process considers stronger relationships first and produces a nonoverlapping partition. It is conservative and can miss alternative or overlapping groupings.

Pairwise support does not necessarily mean that every member was at one common AP simultaneously. That stronger requirement is evaluated separately when assigning a standing category.

A group observed during one thirty-minute window is called a **snapshot**. Consecutive snapshots can describe the same continuing group. Snapshot counts therefore represent repeated observations, not distinct social groups or people.

## 7. How group behavior categories are assigned

### 7.1 Snapshot categories

Once group membership has been established, the method assigns a behavior category using evidence from the current half-hour. The category applies to the group during that interval, not permanently to its members.

| Assigned category | Evidence required | Intended interpretation |
| --- | --- | --- |
| Walking gathering | Every member pair has a matched directed AP transition in the window | Association changes are compatible with collective movement |
| Standing gathering | All members share one AP for at least fifteen binned minutes, and every known member observation in the window is at that AP | Association stability is compatible with a stationary gathering |
| Unclassified | Neither condition is satisfied | Group membership has support, but a specific behavior remains unresolved |

The walking rule is evaluated first. If it fails, the standing rule is checked. If both rules fail, the group remains unclassified. These are operational adaptations of the behavior vocabulary already recorded in the project's taxonomy.

The walking condition is pairwise. For groups larger than two devices, it does not independently establish a single ordered route followed by everyone. Similarly, remaining at one AP is compatible with movement inside its coverage. The categories should therefore be described as **Wi-Fi proxies for group behavior**.

Unknown observations can coexist with a standing label. If all members share one AP for fifteen minutes and the rest of the window is unobserved, the standing rule can be met. The amount of missing evidence must remain visible alongside the category.

### 7.2 Why a group may remain unclassified

A group can have strong daily relationship evidence but mixed behavior in one half-hour. For example, its members may share an AP for part of the interval, then appear at different APs without satisfying the synchronized-transition rule.

The method distinguishes four explanations for unresolved windows:

- **Limited observation:** more than 20% of member-time observations are unknown.
- **Multiple shared APs:** everyone shares more than one AP at different times, but the walking evidence is incomplete.
- **Partial divergence:** a substantial common stay exists, but some known associations conflict with a standing interpretation.
- **Insufficient group consensus:** pair relationships exist without enough all-member common-AP evidence.

The first applicable explanation is recorded in that order. Shorter phases can also be described as shared AP, different APs, partly observed, or unobserved. These are descriptions of evidence, not additional physical behavior categories.

Unclassified is an explicit decision to withhold a behavior interpretation. It should not be replaced automatically with wandering or whichever category appears most plausible.

## 8. How continuity, merging, and dispersing are assigned

### 8.1 Establish continuity of membership

Adjacent group snapshots are compared using their member sets. To inherit a continuing group identity, the current group must share at least two members with a predecessor and have membership Jaccard similarity of at least 0.5:

\[
J(G_{t-1},G_t)=\frac{|G_{t-1}\cap G_t|}{|G_{t-1}\cup G_t|}.
\]

For example, a change from \(\{A,B,C\}\) to \(\{A,B,C,D\}\) gives similarity \(3/4\), so the identity can continue. A change from \(\{A,B\}\) to \(\{A,C\}\) shares only one member and cannot qualify.

The best available predecessor supplies the continuing identity, and a previous identity can continue only once. Other adjacent groups sharing at least two members retain relationship links, even if they do not supply the continuing identity. Observation gaps and week boundaries interrupt current tracking.

### 8.2 Interpret the membership change

Membership changes receive a separate category from the group's standing or walking state:

| Assigned event | Required evidence |
| --- | --- |
| Continuation | The member set is unchanged |
| Merging | The old group is wholly contained in the enlarged group; the enlarged group has a common AP; each newcomer was observed elsewhere for at least fifteen binned minutes in the previous window |
| Dispersing | The smaller group is wholly contained in the old group; the old group had a common AP; each departing member is observed elsewhere for at least fifteen binned minutes in the current window |
| Membership change | Membership overlaps, but the stronger merging/dispersing requirements are not met |

The common AP must have at least fifteen binned minutes of all-member support. The elsewhere observations need not be consecutive.

A device disappearing from observation does not establish dispersal. Likewise, complete breakup into individuals cannot receive this link-based dispersing label because no surviving group of at least two devices remains. A standing group may have a merging event at the same time: one label describes its current association pattern, while the other describes how its membership changed.

## 9. Worked example: from observations to assigned behavior

This is an illustrative example, not a finding about actual participants. Suppose A, B, and C have complete, identical histories during one hour, with no additional observations that day:

| Time | Observed association of A, B, and C |
| --- | --- |
| 10:00–10:10 | AP-X |
| 10:10–10:20 | AP-Y |
| 10:20–11:00 | AP-Z |

All three pair relationships have complete overlap and two synchronized transitions. Each pair passes the daily requirements, and every pair has sufficient shared presence in both half-hours.

For **10:00–10:30**, the three devices form a group and receive the walking-gathering category because every pair has matched transitions. For **10:30–11:00**, they receive standing gathering because all known observations are at AP-Z. Membership is unchanged, so the snapshots belong to one continuing track.

The result is one candidate group episode with two behavior snapshots. It does not establish three distinct owners, a shared purpose, or student status. Identical device histories also merit the common-ownership ambiguity flag.

If D appears only at AP-Z during the final forty minutes and has no qualifying transitions that day, co-presence alone does not admit D to the detected group. This demonstrates why the existing method cannot serve as a complete attendance-cohort detector.

## 10. Proposed extension: extracting activities and recurring routines

**Sections 10–11 describe proposed semantic activity and role inference. The current analysis has not produced these assignments.** Recurring co-presence itself is now implemented as described in section 14; interpreting it as an activity or affiliation remains a separate task.

### 10.1 Discover gatherings independently of movement

The extension would examine each AP's associated-device count and participant turnover over time. Changes in these quantities can suggest the beginning and end of a gathering. Repeated timing and participant overlap can connect event instances across different weeks.

This permits a stationary cohort to be studied even when its members do not travel together. A shared event cohort and a co-moving subgroup remain different relationships: people can attend the same event without being companions.

AP-specific time-of-week patterns provide context. A large count at a consistently busy AP is weaker event evidence than a distinct, recurring change with a relatively stable participant set. Counts describe connected devices, not verified physical occupancy.

### 10.2 Separate participation evidence from observation coverage

For each device and candidate event, retain two quantities:

\[
P=\frac{\text{observed time at the event AP}}{\text{event duration}},
\qquad
C=\frac{\text{time with any usable device observation}}{\text{event duration}}.
\]

Here \(P\) is an observed participation fraction, not a probability of attendance; \(C\) measures coverage. A device observed at the event for 20% of its duration and unobserved for the remainder has different evidence from a device observed there for 20% and elsewhere for 80%.

Keeping both quantities prevents missing records from becoming definite nonattendance and prevents a brief observation from becoming assumed full attendance.

### 10.3 Identify duration and return patterns

Individual histories would be segmented into sustained associations, AP changes, returns, and unknown gaps. The proposed 50-minute session, 10-minute break, 50-minute session is one pattern to investigate, rather than a fixed rule imposed on every history.

| Observed sequence | Assigned observation pattern | Possible activity interpretation |
| --- | --- | --- |
| AP-X for 50 minutes, AP-Y for 10, then AP-X for 50 | Observed AP departure and return | Compatible with a block activity interrupted by a break |
| AP-X for 50 minutes, unknown for 10, then AP-X for 50 | Interrupted observation followed by return to the same AP | A break is possible but not observed |
| AP-X continuously for 110 minutes | Long association episode | Any internal break is unresolved |
| A roughly fifty-minute block recurring weekly | Recurring association block | Compatible with scheduled participation |

Duration analysis should compare the expected cadence with other durations and account for logging/reconnection cycles. Simple duration and recurrence rules provide a baseline. A proposed duration-aware sequence model, such as a hidden semi-Markov model, would represent activity-like episodes with explicit duration distributions and plausible transitions. Its inferred states would still require interpretation; naming a latent state “lecture” does not independently verify a lecture.

### 10.4 Build routine profiles

Across sufficiently observed days and weeks, each device would receive a profile describing:

- Recurring event timing and membership.
- Typical association durations and return patterns.
- Stable daytime or recorded overnight anchors.
- Repeated routes or circuits across APs.
- Participation in several different recurring cohorts.
- Coordinated activity within and outside common scheduled events.

Profiles should permit several components. One device history can contain both regular daytime presence and scheduled gathering participation. A provisional eligibility rule in the proposal is at least six observed days across three weeks, with adequate coverage of relevant events; this is a development threshold to test, not an established requirement for valid inference.

## 11. Proposed methodology for assigning campus-role hypotheses

### 11.1 Assign a routine description before interpreting a role

The first semantic output should describe the pattern that is supported: recurring block participant, regular daytime anchor, overnight anchor, or repeated circuit. A role is then considered as one possible explanation of that pattern.

The proposed role-assignment process is:

1. **Check eligibility.** Confirm that the history has enough days, coverage, and recurrence to support a longer-term interpretation. Sparse histories remain unresolved.
2. **Summarize the routine.** Describe the repeated timing, locations, transitions, and cohorts using observable features.
3. **Collect supporting evidence.** Identify which routine features are compatible with each candidate role.
4. **Retain competing explanations.** Consider other roles that could generate the same history and any observations inconsistent with the interpretation.
5. **Assign compatible hypotheses or abstain.** Return several alternatives when evidence does not distinguish them. Do not force every device into one role.
6. **Validate semantic assignments independently.** Use verified roles and contextual data before claiming occupational accuracy or calibrated role probabilities.

These steps specify an interpretation procedure. They do not describe an already fitted role classifier or a validated weighting scheme. A numerical ranking would require explicit rules or learned weights that are evaluated against independent evidence.

### 11.2 Evidence-to-role assignment table

| Routine evidence | Descriptive assignment | Compatible role hypothesis | Alternatives that must remain visible |
| --- | --- | --- | --- |
| Repeated block-like events with recurring participants, possibly at several daily locations | Scheduled-block participant | Student | Instructor, teaching assistant, training participant, staff meeting attendee |
| Stable anchor plus repeated participation in several distinct event cohorts | Anchored cross-cohort participant | Lecturer or teaching staff | Teaching assistant, student with varied classes, administrator, technician |
| Long, repeated daytime presence at a stable AP set | Regular daytime-anchor routine | University employee | Research student, laboratory participant, regular library user |
| Repeated recorded overnight presence at a stable AP set | Overnight-anchor routine | Campus resident | Shift worker, resident staff, device left behind; AP function unverified |
| Repeated short visits across APs, sometimes following gathering endings | Repeated-circuit or post-event-visit routine | Service or cleaning staff | Security, maintenance, delivery, technical support, ordinary movement, network roaming |
| Recurrent event co-membership and coordinated transitions across contexts | Recurring cohort with a co-movement subgroup | Possible student cohort or companion group | Shared timetable, mixed-role participants, multiple devices belonging to one owner |

The table maps observations to plausible interpretations. It does not make any pattern exclusive to a role. A resident can also be a student or employee; a teaching assistant can have both student-like and staff-like routines. Residence, employment, affiliation, and current activity should therefore be treated as separate attributes.

### 11.3 Use an evidence graph to explain the assignment

The proposed evidence graph connects a device to its observed episodes, recurring events, routine features, and role hypotheses. A role interpretation must be traceable through those relationships to the observations.

For example:

**Repeated shared blocks → recurring event participation → scheduled-participant routine → student-compatible or teaching-compatible hypotheses.**

An anchor combined with multiple distinct event cohorts may add support for a teaching-compatible interpretation. It does not eliminate students, assistants, or technical staff who display the same pattern.

The graph organizes evidence and contradictions; merely storing information in a graph does not make a role assignment correct. Repeated transformations of one observation must not be counted as independent support. Similarly, an inferred student role cannot be used to declare an AP a dormitory and then be “confirmed” by that same inferred dormitory label.

### 11.4 Example of a role interpretation

Suppose a device participates in similarly timed gatherings across several weeks, repeatedly returns to the same participants, and has additional overnight associations at a stable AP set.

The proposed descriptive assignment is **recurring scheduled-block participant with an overnight anchor**. Student, teaching-assistant, and resident-staff interpretations may all be compatible. Without independent room functions, ownership information, or role labels, the method should retain those alternatives and leave role correctness uncalibrated.

If the history consists of one isolated session, the appropriate output is insufficient evidence for a routine or role. If a simulation needs a student character despite this ambiguity, that role can be supplied as a scenario assumption, explicitly distinct from a role inferred about the observed device.

## 12. How assignment quality should be evaluated

Different assignments require different kinds of validation. Agreement with logs can verify an extracted observation pattern, but cannot by itself verify friendship, occupation, or subjective intent.

| Target | Evaluation question | Appropriate evidence |
| --- | --- | --- |
| Observation reconstruction | Were usable intervals, conflicts, and gaps represented correctly? | Independently reviewed source intervals |
| Group relationships | Do candidate relationships exceed what common occupancy and schedules explain? | Time/AP-matched controls, suitable identity permutations, and independent group evidence where available |
| Behavior categories | Does each assigned category satisfy its evidence definition, and does it correspond to physical behavior? | Trace review for operational correctness; separate observations for physical validity |
| Recurring activities | Are events stable and useful on later dates? | Chronologically held-out events, return times, and observed AP associations |
| Role hypotheses | Are semantic interpretations correct and appropriately uncertain? | Independently verified, time-valid roles linked to sampled devices |

The existing detector uses a full day's observations to qualify pairs, including evidence later than an early snapshot. It is retrospective. A forecasting evaluation must recompute features using only evidence available at the prediction time.

For the proposed routine layer, compare against simple time-of-week, most-frequent-AP, transition, and recurrence baselines. An improvement in next-observed-AP prediction supports the usefulness of a routine representation; it does not establish that its role interpretation is correct.

Threshold sensitivity should examine the five-minute representation, brief-run suppression, shared-time requirement, synchronization tolerance, and group continuity threshold. Assessment should include both incorrect labels and withheld labels. Lowering the unclassified fraction alone is not evidence of improvement.

## 13. What the methodology currently supports

The current method supports extraction of movement-associated candidate groups and recurring co-presence cohorts, with standing, walking, merging, and dispersing proxies at specific times. It retains unresolved observations and ambiguous group behavior. Both detectors' complete outputs are saved alongside the valid interval observations, including devices that never join a detected group.

The proposed extension adds flexible event boundaries, duration patterns, semantic routines, and role hypotheses. Its central methodological commitment is to assign the strongest description justified by the evidence: an association pattern first, a recurring routine when supported, and a semantic role only with explicit alternatives and appropriate validation.

### Related project reports

- [Wi-Fi group-behavior methodology and literature](../../research/crowd-simulation-group-behavior/group-behavior-methods.md).
- [Campus activity and role-inference research](../../research/wifi-campus-role-intent-inference.md).
- [Proposed routine and role-inference methodology](../../research/crowd-simulation-group-behavior/role-intent-improvement-plan.md).

This report describes the project's operational rules and proposed research design as updated on 22 October 2026. It does not report newly validated behavioral or occupational accuracy.

## 14. Added method: recurring co-presence and the complete retained graph

### 14.1 Why introduce a second detector?

Consider three devices that spend an hour together at the same AP on several days, but never show enough shared AP transitions. The movement baseline has no accepted relationship from which to form a group. The new detector treats the repeated stationary association as its own evidence. It identifies a recurring observed cohort, without assuming that its members are friends, attending a class, or occupying a particular role.

The two detectors are retained separately. A pair can be accepted by one, both, or neither. Their scores answer different questions and are not directly interchangeable. Additional detections measure additional coverage, not automatically better accuracy.

### 14.2 What counts as a co-presence observation?

The same five-minute filtered device states are used. Within each half-hour and AP, a pair must share at least three known bins at that AP. Those shared bins become a qualifying co-presence observation. Unknown states never supply evidence of co-presence. The 15-minute quantity is a bin equivalent and need not describe one uninterrupted physical meeting.

All qualifying pair observations are retained, including relationships that fail the final recurrence criteria. This allows repeated evidence to accumulate without requiring an earlier group label. Devices with usable intervals but no known filtered states also remain in the observation layer.

### 14.3 How is a recurring relationship assigned?

The default history contains the current calendar week and the preceding two calendar weeks. For each pair appearing together in the current week, three similarities are evaluated over that history:

1. **Spatial similarity:** the number of APs with qualifying shared presence divided by the number of APs visited by either device.
2. **Temporal similarity:** qualifying shared bins divided by the sum of each device's known bins minus those shared bins. Time observed apart therefore reduces this similarity.
3. **Social-context similarity:** Jaccard similarity between the devices' sets of other co-presence partners. The pair itself is excluded from those partner sets. Two empty sets contribute zero rather than inventing third-party evidence.

The relationship score is the mean of these three components. Acceptance requires at least three distinct days with qualifying co-presence, at least 45 shared binned minutes in total, and a score of at least 0.5. These are explicit, uncalibrated research thresholds. The component values, supporting days and duration, and history bounds accompany each accepted relationship.

An isolated pair can still qualify: identical stationary histories give spatial and temporal similarities of one and a social-context similarity of zero, yielding a score of two-thirds. A single encounter fails the distinct-day requirement. Additional time spent separately or at different APs can reduce the score below acceptance even if the pair meets repeatedly.

### 14.4 How does a recurring pair become a labeled group?

An accepted relationship is active only in current-week half-hours with qualifying shared presence. The all-pair grouping rule from section 6 is then applied independently to this detector's edges. A large cohort cannot be assembled solely through a chain of pair connections.

The standing and membership-change rules remain the same. Walking requires accepted handoff evidence from the movement detector for every member pair in the window. Consequently, stationary cohorts can receive standing labels without handoffs, while recurring groups with mixed observations may remain unclassified. Missing observations are still not dispersal.

Recurrence does not create a permanent social-group identity across weeks. Each week's group episodes remain distinct, while stable device and AP identities allow later analysis to investigate whether episodes correspond to a recurring cohort.

### 14.5 What is preserved for subsequent research?

The retained graph connects devices to AP observations over time, devices to other devices through supported pair relationships, and devices to group snapshots through membership. Temporal links connect adjacent snapshots and describe membership changes. Each interpretation retains its detector, parameters, evidence and observation diagnostics.

All valid interval fragments and complete filtered histories are kept, rather than only histories selected for presentation. This matters because a future method may detect a group among devices that the present method leaves isolated. Invalid observations remain available in the original CSV, with exclusion reasons counted in the dataset metadata.

Storage consists entirely of local compressed CSV and JSON files, partitioned by week. The methodological graph does not require a database: the saved identifiers and typed relationships define it. A later analysis can read only the weeks and relationship types it needs, or export a complete week as one JSON graph. The [local graph guide](LOCAL_GRAPH_GUIDE.md) documents the file format and commands.

### 14.6 Interpretation and evaluation limits

This analysis is retrospective. The recurrence score for an early-week snapshot can depend on observations later in that same week, although no subsequent week is included. A future forecasting experiment must recompute features using only the information available before its prediction time.

Repeating a timetable or sharing AP coverage does not establish social interaction. Scores are similarities rather than calibrated probabilities. Structural checks establish that saved groups have the required evidence and that graph references are consistent; they do not establish physical behavior or role accuracy. Independent observations and verified location semantics remain necessary to evaluate those interpretations.
