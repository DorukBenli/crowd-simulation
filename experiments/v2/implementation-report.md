# Wi-Fi retargeting across four campus buildings

17 December 2026 · **Implementation complete** · **Scientific outcome mixed** · **Registered verdict inconclusive**

Individual reproduced the distribution of movement motifs better than B2 Markov in all four buildings. It generated less than half the observed motif windows in **12 of 16 folds**. CP was the only building to meet both volume requirements in every fold, and there Individual lost to the baselines on dwell and occupancy timing. **No building met all three distance advantages and both volume requirements together.**

[Registered rule](decisions.md) · [Verdict and all fold ratios](results/decision.json) · [480 cases](results/cells.csv) · [Independent verification](results/audit.json)

![Three paired distance comparisons and the four fold volumes in each held-out building](results/comparison.png)

## Primary comparisons

A positive difference means the baseline was farther from the observations than Individual. Each entry gives the mean paired difference and basic 95% interval. The last two columns are mean simulated-to-observed ratios for Individual. The decision uses every fold separately.

| Building | B2 − Individual motif JSD, bits | B2 − Individual dwell W1, min | B4 − Individual occupancy W1, min | Device-minutes | Motif windows |
| --- | ---: | ---: | ---: | ---: | ---: |
| FENS | 0.0509 [0.0482, 0.0537] | 2.23 [2.17, 2.29] | 21.73 [18.19, 25.46] | 54.7% | 33.3% |
| FASS | 0.0612 [0.0584, 0.0647] | 0.83 [0.68, 1.00] | 38.44 [36.73, 40.82] | 29.1% | 23.0% |
| UM | 0.0627 [0.0590, 0.0667] | 1.82 [1.78, 1.87] | −15.14 [−18.95, −12.38] | 51.2% | 20.2% |
| CP | 0.0736 [0.0685, 0.0801] | −0.15 [−0.21, −0.08] | −15.49 [−21.80, −13.28] | 104.8% | 131.0% |
| **Pooled** | **0.0621 [0.0602, 0.0643]** | **1.18 [1.14, 1.24]** | **7.39 [5.09, 8.62]** | **59.9%** | **51.9%** |

The [primary table](results/primary.csv) includes both distances for every contrast. Pooled Individual and baseline distances were 0.22536 versus 0.28747 bits, 1.79 versus 2.97 minutes for dwell and 39.51 versus 46.89 minutes for occupancy. The mean cell ratio of Individual JSD to its matched historical reference was 1.96. A baseline advantage does not establish equivalence to real weeks.

### Why the joint claim did not pass

- **Activity volume.** Both five-seed mean ratios had to lie in 0.5–2.0 in every building, week and direction. FENS, FASS and UM missed the window floor in all four folds each. FASS missed the minute floor in all four folds and UM in both November 14 folds. All 18 violations were below the floor. Equal building averages conceal these failures because CP generated far more relative activity.
- **Consistency across buildings.** At least three building means had to favor Individual on each distance. Motif shape won in four and dwell in three. Occupancy won in two. Omitting FASS changes the occupancy advantage from +7.39 to −2.97 minutes. See the [leave-one-building-out results](results/bootstrap.json).
- **Interval completeness.** All point estimates were available. Both W1 comparisons had 1,000 valid draws. For CP on November 14, A → B, four whole-device resamples supplied only 7,040, 7,116, 7,207 and 7,328 windows against a fixed budget of 7,362. The [count replay](results/draw-support.csv) accounts for all four missing draws. The CP and pooled motif intervals use the remaining 996 draws and are descriptive. The rule requires all 1,000, so the [formal verdict](results/decision.json) is inconclusive. Even with full draw support, the observed volume and occupancy conditions would still fail.

## What the FENS development experiments established

All 60 November 7 [development cases](results/volume.csv) had too few windows and 40 had too few device-minutes. In the [seed-17 trace](trace.md), only 25 of 259,571 sampled campus handoffs lacked a feasible assignment. Observation preserved 10,190 of 10,193 assigned FENS crossings. The initial short-gap proxy joined some separate spans. Exact agent, interval and place matching supersedes it. The trace locates the deficit before observation. Building identity is absent from extracted templates, so the trace cannot separate masking from location choice.

The [ten-pair oracle](oracle.md) allowed the training arm's October FENS histories while holding the masked scene, sensor, scoring vocabulary, seeds and evaluation arms fixed. Coverage rose from 49.1% to 81.2% for minutes and from 29.2% to 61.4% for windows. At 33,987 windows per side, motif JSD fell from 0.08631 to 0.05149 bits against a 0.02886 real-week reference. Dwell W1 fell from 1.38 to 0.64 minutes. Occupancy W1 rose from 33.62 to 36.58 minutes. A target-blind correction did not follow from these results, so we [retained the original generator](decisions.md#model-decision-after-development). The conditional changed-model rerun did not apply.

## Design, controls and uncertainty

The [lock](configs/prereg-e1-v2.json) was written at 07:19:57 UTC, before the [dry enumeration](results/dry-run.json) and execution. The v1 lock, its 12 completed prediction records and all M4 tables are intact. The earlier E2 study examined the same November weeks. This is an exploratory evaluation on one campus, even with the new registration.

