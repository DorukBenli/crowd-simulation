# Wi-Fi group graph: meaning, methodology, and results

Report date: **22 October 2026**. This report describes the completed full-dataset analysis and the methods actually implemented.

The project converts Wi-Fi connection records into a **graph of observed associations and inferred group episodes over time**. It uses two separate methods: the original **movement detector**, which requires coordinated access-point changes, and the added **recurring co-presence detector**, which can identify repeated stationary associations without those changes. Both outputs and their supporting observations are saved locally for later analysis.

## 1. One graph focused on behavior

**The behavior output is one directed graph with one node type: a group snapshot.** Devices and access points are attributes of these nodes, not additional nodes in this graph.

| Graph element | Meaning | Saved information |
| --- | --- | --- |
| **Node: group snapshot** | One inferred group roster during one 30-minute window | Member device IDs, start/end time, standing/walking/unclassified label, AP anchor when supported, detector, relationship score, observation diagnostics |
| **Edge: temporal relationship** | A recorded relationship between group snapshots in adjacent windows | Continuation, membership change, merging, or dispersing; added/removed members and supporting evidence |

```mermaid
flowchart LR
    G1["08:00: A, B; standing"] -->|"merging, if supported"| G2["08:30: A, B, C; standing"]
    G2 -->|continuation| G3["09:00: A, B, C; walking"]
```

This is an illustration. A membership change alone does not establish approach or departure. A continuation edge means the roster is unchanged; its behavior label can change. The operational rules are in section 2.6.

Read [output/behavior-graph.json](output/behavior-graph.json) for the recurrence detector's full-semester behavior graph. It has `nodes` and `edges` arrays, one method, provenance, parameters, and taxonomy. The [behavior exporter](export_behavior_graph.py) also supports movement or a selected week:

```powershell
python implementation/crowd-simulation-group-graph/export_behavior_graph.py --method recurrence --output implementation/crowd-simulation-group-graph/output/my-behavior-graph.json
```

The export selects **one detector at a time**. It does not merge movement and recurrence detections, recompute labels, or claim better detection accuracy. Both methods can produce this same simple output schema.

### What happened to the other graph layers?

The complete evidence dataset remains in `output/full-graph/`. It stores device and AP catalogs, connection intervals, filtered histories, candidate co-presence, accepted pair relationships, snapshots, and temporal events. These are linked records supporting detection and audit. Their shared identifiers allow graph views, but they do not all have to be presented in the behavior graph.

Thus, **one behavior graph is the analysis output; supporting records are the evidence used to build it**. The earlier version of this report described every evidence relationship together under ?graph,? obscuring this distinction. See [the storage guide](LOCAL_GRAPH_GUIDE.md) when those details are needed.

### What the graph establishes

A track connects sufficiently similar snapshots in consecutive half-hours within one week. It is an episode identifier; tracks restart across gaps and week boundaries. The behavior graph can therefore have many disconnected components while remaining one graph.

Device IDs represent devices, not verified distinct people. APs do not establish exact positions or room boundaries. Snapshot scores summarize supporting pair relationships; they are not calibrated probabilities that a behavior label is correct. An unclassified node preserves uncertainty. Campus roles and semantic activities are not assigned.

A future encoder or LLM-based detector can write the same node/edge schema. It still needs observations as input and independent evaluation. [The model exploration](../../research/wifi-behavior-graph-models.md) separates the implemented graph export from proposed learned detection.

## 2. What is the methodology, and how do we extract group behavior?

### 2.1 Overall process

The sequence is:

**Connection intervals → filtered device histories → pair evidence → accepted relationships → half-hour group snapshots → behavior labels and temporal events.**

The two detectors share the same cleaned histories, group-construction rule, and behavior definitions. They differ in the evidence needed to accept a device-pair relationship. They run independently rather than combining all their edges into one group detector.

This is a rule-based, retrospective analysis. No neural network or LLM is trained to assign these labels.

### 2.2 Prepare the observations

Each source row provides an AP, device identifier, connection time, and disconnection time, alongside fields such as operating system and traffic rate. The detectors use the device, AP, and interval; they do not use the operating-system or traffic-rate fields.

The preparation procedure is:

1. **Check the interval.** Exclude unusable disconnection times, nonpositive durations, and sessions longer than the configured maximum of 24 hours. Count the exclusion reasons.
2. **Partition by calendar week.** A session crossing a week boundary is saved as a clipped fragment in each affected week, retaining the original endpoints and source-row reference.
3. **Retain the valid evidence.** Save all valid interval fragments, including duplicates. For inference, merge overlapping same-AP coverage so repeated records do not multiply presence time.
4. **Construct five-minute states.** A device receives an AP state when that AP supplies at least three minutes of coverage in the bin and there is no simultaneous conflicting AP association. Any such conflict makes the affected bin unknown.
5. **Suppress brief runs.** A run lasting only one five-minute bin is changed to unknown. Retained AP runs therefore span at least two consecutive bins.

