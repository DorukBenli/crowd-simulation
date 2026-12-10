# Group behavior output format (v4: final design, motif first)

This document defines:
- the form in which group extraction (`groups.py` and later versions) hands
  data to the simulation;
- the stages of the algorithm that produces that output.

The pipeline has been implemented from this document: `segments.py`,
`motifs.py`, `group_statistics.py`, `validate.py` and `behavior_profile.py`.
The exact implemented motif schema is in section 5.1. The behavior profile
schema is in [BEHAVIOR_PROFILE.md](BEHAVIOR_PROFILE.md). The affected fields
will be fixed once the questions in section 10 are settled.

Overview and figures: [GROUP_BEHAVIOR_README.md](GROUP_BEHAVIOR_README.md).

## 1. Goal and scope

- **We do not replay observed events.** We extract the recurring **group
  behavior structures** behind them. Doruk's binder will bind these structures
  in a new environment.
- **We do not extract a social friendship network.** We extract **group
  behavior that happens over time**.
- **Our claim covers co-presence statistics only.** Being seen together at AP
  level does not verify conversation, friendship or intent.
- **Scope decision:**
  - The technical contribution of the paper is behavior retargeting and
    constrained binding. Developing a new crowd behavior generation model is
    outside that contribution.
  - So the first stage produces the simplest data-driven, transferable
    representation: **group motifs**.
  - A factored generative model (`group-model.json`) is **deferred**. It will
    be added only if the criterion in section 8 is met.
  - The size-conditioned behavior profile (`group-behavior-profile.json`) is
    a set of empirical distributions over the same instances, not a fitted
    model. It supports characterisation and step-by-step use; see section 3.

## 2. Why motif first?

The research plan uses motifs on the individual side, and the binder works
with templates:

- **WI-3: individual motifs.**
  - Sequences of 2–4 stops, keyed by "slot pattern + place type".
  - Up to 128 joint samples are stored per motif.
  - Samples are resampled as whole vectors.
- **WI-5: the binder.**
  - Runs beam search over templates, then solves an integer program with
    HiGHS that includes a "source template mixture" term.
  - The plan also has an item "assign the members of a shared group event
    together".

The binder does not sample sequentially from a distribution. It chooses among
empirical templates and binds them to new places. A group motif fits this
structure directly: it acts as **a template with k roles**.

| | Motif-based (chosen) | Generative | Hybrid |
|---|---|---|---|
| Fit to the plan | The group counterpart of WI-3: same key, same joint-sample logic, same WI-1 support floor | Not in the plan; brings a new model and validation burden | The motif part fits; the model part is extra work |
| Fit to the binder | Direct: a multi-role template | Needs a sampling stage in front of the binder; the template mixture term loses its meaning | The motif part fits directly |
| What it keeps | The relations between place order, membership structure and durations | Separate conditional distributions; dependence across a sequence is lost | Both |
| What it cannot do | Cannot produce unseen combinations. Sparse long sequences cannot pass the support floor. | – | – |
| Extra work | Motif mining, rates, multi-role binding in the binder | Six components, backoff, a sampler, a new binder stage | The sum of both |

## 3. Outputs

| File | Role | Holds identities? | Committed | Stage |
|---|---|---|---|---|
| `group-motifs.json` | **Simulation input.** Recurring abstract group sequences, membership structure, rates and joint timing samples. | No | Not yet (provisional) | 1 |
| `group-behavior-profile.json` | **Characterisation and step-by-step input.** Next-event, dwell, size-transition and rate distributions by group size, place type and context. | No | Not yet (provisional) | 1 |
| `group-statistics.json` | **Evaluation reference and first-order ablation input.** Group size, lifetime, participation share, sequence frequencies, motif coverage, group-level OD table (`group_od`). | No | Not yet (provisional) | 1 |
| `group-instances.jsonl.gz` | **Local analysis and evaluation only.** Detailed events extracted from real data. Not a simulation input. | Anonymous numbers, but of real people | Never | 1 |
| `group-model.json` | Formation, size, dwell, transition, membership and after-group distributions | No | – | **Deferred** (section 8) |

