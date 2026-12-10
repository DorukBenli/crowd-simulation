# Group behavior profile (stage I)

`behavior_profile.py` turns the local group instances into
`group-behavior-profile.json`: P(behavior | group size, place type, context).
It sits next to the structural motif library and changes none of these:
- the motif library;
- the detector (`groups.py`);
- the segmentation (`segments.py`).

| Choice | Current production setting |
|---|---|
| Group detector (`groups.py --variant`) | `v4-direct` (`direct_coordination`) |
| Segmentation level (`--segment-level`) | `zone` |
| Motif key mode (`motifs.py --key`) | `structural` (316 exported motifs) |
| Behavior profile | `behavior_profile.py`, schema version 1 |

Detector versions and motif key modes are independent choices:
- the detector decides who is in a group;
- the key mode decides how motif windows are grouped.

`groups.DETECTOR_NAMES` gives every detector version id a descriptive name.

## Spells

`segments.py` cuts an instance only where the place changes. In the three
training weeks, 15,853 of 22,879 join / leave events (69%) happen inside a
segment, at the same place. Counting segment boundaries alone would lose them.

The profile therefore cuts each instance into **spells**. A spell ends at the
first of three things:
- **Place change.** A segment boundary at the segmentation level (zone): an AP
  change inside one zone is not a place change. Short same-place interruptions
  are already absorbed by `segments.py`.
- **Roster change.** A role's join bin or leave bin; first and last seen, as
  tracked.
- **End of the instance.**

So spell boundaries are the union of location changes and roster changes. A
roster change that coincides with a place change (inside the unobserved gap
between two segments, or at the boundary bin) is one event,
`move_with_membership_change`, not two.

Of the 92,946 spells in the training weeks:

| Spell ends at | Spells |
|---|---|
| a place change | 34,599 (28,383 with the same roster, 6,216 with a roster change) |
| a roster change at the same place | 14,480 |
| the end of the group | 38,049 |
| an unobserved end (censored) | 5,818 |

**Terms.**
- **Dwell** is the spell's length. Staying together is a dwell, never a next
  event.
- **Next event** is what ends the spell.
- **current_size** is the roster size during the spell.
- **initial_size** is the roster size of the first spell: the founding
  members, present at the formation bin.

| Next event | Meaning | Validated |
|---|---|---|
| `move_together` | place change, same roster | yes |
| `move_with_membership_change` | place change and roster change | yes |
| `join` / `leave` / `join_and_leave` | roster change at the same place | yes |
| `dissolve` | observed end of the group | yes |
| `split` | a leaver starts a split-off instance at that bin | **no** |
| `absorbs_group` | a joiner comes from an instance that merges here | **no** |
| `merges_into_group` | the instance ends by merging into another one | **no** |
| `censored` | end not observed; reported as `censored_share`, never in `probabilities` | n/a |

### Why split and merge are unvalidated

`split`, `absorbs_group` and `merges_into_group` come from tracking flags, not
from observed behavior. In the training weeks there are 426 split-off
instances:
- 66 link to a same-place leave (`split`);
- 217 start in the bin where another instance merges away (a roster
  reshuffle by the tracker);
- 53 split at a place change (counted as `move_with_membership_change`).

The JSON lists them under `unvalidated_events`. Every next-event row has
`unvalidated_event_probability`. In the preview CSV their columns are suffixed
`_unvalidated`. Do not drive simulated behavior with them until the
controlled benchmark validates them.

## Contents of `group-behavior-profile.json`

| Field | What it measures | Denominator |
|---|---|---|
| `formation_rate` | new groups (observed start, not split off, after the first 15 minutes of the week) per 100 non-grouped device-hours | non-grouped device-hours |
| `founding_member_rate` | founding members of those groups | non-grouped device-hours |
| `join_rate` | devices joining an existing group (not by merge), by the place they join at | non-grouped device-hours |
| `initial_size` | founding roster size of new groups | new groups |
| `next_event` | next event by current size and context; all nine events listed, zeros included | `observed_endings` = `count` − `censored` |
| `next_event_by_initial_size` | the same, by initial and current size band | `observed_endings` |
| `size_transition` | next size, `end` or `unchanged` (place-only move) | observed spell endings; `probabilities_given_change` divides by `roster_changes_or_ends` |
| `spell_dwell` | minutes to the next event | Kaplan-Meier, right-censored |
| `place_dwell` | minutes of a whole segment (stay at one place) | Kaplan-Meier, right-censored |
| `lifetime` | minutes of an instance with an observed start | Kaplan-Meier, right-censored |
| `place_sequence` | place types of whole instances; sequences under the floor pooled into `other`; `motif_ids` name the structural motif | `count` |

