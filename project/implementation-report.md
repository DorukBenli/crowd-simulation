# Can Wi-Fi routines transfer to a new building?

**Sabancı University · Project report · 18 December 2026**

Evidence through 17 December 2026 · Repository revision `fc2d906`

## 1. What the project can show

**Abstract**

Can routines learned elsewhere on campus reproduce activity in a building whose Wi-Fi history was withheld? In all four buildings, the Individual model, which samples whole days, matched the mix of short visit sequences more closely than a model that predicts one stop at a time. It generated fewer than half the observed sequences in 12 of 16 comparisons. Most of the shortfall involved visits on both sides of a building boundary. The next question is where the simulator loses those visits.

### A classroom, a café and a return trip

Imagine a student leaving a classroom for a café and returning to the same room. A **motif** records the types of stops and the return to the first location. The simulator can preserve that pattern while putting the café in the wrong building. It can also match the lunch peak while sending far too few devices through the door.

The project calls the reuse of a routine in a different setting **retargeting**. The team's [literature review](../reports/behaviour-retargeting.md#literature-evidence) describes earlier work on learning daily schedules and assigning destinations. The question here is how much of the observed behaviour survives both assignment and walking.

| Question | Evidence so far | What remains open |
| --- | --- | --- |
| Do routines recur? | The library matched 87-90% of eligible complete group episodes in later weeks. | How often each pattern should recur. |
| Can we place routines? | The simulator improved the mix of motifs in all four buildings. Occupancy timing improved in two. | How to recover the right volume and timing together. |
| Can agents execute them? | Synthetic walkers completed planned visits even when queues delayed them. | Whether real routines survive navigation in a new scene. |

### How to use this report

Sections 2-5 trace what the team built and how the tests changed. Sections 6-8 distinguish the registered results from additional analyses. Section 9 gives experiments for discussion. Section 10 lists the evidence and checks.

The team kept the model trained with each target building hidden as an exploratory baseline. All 13 implementation tasks are complete. The team has yet to select a replacement model or a new validation protocol.

[Decision log](status.md) · [Completed tasks](todo.md) · [Four-building report](../experiments/v2/implementation-report.md)

## 2. What the earlier prototypes tested

### From wireless records to reusable routines

The first pipeline converted connections to Wi-Fi access points into five-minute observations. It marked conflicting or missing observations as unknown and broke routes at gaps and midnight. Replacing place names with numbered slots preserved returns to the same location. The team built a route library, detectors for coordinated movement and repeated co-presence, a schedule generator and a viewer.

In the original four-week training and two-week test split, all 114 selected routes appeared again. Yet they covered only 7.46% of eligible two-stop windows and 0.89% of four-stop windows. A **window** is one contiguous stretch of stops. Nearby windows can overlap, and the same devices could appear on both sides of this early split.

### What the controls revealed

| Test | What happened | Implication |
| --- | --- | --- |
| Link devices carried together | The rule recovered 42 of 50 planted duplicate pairs. It missed all eight stationary pairs. | Different device IDs can still belong to the same person. |
| Shuffle the middle stay on three-stop routes | Of 488 qualifying routes, 79 had enough later observations. Intact timing won on 35, shuffling won on 43 and one tied. | The data gave little overall support for keeping that timing dependency. |
| Predict the next building label | On 185,836 eligible starts, a transition model chose the right label 66.93% of the time. On 65,370 actual changes it scored 9.51%. | Repeated labels made the overall task easier. Labels came from access point names. |

The shuffle kept each stop's duration distribution fixed. The timing score detected a deliberately planted dependency in synthetic data. Across the 79 real routes, the median change in joint timing distance was only -0.0165 minutes. The forecast tested one event at a time. Neither test evaluated a whole generated week.

### What the campus demonstration established

In a synthetic noon release, 24 walkers in 12 pairs shared routes to lunch and back. All kept the planned order. The queue reached six people, lunch began 117 seconds late on average and pairs retained 91.7% of planned time together. A separate 240-condition sweep varied the route planner, population, timing rule and random seed. The team supplied the endpoints, walking speeds and service rates. Real walking choices and collision avoidance remain unverified.