## 4. Existing interfaces

| Interface | Where | Unit | Relation |
|---|---|---|---|
| Individual motif `empirical_movement_pattern` | `social-behavior-library/social_behaviors/pattern_assets.py` | minutes | The group motif follows the same contract: slots, joint samples, hour and day histograms, support, provenance, limitations. |
| Scene programme `stays` (`agent_id, region_id, planned_start_s, stay_s`) | `crowd_simulation/retarget/README.md` | seconds, Monday 00:00 = 0 | Group motifs bound by the binder expand into these rows. |
| Old social library `fit_graph` | `social_behaviors/evidence.py` | 2-hour slices | Replaced by group motifs. `groups.as_found` still produces the old schema for backward compatibility. |
| Group binder (G2) | `crowd_simulation/retarget/group_binding.py` | minutes, 30-min window | Takes events of the old detectors (`events-<week>.jsonl`: roster, window, `anchor_place`), copies the source day's roster and binds the members to a shared region. Does not read group motifs. The input form for WI-5 multi-role binding has to be settled. |

## 5. `group-motifs.json`

Places are given by their **function type** from the place table:
`classroom`, `library`, `cafe`, `office`, `residence`, `circulation`,
`unknown`. A motif never holds an AP name, room code, device id or individual
motif id.

The original design keyed a motif on four components (the implemented key is
in section 5.1):
- slot pattern (repeated places such as `L0 → L1 → L0` are kept);
- the place type of every slot;
- the **exact** group size of every segment;
- the sequence of membership events.

Length is 1–4 segments. Single-segment motifs exist too: arriving together,
sitting in a cafe and leaving together is also group behavior.

```json
{
  "schema_version": 1,
  "kind": "empirical_group_motif",
  "id": "gmotif-3f9a0c1d2e4b5a69",
  "key": {
    "slots": ["L0", "L1", "L2"],
    "place_types": ["classroom", "cafe", "library"],
    "sizes": [3, 3, 2],
    "events": ["form:arrive_together", "move_together", "leave", "move_together", "end"]
  },
  "roles": ["m0", "m1", "m2"],
  "segments": [
    {"slot": "L0", "place_type": "classroom", "label": "scheduled", "present": ["m0", "m1", "m2"]},
    {"slot": "L1", "place_type": "cafe", "label": "coordinated", "present": ["m0", "m1", "m2"]},
    {"slot": "L2", "place_type": "library", "label": "coordinated", "present": ["m0", "m1"]}
  ],
  "membership": [
    {"type": "leave", "after_segment": 1, "roles": ["m2"]}
  ],
  "member_context": {
    "before": {"m0": "same_as_group", "m1": "same_as_group", "m2": "same_as_group"},
    "after_type_histogram": {"m2": {"residence": 4, "unknown": 6, "classroom": 2}}
  },
  "context": {
    "starts_after": "scheduled_event_end",
    "start_hour_histogram": {"12": 14, "13": 9, "15": 6},
    "weekday_histogram": {"0": 7, "1": 8, "2": 5, "3": 6, "4": 3}
  },
  "rate": {
    "per_100_device_hours": 0.0,
    "exposure": {"place_type": "classroom", "hour_band": "12-15", "day_type": "weekday",
                 "device_hours": 0},
    "observed_formations": 0
  },
  "samples": [
    {"start_minute_of_week": 2160, "segment_minutes": [70, 35, 60],
     "leave_minute": [null, 30, null], "gap_minutes": [5, 10],
     "censor": {"start": false, "segments": [false, false, true]}}
  ],
  "support": {"occurrences": 29, "distinct_rosters": 23, "distinct_devices": 61, "distinct_dates": 9},
  "timing": {"units": "minutes", "resolution_minutes": 10,
             "meaning": "observed_AP_co_association_proxy",
             "sampling": "whole vectors; at most 128 per motif; one per roster-day"},
  "provenance": {"detector": "groups.py", "variant": "v4", "train_weeks": ["2016-10-24", "2016-10-31"],
                 "place_map_sha256": "…", "code_sha256": "…"},
  "limitations": [
    "Co-presence at AP level; social interaction is not verified.",
    "Logging was polled about every 10 minutes; sub-10-minute timing is not signal.",
    "Censored segments are lower bounds; unobserved ends are not dissolutions.",
    "Location binding and travel times in a new environment are authored by the binder."
  ]
}
```

