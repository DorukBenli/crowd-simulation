# Group behavior patterns: from Wi-Fi logs to group motifs

The new pipeline in this folder extracts the **recurring structure of group
behavior over time** from Wi-Fi logs:

- at which type of place,
- how many people,
- for how long,
- where they go together,
- who leaves or joins,
- how often.

The goal is not to replay observed events. It produces **place-type-level
group motifs, rates and behavior distributions** that the simulation's binder
can attach to a new campus. The pipeline measures co-presence only. It makes
no claim about conversation or friendship.

More detail:
- [HANDOFF-group-pipeline.md](HANDOFF-group-pipeline.md): code and decisions.
- [GROUP_OUTPUT_FORMAT.md](GROUP_OUTPUT_FORMAT.md): the output format and why
  it looks this way.
- [BEHAVIOR_PROFILE.md](BEHAVIOR_PROFILE.md): the size-conditioned behavior
  profile.

## 1. Pipeline

![Group behavior pipeline A–I](docs/group-behavior/1-pipeline.svg)

| Stage | File | What it does |
|---|---|---|
| Input | `place_map.py` | Place, type (classroom, cafe, residence, …), zone and building of every AP. This table is the only campus-specific input: moving to another campus changes the table, not the code. |
| A | `episodes.py`, `cohorts.py` | Episodes: the continuous time two devices spend at one place. Each episode carries crowding, arrival / departure, before / after and censoring. Cohorts: events that repeat in the same room at the same time every week (lectures). |
| B | `groups.py` | Labels every episode `passive`, `scheduled` or `coordinated`. |
| C | `groups.py` | Builds groups from coordinated episodes only and tracks formation, join, leave, moving together and dissolution. |
| D | `segments.py` | Cuts each group into zone segments. Identities are dropped and members become anonymous roles. |
| E | `motifs.py` | Collects recurring structures as motifs and exports those above the support floor. |
| F | `motifs.py` + `--exposure` | Formation and occurrence rates per motif, per 100 device-hours. |
| G | `group_statistics.py` | Size, lifetime, origin → destination and participation share. Real and simulated data are measured with the same code. |
| H | `validate.py` | Planted-group benchmark, real-week sanity check and leave-one-week-out validation. |
| I | `behavior_profile.py` | Size-conditioned behavior profile: next event, dwell, size transitions and rates by group size, place type and context. |

**Ground rules:**
- All thresholds are set by hand in advance; there is no learned model.
- The test weeks (14 and 21 November 2016) were not touched.
- The old detectors (`build_graph.py`, `recurrence_graph.py`) were not changed
  and remain as baselines.

## 2. Classification: separating groups from lectures and crowds

![Labelling a lunch break](docs/group-behavior/2-classification.svg)

Most raw episodes are not groups, only people sharing a place. One lecture of
40 people produces 780 pairs on its own. So every episode gets one of three
labels:

| Label | Meaning | Where it comes from in the simulation |
|---|---|---|
| `passive` | in the same crowd by chance | emerges from individual motifs |
| `scheduled` | in the same lecture | individual motifs and the timetable |
| `coordinated` | a group moving together | **the group motifs of this pipeline** |

The evidence for coordination is:
- changing place together;
- arriving together;
- leaving together;
- synchrony within 10 minutes.

Each piece of evidence is **weighted by crowding**: `min(1, 5/(n−1))`, with a
threshold of 10. When 50 people leave a lecture at once, that brings almost no
points. Two people moving together to a quiet cafe get full points.

The current setting is **v4-direct** (`direct_coordination`). Only the day's
direct evidence counts; meetings in earlier weeks add nothing. On real data:

| Label | Share of episodes |
|---|---|
| coordinated | 1.0% |
| scheduled | 10.1% |
| passive | 88.9% |

## 3. From an event to a motif

![From an event to a motif, and how the binder uses it](docs/group-behavior/3-motif.svg)

1. **Segmentation.** Each group track is cut into zone segments. We work at
   zone level because changing AP on the same residence floor is not a change
   of place.
2. **Structural key.** From each event we take windows of 1–4 segments that
   contain at least one coordinated segment. The key has three parts:
   - **place types**;
   - **slots**: a return to the same place reuses the same slot;
   - **presence per segment**: roles in canonical order, those present early
     first, so the leaver is always the same role.

   Leave, join and moving together are derived from these presence lists, so
   sizes, roles and events always agree.
3. **Support floor.** A motif is exported only with at least 20 roster-days,
   5 distinct devices and 3 distinct dates.
4. **A motif stores:**
   - the distribution of start kinds;
   - two rates;
   - up to 128 **whole** timing samples. Start time, segment durations and
     leave time are sampled together, so the relations between them are kept.

**The two rates:**

| Rate | What it counts | What the binder uses it for |
|---|---|---|
| `rates.formation` | groups that **start** with this motif and whose formation was observed | "How many groups should I create?" |
| `rates.occurrence` | every occurrence, including those inside longer groups | "How often is this structure seen?" |

Both have the same denominator: device-hours at the first place type, in the
same hour band and day type. Rates are per device-hour, so they scale with the
number of agents on a new campus.

## 4. What the real data shows