Unknown means insufficient or conflicting observation. It does not mean the device left campus or its owner left a group. The procedure does not fill unknown intervals with assumed locations.

Subsequent shared durations count retained five-minute bins. Thus, **15 shared binned minutes means three matching bins**, not necessarily an uninterrupted, directly observed 15-minute meeting. Timestamps retain the recorded clock; their timezone has not been independently established.

### 2.3 Method A: accept relationships through coordinated movement

The movement detector asks: **do these devices repeatedly change between the same APs at approximately the same time, and also spend enough observed time together?**

A candidate handoff connects different stable AP runs separated by no more than two unknown bins. Two devices have a matched handoff when they follow the same directed transition, such as AP-X → AP-Y, within one five-minute bin of each other on the same day. Matches are one-to-one for each pair and route.

For each candidate pair and day, calculate:

| Quantity | Definition |
| --- | --- |
| **Overlap** | Same-AP bins divided by bins where both devices have a known state |
| **Synchrony** | Twice the matched-handoff count divided by the sum of the devices' handoff counts |
| **Movement score** | The mean of overlap and synchrony |

A day supports the pair only if **all** of these conditions hold:

- At least **two matched handoffs**.
- At least **15 shared binned minutes**.
- Overlap of at least **0.4**.
- Movement score of at least **0.5**.

On a supported day, the pair edge is active in half-hours containing at least three same-AP bins. For this detector, these matching bins may be distributed across APs as the pair moves.

An accepted pair can therefore form a standing group during a stationary phase, even though coordinated movement elsewhere that day was necessary to accept the relationship. A purely stationary pair with no qualifying handoffs cannot enter through this method.

### 2.4 Method B: accept relationships through recurring co-presence

The added detector asks: **do these devices repeatedly appear together, with sufficiently similar observed locations, time, and surrounding participants?**

First, consider devices sharing an AP within a 30-minute window. A qualifying pair must share at least three of the same five-minute bins **at that AP**. These observations are saved before the recurrence decision, so evidence can accumulate even if the pair was previously rejected.

For pairs observed together in the current week, combine evidence from the **current calendar week and the previous two calendar weeks**, where available. Empty weeks still occupy part of this horizon. Three similarities are calculated:

| Component | Calculation | Interpretation |
| --- | --- | --- |
| **Spatial** | Number of APs with qualifying shared presence ÷ number of APs visited by either device | How much of their observed location repertoire is shared |
| **Temporal** | Qualifying shared bins ÷ (known bins of A + known bins of B − qualifying shared bins) | How much of their combined observed time supports being together |
| **Social context** | Shared other co-presence partners ÷ all other co-presence partners of either device | How similar their surrounding observed participants are |

For social context, exclude A and B from each other's partner sets. If neither has another partner, this component is zero. These partners come from qualifying co-presence observations, not only accepted group relationships. “Social” here describes a network feature, not confirmed social interaction.

The **recurrence score is the mean of these three components**. Acceptance requires all of the following:

- Qualifying co-presence on at least **three distinct days**.
- At least **45 shared binned minutes** across the history.
- Recurrence score of at least **0.5**.

Time observed alone or elsewhere contributes to the temporal denominator and can reduce similarity. Repeated encounters therefore do not automatically pass. Conversely, an isolated pair with identical stationary histories can pass with spatial and temporal scores of one and a social-context score of zero: its mean is two-thirds.

An accepted edge is active only in current-week half-hours with qualifying co-presence. Historical recurrence does not imply that the pair is together continuously. The three-day rule also does not require meetings at the same clock time or on the same weekday: this detector does not yet extract a timetable.

Candidate generation compares devices within AP/window buckets, avoiding a campus-wide comparison of every device with every other device. No occupancy cap, sampling, or top-k truncation is used. A crowded AP can still require many pair comparisons.

### 2.5 Turn accepted pairs into groups

For each half-hour and each detector separately, begin with its active accepted edges. Merge candidate sets only when **every pair of members has an active accepted relationship**. Edges with higher scores are considered first, with deterministic tie-breaking.

For example, A–B and B–C alone cannot form the three-member group {A, B, C}; A–C must also pass. This prevents a chain of relationships from joining an entire busy AP into one group.

The result is a greedy partition into groups of at least two devices. Within one detector/window, a device is assigned to at most one output group. This does not enumerate every possible overlapping group, and strong pair requirements can fragment a larger real-world cohort when observations are missing.