**Non-grouped exposure.** All device-hours present (`groups.exposure`) minus
the device-hours inside group spells, by place type × hour band × day type. A
device outside every detected group is *non-grouped*: we do not know that it
is alone.

**Backoff.** Context rows are exported at six levels, most specific first:

1. `size+place_type+hour_band+day_type+label`
2. `size+place_type+hour_band+day_type`
3. `size+place_type`
4. `size`
5. `size_band`
6. `all`

Rate rows use `place_type+hour_band+day_type → place_type → all`. Read the
most specific exported row that matches.

**Support.** Support counts roster-days of whole instances, so the spells of
one group-day count once. The floor is the motif library's: 20 roster-days,
5 devices, 3 dates. A row under the floor is not exported, but its counts
still feed the coarser levels.

**Use with the motif library.** Drive one simulated group either by a whole
motif or step by step with this profile, never both. Otherwise join / leave
events are produced twice.

## Reconciliation with `group-statistics.json`

`group-statistics.json` reports 37,678 observed formations with 82.9% of size
2. This profile reports 37,411 formations with 90.0% of size 2. The input is
the same 43,867 instances; the definitions differ.

| Step | Formations | Size 2 |
|---|---|---|
| `group_statistics`: start not censored; size = roles present in ≥ 50% of the first segment's bins | 37,678 | 82.9% |
| − 236 split-off instances (their start is a split, not a formation) | 37,442 | 83.4% |
| − 31 groups starting in the first 15 minutes of the week, where exposure is zero | 37,411 | 83.4% |
| size = founding roster at the formation bin (this profile) | 37,411 | 90.0% |

The size difference comes from the size definition, not from the sample.
"Present in the first segment" counts members who join soon after the start
and stay for most of the first place. The founding roster does not count
them; they appear as `join` events instead. Use `initial_size` with the
spell model, and the first-segment size only next to motif presence lists.

## Results

Data:
- detector `v4-direct`, zone segmentation;
- weeks of 24 Oct, 31 Oct and 7 Nov 2016;
- 43,867 instances and 92,946 spells.

The final test weeks (14 and 21 Nov) were not used.

### Founding size of new groups (37,411)

| Size | 2 | 3 | 4 | 5 | 6+ |
|---|---|---|---|---|---|
| Share | 90.0% | 9.0% | 0.8% | 0.2% | 0.04% |

### Complete next-event distribution by current size

Counts first, then probabilities over observed endings. Every row sums to
1.000. Columns marked † are unvalidated.

| Size | Spells | Censored | Observed | move_together | move_with_membership_change | join | leave | join_and_leave | split † | absorbs_group † | dissolve | merges_into_group † |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 72,490 | 5,441 | 67,049 | 24,223 | 2,401 | 6,017 | 0 | 0 | 0 | 61 | 34,175 | 172 |
| | | 7.5% | | .3613 | .0358 | .0897 | .0000 | .0000 | .0000 | .0009 | .5097 | .0026 |
| 3 | 17,300 | 351 | 16,949 | 3,387 | 3,205 | 685 | 5,689 | 769 | 3 | 26 | 3,009 | 176 |
| | | 2.0% | | .1998 | .1891 | .0404 | .3357 | .0454 | .0002 | .0015 | .1775 | .0104 |
| 4 | 2,319 | 23 | 2,296 | 578 | 450 | 149 | 744 | 23 | 45 | 11 | 249 | 47 |
| | | 1.0% | | .2517 | .1960 | .0649 | .3240 | .0100 | .0196 | .0048 | .1084 | .0205 |
| 5 | 651 | 3 | 648 | 139 | 126 | 25 | 155 | 10 | 14 | 1 | 65 | 113 |
| | | 0.5% | | .2145 | .1944 | .0386 | .2392 | .0154 | .0216 | .0015 | .1003 | .1744 |
| 6+ | 186 | 0 | 186 | 56 | 34 | 14 | 34 | 1 | 4 | 0 | 11 | 32 |
| | | 0% | | .3011 | .1828 | .0753 | .1828 | .0054 | .0215 | .0000 | .0591 | .1720 |
| all | 92,946 | 5,818 | 87,128 | 28,383 | 6,216 | 6,890 | 6,622 | 803 | 66 | 99 | 37,509 | 540 |
| | | 6.3% | | .3258 | .0713 | .0791 | .0760 | .0092 | .0008 | .0011 | .4305 | .0062 |

