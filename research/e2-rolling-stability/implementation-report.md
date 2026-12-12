# E2 | Weekly stability of Sabancı Wi-Fi behaviour

**Implementation complete. Scientific outcome mixed.** The study tests whether motifs extracted from earlier weeks recur in the next week among different devices. Each comparison uses observed Sabancı records on both sides. No simulated population, held-out building or external campus enters E2.

The group library matched **87.31–90.39% of eligible complete episodes** and **90.41–94.59% of coordinated stays in multi-stay episodes**. The campus-wide daily occupancy profile stayed within the median historical distance in all six comparisons. Individual motif shapes and restricted dwell times exceeded that reference in both directions for the week of 7 November. Stability therefore depends on the metric and the evaluation week.

![Group motif coverage and individual distance relative to earlier weeks](experiments/results/stability.svg)

The upper panels show coverage with conditional 95% device bootstrap ranges. The lower panels show each individual distance divided by its historical reference. The dashed line marks equality with the median historical distance. The horizontal axis changes both the amount of training history and the calendar week.

## Observations and design

The source comprised 9,036,763 CSV rows. The clock-corrected reader excluded 213,592 records with invalid or missing times, 363 nonpositive intervals and 3,158 intervals over 24 hours across the file. It retained 3,368,184 session fragments in the six selected weeks before deduplication and campus filtering. The name-based dictionary contained 609 access points, 13 excluded and 127 with unknown type. No access point received a type inferred from held-out occupancy.

After filtering and binning, **12,168 devices in A and 12,059 in B** contributed 206,030 active device-days, 5,202,097 overlapping individual motif windows and 97,902 candidate group episodes. The arms shared zero device IDs. Assignment used the existing hash partition before grouping. A person carrying multiple devices can still occur in both arms.

Training began on 17 October 2016. For each history length, the library for one arm used all earlier weeks. Evaluation used only the opposite arm in the next week. Both directions were run. The chronological histories overlap, so these six observations are related. Some weeks were already used in earlier project work. The results are descriptive.

The historical reference for each distance is the median of all pairs of different earlier weeks, using the earlier week in one arm and the later week in the opposite arm, in both directions. The three windows provide 6, 12 and 20 directed reference values respectively, drawn from 20 unique historical comparisons. The evaluation week never enters its reference. A ratio below one means the measured distance was smaller than the median reference. It does not establish statistical equivalence. No E2 acceptance threshold was specified.

## Individual routines

Parentheses give the ratio to the historical reference. Jensen–Shannon divergence (JSD) uses base 2. Wasserstein distances (W1) are in minutes.

| Evaluation week | Train to test | Motif shape JSD | Dwell W1 | Occupancy W1 |
|---|---|---:|---:|---:|
| 7 Nov | A to B | 0.00910 (1.303) | 0.18526 (1.308) | 11.57283 (0.522) |
| 7 Nov | B to A | 0.00923 (1.321) | 0.19601 (1.384) | 11.89476 (0.536) |
| 14 Nov | A to B | 0.00335 (0.371) | 0.09226 (0.606) | 6.27646 (0.442) |
| 14 Nov | B to A | 0.00362 (0.401) | 0.15182 (0.997) | 5.99417 (0.422) |
| 21 Nov | A to B | 0.00315 (0.446) | 0.03556 (0.244) | 1.13364 (0.215) |
| 21 Nov | B to A | 0.00440 (0.624) | 0.08466 (0.580) | 3.38576 (0.641) |

The occupancy references were 22.18, 14.20 and 5.28 minutes. We pooled device counts by five-minute bin of the day and normalized each profile to unit mass. W1 measures changes in timing. Absolute head counts can differ even with a perfect shape match. The aggregate masks some local shifts. Classroom occupancy exceeded its reference in one comparison and classroom dwell exceeded it in three.

Individual motifs are contiguous two- to four-stop windows with place types and repeated-place slots. Unobserved gaps and midnight break sequences. We used a 30-minute restricted Kaplan–Meier integral for dwell times, excluding each span's unknown first arrival and treating its final departure as censored. Of 2,061,141 stays with known starts, 1,710,306 had observed departures. Small W1 values describe distances between distributions. The underlying Wi-Fi data do not resolve individual movements to fractions of a minute.

Daily distinct-place JSD ranged from 0.00061 to 0.00147. The rank-frequency JSD of visit counts ranged from 0.00056 to 0.00096, while Kendall tau-b for matched places ranged from 0.596 to 0.622. Similar popularity curves can coexist with changes in which places are popular. See the [full 156-row table](experiments/results/e2.csv) for point estimates, intervals, reference distances and ratios, including all seven place types. For correlations and coverage the ratio uses one minus the reported value.

## Group recurrence

The detector uses direct coordination evidence within each arm. The structural library counts repeated place slots and anonymous role presence across one to four zone segments. Each exported motif requires at least 20 roster-days, five devices and three dates. One roster-day counts a given device set at most once per date. Cohorts use at most three same-arm weeks ending in the observation week.

