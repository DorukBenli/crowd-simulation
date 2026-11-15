# Data-derived reusable movement assets: final methodology and results

Historical report. The runnable entry point and current outputs are documented in [README.md](README.md). Superseded generated run folders were removed on 2026-11-15; their old output links are archival references, not current paths.

## 1. Executive summary

Extended the same `wifi/pipeline/behavior-library` workflow to learn reusable movement patterns from existing per-device Wi-Fi state sequences. It exports 90 portable assets with observed location order, empirical timing and independent-device/day support, an offline catalog, target bindings, schedules and illustrative trajectories. Existing LLM interpretation and social-behavior APIs remain intact; the [earlier workflow report](workflow-report-2026-11-14.md) is preserved.

The final catalog contains 30 transitions, 25 returns, 20 alternating routes, 10 multi-stop routes and five loops. All 90 recur in later held-out weeks. Second-order next-AP prediction reaches 27.39%, versus 20.99% for first order. These are AP-sequence results, not activity recognition. Student/professor roles and lecture attendance remain unverified.

Start with the [interactive catalog](experiments/movement-patterns-v2/catalog.html), [usage guide](movement-patterns-guide.md), [asset index](experiments/movement-patterns-v2/catalog.json) and [results](experiments/movement-patterns-v2/results.json). Generated outputs remain local and ignored by Git; source, scripts and reports remain trackable.

## 2. Problem definition

The user clarified that an asset means a reusable movement pattern learned from data. Input is the complete schema-1 full-graph dataset: five-minute run-length-encoded AP associations. Output is an ordered location-slot recipe with joint timing samples, support, summaries and provenance. Reuse binds slots to a new environment and controls timing.

The source lacks metric coordinates, room functions, timetables and verified occupations. Devices are not equivalent to people. The task supports symbolic movement proxies and contextual hypotheses, not automatic classification of students or professors.

## 3. Related work

The [eight-paper review](../../../research/reusable-movement-patterns-2026-11-14.md) records six full-text reviews and two abstract-only access limits. TiPam [P1] motivates preserving time and order. PrefixSpan [P2] motivates sequence-level support, adapted here to contiguous windows. Robotics reviews [P3, P4] motivate parameterized reuse; continuous primitives require unavailable coordinates. Daily mobility generation [P5] motivates chronological and order-sensitive evaluation. Event-log quality [P6] motivates explicit gaps. Temporal factorization [P7] and motion-encoding comparisons [P8] provide adjacent background; their inaccessible full results were not used numerically. No novelty or reproduction claim is made.

## 4. Final methodology

1. Verify state-file bytes and SHA-256 against the manifest. Validate row counts, device uniqueness and complete, nonoverlapping RLE partitions.
2. Divide each device week into source-local calendar days. Split at every unknown interval and midnight. Flag span endpoints as censored observed stays.
3. Mine contiguous AP tuples of lengths 2–4. Count each tuple once per device-day for support. Require >=20 device-days, >=5 devices and >=3 dates for the primary catalog.
4. Select one random occurrence per device-day, then a seeded reservoir of up to 128 joint duration vectors per pattern. Preserve censor flags, start-minute and weekday. Quantiles describe the reservoir; histograms describe case representatives.
5. Select 30 patterns per length, reserving up to five places per observed shape and filling the remainder by support. Ties are deterministic. Support-only selection remains a comparison.
6. Replace AP identifiers by equality-preserving slots: A→B→A becomes L0→L1→L0. Keep source mapping in a separate local audit index. Portable JSON has no raw AP/device IDs, and includes version/hash validation and provenance.
7. Bind slots to authored target names/coordinates. Seeded replay samples a joint timing vector and scales observed stays plus separately specified travel durations. Emit `stay`/`move` instructions; straight-line trajectories are illustrative. Context labels require a source and are marked user supplied.

Bounded contiguous mining, thresholds, reservoirs and shape quotas are task-specific engineering choices, not full PrefixSpan/TiPam implementations. This extension makes no API calls. The existing optional LLM workflow does not supply empirical movement evidence.

## 5. Implementation

The existing package now contains `pattern_data.py` (streaming/mining/baselines), `pattern_assets.py` (validation/binding/replay), `pattern_eval.py` (evaluation), and `patterns.py` (CLI/catalog/examples). Sixteen focused tests were added in `test_patterns.py`. The new `movement-patterns` command is equivalent to `python -m social_behaviors.patterns`. No new runtime dependencies were added.

Reproduction and verification scripts live in this pipeline's `experiments/` directory. All new modules are included in the wheel and were verified from an isolated installation, without relying on the editable source.

## 6. Experimental setup