Every group becomes a **snapshot**. Its score is the weakest accepted pair score in its roster. Pair support within the same half-hour does not by itself guarantee that every member was simultaneously present; the standing rule below additionally checks common bins across the entire group.

### 2.6 Assign behavior labels and temporal events

Behavior is assigned after constructing the group. Snapshot categories and between-snapshot events are different outputs.

| Assignment | Operational evidence required |
| --- | --- |
| **Walking gathering** | Every member pair has accepted matched-handoff evidence in the current half-hour. Recurrence groups use the movement detector's evidence for this check. |
| **Standing gathering** | Every member shares one common AP in at least three bins, and all known states of every member in that half-hour are at that AP. |
| **Unclassified** | The group passes relationship/grouping requirements but neither behavior rule is satisfied. |
| **Continuation** | Linked snapshots in adjacent windows have the same roster. |
| **Merging** | The earlier roster is a strict subset of the later roster, and every added device was observed away from the later snapshot's AP anchor for at least three bins in the previous window. |
| **Dispersing** | The later roster is a strict subset of the earlier roster, and every removed device is observed away from the earlier snapshot's AP anchor for at least three bins in the current window. |
| **Membership change** | Adjacent snapshots share at least two members but do not satisfy the continuation, merging, or dispersing rule. |

Walking is checked before standing. AP changes are movement proxies; no physical walking speed or route geometry is measured. “Merging” can mean participants joining an existing roster, not necessarily two independently detected groups combining. Disappearance alone does not qualify as dispersal.

Temporal links require at least two shared members. Reusing a track ID additionally requires a best available predecessor with roster Jaccard similarity of at least 0.5: shared members divided by all members in either roster. Links can record other qualifying predecessor relationships as well, so links and track IDs serve different purposes.

### 2.7 What is different from the other approach?

**Compared with the original movement method**, the added method changes the relationship evidence, while preserving the shared observation and grouping framework:

| Aspect | Original movement detector | Added recurring co-presence detector |
| --- | --- | --- |
| Main question | Do devices move together and share observed time? | Do devices repeatedly share presence and context? |
| Evidence horizon | A full day, evaluated within each week | Current week plus two previous calendar weeks |
| Coordinated AP changes | Required to accept a pair | Not required to accept a pair |
| Minimum repeat evidence | Two matched handoffs in a supported day | Co-presence on three distinct days |
| Purely stationary relationships | Missed without qualifying movement | Can be accepted |
| Main limitation | Misses stationary-only cohorts; roaming may resemble movement | Similar routines and crowded APs may resemble social association; strict scoring can miss genuine groups |

**Compared with an occupancy-only approach**, the project does more than count devices at an AP. It retains device-level evidence, screens relationships, constructs rosters, and follows membership changes. Occupancy can describe a busy location without establishing any of these pair relationships.

**Compared with W4-Groups**, the recurrence detector adopts the general idea of combining co-occurrence with longer-term spatial, temporal, and social similarity. The published method uses richer recurrence/variability features, session-based locations, recursive connected-component construction, and duration-dependent group acceptance. It can also use location semantics to describe activities. Our implementation uses categorical APs, simplified similarities, explicit repeat-day gates, fixed half-hours, and an all-pair grouping requirement. It does not implement the paper's semantic activity mapping. See [W4-Groups, particularly sections 3.2–3.3](https://arxiv.org/html/2312.15041v2).

This is therefore an **adaptation, not an exact reproduction or a demonstrated improvement over W4-Groups**. No benchmark here establishes state-of-the-art accuracy or a novel group-detection algorithm.

The other completed change is **full retention**. The previous compact batch report retained aggregate results and selected examples. The current local dataset retains all valid interval fragments, filtered histories, qualifying co-presence evidence, accepted pair relationships, snapshots, and temporal events. This makes the output reusable for subsequent research.

## 3. Overall results

### 3.1 Data coverage

The completed run processed the entire source CSV. The row count is the number of input records, not a sum of repeated weekly scans.

| Measure | Result |
| --- | ---: |
| Source data rows, excluding the header | **9,036,763** |
| Valid interval rows | **8,819,653** |
| Excluded interval rows | **217,110** |
| Saved valid interval fragments after week-boundary splitting | **8,862,809** |
| Calendar-week partitions | **22** |
| Device identifiers in the catalog | **68,114** |
| Access points in the catalog | **613** |
| Qualifying co-presence pair/week records retained | **22,049,524** |
| Compressed dataset size, excluding source CSV and standalone export | **Approximately 1.01 GB** |

Partitions run from the week beginning **22 August 2016** through the week beginning **16 January 2017**, including empty and partial weeks. Exclusions comprise 213,592 missing/invalid disconnection times, 3,155 overlong intervals, and 363 nonpositive intervals.

