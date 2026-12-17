# Corrected Wi-Fi measurements

16 December 2026 · [Tasks 01–05](../../project/todo.md) · **Implementation complete** · **Scientific outcome mixed**

**The FENS pilot reproduced the 6.12× to 2.99× change.** Matching the window counts made the real-week reference 2.25 times larger. Individual's own distance increased by 9.9%. The ratio fell by 51.1% because the denominator grew faster. The predictions and their volume stayed the same.

Individual had smaller distances than the designated baselines in both directions on 7 November 2016. It still produced only 49.1% of observed device-minutes and 29.2% of motif windows, below the 50% lower bound on both measures. These are development results. The revised decision rule, oracle, volume diagnosis and four-building evaluation remain outside this replay.

## FENS development results

Each direction averages five simulation seeds. The combined row weights directions equally. Ratios are means of cell ratios, computed before rounding. JSD is in bits and lower is better.

| Train → evaluate | Individual full → matched | B2 full → matched | Real reference full → matched | Individual / real full → matched |
| --- | ---: | ---: | ---: | ---: |
| A → B | 0.07716 → 0.08464 | 0.13990 → 0.14819 | 0.01285 → 0.02891 | 6.01× → 2.93× |
| B → A | 0.07991 → 0.08799 | 0.14122 → 0.14975 | 0.01280 → 0.02881 | 6.24× → 3.05× |
| Both | 0.07853 → 0.08631 | 0.14056 → 0.14897 | 0.01283 → 0.02886 | 6.12× → 2.99× |

The W1 distances and their references use all observations in both scoring procedures. Dwell uses the restricted Kaplan–Meier integral through 30 minutes. Occupancy compares normalized mass over the 288 five-minute bins of the day.

| Direction | Individual dwell | B2 dwell | Real dwell | Individual occupancy | B4 occupancy | Real occupancy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A → B | 1.440 | 3.607 | 0.335 | 33.050 | 66.646 | 27.141 |
| B → A | 1.322 | 3.489 | 0.335 | 34.198 | 62.861 | 27.141 |
| Both | 1.381 | 3.548 | 0.335 | 33.624 | 64.754 | 27.141 |

### Paired differences and 95% intervals

Positive differences favor Individual. The [original intervals](../e1/results/m4-contrasts.csv) concerned other contrasts. We recomputed the full-count intervals below on the same primary pairs as the corrected intervals. The matched and full W1 intervals agree exactly.

| Direction | B2 − Individual JSD, full | B2 − Individual JSD, matched | B2 − Individual dwell, min | B4 − Individual occupancy, min |
| --- | ---: | ---: | ---: | ---: |
| A → B | 0.06274 [0.05870, 0.06692] | 0.06356 [0.05969, 0.06771] | 2.167 [1.990, 2.292] | 33.60 [28.39, 40.04] |
| B → A | 0.06132 [0.05725, 0.06573] | 0.06176 [0.05764, 0.06635] | 2.167 [2.079, 2.247] | 28.66 [24.59, 33.71] |
| Both | 0.06203 [0.05922, 0.06507] | 0.06266 [0.05985, 0.06589] | 2.167 [2.071, 2.247] | 31.13 [27.77, 35.38] |

All ten seed pairs and all 1,000 bootstrap draws contributed to each combined comparison. The [cell table](results/e1-cells.csv) retains all six methods and the full window counts. The [controls](results/e1-controls.csv), [contrasts](results/e1-contrasts.csv) and [bootstrap details](results/e1-bootstrap.json) give unrounded results.

### Sampling and uncertainty