| Training weeks | Train to test | Retained motifs | Multi-segment coverage % | Complete episode coverage % |
|---:|---|---:|---:|---:|
| 3 | A to B | 167 | 90.41 [89.96, 90.88] | 87.31 [86.79, 87.80] |
| 3 | B to A | 175 | 91.25 [90.81, 91.65] | 88.20 [87.78, 88.63] |
| 4 | A to B | 208 | 92.05 [91.59, 92.46] | 88.19 [87.69, 88.64] |
| 4 | B to A | 217 | 92.82 [92.38, 93.23] | 90.08 [89.67, 90.50] |
| 5 | A to B | 254 | 93.41 [92.98, 93.83] | 88.92 [88.36, 89.46] |
| 5 | B to A | 258 | 94.59 [94.26, 94.96] | 90.39 [89.97, 90.83] |

Multi-segment coverage counts coordinated stays covered by a matching window of at least two stays within a longer episode. Complete coverage requires an exact structural match for the entire episode, limited to eligible episodes of at most four segments with coordination evidence. Longer episodes do not enter the complete-episode denominator. The unweighted means across the six comparisons are 92.42% and 88.85% respectively.

These counts cannot be compared directly with the earlier provisional library of 316 motifs. Detecting groups after splitting devices changes observed crowd density, which members remain visible together and the evidence for coordination. The aggregate group counts do not represent verified social groups.

Formation size W1 ranged from 0.0019 to 0.0142 devices with sizes capped at six. Group lifetime W1 ranged from 1.45 to 8.41 minutes and exceeded the historical median in four comparisons. Group lifetime uses the shorter observed follow-up of the two samples and is sensitive to rare long tracks. Origin-conditioned next-outcome JSD ranged from 0.00164 to 0.00355. Every evaluation origin had training support.

### Why group frequency stability remains uncertain

The primary group sequence JSD ranged from 0.01140 to 0.01562. The original reference ratios were **1.28–1.83**. This measure retains sequences observed at least five times in training and pools rarer sequences. Each one-week reference fit usually retains fewer categories than a multi-week fit. That difference can change the comparison even when coverage is high.

A [post-run diagnostic](experiments/results/support-diagnostic.json) held each fold's training vocabulary fixed for all earlier week pairs. The measured evaluation JSD stayed identical, while the reference ratios fell to **0.60–0.69**. The conclusion reverses solely through the definition of the reference. The structural recurrence result is clear. The evidence for stability of relative frequencies is sensitive to vocabulary selection. Future comparisons should fix the vocabulary before comparing methods.

## Uncertainty and verification

Each comparison used 500 whole-device bootstrap draws. The group bootstrap apportions each episode equally among its members, conditional on the detected episodes and fitted library. It cannot express detector uncertainty or uncertainty from additional weeks. All 156 reported metrics had valid intervals. In **22 of 156** cases the observed statistic lay outside its bootstrap percentile range, including every individual motif JSD, group sequence JSD and Kendall tau-b estimate. The empirical ranges for those statistics exhibit resampling bias and should not support significance or equivalence claims. The protocol did not estimate confidence intervals on the reference ratios.

An [independent audit](experiments/results/audit.json) reconstructed four individual metrics from the day records, checked arm membership and all 156 references, and ran the repository's original motif miner on all six folds. Library sizes matched exactly and both coverage metrics matched the original validator's three-decimal precision. A full scoring replay reproduced the numerical outputs, support counts and intervals exactly. The [test log](experiments/logs/tests.txt) records 277 passes and two unrelated skips. The [registry](experiments/registry.jsonl) includes the failed Windows worker-pipe attempt and successful retry. No research skill invocation was necessary.

## Reproduction

Run from the repository root with the original CSV under data/. The tested environment was Windows, Python 3.12.1, NumPy 1.26.4 and SciPy 1.17.0. Matplotlib renders the optional curve. Windows needs IANA time zones available to Python. Use a normal local shell with permission to create multiprocessing pipes. No GPU or network is required.

~~~powershell
python -B -m unittest discover -s implementation/crowd-simulation-group-graph -p "test_*.py"
python -B -m unittest discover -s crowd_simulation/retarget/tests -p "test_*.py"
python -B -m crowd_simulation.retarget.e2_data
python -B -m crowd_simulation.retarget.e2 --pilot
python -B -m crowd_simulation.retarget.e2
python -B -m crowd_simulation.retarget.e2_audit
python -B -m crowd_simulation.retarget.e2_diagnostic
python -B -m crowd_simulation.retarget.e2_plot
~~~

The two data preparation stages took about 217 seconds combined. The pilot took 19 seconds, scoring 58 seconds and the audit 43 seconds on this machine. With intact verified local observations, resume at the scoring command. A clean run regenerates private data under output/e2. Keep that directory, its salt and all per-device artifacts local. Only aggregate results are included here.

Implementation files live under [crowd_simulation/retarget](../../crowd_simulation/retarget/). The e2_data module handles extraction, e2_individual and e2_groups calculate metrics, e2 orchestrates the comparisons, e2_run records provenance, verify_e2 and e2_audit verify results, e2_diagnostic checks sequence pooling, and e2_plot renders the curve. Four test modules cover these interfaces. The original extraction code and v3 document were left intact. The WI-9 checklist links to this report.

[Execution plan](plan.md) · [Decisions](decisions.md) · [Claim ledger](evidence-ledger.md) · [Full results](experiments/results/e2.json) · [Machine-readable task list](tasks.yaml)