The team also converted an external campus dataset, labelled UPC, into 247 floor polygons and tested the software for a human perception study. The project has no transfer scores for that campus or judgments from participants. Those preparations remain separate from the Sabancı evaluation.

[Earlier experiments](../reports/behaviour-retargeting.md) · [Route pipeline](../pipeline/behavior-library/README.md) · [Campus execution](../crowd_simulation/retarget/README.md)

## 3. Do real routines recur across weeks?

**Experiment E2 compared observations with observations.** It asked how much real Wi-Fi behaviour changes before a simulator enters the comparison. It used six weeks at Sabancı University starting 17 October 2016. The team split devices into groups A and B before detecting coordinated movement. After filtering, A contained 12,168 devices and B contained 12,059, with no shared device IDs.

The six weeks supplied 206,030 active device-days, 5,202,097 overlapping windows of two to four stops and 97,902 candidate group episodes. An active device-day counts one device once on a date when it was observed. An episode links stays with evidence of coordination.

### The original comparison

The team learned patterns on one side for three, four or five weeks and checked the opposite side the following week. Swapping A and B gave six comparisons. Earlier patterns covered 87.31-90.39% of eligible complete episodes of at most four segments. They covered 90.41-94.59% of coordinated stays in longer sequences of at least two segments.

Campus occupancy followed a similar daily rhythm in all six comparisons. Individual motifs and lengths of stay differed more than usual in both comparisons for 7 November. The original reference compared single weeks, even when the evaluation pooled several weeks of history.

### Why the reference changed

**Jensen-Shannon divergence (JSD)** measures how much two distributions differ, in bits. Zero means identical proportions. The team divided each test distance by the median distance between earlier weeks. Holding the categories for rare group sequences fixed moved those ratios from 1.28-1.83 to 0.60-0.69 without changing the test distances. The choice of reference could reverse the interpretation.

The revised test compared two earlier weeks with one later week on both sides. It kept the direction and categories fixed and matched the number of windows using earlier data alone.

| Week starting in 2016 | Earlier controls per direction | A to B | B to A |
| --- | ---: | ---: | ---: |
| 7 November | 1 | 0.989 | 1.048 |
| 14 November | 2 | 0.503 | 0.656 |
| 21 November | 3 | 0.769 | 1.104 |

*Individual motif JSD divided by the median historical JSD. Below one means closer than the historical median. These are six related comparisons on three dates.*

The team resampled whole devices 500 times per comparison. The revised point estimates fell below their 95% percentile intervals in all six comparisons. Only 397 of 500 draws had enough windows for B to A on 21 November. Sparse controls and this bias limit the evidence for stable frequencies.

[E2 report](../experiments/e2/implementation-report.md) · [Original results](../experiments/e2/results/e2.csv) · [Corrected comparisons](../experiments/measurements/results/e2-matched.csv)

## 4. How the simulator assigns a routine

**Experiment E1 compared simulated weeks with observed weeks.** The team hid one building at a time during training. The simulator could still see its zones and place types when placing visits. It had to decide how much activity belonged there without fitting the building's observed demand.

### How a prediction reaches the test

**Fit.** For one device group, the code removes target sessions and blocks every five-minute interval they touch. This stops the extractor from inventing consecutive visits across a missing stop. It learns day patterns from the remaining records for the weeks starting 17, 24 and 31 October.

**Generate and assign.** The simulator samples active days and passes visits to the assignment algorithm, called the binder. It searches for compatible locations across campus and preserves returns to the same place. It assumes travel takes 0 minutes within a zone, 2 between zones in one building and 8 between buildings. Capacity is a soft limit estimated from other locations.

**Observe and score.** The code converts scheduled stays back into Wi-Fi sessions. The same detector processes each method without seeing the intended group labels. Predictions are saved and checked by hash before scoring against the other device group. The team repeats the comparison with the groups reversed.

### The six methods

