# Wi-Fi retargeting tasks

**Next up is task 06.** The [measurement replay](../experiments/measurements/implementation-report.md) is complete. The FENS volume shortfall remains open.

Check off each task when its result is verified and link the test, table or report beside it. Record decisions and their rationale in [status.md](status.md). The [broader research backlog](../behaviour-retargeting-todo.md) covers longer-term work.

## 1. Correct the measurements

- [x] **01 · Design a matched E2 reference.** Write out the training, test and reference weeks for both device splits. Each historical control must compare the same number of pooled weeks against one later week, using only dates before the test. With three prior weeks, a three-week pool plus a fourth historical week is impossible. Test a two-week pool on both sides as one option. Document how unavailable comparisons will be reported. [Calendar and missing results](../experiments/measurements/plan.md#e2-calendar)
- [x] **02 · Implement and test the E2 reference.** Update the [E2 comparison code](../experiments/e2/runner.py) and its [tests](../experiments/e2/tests/). Verify that no test week enters its own reference, both directions use the same calendar, and motif categories stay fixed within each comparison. Produce a table of old and revised reference distances. [Reference table](../experiments/measurements/results/e2-matched.csv) · [Calendar and support tests](../experiments/e2/tests/test_matched.py)
- [x] **03 · Match sample sizes for JSD.** Define which comparisons share a window count, how repeated samples are drawn and what happens when a method has too few windows. Apply the same rule to the real-week reference. Reproduce the [FENS sensitivity check](status.md#evidence-behind-the-decisions) with a fixed seed. Keep full counts for volume reporting. [Sampling rules](../experiments/measurements/implementation-report.md#sampling-and-uncertainty) · [Full counts and matched scores](../experiments/measurements/results/e1-cells.csv)
- [x] **04 · Verify device-level confidence intervals.** Extend the [E1 bootstrap](../experiments/e1/uncertainty.py) to all three primary comparisons and check E2 resampling. Keep each device's history together and pair methods on the same draws and simulation seeds. Restore per-device occupancy when loading [cached features](../experiments/e1/runner.py). Test that cached and fresh inputs give identical results. [Paired tests](../experiments/e1/tests/test_primary_uncertainty.py) · [Cache test](../experiments/e1/tests/test_runner.py) · [E2 checks](../experiments/e2/tests/test_matched.py)
- [x] **05 · Re-score the development pilot.** Compare original and corrected distances, references and paired intervals for both directions of the week starting 7 November 2016. Explain how much the Individual-to-real JSD ratio changes. Keep the [original 60 results](../experiments/e1/results/m4-cells.csv) intact. [Development report](../experiments/measurements/implementation-report.md) · [Paired intervals](../experiments/measurements/results/e1-contrasts.csv)

## 2. Diagnose the FENS volume shortfall

- [ ] **06 · Report volume for all six methods.** For each direction and seed, show simulated and observed device-minutes, active device-days, and motif windows split into internal and crossing windows. Check that the two window counts sum to the total. Flag both required volume ratios outside 0.5–2.0.
- [ ] **07 · Trace missing crossings.** Measure how many transitions survive template extraction, assignment to buildings and simulated Wi-Fi observation. Compare incoming, outgoing and internal transitions. Identify which stage best explains the [observed crossing shortfall](../experiments/e1/results/m4-metrics.csv), or document what remains unresolved.
- [ ] **08 · Run the FENS-only oracle.** Give Individual access to historical FENS data from the training arm for the three October weeks. Keep the simulator, evaluation arm, seeds, observation process and scoring fixed. Compare against masked Individual on 7 November in both directions. Report how much of the shape and volume gap remains.
- [ ] **09 · Decide whether the model needs a change.** Use tasks 06–08 to select a targeted fix or retain the current model. If changed, repeat the FENS pilot with paired seeds and report the effects on all three distances and both volume ratios. Record the decision even if volume still falls short.

## 3. Freeze the protocol and evaluate four buildings

- [ ] **10 · Encode the revised decision rule.** Require Individual to beat B2 on motif JSD and dwell W1, and B4 on occupancy W1. Require both device-minute and motif-window ratios in 0.5–2.0. Specify how intervals, building averages, missing results and per-fold volumes affect the verdict. Test cases where each condition fails separately. Report group coordination separately.
- [ ] **11 · Preregister v2 and verify a dry run.** Document changes from [v1](../experiments/e1/configs/prereg-e1-v1.json). Preserve the [12 earlier prediction records](../experiments/e1/registry.jsonl) and keep their outputs separate. Freeze the revised code, settings, seeds and scoring rules. Check that the dry run lists all expected cases without reading evaluation outcomes.
- [ ] **12 · Run and independently verify the evaluation.** After task 11, evaluate FENS, FASS, UM and CP for the weeks starting 14 and 21 November 2016. With two directions, five seeds and six methods, account for 480 planned results, including any exclusions or failures. Independently recompute one complete fold and the pooled comparisons.
- [ ] **13 · Write the four-building report.** Show per-building and pooled comparisons, intervals, volume ratios, exclusions and the preregistered verdict. Explain limitations from earlier E2 use of the same weeks. Link the aggregate results and record the next research decision in [status.md](status.md).

## Deferred work

Revisit the end-to-end scene and UPC transfer after the four-building report. The G score and full oracle validation remain deferred.
