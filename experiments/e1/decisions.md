# E1 Written Decision Rule and Protocol Record

## Pre-M4 Pilot Decision Rule (Written Before Scoring)

- **Timestamp (UTC)**: 2026-12-13T21:45:55.073480+00:00
- **Branch / Base revision**: `behavior-generation` / `84a5252b0bdb7a90b5b20e4d2d32ca7481aa94c7`
- **Protocol draft SHA-256**: `8204af84dbce354d6e229e34990efc43f43bdaae1d2f4a8522a93e1630310c27`
- **Study classification**: Locked exploratory replication within Sabancı University (2016 Wi-Fi dataset; earlier E2 and planning diagnostics already inspected some of these weeks; no claim of a previously untouched confirmatory dataset).

### 1. Split, Isolation, and Eligibility
- **Calendar**: Training weeks W1–W3 (`2016-10-17`, `2016-10-24`, `2016-10-31`); M4 development week W4 (`2016-11-07`, FENS only); M5 locked evaluation weeks W5–W6 (`2016-11-14`, `2016-11-21`, regions `FENS`, `FASS`, `UM`, `CP`).
- **Device partition**: Pre-staged device-disjoint arms `A` and `B` (`identity.partition`, verified overlap = 0). Both swap directions `A->B` and `B->A` run independently; no cross-arm pooling.
- **Three-stage isolation**: `fit(masked_source, static_scene, fit_config)` never opens evaluation weeks or opposite arm; `predict(fit_bundle, scene, calendar, seed)` seals predictions and hashes them before `score(...)` opens evaluation features.
- **Density**: 25% thinning (`sha256(f"{seed}:{key}")[0] < 64` applied before extraction) is strictly for the 12-row smoke check. M4 (60 rows) and M5 (480 rows) use 100% full arm density. Smoke and M4 rows never enter M5 primary estimates.
- **Eligibility**: One-way scoring-side gate of ≥ 500 distinct active `(device, date)` pairs with ≥ 1 retained bin in region R per `(eval_arm, region, eval_week)` at full density (skipped for smoke). Publish counts and exclusions separately before inspecting scores. Never replace a sparse region.

### 2. Primary Estimand, Support, Controls, and Missingness
- **Primary unit**: Individual typed repeated-place 2–4-stop contiguous windows (`motif_library.occurrences`) touching region R (unclipped before window enumeration).
- **Fixed support**: Built per `(train_arm, region, density)` strictly from masked training windows outside R, plus explicit `__OOV__` bin. Individual support = all observed masked training keys; group support = structural window miner floor (≥ 20 roster-days, ≥ 5 devices, ≥ 3 dates, 1–4 segments with ≥ 1 coordinated segment). Identical vocabulary mapping across all 6 methods, real evaluation, and real-week controls.
- **Metrics**:
  - Primary shape: Base-2 `motif_shape_jsd`, smoothing `1e-6` after normalization, fixed support + `__OOV__` (bits).
  - Group shape: Base-2 unsmoothed `motif_shape_jsd` on fixed group structural support + `__OOV__`, plus group size W1 (devices) and restricted Kaplan–Meier lifetime W1 (horizon 60 min).
  - Dwell W1: Restricted KM survival L1 (horizon 30 min) on observed-start in-R stays (retaining outside-R context for boundaries; unknown ends right-censored).
  - Occupancy W1: Linear-clock minute-of-day W1 on `0, 5, ..., 1435` min, plus weekday/weekend, NRMSE divided by mean real occupancy, peak time, and device-minutes.
  - Timing ablation: Real-weighted `sliced_w1` (128 fixed unit directions per dimension, seed 271) on common supported 2–4-segment keys with ≥ 5 complete uncensored vectors per side.
  - Real-week reference `D_real`: Score-only median across the 6 cross-arm unequal week pairs among W1–W3 (`cohort_window=1`, frozen outside-R support). `D_sim / D_real` is descriptive; zero/missing floor returns `null` with reason.
- **Undefined semantics**: Empty raw distributions, unidentified KM tails, zero denominators, or missing common timing keys return `null` with an explicit reason code. Undefined comparisons remain strictly distinct from negative ones.

### 3. Paired Contrasts, Uncertainty, Volume Safeguard, and Decision Rule
- **Contrasts** (positive favors `Ours-Group`, computed per paired `(region, eval_week, direction, seed)` BEFORE aggregation):
  - Primary shape: `delta_shape = JSD(B4, real) - JSD(Ours-Group, real)`
  - Coordination (secondary): `delta_group = groupJSD(Ours-Individual, real) - groupJSD(Ours-Group, real)`
  - Timing (secondary): `delta_time = slicedW1(Ours-Shuffled, real) - slicedW1(Ours-Group, real)`