Fixed before implementation: train on weeks beginning 2016-10-17, 10-24, 10-31 and 11-07; test on 2016-11-14 and 11-21. The source has 20 nonempty weeks; this bounded regular-term experiment is not exhaustive. Train contains 40,323 device-weeks, 147,726 observed device-days and 1,402,627 within-span transitions. Test contains 19,611 device-weeks and 73,997 observed device-days. Devices can recur across splits: this tests future time, not new-person generalization.

First-order prediction selects the most frequent next AP given the previous AP. Second order uses the previous two, backing off to first order and then global frequency. Both use identical test positions with two preceding observations; unseen contexts remain in the denominator. Timing baselines use uncensored training runs. MAE uses uncensored positions within matched held-out windows; overlapping windows can count a position repeatedly.

Fixed diagnostics: support thresholds 10/20/50 with identical size caps, and hypothetical additional edges from bridging one five-minute unknown interval. Python 3.12.1/Windows/CPU, seed 7, no GPU/API spending. Results record source/code hashes, configuration, platform/processor and Git HEAD. Peak memory was not instrumented. V1 took 31.46s; v2 took 30.22s.

## 7. Results

### Prediction and timing

| Metric | Baseline | Pattern-aware comparison | Shared denominator |
|---|---:|---:|---|
| Next-AP accuracy | First order: 20.9909% | Second order: 27.3885% | 563,493 positions |
| Observed-stay MAE | Global median: 10.2725 min | Pattern-position median: 9.8191 min | 127,851 uncensored matched positions |
| Observed-stay MAE | AP median: 10.2151 min | Pattern-position median: 9.8191 min | Same 127,851 positions |

Next-AP improvement is +6.3976 percentage points (about 30.48% relative); 95.8424% of second-order contexts were seen in training. Correct predictions: 118,282 first order; 154,332 second order. Timing MAE improves by 0.4534 minutes versus global median and 0.3960 minutes versus AP median. No significance claim: positions overlap and devices repeat. Most next-AP predictions are still incorrect.

### Final catalog coverage

| Length | Assets | Matched / total held-out windows | Occurrence coverage | Device-day coverage among eligible days |
|---|---:|---:|---:|---:|
| 2 | 30 | 48,222 / 689,202 | 6.9968% | 23,641 / 62,446 = 37.8583% |
| 3 | 30 | 11,819 / 563,493 | 2.0975% | 7,192 / 55,996 = 12.8438% |
| 4 | 30 | 3,758 / 464,149 | 0.8097% | 2,217 / 49,639 = 4.4662% |

All 90 selected assets occur in test. This does not imply high coverage: the capped catalog covers a small fraction of all route windows, especially longer ones.

Actual extracted examples:

| Pattern | Observed-stay medians (minutes) | Support |
|---|---|---|
| [L0→L1→L0](experiments/movement-patterns-v2/assets/pattern-4cd658e6410a10d9.json) | 50, 10, 45 | 482 device-days; 343 devices; 26 dates |
| [L0→L1→L0→L2](experiments/movement-patterns-v2/assets/pattern-9ce9dae551dc1ae0.json) | 40, 10, 40, 10 | 121 device-days; 112 devices; 23 dates |
| [L0→L1→L2→L0](experiments/movement-patterns-v2/assets/pattern-838266b8f882cf3a.json) | 10, 10, 10, 20 | 56 device-days; 52 devices; 24 dates |

Medians are descriptive proxies, including censored observations; these examples have no verified activity names.

### Diagnostics and verification

After independent-device/date filtering, support thresholds 10/20/50 retain 32,578 / 15,867 / 5,789 candidates. They select the same capped final catalog, so coverage is unchanged. The support floor is not the limiting factor for these top assets. Bridging five-minute gaps would introduce 220 transitions in train and 173 in test; the primary method excludes them, and they are not validated physical transitions.

All 55 package tests pass (39 previous, 16 new). All 12 original planner hashes match and their plans validate. Each final asset passes JSON reload and 18 environment/seed/time-scale combinations: 1,620 successful instantiations, repeated against the installed wheel. CLI schedules/trajectories match the API. The wheel includes new modules and excludes generated runs/credentials. Catalog JavaScript passes Node syntax checking; browser-rendered appearance/interaction was not verified. See [verification record](experiments/movement-patterns-v2/verification.json).

## 8. Iterative improvements

The synthetic smoke run passed before full-data work. V1's training-selected support-only catalog contained 30 transitions, 28 returns, 30 alternations, two multi-stop routes and zero loops. This imbalance motivated one refinement: per-shape reservations under the same size/support constraints. V2 contains all five shapes.