| Field | Meaning |
|---|---|
| `roles` | Anonymous member roles within an event. Not a person's identity. |
| `segments[].present` | The roles present in that segment. Group size is read from here. |
| `segments[].label` | `scheduled` or `coordinated` (section 7.5). |
| `membership` | `join`, `leave`, `split`, `merge`. Their timing is in the samples (`leave_minute`). |
| `member_context` | Where members came from before the group, and which place type they went to after leaving. Only place-type context, not an individual motif id (section 9). |
| `rate` | Basis for how many instances to bind in the target environment (section 7.1). |
| `samples` | Joint timing samples stored as whole vectors: start time, segment durations, leave time, gaps between segments and censor flags. The binder chooses one sample as a whole, so the relations between durations, size and start time are kept. |
| `support` | Same floor as WI-1: at least 20 roster-days, 5 distinct devices and 3 distinct days. Motifs below the floor are not exported. |

### 5.1 Implemented schema (motif schema 2)

The motif written by `motifs.py` differs from the example above as follows;
this is the authoritative form.

- **Roles and presence (`segments[].present`).**
  - In every window, roles are put in canonical order by presence pattern,
    those present early first.
  - Roles with the same pattern are interchangeable. So in every sample of a
    motif the "leaver" is the same role (for example `r2`).
- **Membership events (`membership`).**
  - Form: `{"type": "leave" | "join" | "move_together", "between_segments":
    [k-1, k], "roles": [...]}`.
  - They are derived from the presence lists, so size, roles and events agree
    by definition.
  - Raw join / leave events in the middle of a segment that do not change
    presence are not used, only counted. The behavior profile keeps them:
    see [BEHAVIOR_PROFILE.md](BEHAVIOR_PROFILE.md).
- **Two key modes.**
  - `detailed`: slots, place types, presence, sizes and the event sequence,
    including start and end markers.
  - `structural`: slots, place types and presence only. The start markers
    (`form:meet`, `form:arrive_together`, `form:unobserved`, `continuing`)
    and end markers are kept in the motif as histograms (`start_markers`,
    `end_markers`).
- **Two rates (`rates`).** Both have the same denominator: device-hours of
  all devices at the first place type, in the same hour band and day type.
  - `formation`: the number of groups that **start** with this motif and
    whose formation was observed. `null` if the motif never starts a group.
    The binder uses it for "how many groups should I create?".
  - `occurrence`: every occurrence with an observed start, including those
    inside longer groups. The binder uses it for "how often is this
    structure seen?".
- **The default key is `structural`.** The detailed key splits one structure
  by start / end kind and pushes long motifs below the support floor:
  held-out multi-segment coverage is 0.70 with the detailed key against 0.93
  with the structural key.
- **Support** also includes `observed_formations`.

## 6. `group-statistics.json`

This is the evaluation reference. It is computed the same way, with **the same
detector**, on the real and the simulated side. The simulated side's chain
is: `stays` → synthetic Wi-Fi sessions (including 10-minute logging) →
`groups.py`.