![Results of the provisional library](docs/group-behavior/4-results.svg)

The provisional library was built from three training weeks (24 October – 13
November 2016):

- **Scope:** 43,867 group events and 316 motifs.
- **Group size:**
  - First-segment size: 83% of groups have two members and 15% three.
  - Founding size (`behavior_profile.py`): 90% have two members and 9% three.
- **Lifetime:** median 50 minutes.
- **Most frequent two-segment motifs:** residence › residence (another floor or
  block), residence › cafe, classroom › classroom, circulation ↔ unknown place.
- **Leave / join examples:**
  - in a residence, one of 3 leaves and 2 continue together (399
    roster-days);
  - 3 people leave a lecture, one leaves the group and 2 go to another
    classroom (251).
- **Stability:**
  - The weeks are very similar (sequence JSD 0.010).
  - When one week is held out, the motifs cover 93% of its multi-segment
    segments and 87% of its full sequences.
  - So a separate generative model does not look necessary for now.

This library is **provisional**. It will not be used in the final experiments;
its purpose is to see what kinds of patterns appear in real data.

## 5. Outputs

| File | Used by | Shareable |
|---|---|---|
| `group-motifs.json` | binder (simulation input) | yes, no identities |
| `group-behavior-profile.json`, `group-behavior-profile-preview.csv` | size-conditioned behavior distributions ([BEHAVIOR_PROFILE.md](BEHAVIOR_PROFILE.md)) | yes, no identities |
| `group-statistics.json` | real ↔ simulation comparison | yes |
| `validation.json` | noise floor, coverage | yes |
| `group-motifs-preview.csv` | human reading | yes |
| `exposure-*.json` | rate denominators | yes |
| `instances-*.jsonl.gz`, `instances-preview.csv`, `.member-salt` | local analysis | **no**: events of real people |

Provisional files are under `output/group-trial/provisional-zone/`. `output/`
is not tracked by git.

## 6. How to run

Run from the `wifi_project` folder. First build the place table:

```bash
python3 implementation/crowd-simulation-group-graph/place_map.py --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --output output/group-trial/place-map-sabanci.csv --anchors output/group-trial/anchors-2016-11-07.json.gz --occupancy output/group-trial/occupancy-2016-11-07.json.gz
```

Extract groups and events for every training week (example: 7 November):

```bash
python3 implementation/crowd-simulation-group-graph/groups.py --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --week 2016-11-07 --variant v4-direct --place-map output/group-trial/place-map-sabanci.csv --segment-level zone --output output/group-trial/provisional-zone/groups-v4direct-2016-11-07.json --instances output/group-trial/provisional-zone/instances-2016-11-07.jsonl.gz --exposure output/group-trial/provisional-zone/exposure-2016-11-07.json
```

Build the motifs, statistics, validation and behavior profile:

```bash
cd output/group-trial/provisional-zone && python3 ../../../implementation/crowd-simulation-group-graph/motifs.py --instances instances-*.jsonl.gz --exposure exposure-*.json --output group-motifs.json
```

```bash
cd output/group-trial/provisional-zone && python3 ../../../implementation/crowd-simulation-group-graph/group_statistics.py --instances instances-*.jsonl.gz --exposure exposure-*.json --groups-reports groups-v4direct-*.json --output group-statistics.json
```

```bash
cd output/group-trial/provisional-zone && python3 ../../../implementation/crowd-simulation-group-graph/validate.py --instances instances-*.jsonl.gz --groups-reports groups-v4direct-*.json --output validation.json
```

```bash
cd output/group-trial/provisional-zone && python3 ../../../implementation/crowd-simulation-group-graph/behavior_profile.py --instances instances-*.jsonl.gz --exposure exposure-*.json --motifs group-motifs.json --output group-behavior-profile.json --preview group-behavior-profile-preview.csv
```

Run the tests:

```bash
cd implementation/crowd-simulation-group-graph && python3 -m unittest discover -s . -p 'test_*.py'
```

## 7. Known limits

- **The detector is not perfect.**
  - Friends meeting in a crowded cafe, and friends inside a lecture, can be
    missed. No variant is good in every scenario (details:
    [HANDOFF-group-pipeline.md](HANDOFF-group-pipeline.md), sections 5–5d).
  - That is why stages D–I were written independently of the detector: when
    the detector changes, they are only re-run.
  - The controlled population benchmark (Task B) measures this bias.
- **Place types are incomplete.** The type of 93 APs is unknown. The 35 type
  proposals inferred from usage (`type_source = usage`) must be checked by
  hand.
- **Timing is coarse.** Logging happens about every 10 minutes; timing below
  that is not signal.
- **Split / merge events are unvalidated.** They come from tracking flags and
  are flagged as unvalidated in the behavior profile until the benchmark
  checks them.
- **Motifs are not yet connected to the simulator.**
  - `crowd_simulation/retarget/group_binding.py` (G2) takes group events from
    the two old detectors and copies the source day's roster; it does not
    read group motifs.
  - How motifs become G2 input (binding roles to agents, slots to zones) is
    still to be decided.
  - In the section 5 benchmark, the old co-presence detector cannot find
    local groups and the movement detector collapses under noise. The motifs
    can replace that input or sit next to it.