- E1 evaluates one simulated week against one observed week. Its reference is the median over the six directed cross-arm comparisons between different October training weeks. E2 has a different unit of comparison, described below. Each E1 fit retains the masked training vocabulary and one unseen bucket, with smoothing of 10⁻⁶ after normalization.
- The minimum across the primary simulated and real distributions, all seeds, both swaps and all control sides was 33,987 windows. B1 also supplied that many. Group and Shuffled share 25,825 windows. B4 supplied only 3,223 at its minimum. Each smaller comparison has its own identically sized reference. **Do not rank JSD values or ratios across these sample sizes.** B4's primary comparison is occupancy, which uses full counts.
- Point estimates average 200 multivariate hypergeometric draws without replacement, using deterministic streams from seed 701. A distribution resets to its full counts for each repetition. Methods share the same observed subsamples and use common random numbers for each paired simulation seed. Each real control distance averages its subsamples before taking the median over controls. Empty samples cannot be upsampled. The development replay requires all 60 inputs and stops if a required distribution is empty.
- The E1 bootstrap resamples entire real devices within arms, reusing multiplicities across weeks, regions and methods. Within each fold, it jointly resamples simulation seeds 17, 43, 73, 101 and 137 across all comparisons. Each simulated population stays intact. The matched statistic averages eight inner subsamples per draw. The basic interval reflects the 2.5th and 97.5th percentiles around the point estimate. These intervals condition on the fitted models, observed weeks, support, detector and scene. They do not measure uncertainty in the reference ratios.

## E2 historical controls