Diversity trades frequency coverage for variety: length-3 occurrence coverage decreases from 2.1693% to 2.0975%, and length-4 from 1.0223% to 0.8097%; length-2 is unchanged. Retain v2 for reusable catalog variety, retaining v1 and support-only metrics. The catalogs match different timing positions, so their MAEs must not be compared as if evaluated on the same set. Prediction baselines are unchanged. This is an exploratory refinement using the same held-out weeks, not an independent confirmation. No further tuning was performed.

## 9. Discussion

H1 is supported in the limited sense that all selected routes recur later, with modest coverage. H2 has higher descriptive second-order accuracy. H3 has modest timing-MAE reductions on the final matched uncensored positions. Mechanical checks establish consistent rebinding/replay, not realistic behavior transfer to another setting.

An asset can be used in a lecture-room scenario with supplied context, but this is authoring. It is not evidence that the original users attended lectures or held particular occupations.

## 10. Limitations

AP changes may be radio handoffs; no correction or physical ground truth was evaluated. Missing bins are substantial, and gap splitting yields incomplete routines. Five-minute resolution/censored boundaries limit timing precision. Reservoirs balance device-days, while timing evaluation weights occurrences. Patterns overlap and are not independent. Identical canonical shapes from different source routes remain separate assets with different distributions, not merged clusters. Quotas support browsing, not proven semantic diversity. Geometry, coordinated groups, lecture meaning and occupations require additional data. One-campus temporal evaluation does not establish population or geographic transfer.

## 11. Conclusion and reproduction

Completed research, design, implementation, two full-data configurations, baseline comparisons, reuse checks and documentation under the same pipeline. New mining stayed local. The earlier six-summary export approval was not reused.

```powershell
.venv\Scripts\python.exe wifi/pipeline/behavior-library/experiments/run_patterns.py --output wifi/pipeline/behavior-library/experiments/my-new-pattern-run
.venv\Scripts\python.exe -m unittest discover -s wifi/implementation/social-behavior-library -p test_*.py
```

Choose a new run directory. See [guide](movement-patterns-guide.md), [methodology](methodology.md), [TODO](TODO.md), [implementation log](implementation-log.md), and [iteration log](iteration-log.md).

## References

- [P1] Yang, H.; Yao, X. A.; Whalen, C. C.; Kiwanuka, N. (2025). *Exploring Human Mobility: A Time-Informed Approach to Pattern Mining and Sequence Similarity*. IJGIS. [Manuscript](https://pmc.ncbi.nlm.nih.gov/articles/PMC11906185/).
- [P2] Pei, J.; Han, J.; Mortazavi-Asl, B.; Pinto, H.; Chen, Q.; Dayal, U.; Hsu, M.-C. (2001). *PrefixSpan: Mining Sequential Patterns Efficiently by Prefix-Projected Pattern Growth*. ICDE. [Paper](https://hanj.cs.illinois.edu/pdf/span01.pdf). Foundational exception.
- [P3] Saveriano, M.; Abu-Dakka, F. J.; Kramberger, A.; Peternel, L. (2023). *Dynamic Movement Primitives in Robotics: A Tutorial Survey*. IJRR. [Preprint](https://arxiv.org/pdf/2102.03861).
- [P4] Gutierrez, N. B.; Cloud, J. M.; Beksi, W. J. (2026). *Movement Primitives in Robotics: A Comprehensive Survey*. arXiv. [Text](https://arxiv.org/html/2601.02379).
- [P5] Wang, W.; Osaragi, T. (2024). *Learning Daily Human Mobility with a Transformer-Based Model*. ISPRS IJGI 13(2), 35. [Article](https://www.mdpi.com/2220-9964/13/2/35).
- [P6] Dakić, D.; Stefanović, D.; Vučković, T.; Žižakov, M.; Stevanov, B. (2023). *Event Log Data Quality Issues and Solutions*. Mathematics 11(13), 2858. [Article](https://www.mdpi.com/2227-7390/11/13/2858).
- [P7] Yin, B.; Leurent, F.; Chevalier, P.; Liu, L. (2024). *Exploring 2-D temporal patterns of individual mobility using non-negative matrix factorization*. Transportation Research Procedia 78, 87–94. [Abstract](https://www.sciencedirect.com/science/article/pii/S2352146524000656); full text unavailable.
- [P8] Jahn, L.; Wörgötter, F.; Kulvicius, T. (2022, revised 2024). *Comparison of Motion Encoding Frameworks on Human Manipulation Actions*. arXiv. [Abstract](https://arxiv.org/abs/2211.13024); full text unavailable through retrieval.