**Unvalidated share of the probability mass:**

| Size | 2 | 3 | 4 | 5 | 6+ |
|---|---|---|---|---|---|
| Share | 0.4% | 1.2% | 4.5% | 19.8% | 19.4% |

**Why size 2 has no `leave`.** In a size-2 group, when one member leaves the
group ends, so that ending is counted as `dissolve`.

### Size transitions

The denominator is every observed spell ending of that size. A place-only move
(`move_together`) keeps the size and is listed as `unchanged`. The earlier
version left `unchanged` out. That is why "end" was 80% for size 2 while
`dissolve` was 51% of next events: 80.2% = (34,175 + 172) / 42,826, the ending
spells that change the roster or end the group. Both views are now exported.

| From | Observed endings | Over all observed endings | Given a roster change or end (count) |
|---|---|---|---|
| 2 | 67,049 | end .512, unchanged .361, 3 .121, 4 .005 | end .802, 3 .190, 4 .008 (42,826) |
| 3 | 16,949 | 2 .495, unchanged .200, end .188, 3 .062, 4 .047, 5 .008 | 2 .619, end .235, 3 .077, 4 .058 (13,562) |
| 4 | 2,296 | 3 .349, unchanged .252, 2 .169, end .129, 5 .081 | 3 .467, 2 .225, end .172, 5 .108 (1,718) |
| 5 | 648 | end .275, 4 .264, unchanged .215, 3 .173, 6+ .053 | end .350, 4 .336, 3 .220, 6+ .067 (509) |

A next size equal to the current size means the roster changed without
changing size: `join_and_leave`, or a move with one joining and one leaving.

### Place-conditioned next events (level `size+place_type`)

Support columns are roster-days / devices / dates.