| Statistic | Definition |
|---|---|
| `size_at_formation` | Size of groups whose start was observed, counted as the roles present in at least half of the first segment (exact integer, 6+ apart). This is not the founding roster; `behavior_profile.py` reports that as `initial_size` (reconciliation in [BEHAVIOR_PROFILE.md](BEHAVIOR_PROFILE.md)). |
| `lifetime` | Censored lifetime quartiles, Kaplan–Meier |
| `formation_rate` | Formations per 100 device-hours, per place type × hour band × day type |
| `participation` | Share of present device-hours spent inside a group, per place type × hour band |
| `transitions` | Place type groups move to together, dissolution and unobserved end |
| `membership_change` | Leaves and joins per member-hour at risk (section 7.2) |
| `sequence_frequencies` | Frequency distribution of motif keys, compared between real and simulated sides with JSD |
| `motif_coverage` | Coverage, separately: any window, single-segment, multi-segment (in events with ≥ 2 segments) and the whole event (`full_sequence`). Single-segment motifs cover nearly everything, so the decision criterion is multi-segment and full-sequence coverage. |
| `class_shares` | Passive / scheduled / coordinated shares of episodes (for auditing) |
| `group_od` | Group-level origin–destination table (6.1) |

Every metric is read divided by its week-to-week variability (the
normalisation of E1).

### 6.1 `group_od`: group-level origin–destination table

CrowdMirage-style flow matrices say "40 people went from the classroom to the
cafe" but not in how many groups. `group_od` fills that gap. Its source is
**two consecutive segments** of group events, so it is a first-order summary
of the motifs, not a separate model.

```json
{
  "origin_type": "classroom",
  "destination_type": "cafe",
  "context": {"hour_band": "12-15", "day_type": "weekday", "after_scheduled_event": true},
  "group_size": {"2": 0.0, "3": 0.0, "4": 0.0, "5": 0.0, "6+": 0.0},
  "shared_dwell_minutes": {"p25": 0, "median": 0, "p75": 0, "censored_share": 0.0},
  "continuation": {"moves_on_together": 0.0, "dissolves": 0.0, "unobserved_end": 0.0},
  "rate_per_100_device_hours": 0.0,
  "support": {"transitions": 0, "distinct_rosters": 0, "distinct_dates": 0}
}
```

It has two uses:
1. **Evaluation:** flows split by group size are compared between real and
   simulated sides.
2. **First-order ablation:** a chain sampled from this table produces a
   motif-free, group-aware scene (section 13).

Fields:
- `group_size` is the **exact** size of the group leaving the origin segment.
- `continuation` gives what happens after the destination segment. An
  unobserved end is not counted as a dissolution.
- The support floor is the same as for motifs.

## 7. Definitions

### 7.1 Formation exposure

- **Numerator:** the motif's instances whose **formation was observed** in a
  context (place type × hour band × day type of the first segment's place and
  start time).
- **Denominator:** the presence time of **all** devices in the same context
  (device-hours), non-grouped devices included. Its source is the occupancy
  table written by `episodes.py`.
- **Removed from the denominator:** times at which a formation cannot be
  observed, that is the week edge and intervals where the device is not
  seen.
- **Transfer to the target environment:** expected instances = rate × the
  agent-hours of the same context in the target scene.
- **Implementation:**
  - `groups.py --exposure` writes weekly exposure as place type × day type ×
    hour.
  - `motifs.py --exposure` sums it into hour bands (a priori 00–06, 06–09,
    09–12, 12–15, 15–18, 18–24) and fills each motif's `rate`.
- **Device versus person:** device-hours are not person-hours. Consistency
  comes from measuring the simulated side through synthetic logs too.
- **Behavior profile:** `behavior_profile.py` uses *non-grouped*
  device-hours (all device-hours minus those inside group spells) for its
  formation and join rates, because a device already in a group cannot form
  or join one.

### 7.2 Membership hazard denominator

- **Denominator:** member-hours at risk. The time every member spends in the
  group while the group exists and is observable. Time after censoring and
  intervals in which the member is not seen are removed.
- **In motifs:** there is **no** separate hazard parameter. Who leaves is in
  the motif's structure, and when they leave is in the samples.