| Method | How it generates a schedule |
| --- | --- |
| B1 Random | Draws destination types independently from observed frequencies. |
| B2 Markov | Predicts the next type from the previous two types. It uses less history when examples are scarce. |
| B4 Timetable | Fits a mixture of authored schedules to hourly activity by place type outside the target. |
| Individual | Samples entire masked days for weekdays or weekends and assigns locations without explicit meetings. |
| Group | Samples coordinated events, assigns participants and places their shared and solo visits. |
| Shuffled | Keeps Group's participants, locations and order. It redraws durations separately for eligible segments. |

### What passed before evaluation

The assignment code recovered every planted visit in five synthetic tests with 24 to 3,000 agents. Tests using masked FENS data exceeded estimated capacity at both 25% and 100% density. A separate run at 25% density verified 12 cases before the 60 full-density development cases.

[Masking](../experiments/e1/masking.py) · [Generators](../experiments/e1/baselines.py) · [Assignment](../experiments/e1/allocation.py) · [Observation](../experiments/e1/observation.py) · [Benchmarks](../experiments/e1/results/binding-benchmark.json)

## 5. Where the FENS pilot lost activity

The first full test used the engineering building, FENS, in the week starting 7 November. Six methods, both directions and five random seeds produced 60 cases. Every case produced fewer than half the observed motif windows. Forty also fell below half the observed device-minutes. One device present for ten minutes contributes ten device-minutes.

### Did the score exaggerate the gap?

Small samples can make two distributions look farther apart. The team rescored the same predictions using 200 samples without replacement at 33,987 windows per side. Each real-week reference used the median of six comparisons between different October weeks across device groups.

| Mean over both directions and five seeds | Individual JSD | B2 JSD | Real reference | Individual / real |
| --- | ---: | ---: | ---: | ---: |
| Original counts | 0.07853 | 0.14056 | 0.01283 | 6.12× |
| Matched counts | 0.08631 | 0.14897 | 0.02886 | 2.99× |

*Distances in bits. Ratios average the individual comparisons. The historical distance grew faster than Individual's distance. The new score used exactly the same simulated visits.*

### Did the Wi-Fi detector erase the crossings?

The team followed consecutive stops through assignment and observation for seed 17 in both directions. Only 25 of 259,571 sampled campus transitions went unassigned. Of 10,193 assigned FENS crossings, 10,190 survived detection. At assignment, those crossings already numbered only 20.2% of the observed total. A single crossing can appear in several motif windows.

### What if the model could see FENS history?

A diagnostic called the **oracle** restored October FENS history for the training group. It kept the scene, observation rules, scoring categories, evaluation devices and seeds fixed.

| Mean of ten paired cases | Masked | With history |
| --- | ---: | ---: |
| Motif JSD at equal counts, bits | 0.08631 | 0.05149 |
| Distance in length of stay, minutes | 1.38 | 0.64 |
| Distance in occupancy timing, minutes | 33.62 | 36.58 |
| Device-minutes relative to observed | 49.1% | 81.2% |
| Motif windows relative to observed | 29.2% | 61.4% |

Access to history restored some volume and worsened timing. It changed what the model could learn, so it cannot isolate which part of assignment caused the loss. The team retained the masked generator.

[Measurement replay](../experiments/measurements/implementation-report.md) · [Pilot counts](../experiments/v2/results/volume.csv) · [Exact trace](../experiments/v2/trace.md) · [Oracle](../experiments/v2/oracle.md)

## 6. What the four-building test established

Version 2 of E1 used the weeks starting 14 and 21 November 2016. A **fold** pairs one building and one week with one training direction. FENS, FASS, UM and CP are the four building codes in the study. All 16 folds cleared the minimum of 500 active device-days, with 1,658 to 9,930 observed. Five paired seeds and six methods gave 480 completed cases with no exclusions.

### Three distances and two checks on volume

