# Group behavior extraction: handoff note

**Status.** Written 9 December 2026 and updated 11 December 2026. It now
covers:
- the v4 family;
- all stages A–I;
- the provisional motif library;
- the size-conditioned behavior profile.

The code is on the `group-behavior-motifs` branch. Generated files
(`output/`) stay local and are not tracked by git.

## 1. What we are doing, and why

The two old group detectors were **not changed** and remain as baselines:
- `build_graph.py`: movement;
- `recurrence_graph.py`: repeated co-presence.

The planted benchmark showed two problems:

- **The repeated co-presence detector** measures a similarity over the whole
  day.
  - It rejects local, repeated groups: the highest score of a planted group
    is 0.178 against a threshold of 0.5.
  - Yet it accepts about 2% of stranger pairs who attend the same lecture.
- **The movement detector** finds groups walking together, but it collapses
  under noise and misses groups that stay in one place.

**The new pipeline.**
- **What it measures.** Not whole-day similarity: how groups form, move
  together and dissolve during specific parts of the day.
- **What it outputs.** Group events and distributions for the simulation, not
  a person-by-person replay.
- **Labels.** Only what Wi-Fi can support: `co_dwelling` (being together) and
  `co_movement` (changing place together).
- **No social claims.** It makes no claim about social relations or intent.
  This matches section 4.5 of the paper draft: "we only produce co-presence
  statistics".
- **Thresholds.** All thresholds were set by hand in advance; there is no
  learned model.
- **Data used.** Tuning used the training weeks only. The test weeks of 14 and
  21 November were not touched.

Stages:

```
A  episodes.py   pair co-presence episodes, censoring, arrival / departure, place before / after
   cohorts.py    stay → shared event → weekly anchor → cohort
B  groups.py     (v4) a label per episode: coordinated / scheduled / passive
C  groups.py     5-minute group assembly → tracking (from coordinated episodes only in v4)
D  segments.py   group track → place segments, roles, membership events, censoring → group-instances (local)
E  motifs.py     recurring group motifs from segments                              → group-motifs.json
F  groups.py --exposure + motifs.py --exposure: motif rates (observed starts / device-hours)
G  group_statistics.py  evaluation statistics and group_od                         → group-statistics.json
H  validate.py   planted summary, real-week sanity check, leave-one-week-out held-out
I  behavior_profile.py  size-conditioned next event, dwell, transitions, rates     → group-behavior-profile.json
   place_map.py  AP → place table (the only place-specific input)
```

**Output format.** The format and its design reasons are in a separate
document: [GROUP_OUTPUT_FORMAT.md](GROUP_OUTPUT_FORMAT.md) (v4, final
design). In short:
- **Goal.** Not to replay observed events, but to extract the recurring group
  behavior structures behind them.
- **Files.**
  - `group-motifs.json` is the simulation input.
  - `group-behavior-profile.json` characterises behavior by group size.
  - `group-statistics.json` is the evaluation reference.
  - `group-instances` stays local.
- **Deferred model.** A full generative model (`group-model.json`) is
  deferred. It will be added only if motif coverage falls below 70% or W1
  exceeds the noise floor.
- **Scope reason.** The paper's contribution is retargeting and constrained
  binding, not a new behavior generation model.

## 2. What to know first (data)

1. **Clock fix** (commit `517e8a7`, `profile_sessions.py`).
   - English AM/PM rows (from 19 October 2016) were recorded in **US Pacific
     time**. They are converted to Europe/Istanbul: 10 hours in summer time,
     11 in winter; `zoneinfo` handles this.
   - Turkish ÖÖ/ÖS rows are already in campus time.
   - **Without this fix every E1 result on real data (especially occupancy W1
     and B4) runs on shifted clocks.** The hourly plots of the dataset report
     show the shift: buildings look fullest at 1–2 am.
2. **The CSV holds mobile devices only.**
   - The raw data's `os` field has values such as Windows and Linux, but our
     6-column file is filtered to iOS and Android. iPads are iOS, so tablets
     are in the data and laptops are not.
   - The "phone + laptop" assumption of the plan and draft (WI-2) does not
     hold for this data; possible duplicates are phone + tablet.
   - The figures of the original pipeline and the plan (9,036,763 rows,
     68,114 devices, 613 APs) come from this filtered file.
3. **`device_id` = anonymised MAC** (Orman et al. 2021, J. Stat. Mech.).
   About 8% of ids switch between iOS and Android during the term, and
   sessions with the two OSs never overlap in time. So `os` is a noisy
   fingerprint label, not hardware information.
4. **Logging happens every 10 minutes.**
   - Most session durations are multiples of 10 minutes (+0/1 min), and
     sessions shorter than 10 minutes barely exist.
   - The code inherited the old `BIN = 5` (`build_graph.py`).
   - Differences below 10 minutes (arrival / departure gaps, handoffs in the
     same bin) are below the sensor's resolution.
5. **Karaköy APs are out of scope.** The city-centre building is marked
   `excluded` in the mapping table and dropped on reading.

## 3. New files

### `place_map.py`: AP → place table

**Purpose.** Separates place-specific knowledge from the code. The
algorithms should not depend on how AP names are written, so this knowledge
lives in a CSV table. A new site (UPC, IIIT, another campus) supplies its own
table.

**Table columns:** `ap_name, place_id, place_type, label, rule, source_type`.
- APs with the same `place_id` are one place (an auditorium with two APs, for
  example).