The [calendar](plan.md#e2-calendar) uses the preceding two weeks to predict one later week. With just three earlier weeks on 7 November, a three-week historical pool would leave no earlier target. Each direction therefore has one earlier two-to-one control on 7 November, two on 14 November and three on 21 November. All controls have the fold's direction. A missing control makes the reference unavailable. Zero references yield no ratio.

The table shows the campus-wide individual motif reference in bits. The intermediate column changes the calendar, direction and vocabulary together. The last sampling step isolates the effect of equal counts within that design. [All 156 rows](results/e2-matched.csv) include the original and revised distances, individual controls and valid draw counts. [The JSON record](results/e2-matched.json) gives the exact dates and settings.

| Test week | Direction | Old reference | Two-week full reference | Matched reference | Matched test | Windows per side | Valid matched draws |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nov 7 | A → B | 0.00699 | 0.00775 | 0.00849 | 0.00839 | 426,108 | 500 |
| Nov 7 | B → A | 0.00699 | 0.00731 | 0.00806 | 0.00844 | 419,923 | 500 |
| Nov 14 | A → B | 0.00902 | 0.00759 | 0.00834 | 0.00419 | 426,108 | 499 |
| Nov 14 | B → A | 0.00902 | 0.00739 | 0.00817 | 0.00536 | 419,923 | 500 |
| Nov 21 | A → B | 0.00706 | 0.00747 | 0.00838 | 0.00644 | 402,652 | 443 |
| Nov 21 | B → A | 0.00706 | 0.00728 | 0.00809 | 0.00894 | 408,631 | 397 |

Within each fold the vocabulary comes from its training arm's two-week pool. Individual motifs require one occurrence and group sequences require five. Other keys share one bucket. Every comparison uses the same categories, including empty bins, and the original smoothing for its family. The group coverage library still measures recurrence from each pool. Coverage and correlation are displayed as one minus the statistic.

For individual motif windows and group track sequences, use 90% of the smallest historical control side, rounded down with a minimum of one for nonempty inputs. This exploratory choice leaves room for volume variation while keeping the test distribution out of the reference, even through the sample size and random stream. Insufficient samples yield a missing estimate. Daily distinct-place, rank-frequency and conditional movement diagnostics have different observation units and retain full counts.

**E2 uncertainty remains limited.** Whole-device draws combine a device's contributions across both weeks before resampling. All full-count metrics had 500 valid draws. Group intervals use full counts with fractional attribution to detected members. No matched group interval is reported because fractional bootstrap mass is not a count of tracks. The matched individual intervals use eight inner subsamples and exclude draws with too few windows. The point fell below the percentile interval in every fold, consistent with the earlier E2 resampling bias. Treat these as diagnostics. The 21 November estimates also condition on having sufficient volume. Neither significance nor equivalence follows from these intervals.

## Audit follow-up

On 16 December we addressed all six findings in the measurement audit. **The published numbers did not change.** Both scorers ran again, and the six output files matched the SHA-256 hashes from the earlier runs. The [isolated M4 replay](audit.py) used only the current real feature cache. It verified all 60 prediction digests, recomputed the six methods for FENS A → B with seed 17 and checked the original pooled shape and group contrasts. The maximum absolute discrepancy was 5.68 × 10⁻¹⁴ against a tolerance of 10⁻⁸.

| Finding | Correction and verification |
| --- | --- |
| Independent verification depended on the old filename. | [The verifier](../e1/verify.py) now uses the scorer's cache path. [Stage tests](../e1/tests/test_verify.py) cover v2 alone, a stale legacy file alongside v2 and legacy alone. |
| Bootstrap draws could lose a fold or building and still count. | Each aggregate draw requires every unit used in its point estimate. In a [fixture with constant +10 and −10 minute effects](../e1/tests/test_primary_uncertainty.py), the old interval was [0, 10] on 200 draws. The corrected interval is [0, 0] on the 153 complete draws. If no draw qualifies the interval is undefined. Seed pairing within a fold is unchanged. |
| E2 identified a sample shortfall only on the test side. | [E2 tests](../e2/tests/test_matched.py) now require the same reason for either side falling below the budget, including 50 training windows and 100 test windows against a budget of 90. |
| Sparse group subsamples could have no known training sequences. | [The matched scorer](../e2/runner.py) excludes those paired subsamples before taking the mean. If none qualify, it returns a missing score. |
| Invalid sample sizes and category collisions could pass silently. | [E2 tests](../e2/tests/test_matched.py) reject duplicate and reserved keys and invalid sample counts. [Sampling tests](tests/test_sampling.py) reject boolean sizes and check that NumPy and Python integers seed identical streams. |
| Missing intervals broke export, repeated cache reads could hide stale features, and simulation files stored unnecessary profiles. | [Pilot tests](tests/test_pilot.py) check blank interval bounds and detect a stale warm cache. The pilot re-extracts regional features from detector records. [Runner tests](../e1/tests/test_runner.py) confirm real device profiles survive caching and simulated files retain aggregate occupancy only. Existing sealed predictions were left intact. |

These are development checks. The E2 bias and volume limitations above remain. The audit did not score M5 or set its decision rule.

## Reproduction and checks

Use the repository root with the existing private E2 observations, source CSV, M4 sealed predictions, masked fit bundles and detector caches. Keep private files under ignored local storage. The commands below only write revised public outputs under this directory and versioned derived caches under local output.

~~~powershell
python -B -m experiments.measurements.e2
python -B -m experiments.measurements.pilot
python -B -m experiments.measurements.audit
python -B -m unittest discover -s experiments/e1/tests
python -B -m unittest discover -s experiments/e2/tests
python -B -m unittest discover -s experiments/measurements/tests
~~~

The [registry](registry.jsonl) records the Windows CPU runs, base revision, code and input hashes, timings and memory. The environment used Python 3.12.1, NumPy 1.26.4 and SciPy 1.17.0. We verified all 60 prediction digests and recomputed their original distances with the independent scalar implementations. We checked each E1 point-estimate subsample against squared SciPy Jensen–Shannon distance in base 2. The cached device arrays reconstruct total, weekday and weekend occupancy. All 92 tests passed after the audit, up from 81 in the original replay. The [evidence ledger](evidence-ledger.md) links checks to results.

Changes cover the E1 [cache](../e1/runner.py) and [bootstrap](../e1/uncertainty.py), E2 [runner](../e2/runner.py), [individual](../e2/individual.py) and [group](../e2/groups.py) scorers, shared [sampling](sampling.py), [E1](pilot.py) and [E2](e2.py) replay commands, [tracking](tracking.py), tests and project notes. The original v1 lock and historical outputs remain in place. No new protocol was frozen. No `research` invocation was necessary.