Motif JSD compares the mix of two- to four-stop windows touching the target. For dwell, the team compared the fraction of stays lasting beyond each time up to 30 minutes, accounting for unknown departures. For occupancy, it measured how far the daily profile would have to shift to match observations on a five-minute grid. Both use Wasserstein-1 distance in minutes. Normalizing the daily profile removes information about the number of devices.

| Building | Motifs, bits | Dwell, min | Occupancy, min | Device-minutes | Windows |
| --- | ---: | ---: | ---: | ---: | ---: |
| FENS | +0.0509 | +2.23 | +21.73 | 54.7% | 33.3% |
| FASS | +0.0612 | +0.83 | +38.44 | 29.1% | 23.0% |
| UM | +0.0627 | +1.82 | -15.14 | 51.2% | 20.2% |
| CP | +0.0736 | -0.15 | -15.49 | 104.8% | 131.0% |
| **Pooled** | **+0.0621** | **+1.18** | **+7.39** | **59.9%** | **51.9%** |

*Positive differences favour Individual. Subtract its distance from B2 for motifs and dwell, and from B4 for occupancy. Average paired seeds within folds, then weight folds and buildings equally. The last columns show simulated volume as a percentage of observed volume.*

| Pooled comparison | Baseline | Individual | 95% interval for the difference | Valid draws |
| --- | ---: | ---: | ---: | ---: |
| Motifs, bits | 0.28747 | 0.22536 | 0.0602 to 0.0643 | 996 |
| Dwell, min | 2.97 | 1.79 | 1.14 to 1.24 | 1,000 |
| Occupancy, min | 46.89 | 39.51 | 5.09 to 8.62 | 1,000 |

### Why a positive average was insufficient

Each paired advantage needed a positive pooled mean and lower interval bound, with gains in at least three buildings. Occupancy improved in two. Omitting FASS changes its pooled gain to -2.97 minutes. Each fold needed both volume ratios within 50-200%. Twelve folds missed the window minimum and six missed the minutes minimum.

The rule also required 1,000 complete resamples. Four CP samples lacked the required 7,362 windows. This made the registered verdict **inconclusive** and the motif interval descriptive. Resolving those missing draws alone would leave the volume and timing failures in place.

Even with its advantage over B2, Individual's motif distance averaged 1.96 times the matched historical reference across cases. The baseline comparison leaves a gap to real weekly variation.

[Registered rule](../experiments/v2/decisions.md) · [Estimates](../experiments/v2/results/primary.csv) · [Decision](../experiments/v2/results/decision.json) · [Draw counts](../experiments/v2/results/draw-support.csv)

## 7. Which visits are missing?

**New descriptive analysis for this report.** The saved results distinguish windows entirely inside a target from those containing stops both inside and outside it. This split extends the FENS pilot diagnosis to all four buildings. It uses the existing predictions and leaves the registered scores unchanged.

### Where Individual reproduced the observed volume

| Building | Entirely inside | Crosses boundary | All windows | Share of deficit from crossings |
| --- | ---: | ---: | ---: | ---: |
| FENS | 65.4% | 23.7% | 33.3% | 88.0% |
| FASS | 37.0% | 19.2% | 23.0% | 82.4% |
| UM | 44.7% | 13.7% | 20.2% | 85.4% |
| CP | 165.5% | 126.5% | 131.0% | Net surplus |

*The first three percentages average simulated / observed counts across 20 Individual cases per building. Each category has its own denominator. The last column divides the total missing crossing windows by the total missing windows. The same observations serve all five seeds in a fold.*

### Why the distinction matters

In FENS, FASS and UM, windows that cross the boundary account for **82.4-88.0% of the shortfall**. In each building the simulator also reproduced a smaller fraction of crossing windows than of internal windows. That second comparison matters because crossing windows are common in the observations.

UM offers a direct comparison. Individual generated 44.7% of internal windows and 13.7% of crossing windows. B2 generated 1.8% and 28.6%, respectively. B2 produced more crossings while losing most internal sequences. A method could improve one count simply by moving stops out of the building.

### Why a campus-wide increase is risky