| Size | Place | Spells | Observed | Support | dissolve | move_together | move_with_membership_change | join | leave |
|---|---|---|---|---|---|---|---|---|---|
| 2 | cafe | 6,759 | 6,328 | 5,195 / 4,183 / 21 | .488 | .442 | .045 | .024 | 0 |
| 2 | circulation | 10,722 | 9,253 | 9,009 / 5,929 / 21 | .380 | .530 | .050 | .037 | 0 |
| 2 | classroom | 8,044 | 7,639 | 5,610 / 4,389 / 21 | .468 | .426 | .042 | .062 | 0 |
| 2 | library | 2,799 | 2,674 | 2,279 / 2,272 / 21 | .531 | .339 | .035 | .094 | 0 |
| 2 | office | 4,777 | 4,507 | 4,095 / 3,600 / 21 | .430 | .447 | .041 | .079 | 0 |
| 2 | residence | 26,567 | 24,749 | 18,809 / 4,705 / 21 | .605 | .230 | .022 | .138 | 0 |
| 2 | unknown | 12,822 | 11,899 | 9,906 / 5,953 / 21 | .476 | .391 | .042 | .088 | 0 |
| 3 | cafe | 1,226 | 1,211 | 979 / 2,018 / 21 | .190 | .261 | .280 | .015 | .223 |
| 3 | circulation | 2,299 | 2,189 | 2,037 / 3,545 / 21 | .184 | .350 | .237 | .021 | .179 |
| 3 | classroom | 1,994 | 1,943 | 1,468 / 2,596 / 21 | .202 | .269 | .233 | .031 | .216 |
| 3 | library | 605 | 598 | 500 / 1,072 / 21 | .149 | .154 | .196 | .028 | .406 |
| 3 | office | 1,208 | 1,189 | 1,012 / 1,702 / 21 | .178 | .257 | .239 | .039 | .230 |
| 3 | residence | 6,454 | 6,384 | 4,937 / 3,329 / 21 | .163 | .101 | .125 | .055 | .487 |
| 3 | unknown | 3,514 | 3,435 | 2,776 / 4,026 / 21 | .188 | .215 | .204 | .043 | .287 |
| 4 | cafe | 122 | 122 | 99 / 393 / 21 | .230 | .246 | .164 | .008 | .295 |
| 4 | circulation | 423 | 408 | 395 / 1,391 / 21 | .201 | .358 | .253 | .022 | .137 |
| 4 | classroom | 262 | 261 | 189 / 690 / 19 | .138 | .299 | .245 | .042 | .234 |
| 4 | library | 60 | 60 | 53 / 218 / 19 | .067 | .150 | .183 | .117 | .467 |
| 4 | office | 199 | 199 | 172 / 590 / 21 | .060 | .362 | .226 | .065 | .231 |
| 4 | residence | 677 | 675 | 525 / 1,200 / 21 | .036 | .133 | .150 | .077 | .516 |
| 4 | unknown | 576 | 571 | 461 / 1,520 / 21 | .110 | .268 | .186 | .098 | .296 |
| 5 | circulation | 151 | 148 | 143 / 680 / 19 | .216 | .318 | .210 | 0 | .095 |
| 5 | classroom | 59 | 59 | 47 / 229 / 17 | .119 | .170 | .203 | .051 | .220 |
| 5 | office | 58 | 58 | 49 / 243 / 17 | .069 | .276 | .241 | .035 | .207 |
| 5 | residence | 139 | 139 | 113 / 431 / 21 | .058 | .115 | .137 | .050 | .403 |
| 5 | unknown | 214 | 214 | 178 / 800 / 20 | .051 | .215 | .196 | .056 | .252 |

Not shown:
- the remaining columns (`join_and_leave` and the unvalidated events) are in
  the JSON and the preview CSV;
- size-5 cafe and library rows are under the support floor, so their counts
  feed the `size` row only.

### Dwell and lifetime

Minutes: Kaplan-Meier median, with the observed p25–p75 in brackets.

| Size | Spell dwell | Place dwell | Lifetime (by initial size) |
|---|---|---|---|
| 2 | 20 (10–40) | 20 (10–40) | 50 (20–80) |
| 3 | 15 (10–30) | 20 (10–40) | 45 (20–70) |
| 4 | 15 (10–30) | 20 (10–40) | 40 (15–70) |
| 5 | 15 (10–25) | 15 (10–40) | 20 (15–55) |

### Rates per 100 non-grouped device-hours

| Rate | Overall | Lowest | Highest |
|---|---|---|---|
| Formation | 3.9 | residence 3.1 | office 8.5 |
| Join | 1.2 | residence 0.9 | office 2.7 |

## Caveats

- **Detector groups, not verified social groups.** These distributions
  describe the groups the detector finds. The controlled benchmark (Task B)
  measures how the detector biases them.
- **Possible transient third members.** Size-3 groups lose a member in a
  third of their spells, and the spell median is 15 minutes. This is
  consistent with a third device attached for a short time, especially in
  residences, and the benchmark should test it.
- **Join / leave come from first and last seen.** A member who leaves and
  comes back inside one instance is not a second event.
- **Outputs stay local.** The output files are not committed. They hold no
  device ids or place ids and pass the support floor, but they stay with the
  other outputs until the release decision.

## Run

```
python3 implementation/crowd-simulation-group-graph/behavior_profile.py \
    --instances output/group-trial/provisional-zone/instances-*.jsonl.gz \
    --exposure output/group-trial/provisional-zone/exposure-*.json \
    --motifs output/group-trial/provisional-zone/group-motifs.json \
    --output output/group-trial/provisional-zone/group-behavior-profile.json \
    --preview output/group-trial/provisional-zone/group-behavior-profile-preview.csv
```