- `place_type` uses the plan's classes: `classroom, library, cafe, office,
  residence, circulation, unknown`, plus `excluded`.
- An AP missing from the table is its own place, of type `unknown`.

**Functions:**
- `propose(ap_names)` proposes a first Sabancı table from router names.
  - Parsing uses `social_behaviors.campus_places.parse_ap_name`.
  - APs are merged only when they differ by a number or MAC after the room
    code (`FASS_G062_1`, `FASS_G062_2` → `fass-g062`).
  - APs without a room code stay apart (`SGM_27:ec` and `SGM_28:9e` are not
    merged).
  - Karaköy becomes `excluded`.
- `read(path)`, `write(path, rows)`, `own_place(name)`,
  `drop_excluded(by_week, table)`.

**Sabancı result:**
- 613 APs → 603 places; only 9 places have more than one AP.
- 13 Karaköy APs are excluded.
- 164 APs are of type `unknown`. 99 of them are "room" types whose name does
  not tell office from classroom; they must be checked by hand (plan WI-4).

**Usage:**
`python3 implementation/crowd-simulation-group-graph/place_map.py --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --output output/group-trial/place-map-sabanci.csv`

**Related file:** `router_names_detaylı.csv` maps 525 APs to 17 areas. These
areas are the alias after `@` in AP names; they entered the table as the
`building` column.

**Update (building, zone, type proposals).** Three columns were added:
`type_source`, `zone` and `building`. Old tables still load (zone and
building = `place_id`). The old table is kept as
`output/group-trial/place-map-sabanci-v1.csv`.

| What | Rule (Sabancı proposal; in the table, not in the code) |
|---|---|
| `building` | The alias after `@` in the AP name; for `-`, the most frequent alias of APs with the same prefix. 19 buildings. |
| `zone` | An area inside which changing AP is not "going to another place": a residence block × floor (`Yurt-B3-1-residence`); a library floor; a building's circulation and open areas as one zone; offices and unknown rooms as building × floor; classrooms and cafes as their own place. 603 places → 206 zones. |
| Type from the name (`name_token`) | 26 APs that `parse_ap_name` leaves: IT / service / storage / bank / student union → `office`; `IC_7/24`, `Kut_20..` → `library`; `Simacafe` → `cafe`; balcony, green area, gazebo → `circulation`. |
| Type proposal from usage (`usage`) | For room-coded APs still `unknown`, from training-week data: at least 2 recurring scheduled events (anchors) → `classroom`; weekday 09–18 median occupancy ≤ 4 and used on at least 4 days → `office`. 35 APs (34 offices, 1 classroom). **Must be checked by hand.** |
| Result | `unknown` 154 → 93. Most of the rest are LC (language centre), SNM, SGM and FENS G/L rooms, with neither regular events nor small stable occupancy. Telling classrooms from offices needs a room list (timetable rooms); `DersSaatleri.txt` only holds times. |

Usage: `place_map.py --input <csv> --output output/group-trial/place-map-sabanci.csv --anchors output/group-trial/anchors-2016-11-07.json.gz --occupancy output/group-trial/occupancy-2016-11-07.json.gz`

Segmentation level is chosen with `groups.py --segment-level
place|zone|building`. The cohort and episode stages stay at room level: at
zone level, different lectures on one floor would look like one event.

### `cohorts.py`: shared events, anchors and cohorts (stage 2)

**Purpose.** Finds repeated scheduled events (such as lectures) and their
attendees (cohorts). This separates co-presence that comes from a shared
schedule from co-presence that comes from friendship. By default it reads the
target week and the 2 weeks before.

Rules (fixed):

| Step | Rule |
|---|---|
| Stay | A device at the same place for at least 30 min (`MIN_STAY_BINS = 6`). Unknown gaps of up to 2 bins are bridged. |
| Event (one week) | Same place and day, at least 8 stays (`MIN_EVENT_SIZE`), starts and ends within ±15 min (`SYNC_BINS = 3`). The median start and end of this core define the event interval. Everyone present for at least half of the interval counts as an attendee, late arrivals included (`ATTEND_SHARE`). So synchrony only defines the event; it is not required to attend. |
| Anchor | The same place and weekday in different weeks, start within ±15 min (`MATCH_START_BINS`), attendee overlap coefficient at least 0.3 (`MIN_MEMBER_OVERLAP`), seen in at least 2 weeks. |
| Merge | Two anchors at the same place and day are one if at least 80% of the shorter lies inside the longer (`NEST_SHARE`) and their cohorts overlap by at least 0.5 (`MERGE_OVERLAP`). Example: a 2-hour lecture caught only in its second hour in some weeks. Back-to-back lectures stay apart. |
| Label | Anchor → `scheduled_event`; non-recurring → `non_recurring`. The timetable grid is deliberately not used: in the plan the timetable (T) is an input of the environment, not part of extraction. "Lecture or meeting" cannot be known from Wi-Fi. |
| Cohort | Devices attending an anchor in at least 2 weeks. |

Outputs:
- `--output`: summary JSON without device ids.
- `--anchors-out`: anchors and their members (local only).

**Sabancı, 24 October – 7 November:**
- 1,500–1,900 events per week and 720 anchors (after merging).
- Median cohort of 20 people; about 4,100 devices are in a cohort.
- Almost all anchors are on weekdays between 08 and 18.
- Anchors start 5–10 min after the official lecture times and end at
  :30–:40.
- Cafes have 937 events but only 6 anchors: the lunch crowd is not the same
  people every week.

Usage:
`python3 implementation/crowd-simulation-group-graph/cohorts.py --input <csv> --week 2016-11-07 --place-map output/group-trial/place-map-sabanci.csv --output output/group-trial/cohorts-2016-11-07.json --anchors-out output/group-trial/anchors-2016-11-07.json.gz`

**Known gaps:**
- Anchors in the language building (LC) start at :10/:50. This may be a
  different schedule; it is not verified.
- Anchor recall has not yet been measured with planted lecture cohorts.

### `groups.py`: companion evidence, group assembly, group events (stages 3–4, v0)

**Purpose.** Extracts group events from episodes and cohorts: member list,
time window, place, join / leave, split / merge, and whether formation and
dissolution were observed. It also gives group-size and lifetime
distributions. It is the input for the Group W1 metric of E1 and for the
roster in binding.

Rules (fixed):

| Step | Rule |
|---|---|
| Evidence (per episode) | Crowd-weighted minutes: every 5 minutes, with n devices at that AP, the weight is 1/(n−1). If the episode lies inside at least half of an anchor event and both devices are in that cohort, this is ×0.25 (`COHORT_DISCOUNT`); the evidence is reduced, not deleted. Every shared AP change +10 (`MOVE_BONUS`). Arriving from the same place +5 and leaving to the same place +5 (`CONTEXT_BONUS`). |
| Companion | Evidence at least 10 (`EVIDENCE_MIN`): about 10 minutes alone together in an uncrowded setting. Arrival / departure synchrony is not a threshold. |
| Group assembly | Every 5 minutes, the components of the companion links active at that moment. Density rule: every member must be linked to at least half of the group (`DENSITY`). This prevents chaining. |
| Tracking | A group continues if the member lists have Jaccard ≥ 0.5 (`TRACK_JACCARD`). Gaps of up to 2 bins are tolerated. New members are joins, departing members are leaves. A new group carrying at least 2 members of a live group is a split; an ending group with at least 2 members continuing in another group is a merge. Groups shorter than 3 bins are dropped (`MIN_GROUP_BINS`). |
| Censoring | Formation is observed if the founding pair episode starts with `apart`; dissolution is observed if the last pair episode ends with `apart`. Lifetime uses Kaplan–Meier; groups whose dissolution was not observed are censored. |

Functions:
- `detect(by_week, start, table)`: runs all stages and returns companions and
  tracked groups.
- `as_found(result, ranks)`: converts the result into the form the benchmark
  expects (accepted pairs and 30-minute group snapshots).
- `summarize(result)`: produces the distributions.
- `DETECTOR_NAMES`: a descriptive name for every version id (see 5d).

Usage:
`python3 implementation/crowd-simulation-group-graph/groups.py --input <csv> --week 2016-11-07 --place-map output/group-trial/place-map-sabanci.csv --output output/group-trial/groups-2016-11-07.json`

Note: episode extraction for a target week takes about 3–4 min and about
4 GB of memory.

#### v4: episode classification (stage B)

`VARIANTS['v4']`. v0 and the other variants are unchanged. Instead of an
evidence sum, v4 gives every episode one of three labels, and groups are
assembled from `coordinated` episodes only.

| Rule | Value |
|---|---|
| Coordination signals | Shared AP change 10 (`MOVE_BONUS`); arriving from the same place / leaving to the same place 5 each (`CONTEXT_BONUS`); arriving / leaving together within one logging period (10 min) 5 each (`SYNC_BONUS`) |
| Crowd weight | Each signal is multiplied by `min(1, 5 / (other devices present))` (`CROWD_REF = 5`). A shared move in a flow of 53 devices is worth about 1 point; two people alone get 10. |
| Flexible recurrence | +5 per earlier week (`RECUR_BONUS`) with at least 3 shared bins at another place, or at the same place outside ±1 hour of this episode's time of day (`RECUR_MARGIN_BINS = 12`). Room or office mates who repeat the same place and time do not get it. |
| Label | Total ≥ 10 (`COORD_MIN`) → `coordinated`; otherwise `scheduled` if inside a cohort event; otherwise `passive`. |

**The v4 family.** Only how earlier weeks count changes; the direct signals
and the label rule are the same.

| Variant | Detector name | Earlier weeks |
|---|---|---|
| `v4` | `contextual_classification` | +5 for every week with at least 3 shared bins elsewhere or outside ±1 hour |
| `v4-direct` | `direct_coordination` | Not counted; direct signals only |
| `v4.1` | `crowd_adjusted_recurrence` | As v4, but the crowd-weighted shared minutes of that week (with that week's occupancy) must be at least 5 (`RECUR_CROWD_MIN`). 90 min among 13 people in a busy cafe = 7.5 passes; 110 min in a lecture of 40 ≈ 2.8 does not. |
| `v4.2` | `visit_normalised_recurrence` | At the episode's own place only: shared visit days outside ±1 hour × their share of the two devices' total visit days at that place (`co² / union`). A pair that always comes together scores its number of shared days; regulars who often come alone score very little. |

The benchmark report also gives the class distribution and the episodes
"accepted only thanks to recurrence" (by place type and cohort event) under
`classification`. False positives from scheduled and passive episodes are
tracked there.

**Why.** In the real week of 7 November, of the 325 thousand episodes v0
accepted:
- 39% were long stays together with no coordination signal (86% of them in
  residences);
- 40% were accepted for a single shared AP change in a crowd with a median of
  53 devices. `MOVE_BONUS` equalled the threshold, so one move was enough.

The part with strong coordination evidence was about 12%.

**Known risks.**
- If the same strangers spend long times in the same cafe at different hours
  every week, they can earn the flexible recurrence bonus. The
  `cafe_regulars` negative of the planted benchmark measures this.
- If the first observation of the week starts a group, the arrival counts as
  "unobserved" and the evidence of synchronous arrival is lost.

Usage: `groups.py ... --variant v4 --instances output/group-trial/instances-<week>.jsonl.gz` (`--instances` also runs stage D).

**Known gaps (v0):**
- The thresholds have only been checked with the planted benchmark.
- Split / merge detection is simple. Stage I shows that most split-off
  instances start where another instance merges away (section 5g).
- Group events are not yet mapped to the 8 planner operations (meet, join,
  leave, …).
- Identity resolution is not applied (deferred for now), but phone + tablet
  duplicates can inflate small groups.

### `segments.py`: cutting group tracks into segments (stage D)

**Purpose.** Cuts every group track into place segments. The output is the
`group-instances` layer: for local analysis and evaluation only, not a
simulation input, never committed.

| Rule | Value |
|---|---|
| Segment | A continuous run at one `place_id`. A different-AP sighting shorter than 2 bins between two runs at the same place is absorbed (a radio handoff). |
| Roles | Members are `m0, m1, …` in order of first sighting |
| Presence and size | A role is "present" in at least half of the segment's bins. Size is an exact integer; no bands. |
| Events | `join`, `leave`, `move_together` (at least 2 shared roles), split, merge |
| Label | `scheduled` if half of the segment lies inside a cohort event and every present role is in that cohort; otherwise `coordinated` |
| Censoring | Start and end separately; the last segment is censored if dissolution was not observed; gaps between segments are recorded |
| Context | Formation at most 15 min after an event ends; arriving together from the same place; the place type each role came from and went to |

**Privacy.**
- The records hold no device ids.
- So that motif support can count distinct devices, the local file holds
  members as pseudonyms (HMAC) made with the key
  `output/group-trial/.member-salt`.
- Under the same key the pseudonyms are consistent from week to week; without
  the key they cannot be linked to devices.
- `output/` is ignored by git.

**Observation.** Classmates' lecture and cafe co-presence is one episode, so
the group starts inside the lecture and its first segment is marked
`scheduled`. That is why the context "formed after an event ended" rarely
fires. The motifs also report the share of first segments that are
scheduled.

### `motifs.py`: group motif mining (stage E)

**Purpose.** Builds `group-motifs.json` from the training weeks' instance
files.

| Rule | Value |
|---|---|
| Windows | 1–4 consecutive segments of every event, with at least one `coordinated` segment (a lecture segment alone is timetable behavior) |
| Key | Structural (default): slot pattern (a return to the same place reuses its slot), place types and presence per segment. Detailed (`--key detailed`): also exact size per segment (6+ as one) and the event sequence: start (`form:arrive_together / form:meet / form:unobserved` or `continuing`), every boundary (`move_together` / `apart`, plus `leave` / `join`), end (`dissolve / unobserved_end` or `continues`) |
| Support | WI-1 floor: at least 20 roster-days, 5 distinct devices, 3 distinct days |
| Samples | One per roster-day, at most 128 per motif (seed 7). A whole vector: start, segment durations, gaps, sizes, leave times, censor flags |
| Never exported | Device ids, pseudonyms, AP names, `place_id` (a test checks this) |
| Summary | Candidate and exported motif counts and **motif coverage** (the share of coordinated segments covered by exported motifs) |

**Rates (stage F):**
- **Denominator.** `groups.py --exposure` writes, for every week, the
  presence time of all devices (device-hours) by place type × day type
  (weekday / weekend) × hour.
  - Its source is the occupancy table, which holds only observed devices, so
    invisible time is already absent.
  - The first 3 bins of the week are dropped, because a formation cannot be
    observed there.
  - The file holds no ids.
- **Numerator.** Instances of the motif with an observed start. A window at
  the start of an event counts only if the formation was observed;
  `form:unobserved` motifs have no rate.
- **Context.** Place type of the first segment × hour band × day type.
  - The hour bands are a priori: 00–06, 06–09, 09–12, 12–15, 15–18, 18–24.
  - Exposure is stored hourly, so the bands can be recomputed later.
- **Output.** Every motif has `rates.formation` and `rates.occurrence`:
  counts per context, device-hours and the rate per 100 device-hours, plus an
  overall rate. Expected instances in the target environment = rate ×
  agent-hours in the same context.
- **Week check.** `motifs.py` requires the exposure weeks to match the
  instance file weeks.

Usage (after running `groups.py --variant v4-direct --instances ...
--exposure ...` for each training week):
`python3 implementation/crowd-simulation-group-graph/motifs.py --instances output/group-trial/instances-2016-10-24.jsonl.gz ... --exposure output/group-trial/exposure-2016-10-24.json ... --output output/group-trial/group-motifs.json`

### `group_statistics.py`: evaluation statistics (stage G)

**Purpose.** Builds `group-statistics.json` from instance and exposure files.
The same code will run on real weeks and on the simulation's synthetic logs,
so real and simulated groups are compared under the same observation
conditions. (It is named `group_` so as not to shadow Python's `statistics`
module.)

| Statistic | Definition |
|---|---|
| `size_at_formation` | Size of groups whose start was observed, as roles present in at least half of the first segment (2–5, 6+); not the founding roster (see `behavior_profile.py`) |
| `lifetime_minutes` | Kaplan–Meier quartiles; unobserved ends are censored |
| `formation_rate` | Observed formations per 100 device-hours, per place type × hour band × day type |
| `participation` | Share of present device-hours spent inside a group, same breakdown |
| `transitions` | When a group leaves a place: the place type it moves to together, `apart`, `dissolve`, `unobserved_end` |
| `group_od` | Origin type × destination type × context (hour band, day type, scheduled origin): exact size distribution of the moving group, shared-dwell quartiles at the destination and censored share, and what happens next |
| `membership_change` | Leaves and joins per member-hour at risk, per place type |
| `sequence_frequencies` | Motif key frequencies of whole events (at most 4 segments) |
| `motif_coverage`, `class_shares` | Motif coverage; episode class shares (with `--groups-reports`) |

In tables split by context, cells with fewer than 20 observations are
removed and counted under `suppressed_cells` (the WI-1 support logic).

Usage: `python3 implementation/crowd-simulation-group-graph/group_statistics.py --instances ... --exposure ... --groups-reports ... --output output/group-trial/provisional-zone/group-statistics.json`

### `validate.py`: validation (stage H)

| Check | What it measures |
|---|---|
| H.1 planted | A short table from the `planted_groups.py` report: pair / window / exact-roster recall on planted groups; acceptance and grouping rates of the negative scenarios; acceptance volume; for the v4 family, episode classes and those accepted only thanks to recurrence |
| H.2 sanity | From the `groups.py` reports of real weeks: class shares, companion episodes / pairs, group count, share of size 6+, KM lifetime median, share of moving together |
| H.3 held-out | Leave one training week out: the library is built from the other weeks, and on the held-out week we measure **motif coverage**, sequence-frequency JSD (keys seen fewer than 5 times are "other"), start-size W1, the area between Kaplan–Meier curves (censoring-aware lifetime W1, minutes) and "where next" JSD by place type |

The week-to-week distances of H.3 are also the **noise floor** that the
simulation will be compared against. The test weeks of 14 and 21 November
are never read; the tool uses only the training weeks it is given.

Usage: `python3 implementation/crowd-simulation-group-graph/validate.py --instances ... --groups-reports ... --planted output/group-trial/planted-v4family-2016-11-07.json --output output/group-trial/provisional-zone/validation.json`

### `behavior_profile.py`: size-conditioned behavior profile (stage I)

**Purpose.** Builds `group-behavior-profile.json`: P(behavior | group size,
place type, context). Instances are cut into spells (a run of one segment
with an unchanged roster). Each spell has a dwell and a next event. Full
description, denominators and results: [BEHAVIOR_PROFILE.md](BEHAVIOR_PROFILE.md).

Usage: `python3 implementation/crowd-simulation-group-graph/behavior_profile.py --instances ... --exposure ... --motifs group-motifs.json --output group-behavior-profile.json --preview group-behavior-profile-preview.csv`

### Tests

- **`test_cohorts.py`:**
  - bridging stays;
  - a synchronous core defining an event, with late arrivals counted as
    attendees;
  - scattered cafe visits not forming an event;
  - a weekly lecture becoming an anchor, and different people at the same
    time not;
  - nested anchors merging and back-to-back lectures staying apart;
  - the table proposal;
  - a two-AP auditorium being one place;
  - Karaköy being dropped.
- **`test_groups.py`:**
  - friends walking from a cafe to the library together are one group, with
    formation and dissolution observed;
  - 12 strangers in a weekly lecture (66 pairs) are not grouped, thanks to
    the cohort discount;
  - two classmates coming from a cafe to a lecture together stay a group;
  - chain pruning;
  - join / leave / split counting;
  - Kaplan–Meier handling censoring correctly.
- **`test_groups.py` (variants):**
  - v0 stays fixed; v0-A groups lecture strangers;
  - friends in a crowded cafe are found by v1 / v3; v2 uses meetings in
    earlier weeks.
  - v4:
    - a small group changing place together is `coordinated`;
    - one shared move in a flow of 40 is not a group (v0 groups it);
    - long-staying strangers in a crowded cafe are `passive`;
    - lecture strangers are `scheduled`;
    - friends meeting on different days and hours are `coordinated`;
    - room mates at the same AP every night get no recurrence bonus.
  - Every variant has a unique descriptive detector name.
- **`test_groups.py` (exposure):** device-hours by place type × day type ×
  hour; the bins at the start of the week are dropped.
- **`test_groups.py` (v4 family):**
  - friends meeting in a crowded cafe on different days and hours: v4-direct
    misses them, v4 / v4.1 / v4.2 find them;
  - two regulars who come alone daily and overlap by chance once a week are
    grouped by v4 only;
  - the diagnostic counter counts only episodes accepted thanks to
    recurrence.
- **`test_segments.py`:**
  - lecture → cafe → library (types, sizes 3/3/2, labels, events);
  - classmates going from a lecture to a cafe (the mixed case);
  - a short handoff being absorbed;
  - the "after event" rule;
  - no device ids in records, and pseudonyms consistent across weeks;
  - zone level: two neighbouring residence APs are two segments at place
    level and one at zone level.
- **`test_motifs.py`:**
  - the window rule; the full key; `continuing / continues` in inner windows;
  - the support floor (20 passes, 19 does not); one roster-day counted once;
  - the sample cap and no identities in the export.
  - Rates:
    - hour band and day type;
    - weeks summed;
    - per-context and overall rates of a full motif;
    - no rate for an unobserved formation.
  - Fixes:
    - the same role is the leaver whoever leaves;
    - events are derived from presence, not raw events, with a consistency
      check;
    - the structural key pools start / end markers;
    - formation and occurrence rates are separate;
    - coverage is split four ways.
- **`test_place_map.py`:**
  - floor inference;
  - a residence floor being one zone while classrooms stay apart;
  - name and usage proposals being flagged;
  - old tables loading.
- **`test_validate.py`:**
  - JSD, discrete W1 and the Kaplan–Meier area (including censoring changing
    the curve);
  - identical weeks giving distances of 0 and coverage of 1;
  - a changed week being caught;
  - coverage counting only coordinated segments.
- **`test_group_statistics.py`:**
  - Kaplan–Meier quartiles;
  - size, lifetime, transitions and formation rate;
  - `group_od` (size, continuation);
  - membership change and participation share;
  - small cells being removed with no identity leak;
  - sequence frequencies.
- **`test_behavior_profile.py`:**
  - same-place join and leave kept as spells;
  - a move with a leave as one event;
  - stay not being an event;
  - censoring and observed dwell starts;
  - split / merge linked by members;
  - probabilities excluding censored endings and summing to 1, with all
    events listed;
  - rows under the floor not exported;
  - rates over non-grouped device-hours;
  - formation and founding size;
  - size transitions with `unchanged`;
  - rare place sequences pooled;
  - no member keys in the export.
- **Run all tests:** `python3 -m unittest discover -s
  implementation/crowd-simulation-group-graph -p 'test_*.py'`. All tests pass.

## 4. Changed files

### `episodes.py` (stage 1; first version in commit `a3efa0c`)

**What it does.** Extracts the continuous periods (episodes) in which two
devices are seen together at one AP. For every episode it records:
- minutes together and unknown minutes (bridged gaps are not counted as
  together);
- crowd-weighted minutes, and the median and largest crowd;
- shared AP changes, `co_dwelling` / `co_movement`;
- how the start and end happened (`apart` = observed, `unobserved` =
  censored, `week_edge`);
- the arrival and departure gaps of the two devices, the AP before and
  after, and the time to the same pair's next episode.

Changes in that commit, and why:
- **Place type now comes only from the table** (`--place-map`). Before, the
  summary called the Sabancı-specific name parser directly. The method should
  not depend on how a place is named; output conditioned on place type, and
  so transferable, is a requirement of the plan's hypothesis H1a.
- **Excluded APs are dropped on reading** (Karaköy).

Important decisions of the earlier commit:
- **Complete candidate generator.**
  - The old detector's prefilter missed about 6% of episodes, and about 27%
    of those with a shared AP change (101 thousand instead of 139
    thousand).
  - The new generator takes every pair seen together at least 3 times at the
    same AP within 5 minutes as a candidate, with no loss.
  - The old filter is still available with `--candidates prefilter`, and
    `--audit-candidates N` measures the difference.
- **The occupancy table is written once** (`--occupancy-out`).
  - The 5-minute crowd profile of every episode can be rebuilt with
    `crowd_profile()`.
  - Exposure normalisation needs it too.

### `planted_groups.py` and `planted_scenarios.py` (benchmark)

- **Change.**
  - The scoring functions (`score`, `score_scenarios`) now score not only
    movement and recurrence but also the new extractor's variants
    (`groups_v0`, `groups_v4`, …).
  - New options in `planted_groups.py`: `--with-v0`, `--variants v0 v0-A v1
    v2 v3 v4` (shared preparation runs once and every variant is evaluated
    on the same data), and `--place-map`.
  - The report gained `volume`: the pairs (companion episodes) and snapshots
    each method accepts. It shows whether recall comes from "thinking
    everyone is a group".
- **Why.** To compare the old and new methods on the same planted groups and
  the same data. The scoring of the old detectors is unchanged.
- **Usage:**
  `python3 implementation/crowd-simulation-group-graph/planted_groups.py --input <csv> --week 2016-11-07 --cohorts 20 --levels clean --with-v0 --place-map output/group-trial/place-map-sabanci.csv --output output/group-trial/planted-v0-2016-11-07.json`
- **Known problem.** The scenarios (`planted_scenarios.py`) still encode
  Sabancı assumptions:
  - lectures starting at :40;
  - durations of 50 and 110 min;
  - 85% attendance;
  - cafes and libraries chosen from AP names.

  This risks testing the method with its own assumptions; the parameters
  should be randomised. The controlled population benchmark (Task B) answers
  this with an independent synthetic world.

## 5. Benchmark result (week of 7 November, noise-free, seed 7, 6 minutes)

**Injected data** (the same for every method):
- 200 planted groups: a leader and followers share sessions;
- 200 negatives: 180-minute lagged copies, never at the same time;
- 20 lecture cohorts of 40 people, each with 3 friends inside;
- 50 flexible friend pairs;
- 5 groups of cafe regulars.

| Scenario | Measure | movement | recurrence | **groups_v0** |
|---|---|---|---|---|
| Planted groups (200) | pair recall | 0.354 | 0.000 | **0.980** |
| | window recall (Jaccard ≥ 0.5) | 0.279 | 0.000 | **0.619** |
| | exact roster | 0.139 | 0.000 | **0.314** |
| | walking / standing label agreement | 0.939 | – | 0.865 |
| Negatives (200) | relation accepted / same group | 0 / 0 | 0 / 0 | 0 / 0 |
| Friends inside a cohort (20) | pair / window / exact roster | 0.65 / 0.87 / 0.42 | 0 / 0 / 0 | **0.95 / 0.97 / 0.90** |
| Strangers in a lecture cohort (15,540 pairs) | relation accepted / same group | 0 / 0 | 0.014 / 0.009 | 0.004 / 0.002 |
| Cafe regulars (no overlap / ≥15 min) | relation accepted / same group | 0 / 0 | 0 / 0 | 0.016 and 0.028 / 0 |
| **Flexible friends** (50) | pair / window | 0 / 0 | 0.013 / 0.024 | **0.026 / 0.024** |

Reading:
- **Planted groups.**
  - The new extractor finds almost all planted groups as relations and
    builds the group with the right members in 62% of the true windows.
  - That is about twice the best old detector (movement).
  - It groups none of the negatives.
- **Lecture strangers.**
  - 0.2% of the 15,540 stranger pairs in the same lecture are grouped; the
    recurrence detector groups 0.9%.
  - Real friends inside the same lecture are found with 90% exact roster.
  - **But the v0-A result in 5b shows that the crowd penalty, not the cohort
    discount, makes this separation.**
- **Weak point: friends meeting in a crowded cafe.**
  - In the flexible-friend scenario two people sit together in the same cafe
    for 60–120 min once a week, on different days and at different times.
    They arrive together and leave together but never change place.
  - On real data the weekday 09–18 median crowd in cafes is 54 devices at
    Starbucks and 42 at Yurt Cafe1.
  - In such a crowd the 1/(n−1) weight turns 90 minutes into about 2–3, and
    the threshold (10) is not reached. The crowd weight over-penalises real
    groups here.
- **Possible fix (not yet tried).** Add arriving-together and
  leaving-together evidence, with the ×0.25 discount in cohort events.
  - Risk: in one-off crowded events without a cohort, strangers also arrive
    together.
  - With 10-minute logging, "arrived in the same bin" is noisy.
  - This fix should be tried and measured with the same benchmark.
- **Limits.**
  - Only the noise-free level and one seed.
  - The scenarios carry Sabancı assumptions, so the results may be
    optimistic.

## 5a. v0 is too generous on a real week

Precision cannot be measured on the planted benchmark: the negatives are
easy (lagged copies) or narrow (lecture strangers, cafe regulars). On the
real week of 7 November, v0 gives:

| | |
|---|---|
| Companion pairs | 183,719 (11% of the 1.69 million pairs with an episode) |
| Companions per device | **~37** |
| Groups | 35,158; 3,049 with a largest size of 6+ |
| Lifetime | median 40 min, Kaplan–Meier median 65 min, p99 1,245 min |
| Places | residence 31%, unknown 29%, circulation 13%, classroom 13%, cafe 10%, library 4% |

37 "people one spends time with" per device per week is not realistic.

Likely sources:
- room and office mates;
- strangers sitting side by side for a long time in a small crowd;
- chaining of devices at the same residence AP at night (lifetimes of 20+
  hours).

**Until this is fixed, group-size and lifetime W1 are not meaningful.**

## 5b. Variants (same injected data, noise-free, seed 7)

v0 is kept; every variant changes one component (`groups.py`, `VARIANTS`;
`planted_groups.py --variants ...`).

| | v0 | v0-A (no cohort discount) | v1 (+ arriving / leaving together) | v2 (+ meetings in earlier weeks) | v3 (crowd penalty 1/√n) |
|---|---|---|---|---|---|
| Planted groups: pair / window / exact roster | 0.980 / 0.619 / 0.314 | same | 0.982 / 0.422 / 0.166 | 0.984 / 0.372 / 0.150 | 0.998 / 0.393 / 0.168 |
| Negatives: accepted / grouped | 0 / 0 | 0 / 0 | 0.025 / 0 | 0 / 0 | 0.005 / 0.015 |
| Friends inside a cohort: pair / window / exact | 0.95 / 0.97 / 0.90 | same | 0.95 / 0.71 / 0.60 | 0.95 / 0.61 / 0.60 | 0.95 / 0.66 / 0.56 |
| Lecture strangers: accepted / grouped | 0.004 / 0.002 | same | 0.011 / 0.004 | 0.019 / 0.004 | 0.021 / 0.005 |
| Cafe regulars (≥15 min overlap): accepted / grouped | 0.028 / 0 | same | 0.056 / 0.028 | 0.056 / 0.028 | **0.361 / 0.333** |
| **Flexible friends: pair / window / exact** | 0.026 / 0.024 / 0.012 | same | 0.154 / 0.078 / 0.018 | **1.000 / 0.482 / 0.452** | 0.872 / 0.223 / 0.084 |
| Accepted companion episodes (week + planted) | 324,302 | 324,416 | 696,400 | 642,941 | 695,475 |

Reading:
- **Pair recall does not discriminate** (about 0.98 for every variant).
  Generosity shows in window / exact roster and in the accepted volume.
- **v0-A = v0.** The cohort discount currently does no measurable work: the
  crowd penalty already removes strangers in lectures (without the discount
  only 114 more episodes are accepted).
- **v2 solves flexible meetings but doubles the volume.**
  - Everyone seen at the same place in earlier weeks (room and office mates)
    gets the bonus.
  - Window and exact roster drop because extra members enter groups.
- **v3 starts grouping cafe strangers** (33%). Softening the crowd penalty is
  not acceptable on its own.
- **v1 adds little for flexible friends and doubles the volume again.** With
  10-minute logging the arrival / departure signal is coarse.
- **Conclusion: no variant is acceptable on its own.**
  - A per-device cap (top-k) was dropped: the goal is group behavior over
    time, not a friendship network.
  - Instead v4 (section 3, `groups.py`) separates coordinated / scheduled /
    passive at episode level. The v4 results are in 5c and 5d.

## 5c. v4 results: the flexible recurrence bonus is too strong

Planted benchmark (same injected data, noise-free, seed 7):

| | v0 | v4 |
|---|---|---|
| Planted groups: pair / window / exact roster | 0.980 / 0.619 / 0.314 | 0.860 / 0.424 / 0.247 |
| Negatives: accepted / grouped | 0 / 0 | 0 / 0 |
| **Flexible friends: pair / window / exact** | 0.026 / 0.024 / 0.012 | **0.654 / 0.289 / 0.271** |
| Friends inside a cohort: pair / window / exact | 0.95 / 0.97 / 0.90 | 0.40 / 0.41 / 0.39 |
| Lecture strangers: accepted / grouped | 0.004 / 0.002 | 0.020 / 0.005 |
| Cafe regulars (≥15 min overlap): accepted / grouped | 0.028 / 0 | 0.028 / 0 |
| Accepted episodes (week + planted) | 324,302 | **413,755** |

**Real week of 7 November, v4:**
- Of 2.56 million episodes, 411,200 are `coordinated`, 143,185 `scheduled`
  and 2,006,713 `passive`.
- 31,013 groups (2,645 of size 6+).
- KM lifetime median 55 min; share moving together 22%.
- 13,730 residence groups (10,944 in v0).

**Diagnosis.**
- Without the flexible recurrence bonus, only **27,074** episodes of the same
  week are `coordinated`. So ~93% of the episodes v4 accepts pass only
  thanks to the bonus.
- Why:
  - two earlier weeks × 5 = 10 = the threshold, so recurrence alone is
    enough;
  - "at least 15 min at the same AP elsewhere or at another time in an
    earlier week" is very weak evidence. Students of one department meeting
    in other lectures, residence neighbours on adjacent APs and crowded
    corridors satisfy it easily.
- The principle we use for today's episode (crowd weighting) is not applied
  to earlier weeks.

The direct signals themselves work. The 27 thousand episodes split into:

| Direct signals | Episodes |
|---|---|
| shared move + synchrony | 8,758 |
| same place + synchrony | 5,038 |
| synchrony only | 4,781 |
| move only | 3,151 |

**Proposal (applied and measured in 5d).** v4.1 = v4, but co-presence in an
earlier week is crowd-weighted too (with that week's occupancy, the 1/(n−1)
logic of v0), and the week counts only if this weighted evidence passes a
threshold. The drop for friends inside a cohort is to be examined
separately.

## 5d. The v4 family (same injected data, noise-free, seed 7)

| | v0 | v4 | v4-direct | v4.1 | v4.2 |
|---|---|---|---|---|---|
| Planted groups: pair / window / exact roster | 0.980 / 0.619 / 0.314 | 0.860 / 0.424 / 0.247 | 0.739 / 0.584 / **0.497** | 0.849 / 0.565 / 0.403 | 0.800 / 0.513 / 0.396 |
| Flexible friends: pair / exact | 0.026 / 0.012 | **0.654 / 0.271** | 0 / 0 | 0 / 0 | 0.321 / 0.241 |
| Friends inside a cohort: pair / exact | **0.95 / 0.90** | 0.40 / 0.39 | 0.40 / 0.44 | 0.40 / 0.44 | 0.40 / 0.44 |
| Lecture strangers: accepted / grouped | 0.004 / 0.002 | 0.020 / 0.005 | **0 / 0** | 0.002 / 0.002 | 0.001 / 0.001 |
| Cafe regulars (≥15 min): accepted / grouped | 0.028 / 0 | 0.028 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Accepted episodes | 324,302 | 413,755 | **27,324** | 221,291 | 188,500 |
| Accepted only thanks to recurrence | – | 386,431 | – | 193,967 | 161,176 |
| …of which in residences | – | 143,160 | – | 131,023 | 131,041 |
| …of which inside a cohort event | – | 55,858 | – | 11,717 | 7,147 |

Descriptive detector names (`groups.DETECTOR_NAMES`):

| Id | Name |
|---|---|
| `v0` | `crowd_weighted_presence` |
| `v0-A` | `no_cohort_discount` |
| `v1` | `synchronisation_enhanced` |
| `v2` | `historical_recurrence` |
| `v3` | `relaxed_crowd_penalty` |
| `v4` | `contextual_classification` |
| `v4-direct` | `direct_coordination` |
| `v4.1` | `crowd_adjusted_recurrence` |
| `v4.2` | `visit_normalised_recurrence` |

Reading:
- **v4-direct is the cleanest.**
  - Highest exact roster, zero lecture strangers, and 8% of v0's volume.
  - But it finds none of the flexible friends (meeting in a crowded cafe).
- **v4.1 misses flexible friends in real crowded cafes, as expected.** Real
  cafes hold ~50 devices; 90 minutes together becomes ~1.8 with 1/(n−1),
  against a threshold of 5.
- **v4.2 finds part of the flexible friends (0.32) and largely removes
  lecture strangers.**
  - But it still accepts 161 thousand episodes only thanks to recurrence,
    131 thousand of them **in residences**.
  - The likely source is the place table. In residences every AP was its own
    place, so room mates' co-presence on adjacent APs counted as "meeting
    elsewhere".
- **Friends inside a cohort stay at 0.40 in every v4 variant (0.95 in
  v0).**
  - Inside a lecture the direct signals are weakened by the crowd weight;
    v0 caught them through long shared stays.
  - To be examined separately.
- **Conclusion: no v4 variant is good in every scenario.**
  - We set detector choice aside for now and developed the later stages
    independently of the detector.
  - The provisional library was built with v4-direct, the most conservative
    variant.
  - The controlled population benchmark (Task B) compares all variants under
    the same controlled conditions.

## 5e. Provisional motif library (24 October – 7 November, v4-direct): not for the final experiments

**Files** (`output/group-trial/provisional/`, local):
- `group-motifs.json`, `group-statistics.json`, `validation.json`;
- the instance and exposure files;
- readable previews `group-motifs-preview.csv` and `instances-preview.csv`.

| | Result |
|---|---|
| Coordinated episodes | ~1% every week (scheduled 8–14%, passive 85–91%) |
| Group events | 43,867 (13–15.5 thousand per week) |
| First-segment size | 2: 84%, 3: 14%, 4+: 2% |
| Lifetime (KM) | median 50 min, p90 205 min; 14% censored |
| Motifs | 16,051 candidates, 582 passed the support floor (1 segment 137, 2 segments 353, 3 segments 92); 231 with 3+ people, 94 with a leave / join |
| Held-out (leave one week out) | sequence JSD 0.012; size W1 0.004; lifetime W1 1–5 min; "where next" JSD 0.001: the weeks are very similar |

**Example motifs:**
- couples meeting in residences at night;
- residence → cafe (2 people, 373 roster-days);
- classroom → classroom moves together;
- circulation → unknown place;
- 3 people in a residence → one leaves → 2 continue (360 roster-days).

**Problems:**
1. **Place at AP level.**
   - The most frequent multi-place motifs are `residence > residence` and
     `unknown > unknown`, with 10-minute segments: moving to the next AP in
     the same building looks like "went somewhere else together".
   - The fix is a building / zone-level place definition in the place table
     (for example the area column of `router_names_detaylı.csv`); the code
     does not change.
2. **`unknown` places.** 168 motifs start with `unknown` (164 APs have no
   type). WI-4 hand typing is needed.
3. **Motif coverage (99%) is misleading.**
   - Single-segment pair motifs cover almost everything.
   - The criterion must be reported separately for multi-segment motifs, and
     the generative-model threshold (70%) redefined.

### Rebuilt at zone level (`output/group-trial/provisional-zone/`)

Same 3 weeks, same v4-direct, new place table, `--segment-level zone`:

| | Place level | Zone level |
|---|---|---|
| Motifs (1 / 2 / 3 segments) | 582 (137 / 353 / 92) | 520 (155 / 325 / 40) |
| Multi-place motifs / those staying in one type | 445 / 201 | 365 / 121 |
| Motifs whose first place is `unknown` | 168 | 111 |
| `residence > residence` (most frequent, 2 people meeting, moving together, dissolving) | 1,878 roster-days | 679 |
| `unknown > unknown` | 1,259 | 332 |
| Held-out sequence JSD / size W1 / lifetime W1 | 0.012 / 0.004 / 3.5 min | 0.012 / 0.004 / 3.5 min |

**What changed at zone level:**
- **The most frequent multi-place motifs are now meaningful moves:**
  - classroom → classroom (604);
  - residence → cafe (394 + 284);
  - circulation → cafe (283);
  - circulation ↔ unknown.
- **Remaining `residence > residence` moves** are between floors or blocks.
- **`cafe > cafe` (328)** is probably two APs of one cafe complex (for
  example the UC Starbucks and the dome Starbucks); they can be put in one
  zone in the table.
- **Size and lifetime distributions do not change.** The groups are the same;
  only segmentation changes.
- **A small side effect.** At zone level, the number of roles "present" in a
  few segments can drop to 1, where fewer than half of the members are there
  at the same time in the merged part. Its share is ~0%.

### Four fixes that made the library usable

1. **Formation rate and occurrence rate are separate** (`rates.formation`,
   `rates.occurrence`). Before, one rate mixed windows where a group starts
   with windows inside long groups.
2. **Roles and membership events are consistent.**
   - Roles are canonical by presence pattern.
   - Leave / join / moving together are derived from the presence lists of
     the segments. Inconsistent windows on real data: **0**.
   - Raw leave / join events in the middle of a segment that do not change
     presence are counted: 23,408. They are counted per window, so they
     repeat in overlapping windows. The behavior profile (stage I) now keeps
     them as spells.
3. **A structural key was added** (`motifs.py --key structural`) and compared
   with the detailed key.
4. **Coverage is split four ways:** any window, single segment, multi segment,
   full sequence.

On the zone-level events (3 training weeks, v4-direct):

| | Detailed key | Structural key |
|---|---|---|
| Candidate / exported motifs | 14,124 / 543 | 7,537 / 316 |
| By length (1 / 2 / 3 / 4 segments) | 155 / 348 / 40 / 0 | 28 / 169 / 114 / 5 |
| Coverage: any / single / multi / full sequence | 0.989 / 0.989 / 0.776 / 0.780 | 0.999 / 0.999 / 0.947 / 0.891 |
| Held-out coverage: multi segment / full sequence | 0.701 / 0.748 | **0.925 / 0.873** |
| Motifs with a leave / join | 87 | 103 |
| Motifs with a formation rate | 257 | 315 |

Reading:
- **The detailed key splits one structure by start / end markers into 4–6
  pieces.** For example `residence > residence, 2 people` becomes 679 + 420 +
  365 + … roster-days. So long motifs fail the support floor, and held-out
  multi-segment coverage sits at the 70% limit.
- **The structural key merges them.**
  - `residence > residence, 2 people` becomes 2,059 roster-days. Of its
    starts, 1,207 are `form:meet`, 250 `form:arrive_together`, 420
    unobserved and 689 inside a longer group.
  - The number of 3–4 segment motifs rises from 40 to 119, and held-out
    coverage is 87–93%.
- **Proposal:** build the library with the structural key and keep start /
  end information as histograms inside the motif.

**Applied.**
- `motifs.py` and `validate.py` now use the structural key by default
  (`--key detailed` restores the old behavior), and `group_statistics.py`
  counts sequence frequencies with it too.
- `output/group-trial/provisional-zone/group-motifs.json` was rebuilt with
  the structural key: 316 motifs; held-out coverage multi segment 0.925, full
  sequence 0.873; sequence JSD 0.010.
- The preview `group-motifs-preview.csv` (English columns) shows for every
  motif:
  - the presence pattern (`{r0,r1,r2} > {r0,r1}`);
  - membership events (`leave r2 (0>1)`);
  - shares of start kinds (meet / arrive together / unobserved / inside a
    longer group);
  - shares of end kinds;
  - median segment durations;
  - formation and occurrence rates.

**Example leave / join motifs:**
- 3 people in a residence → one leaves → 2 go to another floor or block
  together (399 roster-days);
- a third joins 2 people in a residence (371);
- 3 people leave a lecture, one leaves the group and 2 go to another
  classroom (251);
- unknown place to circulation, 3 → 2 (213).

Files: `output/group-trial/provisional-zone/group-motifs-detailed.json`, `group-motifs-structural.json`, `validation-detailed.json`, `validation-structural.json`.

## 5f. What to share with Doruk

| What | File | Note |
|---|---|---|
| Format proposal | `GROUP_OUTPUT_FORMAT.md` | The 6 questions of section 10 are the meeting agenda |
| Example library | `output/group-trial/provisional-zone/group-motifs.json` (+ `group-motifs-preview.csv`; built locally) | No identities; provisional, not final |
| Behavior profile | `group-behavior-profile.json` (+ preview CSV), [BEHAVIOR_PROFILE.md](BEHAVIOR_PROFILE.md) | Next event, dwell and size transitions by group size; split / merge flagged as unvalidated |
| Example statistics | `group-statistics.json` (especially `group_od`, `formation_rate`, `size_at_formation`, `lifetime_minutes`) | The answer to the binder's "how many groups, how many people, how long" |
| Code | this folder, this document, [GROUP_BEHAVIOR_README.md](GROUP_BEHAVIOR_README.md) | `group-behavior-motifs` branch |
| Not shared | `instances-*.jsonl.gz`, `instances-preview.csv`, `.member-salt`, episode files | Event records of real people; they stay local |

**Trying it in the simulator.**
- **What G2 does now.** Doruk's `crowd_simulation/retarget/group_binding.py`
  module (G2) takes group events from the two old detectors (`motif_events.py`:
  movement and co-presence, threshold 0.5). It copies the source day's roster
  as is and binds the members to a shared region with an integer program.
- **The problem.** This replays observed rosters; it does not read group
  motifs (place types, anonymous roles, rates). In the section 5 benchmark,
  the co-presence detector finds no local groups at all and the movement
  detector collapses under noise.
- **To try group motifs**, either:
  - produce G2's input from the motifs (binding roles to agents and slots to
    regions); or
  - write a small sampler that produces simple `stays` from motifs or from
    the behavior profile.

## 5g. Size-conditioned behavior profile (stage I)

`behavior_profile.py`, results in [BEHAVIOR_PROFILE.md](BEHAVIOR_PROFILE.md).

**Spells instead of segment transitions.** 69% of join / leave events happen
inside a segment (same place), so the profile cuts instances into spells.
Spell boundaries are the union of place changes and roster changes.

**Founding size.**
- 90.0% of new groups start with 2 members and 9.0% with 3.
- `group-statistics.json` reports 82.9% for size 2. That figure counts
  members present in most of the first segment and includes split-off
  instances. The reconciliation is in the profile document.

**Next event over observed endings:**

| Size | Dissolve | Move together | Most frequent membership event |
|---|---|---|---|
| 2 | 51.0% | 36.1% | join 9.0% |
| 3 | 17.8% | 20.0% | leave 33.6% |
| 4 | 10.8% | 25.2% | leave 32.4% |

**Split / merge are unvalidated.** Of 426 split-off instances, 66 link to a
same-place leave; 217 start where another instance merges away. The events
`split`, `absorbs_group` and `merges_into_group` are flagged as unvalidated
in every output until the controlled benchmark checks them.

## 6. Commits (`group-behavior-motifs` branch)

| Content | |
|---|---|
| Clock fix (Pacific → Istanbul) | `profile_sessions.py` |
| Single-week runner | `week_trial.py` |
| Planted benchmark and scenarios, reproducibility | `planted_groups.py`, `planted_scenarios.py` |
| Stage 1 | `episodes.py` |
| Place table, cohorts, groups | `place_map.py`, `cohorts.py`, `groups.py`, tests |
| Variants, stages D–H, docs | v0-A…v4.2, `segments.py`, `motifs.py`, `group_statistics.py`, `validate.py`, `GROUP_OUTPUT_FORMAT.md`, `GROUP_BEHAVIOR_README.md`, figures, this document |
| Stage I, English documentation | `behavior_profile.py`, `BEHAVIOR_PROFILE.md`, detector names, translated documents and figures |

Run `git log` on the branch for the exact hashes.

## 7. To discuss with Doruk

The proposed output format and open questions:
[GROUP_OUTPUT_FORMAT.md](GROUP_OUTPUT_FORMAT.md).

1. **Clock fix.** It is not yet in `crowd_simulation/retarget`: there is no
   `zoneinfo` or Pacific conversion. It must be added before the E1 pilot.
2. **How group events enter the binder.**
   - G2 currently expects `events-<week>.jsonl` (roster, 30-min window,
     `anchor_place`) and produces it from the old detectors.
   - How do group motifs or the behavior profile replace that input, or sit
     next to it?
3. **Place table.** Are the binder's regions (R) at the same level as our
   `place_id`s? The plan says 42 places; our table has 603 room-level
   places.
4. **10-minute logging.** Its effect on dwell W1 and the timing metrics.
5. **The only current consumer of social group output** is
   `social-behavior-library` (`evidence.fit_graph`).
   - It uses snapshot / transition counts per 2-hour slice × size band, as
     support weights for 8 hand-written behavior cards.
   - Lifetime, place order, membership change and companions per device are
     used nowhere.
   - `crowd_simulation/retarget` takes no social group input; its "group" is
     identity merging.
   - The roadmap has a binder item "assign the members of a shared group
     event together" (`behaviour-retargeting-todo.md`, WI-5), but it is not
     written. Who owns it, and which input format does it expect?
6. **Same detector on both sides.** Group-size and lifetime distributions
   must be measured with the same detector on the real and simulated sides of
   E1.