CP had a net surplus. Its mean window ratio was 172.1% on 14 November and 89.9% on 21 November. Increasing every building's activity by the same factor could worsen the excess in the first week. The pattern calls for separate measures of where visits land and how much activity each day contains.

These counts describe the output. They cannot tell whether the missing routines disappeared when the team hid the building or whether the binder assigned compatible routines elsewhere. Only the two FENS runs in Section 5 trace individual transitions through the detector.

[Case counts](../experiments/v2/results/cells.csv) · [Reproduce this calculation](window_breakdown.py) · [Development trace](../experiments/v2/results/transitions.csv)

## 8. How did the six methods compare?

| Method | Motif JSD, bits | Dwell, min | Occupancy, min | Device-minutes | Windows |
| --- | ---: | ---: | ---: | ---: | ---: |
| B1 Random | 0.3904 | 2.96 | 125.54 | 62.6% | 80.2% |
| B2 Markov | 0.2875 | 2.97 | 123.98 | 60.3% | 77.5% |
| B4 Timetable | Separate | 10.37 | 46.89 | 55.3% | 4.6% |
| Individual | 0.2254 | 1.79 | 39.51 | 59.9% | 51.9% |
| Group | 0.2673 | 2.30 | 39.72 | 63.2% | 38.9% |
| Shuffled | 0.2672 | 2.28 | 39.98 | 61.5% | 38.3% |

*Equal building means over 80 cases per method. Lower distances are better. The last two columns give simulated / observed volume. B4 scored 0.7930 bits at 1,283 windows per side. All other methods used 7,362, so B4's motif score is separate.*

### More detected groups, less accurate size and duration

The detector reconstructs **tracks**, sequences of apparent group activity in Wi-Fi records. It found 453 tracks per case for Group, 302 for Individual and 1,041 in observations. Group's size distribution differed from observations by 1.56 devices versus 0.13 for Individual. Its lifetime distance through 60 minutes was 8.84 minutes versus 2.42. There are no verified labels for social membership.

For the mix of group structures, each comparison used the same number of tracks for the observations, Individual, Group and Shuffled. The available count varied from 168 to 476. Group reduced structural JSD by 0.00471 bits on average. It improved in FASS and UM and lost in FENS and CP.

### Did keeping the original durations help?

Shuffled preserved each meeting's participants and assigned places while redrawing segment durations. Only 47 of 80 pairs had enough shared patterns to compare timing. On those pairs, Group's joint timing distance was 1.55 minutes smaller on average. The other 33 lacked five complete timing examples per side for a common pattern. Their effects remain unknown.

### What the engineering checks rule out

The audit verified all 80 paired assignments and found zero schedule overlaps or failures to put members together. Scheduled demand exceeded the model's estimated capacity by 2,009,530 person-bins, including 997,341 for Group and 962,297 for Shuffled. A person-bin counts one excess person in one 15-minute interval. Actual crowding is unknown.

The group generator also changes how many visits people make and where they go. To isolate coordination, a future comparison would need to hold individual activity fixed while varying who meets whom.

[Method means](../experiments/v2/results/methods.csv) · [Paired results](../experiments/v2/results/coordination.csv) · [Timing control](../experiments/e1/timing_control.py) · [Audit](../experiments/v2/results/audit.json)

## 9. Which experiment would change the direction?

**Proposals for discussion.** The agreed position is to keep version 2 as the exploratory baseline. The most useful next test would follow the same routines through the choices that put them inside a building or across its boundary. The key distinction is whether a crossing was missing from the available choices or lost when the model ranked those choices.

### Follow the same sampled days through assignment

Use the October training period and 7 November development week. Start with FENS in both directions and the same five seeds. Keep the later weeks as historical comparisons. Record three counts for every type of adjacent stop pair and time of day. Count sampled pairs, pairs with at least one feasible crossing assignment, and pairs assigned across the boundary. Retain the count after observation as a final check.