We used full-density, device-disjoint arms. Each fit masked the target building during the weeks starting October 17, 24 and 31. The simulator assigned routines across the campus and passed each generated week through the common Wi-Fi detector. The opposite arm supplied the observed weeks starting November 14 and 21. Both directions, five paired population seeds and six methods gave 480 completed cases. All 16 folds met the [500 active device-day floor](results/eligibility.csv), with 1,658–9,930 observed device-days. There were **zero excluded or failed cases**.

The six methods were B1 Random, B2 Markov, B4 Timetable, Individual, Group and Shuffled. The [method table](results/methods.csv) includes coverage for all six. We applied the masked vocabulary and unseen category to contiguous two- to four-stop windows touching each building. We averaged 200 samples without replacement at the common primary minimum of 7,362 windows, determined by the October 31 CP observations in B. B4 had only 1,283 at its minimum. Its JSD is not comparable to the primary JSD. Its designated comparison uses all occupancy observations. The [192 historical control rows](results/controls.csv) cover six directed unequal October week pairs at each of two budgets for 16 folds. The median matched control is descriptive and conditional on the sample count.

Dwell W1 integrates Kaplan–Meier survival differences through 30 minutes. Occupancy W1 compares unit-mass profiles on the five-minute daily grid. We averaged paired seed differences within folds, folds within buildings and buildings equally. The bootstrap reused whole-device draws within each arm and resampled intact populations by paired simulation seed. Matched JSD used eight inner draws per bootstrap sample. The intervals condition on the realized fits, sample count, scene, detector and dates. They omit training and historical-reference uncertainty. The 480 method-weeks are correlated.

## Coordination is secondary

Group averaged 453 detected tracks per case, Individual 302 and the observations 1,041. Matching 168–476 tracks per side within each seed, the mean Individual minus Group structural JSD was +0.00471 bits. Group improved in FASS and UM and worsened in CP and FENS. Its group size and lifetime distances were 1.56 devices and 8.84 minutes versus 0.13 devices and 2.42 minutes for Individual. Group's mean unseen share was 57.1% versus 33.2% observed. The mean Shuffled minus Group timing difference was +1.55 minutes among the 47 supported pairs. The other 33 lacked common keys with five complete vectors per side. These [paired diagnostics](results/coordination.csv) cannot establish true social membership or isolate coordination from changes in marginal demand.

The [audit](results/audit.json) found zero device overlap, schedule overlaps or co-location errors. All 80 Shuffled binding checks passed. Soft capacity overflow totaled 2,009,530 person-bins over all predictions, including 997,341 for Group, 962,297 for Shuffled, 41,997 for B4 and 7,895 for Individual. B1 and B2 recorded zero. These are proxy-capacity violations, not measured crowding. The [prediction registry](registry.jsonl) records them per case.

## Verification and reproduction

The [independent replay](audit.py) checked 495 quantities across all 30 FENS A → B cases for November 14. The maximum absolute difference was 3.63 × 10⁻¹³ or less. Rebuilding the 80 paired seed comparisons, building means and pooled effects gave a maximum discrepancy below 1.07 × 10⁻¹³. Both meet the 10⁻⁸ tolerance. The [pre-lock development check](results/pilot-check.json) reproduced 240 prior values exactly.

Use the original local Windows workspace with Python 3.12.1, NumPy 1.26.4, SciPy 1.17.0, private E2 staged files, masked E1 fits and M4 outputs. The [manifest](configs/prereg-e1-v2.json) records the base revision, exact source hashes, input hashes, settings and seeds. Private outputs stay under ignored `output/v2`. The three-worker execution took 10,905 seconds including scoring and audit, with about 662 MB of private evaluation files. The initial oracle capacity check and worker-pipe failures are retained in the [blocker log](blockers.yaml). The approved local retry used the same settings.

Run from the repository root. The existing registration is immutable. The one-time command `python -B -m experiments.v2.run freeze` refuses to overwrite it. The execution command validates and reuses matching sealed predictions while repeating scoring. The final figure uses Matplotlib.

~~~powershell
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
$env:MKL_NUM_THREADS='1'
$env:PYTHONHASHSEED='0'
python -B -m experiments.v2.volume
python -B -m experiments.v2.trace
python -B -m experiments.v2.oracle
python -B -m experiments.v2.pilot_check
python -B -m experiments.v2.run dry
python -B -u -m experiments.v2.run execute --workers 3
python -B -m experiments.v2.tables
python -B -m experiments.v2.diagnostic
python -B -m experiments.v2.figure
python -B -m unittest discover -s experiments/v2/tests
python -B -m unittest discover -s experiments/e1/tests
python -B -m unittest discover -s experiments/e2/tests
python -B -m unittest discover -s experiments/measurements/tests
python -B -m unittest discover -s implementation/crowd-simulation-group-graph -p "test_*.py"
python -B -m unittest discover -s crowd_simulation/retarget/tests -p "test_pilot*.py"
~~~

All 228 checks passed across the six suites. Changes are confined to [experiments/v2](./) and the [project checklist](../../project/todo.md) and [decision log](../../project/status.md). The [evidence ledger](evidence-ledger.md) links claims to artifacts. No `research` invocation was necessary. Originality and external validity were not assessed.
