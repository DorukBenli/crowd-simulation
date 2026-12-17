# Correct the measurements

Scope locked for this exploratory replay on 16 December 2026, before revised scoring.
Implement [tasks 01–05](../../project/todo.md) on the existing Sabancı snapshot at
`d004f056`. Keep the simulator, detectors, split, source fits, predictions, v1
protocol and original tables intact. No M5 scoring, new verdict or tuning. The
scientific objective here is to quantify sensitivity to the measurement changes.

## E2 calendar

All dates are Mondays in 2016. Each row runs twice, once with every pool on A
and every target on B, then with every pool on B and every target on A.
Use the immediately preceding two weeks for each target. Take the median
over the listed earlier controls in the same direction. The old table used
expanding 3/4/5-week pools and medians over single pairs in both directions.

| Pool | Test | Historical pools → targets |
| --- | --- | --- |
| Oct 24 + Oct 31 | Nov 7 | Oct 17 + Oct 24 → Oct 31 |
| Oct 31 + Nov 7 | Nov 14 | previous control plus Oct 24 + Oct 31 → Nov 7 |
| Nov 7 + Nov 14 | Nov 21 | previous two plus Oct 31 + Nov 7 → Nov 14 |

Three prior weeks cannot furnish a three-week pool followed by a fourth
historical week. Report unavailable references and ratios as null with counts
and reasons, never fill with a shorter or future control. Within each fold
freeze the training-arm motif vocabulary and group sequence categories for
the target, controls and resamples. Use an explicit other category. Compare
old and new references, including an intermediate full-count calculation.
Retain the original exploratory E2 scope, with 500 whole-device draws.

## E1 development replay

Use 17, 24 and 31 October for training. Restore cached device profiles and
check them against fresh extraction. Verify the 60 original FENS cells for
7 November, seeds 17, 43, 73, 101 and 137 in both directions. Keep the six
unequal-week single-to-single October controls for the **one simulated week**
versus one real week. Hold each fit's vocabulary fixed.

For motif JSD match Individual, B2, observations and every control side at
the minimum full window count across both swaps and all seeds. Show other
methods separately when they cannot supply that count, with their own common
minimum and identically sized reference. B1 can join the primary count.
Group and Shuffled share a smaller count for their paired diagnostic, and
B4 has a separate count. No upsampling or trimming for volume,
dwell or occupancy. The initial E2 plan used the minimum across each fold
and its controls. Before scoring, restrict that choice to earlier dates
so even changing the test volume cannot affect a reference. Use 90% of
the smallest historical side (rounded down, at least one when nonempty),
leaving room for ordinary week-to-week and device-bootstrap fluctuations.
If the test has fewer windows, its matched estimate is unavailable. Use
independent streams for historical and test comparisons.
Use 200 deterministic independent draws of counts without replacement per
distribution (seed 701), sharing the observed draws. Average the JSD, then
take the median of the real pair means. Report undefined zero or missing
samples. Keep full counts alongside estimates.

Compare B2 minus Individual on motif JSD and 30-minute restricted dwell W1,
and B4 minus Individual on occupancy W1. Recompute original full-count paired
intervals as v1 did not publish these contrasts. Use E1's basic 95% intervals,
1,000 draws, seed 701, whole real devices within arm shared across weeks,
regions and methods, and paired whole simulation seeds. For matched JSD
average eight inner subsamples per bootstrap draw to bound cost. Report
valid draws. Check scalar distances and original hashes independently.

## Execution and limits

Implement design, sampling, cache and uncertainty tests before replay.
Run the E1 and E2 suites, validate saved inputs, score E2 and M4 separately
on local CPU, and check arithmetic, completeness and reproducibility.
Allow roughly 15 minutes of compute and 4 GB working memory per scorer.
Keep private histories under ignored output only. Stop after verified
aggregate results and handoff or a documented unavailable input. The next
project priority remains outside this run.

## 16 December follow-up on the six audit findings

Reproduce and repair the reported edge cases in tasks 02–05. Keep the dates,
fit, seeds, sample budgets and all published estimates fixed for comparison.
Use small synthetic failures first. Then run the same E1 and E2 commands,
compare against the pre-fix registry hashes and independently verify M4 in
an isolated results directory. Allow 15 CPU minutes per scorer. Do not
generate predictions, inspect M5 outcomes or start task 06.

1. Share the real-feature path between writing and verification. Prefer v2
   and retain a v1 read fallback for historical aggregate verification.
   Preserve device occupancy only where needed. Compare the existing v2
   cache to an independent regional extraction even on a warm run.
2. Keep the point estimate's folds and buildings fixed on every bootstrap
   draw. Invalidate incomplete draws and report missing intervals safely.
   Reproduce the opposite, constant regional effects from the audit.
3. Check both E2 sides for undersized samples. Exclude all-other training
   subsamples in group sequence JSD, reporting an undefined value if none
   qualify. Reject reserved vocabulary entries and invalid count arguments.
   Normalize NumPy integer stream labels without changing existing streams.
4. Run all three test suites and both replays. Check the six published files
   against the original hashes. Explain any change before updating the report.