- **Aggregation hierarchy**: Mean over 5 paired seeds -> mean over weeks and directions within each building -> equal weight across buildings. Also report per-fold tables, medians, sign counts, per-seed spread, and leave-one-building-out estimates.
- **Uncertainty**: Predeclared basic paired whole-cluster bootstrap (`[2*d - q_0.975, 2*d - q_0.025]`), 1,000 draws, seed 701, arm-stratified whole-device resampling reused across all weeks/regions/methods paired with joint simulation-seed resampling, conditional on fitted models, fixed support, static scene, and realized detector.
- **Volume safeguard (descriptive proposed guardrail)**: For `Ours-Group`, five-seed mean ratio in `[0.5, 2.0]` for BOTH `in_r_device_minutes` and `primary_window_count` in every eligible `(region, eval_week, direction)` fold. Show all methods' volume ratios and show shape results regardless of whether the safeguard holds.
- **Decision rule for primary shape claim**:
  1. Pilot readiness (M4) depends on verified execution, leakage isolation, paired outputs, and reproducible accounting; a negative M4 result does not cancel M5.
  2. Require a defined primary pair for every planned seed in every eligible fold to make an overall positive claim.
  3. Report **evidence of better shape** ONLY if: (a) pooled primary 95% CI lower bound `> 0`, (b) at least 3 of 4 planned buildings have positive mean `delta_shape`, (c) all 4 planned buildings are represented/eligible, and (d) volume safeguard and all audits pass.
  4. If a valid full comparison has nonpositive pooled `delta_shape`, report **no observed average advantage**.
  5. Otherwise report **mixed or inconclusive evidence** with explicit reasons.
  6. Keep group coordination (`delta_group`, alongside recovered group volume, supported mass, OOV, and pre-binding marginals) and duration timing (`delta_time`) strictly separate and descriptive.

## Development Amendments (M4 -> Pre-M5 Lock)

- **Recorded (UTC)**: 2026-12-14T17:56:00+00:00 (strictly prior to freezing `configs/prereg-e1-v1.json`)
- **Scientific parameters / decision rule changes**: **None.** No thresholds, seeds, methods, vocabularies, or decision criteria were retuned after inspecting smoke or M4 results.
- **Engineering bug fixes & memory/speed optimizations applied prior to freeze**:
  1. `population.py` (`_instantiate_event`): ensured every represented segment interval `[start_week_min, end_week_min)` is included in `role_intervals[r]` so participant packing never creates overlapping group stays (eliminated Phase A conflict cuts; regression test added in `test_population.py`).
  2. `timing_control.py` (`build_ours_shuffled`): replaced naive `event_max_end` check with exact per-agent pairwise disjointness across all active `group_anchor` segments AND all immutable `solo` stays (eliminating both joiner-segment backward-slide collisions caught in smoke and cross-midnight `solo` stay collisions caught in M4; regression tests added in `test_timing_control.py`). Clean M4 rerun verified `overlap_errors = 0`, `colocation_errors = 0`, `paired_timing_hashes_verified = 10/10`.
  3. `candidates.py` & `allocation.py`: vectorized NumPy inner beam search, added restricted-master LP column pricing over the fixed width-50 candidate banks (`_solve_phase_b_cg_lp`), switched unmaterialized candidate occupancy sets to compact flat integer cell IDs (`z_idx * 96 + qbin`), added lazy stay materialization for chosen candidates only, and added per-day garbage collection.
  4. `baselines.py` & `runner.py`: released `all_day_templates` in worker processes before binding `Ours-Individual` when `nonparticipating_day_templates` covers both day classes, and fixed the `occupancy_w1_weekend` reference key lookup in `runner.py`.
- **Measured M4 Full-Density Resources & M5 Extrapolation**:
  - Hardware: local 12-CPU Windows host, 15.8 GiB RAM (`~4.7 GiB` free idle).
  - Full-density worker peak RSS: `1,621–1,639 MiB` per worker (down from `7,924 MiB` prior to compact cell-ID and lazy-stay optimizations); parent scoring peak RSS `2,814 MiB`.
  - M4 FENS W4 (`10` folds / `60` cells): `mean_cell_s = 61.15s` (`~367s` per fold on 1 worker); `--workers 3` sealed 3 full folds in `~4.8–6.2 min` (`~20 min` for 10 folds); warm-cache scoring took `37.3s`.
  - Extrapolation for locked M5 (`80` folds / `480` cells across 4 regions × 2 weeks × 2 directions × 5 seeds): at `--workers 3`, predicted wall time is `~2.2–2.7 hours` (plus `~10–12 min` one-time W1–W3 masked bundle caching during `freeze`).
- **Factual M4 FENS W4 Pilot Summary (`verify --stage m4 --independent`: `all_checks_passed = true`, `max_abs_diff = 5.68e-14`)**:
  - Eligibility: `FENS` W4 (`2016-11-07`) arm B = `8,943` and arm A = `8,992` active in-R device-days (`>= 500` floor; both eligible).
  - Primary shape contrast: `delta_shape = JSD(B4, real) - JSD(Ours-Group, real) = +0.5964 bits` (`95% CI [0.5917, 0.6048]`; mean `B4 JSD = 0.7454` vs `Ours-Group JSD = 0.1490`; `Ours-Individual = 0.0785`, `B2 = 0.1406`, `B1 = 0.2796`, `Ours-Shuffled = 0.1493`).
  - Secondary descriptive contrasts: `delta_group = +0.0127 bits` (`95% CI [0.0020, 0.0249]`), `delta_time = +5.0328 min` (`95% CI [1.3088, 8.1431]`, with `4/5` valid pairs on `A->B` and `5/5` on `B->A`).
  - Descriptive volume safeguard (`[0.5, 2.0]` for `Ours-Group`): `vol_ratio_device_minutes = 0.5405` (`A->B`) and `0.5614` (`B->A`) both pass; `vol_ratio_primary_window_count = 0.2300` (`A->B`) and `0.2320` (`B->A`) fall below `0.5` (`volume_safeguard_passed = false`), reflecting blind-spot masking of FENS during training and higher short-window AP switching in real FENS traces. Reported transparently with zero post-hoc retuning.