Interval fragments can outnumber valid input rows because a boundary-crossing session contributes to more than one week. Likewise, 22 million co-presence records are derived pair/week evidence, not additional source rows and not 22 million accepted groups. A busy AP generates many candidate pairs.

Coverage and parameter evidence: [staging record](output/full-graph/staging.json), [dataset manifest](output/full-graph/manifest.json), and [saved comparison](output/full-graph/comparison.json).

### 3.2 Group and behavior results

| Measure | Movement detector | Recurring co-presence detector |
| --- | ---: | ---: |
| Accepted pair/week edges | 23,809 | 433 |
| Group snapshots | **174,991** | **8,289** |
| Contiguous within-week tracks | 30,225 | 1,087 |
| Standing-gathering snapshots | 115,332 | 7,308 |
| Walking-gathering snapshots | 33,028 | 187 |
| Unclassified snapshots | 26,631 | 794 |
| Snapshots with at least three devices | 7,649 | 541 |
| Largest group size | 12 | 6 |
| Distinct device IDs appearing in groups | 9,012 | 270 |
| Continuation links | 142,707 | 7,068 |
| Other membership-change links | 1,633 | 119 |
| Merging links | 298 | 8 |
| Dispersing links | 360 | 10 |

A snapshot is **one roster in one half-hour**. A group continuing for two hours can produce four snapshots. A pair/week edge can refer to the same two devices in several weeks. Tracks are episodes rather than semester-wide unique groups. These units must not be interpreted as counts of distinct people or verified social relationships.

Most snapshots contain two devices. Standing accounts for approximately **65.9%** of movement snapshots and **88.2%** of recurrence snapshots. The high stationary share is consistent with the additional detector's purpose, but it does not validate its labels.

Counts are taken from the [manifest totals](output/full-graph/manifest.json) and [comparison results](output/full-graph/comparison.json).

### 3.3 What did the added detector contribute?

The two methods produced **869 identical roster/window detections**. Recurrence produced **7,420 detections without an identical movement counterpart**, while movement produced 174,122 without an identical recurrence counterpart. Recurrence also included **14,527 device/window combinations** absent from the movement groups.

These numbers show that recurrence adds a different set of detections while covering substantially fewer devices overall. They do not establish that its detections are more accurate. Different rosters can also be subsets or alternative partitions of the same observed population, so the method totals should not be added as independent groups.

A checked example is snapshot `recurrence:2016-11-07:s000065`, covering **8 November 2016, 08:00–08:30**:

- Four devices share the same AP state in all six five-minute bins.
- All six pair relationships have qualifying co-presence on four or five days in the historical window.
- The group satisfies the standing rule using the saved device histories.
- This exact roster/window does not appear in the movement output.

This is evidence of a repeated stationary association. It does not independently identify a lecture, meeting, friendship, or role. The [checked example](output/full-graph/review-example.json) contains the roster, component scores, history bounds, and observation checks.

### 3.4 What has been verified, and what remains unresolved?

The new export's movement counts match the earlier full-dataset aggregate results in **all 22 weeks**. Full structural verification passed for **200 registered data files and 31,461,117 records**, checking file integrity, counts, references, observation coverage, co-presence support, group membership evidence, and temporal links. Five automated test scenarios also passed. These checks are recorded in [validation.json](output/full-graph/validation.json) and explained in [FULL_DATASET_RESULTS.md](FULL_DATASET_RESULTS.md).

Behavioral precision, recall, and role accuracy have **not** been measured against independently observed ground truth. The thresholds are explicit research choices, not calibrated probabilities. Neither method yet resolves shared device ownership, exact physical proximity, or whether repeated association reflects a shared schedule rather than social interaction.

The analysis is retrospective: movement screening uses the full day, and recurrence uses the full current week plus prior weeks. An early snapshot can depend on evidence recorded later that day or week. Prediction experiments must recompute features using only evidence available before the prediction time.

**The completed output is a reusable local evidence graph with group and behavior proxies.** It can support later cohort analysis, routine modeling, and simulation preparation. Campus roles, semantic activities, physical trajectories, and animation remain separate work; they are not already assigned by this run.

### 3.5 Where to read the saved output

| Artifact | Purpose |
| --- | --- |
| [Full graph manifest](output/full-graph/manifest.json) | Entry point for all 22 weeks, parameters, catalogs, and registered files |
| [November 7 recurrence graph](output/november-07-recurrence.json) | A self-contained example week with device states, APs, accepted pair edges, group snapshots, and temporal links |
| [Local graph guide](LOCAL_GRAPH_GUIDE.md) | How to read, filter, verify, and export the local files |
| [Detailed methodology guide](IMPLEMENTATION_GUIDE.md) | Extended reasoning and clearly marked proposals for future activity/role inference |