- **Where it is used:** only in `group-statistics.json`
  (`membership_change`) for evaluation, and later if a model is added.

### 7.3 Censoring

| Kind | When | How it is handled |
|---|---|---|
| Left | Formation not observed: the group is first seen at the start of the week or after an interval of invisibility | Not counted in the formation rate. The sample can stay in a motif with `censor.start = true`. |
| Right | End not observed: week edge or members becoming invisible | Not counted as dissolution. The segment duration is a lower bound. Statistics use Kaplan–Meier. |
| Interval | 10-minute logging | Timing below 10 minutes is not signal. Samples are kept at 10-minute resolution. |

Every sample carries its own censor flag for every segment (as in WI-3).

### 7.4 Exact group size

- **In the key:** size is an **integer sequence** in the motif key (for
  example 3, 3, 2). No bands are used. Sizes 6 and above share one key value;
  the exact size is kept in the samples.
- **In sampling:** size is not sampled separately. Motif and sample are
  chosen together, so the relation of size to duration and time is kept.

### 7.5 Scheduled versus coordinated

The label is given at the level of a **group segment**, not an episode:

| Label | Rule |
|---|---|
| `scheduled` | The segment lies inside the place and time of a cohort event; all members attend that event; there is no coordination evidence outside the event. |
| `coordinated` | There is coordination evidence outside the event: arriving together from the same place, leaving together to the same place, moving together beyond what crowding explains, or co-presence repeated at different places or times. |
| Mixed | Friends from the same lecture go to a cafe together: the lecture segment is `scheduled`, the cafe segment `coordinated`. The motif's context is `starts_after: scheduled_event_end`. |
| Not counted as a group | A single shared move inside a crowd flow is not coordination on its own. A long stay together without coordination evidence (`passive`) produces no group motif; it is only counted in `class_shares`. |

**Scope rule:** a motif without at least one `coordinated` segment is not
exported. Purely scheduled collective movement can already be produced by the
timetable (B4).

This rule must be written down explicitly. The v0-A result showed that the
current cohort discount does no measurable work.

## 8. Criterion for adding a generative model

The model is added if one of these is **measured**:

1. **Low coverage.** On a held-out week, **multi-segment** or
   **full-sequence** coverage is below 70%. Any-window coverage is not a
   criterion, because single-segment motifs push it to about 99%.
2. **Large distribution gap.** In a simulation with motifs only, group-size
   or lifetime W1 stays above the week-to-week noise floor.

Even then the model does not replace the motifs. It completes the part
motifs cannot represent (hybrid). Until then the comparison with a
first-order representation is made with the `group_od` chain (section 13).

So "motif or transition?" can be answered experimentally without writing a
full model. The threshold values (70%, the noise floor) are a priori
proposals and must be fixed before the experiment.

## 9. An open conflict with the research plan

The WI-3 section of the plan (`behaviour-retargeting-todo.md`, line 73) asks
that every group event carry "roster, time window, anchor place and **the
members' motif references**". We prefer not to bind to specific individual
motif ids.

Proposed compromise:
- The group motif keeps only the members' **place-type context** before and
  after the group (`member_context`).
- The binder decides which individual motif to use. It chooses among motifs
  that have a slot overlapping the group segment.

This split must be settled.

## 10. To settle with Doruk

1. **Multi-role binding.** G2 can bind one roster to a shared region. Can it
   be extended to bind the k roles of a group motif to chosen agents (instead
   of the source roster), and its slots to regions?
2. **Place level.** Does the binder take types or regions? The plan says 42
   regions; our table has 603 room-level places.
3. **Link to individual motifs.** Does the compromise in section 9 fit the
   binder? Does a group motif take over its members' individual programme for
   that time slice?
4. **Rates and template mixture.** Can the "source template mixture" term of
   the integer program also cover the rates of group motifs?
5. **Units and hour bands.** Motifs use minutes, `stays` uses seconds. Hour
   bands must match the individual motifs.