| What the development run shows | What to test next | What would weaken that explanation |
| --- | --- | --- |
| Few compatible pairs reach assignment. | Hide a second, known source building during training. Measure which visit types and return patterns disappear under masking. | The same types and times remain well represented after masking. |
| Pairs exist but crossing options are scarce. | Keep sampled days fixed. Compare the current search with a wider search that reserves room for feasible crossings. | The wider search adds few feasible options. |
| Options exist but are seldom chosen. | Keep the candidate lists fixed. Vary one travel or capacity cost at a time, retaining hard feasibility rules. | The chosen crossings barely change, or gains cost too many internal visits. |

### What would count as progress?

Compare paired changes in internal and crossing counts, active device-days, minutes per active day, motif mix, timing and excess demand. Reject a simple increase in crossings as an explanation if it only relocates the deficit. Learn settings outside the target. Use the target's development observations for diagnosis and keep them out of the generator.

### Two separate research questions

**Coordination.** Start from the same individual days. Match visit totals by type and hour, then compare shared events with a control that permutes feasible participant assignments. Check how often the detector recovers planted meetings before interpreting real tracks.

**Execution.** If the team reopens the scene work, replay exactly the same schedules with and without queues. Measure missed visits and lost time together before and after walking. A new campus or untouched dates would be needed for an independent test of transfer.

[Agreed scope and open questions](status.md) · [Candidate search](../experiments/e1/candidates.py) · [Current decision rule](../experiments/v2/decisions.md)

## 10. Evidence and reproducibility

### What changed between versions

The first E1 protocol compared Group with B4 on motif shape. Its registry contains 12 completed predictions for the later weeks, with no completed scoring report located. Those records are separate from the 12 early runs at reduced density. The revised protocol made Individual the primary model and required three comparisons plus volume checks. It generated all 480 cases afresh. E2 had already examined both later weeks, so the evaluation remains exploratory.

### How to interpret the intervals

The primary motif comparison averaged distances over 200 samples of 7,362 windows per side, drawn without replacement. The training categories and a category for unseen patterns were fixed for each fit. The historical reference used six directed October comparisons. B4 supported only 1,283 windows at its minimum. Its primary comparison uses all occupancy observations. Ranking its motif score against the primary scores would mix sample sizes.

For each of 1,000 bootstrap draws, the team resampled whole devices within each group and paired simulation seeds within each fold. It used eight inner samples for matched JSD per draw and basic 95% intervals. The intervals condition on the fitted models, weeks, scene, detector and window count. They omit uncertainty in training and the historical reference. The 480 cases share observations.

### What was verified

The original audit checked all 480 prediction hashes. It independently recomputed 495 quantities from 30 cases in FENS for 14 November, A to B, and rebuilt pooled differences from 80 combinations of fold and seed. Maximum discrepancies were below 0.00000001. The team used a 12-CPU Windows host with Python 3.12.1, NumPy 1.26.4, SciPy 1.17.0 and three workers. The population seeds were 17, 43, 73, 101 and 137.

For this report, all six documented test suites passed again on 18 December. Their 228 checks cover E1, E2, measurements, version 2, group detection and the earlier pilot. Section 7 uses aggregate counts only. The full simulation and the original independent audit were not rerun for this report.

### Repository guide

| Purpose | File or command from the repository root |
| --- | --- |
| Earlier pilots and literature review | [reports/behaviour-retargeting.md](../reports/behaviour-retargeting.md) |
| Weekly comparisons and corrections | [experiments/e2/implementation-report.md](../experiments/e2/implementation-report.md) and [experiments/measurements/implementation-report.md](../experiments/measurements/implementation-report.md) |
| Frozen settings and run instructions | [experiments/v2/configs/prereg-e1-v2.json](../experiments/v2/configs/prereg-e1-v2.json) and [experiments/v2/implementation-report.md](../experiments/v2/implementation-report.md) |
| Check the public results | `python -B -m unittest experiments.v2.tests.test_results` |
| Rebuild the boundary comparison | `python -B project/window_breakdown.py` |

Full reproduction requires the original local Wi-Fi records, staged observations and saved models. The aggregate checks above run without device histories. Keep private records local.