6. **Synthetic logs.** Who owns the `stays` → Wi-Fi session conversion
   (including 10-minute logging)? Running the same detector on both sides
   depends on it.

## 11. Known risks

- **The model is only as good as the detector.** v0 is too generous on real
  data (about 37 companions per device). On a real week only about 12% of
  episodes have strong coordination evidence. Motifs extracted without
  classification (v4) would be inflated.
- **Sparsity.** Long motifs may not pass the support floor. This is tracked
  with multi-segment and full-sequence coverage; if the detailed key is
  sparse, the structural key is used.
- **10-minute logging.** Formation kind and synchrony are measured coarsely.
- **Place type table.** Transferability depends on the correctness of the
  types. At Sabancı, 164 APs are `unknown`.
- **Split / merge events.** They come from tracking flags. The behavior
  profile flags them as unvalidated until the controlled benchmark checks
  them.

## 12. Algorithm stages

Existing stages are kept. v0 does not change; the new classification is a
separate variant (v4).

| Stage | What it does | Output | Status |
|---|---|---|---|
| **A. Episodes** | `episodes.py`: pair co-presence, arrival and departure context, occupancy table | episodes, occupancy | Done |
| **B. Classification (v4)** | Labels every episode `passive`, `scheduled` or `coordinated`. Coordination evidence is weighted by crowding: one shared move in a crowd flow is not enough. A recurrence bonus is given only for co-presence at different places or times (v4; v4-direct drops it). | labelled episodes | Done |
| **C. Group assembly and tracking** | Density rule and Jaccard tracking in `groups.py`. Input: only pairs with coordination evidence. | group tracks | Done |
| **D. Segmentation** | Cuts every track into place segments: roles, exact size, membership events, censor flags. Segment labels follow section 7.5. | segmented events → `group-instances` | Done |
| **E. Motif mining** | Takes windows of 1–4 segments and their motif key. Rules: at least one `coordinated` segment, the WI-1 support floor, one sample per roster-day, at most 128 samples per motif. | `group-motifs.json` | Done |
| **F. Rates** | Observed formations / all device-hours in the same context (section 7.1) | `rate` in motifs | Done |
| **G. Statistics** | Statistics of section 6, `group_od` and motif coverage | `group-statistics.json` | Done |
| **H. Validation** | The three checks below | report | Done |
| **I. Behavior profile** | Spells, next event, dwell, size transitions and rates by size, place type and context | `group-behavior-profile.json` | Done |

Checks of stage H:
1. **Planted benchmark.** v4 is compared with v0. Flexible friends must be
   found; cafe strangers and lecture strangers must not be grouped. The
   acceptance volume is reported. The controlled population benchmark (Task
   B) extends this.
2. **Real-week sanity check.** Class shares, acceptance volume and
   companions per device (diagnostic only, not an output).
3. **Held-out week.** Stability of motif coverage and sequence frequencies.
   This is the group counterpart of the motif stability curve in E2.

**Order:** B → H.1 and H.2 → C–G → H.3 → I. If B does not hold, every later
stage works on inflated data.

## 13. Next experiment: group ablation (part of E1, not now)

Three conditions are produced with the same scene, the same individual
motifs and the same binder:

| Condition | Group information |
|---|---|
| No groups | None; individual motifs only. |
| Group-OD chain | First-order representation: an origin → destination → continuation chain sampled from `group_od`. |
| Group motifs | The proposed representation: `group-motifs.json`. |

**Comparison metrics** (all read divided by the week-to-week noise floor):
- sequence JSD;
- group-size W1;
- lifetime W1;
- OD difference split by group size;
- individual metrics (motif shape, dwell, occupancy).

**Expected reading:**
- The gap between no groups and the group conditions shows what group
  information adds to the simulation.
- The gap between the group-OD chain and the motifs shows the value of
  keeping long group sequences. If it is below the noise floor, the
  first-order representation is enough.
