# Sabanci Wi-Fi CSV: data audit for group inference

Full-file scan completed on 14 October 2026 using [profile_sessions.py](../../implementation/crowd-simulation-group-graph/profile_sessions.py), Python 3.12.1, and no third-party packages. Exact counts and daily connection-date totals are in [data-profile.json](data-profile.json). The source CSV was read without modification.

## Measured observations

| Measure | Result | Implication |
| --- | ---: | --- |
| File size | 709,344,159 bytes | Stream/partition the data; avoid a campus-wide all-pairs table |
| Data rows | 9,036,763 | Raw association records, not people or visits |
| Distinct nonempty device IDs | 68,114 | Persistence, ownership, and number of people are unverified |
| Distinct nonempty router names | 613 | Need verified AP-to-zone/coverage mapping |
| Earliest parsed connection | 2016-08-23 16:45 | As recorded; timezone unverified |
| Latest parsed disconnection | 2017-01-16 16:53 | As recorded; does not establish uninterrupted coverage |
| Distinct connection dates | 137 | Inspect the date histogram before choosing evaluation blocks |
| Blank fields / malformed-width rows | 0 / 0 | Placeholder values still require explicit treatment |
| Missing disconnects, represented by `-` | 213,592 (about 2.36%) | Arrival evidence remains; session duration is unknown |
| Rows with both timestamps parsed | 8,823,171 | Before rejecting negative durations |
| Negative-duration rows | 334 | Quarantine and investigate logging/clock issues |
| Zero-duration rows | 29 | No positive overlap evidence at minute resolution |
| Nonnegative complete intervals | 8,822,837 | Population used for the duration quantiles below |
| Intervals longer than 24 hours | 3,155 | Could exaggerate co-presence; inspect timeout semantics |
| Intervals longer than seven days | 71 | Included in the preceding count, not an extra category |
| Maximum nonnegative interval | 43,492 minutes (about 30.2 days) | Not credible evidence of continuously stationary behavior by itself |
| Zero-traffic rows (`kbps = 0`) | 5,316,390 (about 58.83%) | Dropping zero-traffic sessions would discard most rows |
| Invalid/nonfinite/negative `kbps` values | 0 / 0 / 0 | Does not make traffic a behavioral label |
| Device IDs with one row | 20,630 | These cannot support repeated-transition or recurrence inference |
| Median rows per device ID | 3 | The full collection has a substantial sparse-device tail |
| Rows whose router suffix is `@-` | 3,636,754 | Never collapse these routers into one shared physical zone |

The duration nearest-rank quantiles are 10 minutes (25th), **11 minutes (median)**, 31 minutes (75th), 72 minutes (90th), 124 minutes (95th), and 467 minutes (99th). These are recorded association lengths, not validated physical dwell times. They include duplicate/overlapping records if present because those have not yet been measured or removed.

Device-session counts are also highly uneven: the 75th percentile is 12 rows, the 90th 352, the 95th 969, and the 99th 2,256. Eligibility rules should report how many devices and days they retain rather than implying that every device can yield an equally reliable trajectory. Row totals by OS are 6,194,153 iOS and 2,842,610 Android; these are observation counts, not proportions of people.

There are 8,114,231 decreases in connection time between adjacent complete parseable rows. This is a file-order diagnostic, not a count of invalid sessions. Sort device histories before looking for movement.

## Timestamp parsing issue found and handled

All dates use the observed month/day/year structure, with minute-resolution 12-hour clocks. Six period-marker variants occur. Counts below cover both timestamp columns combined:

| Marker | Count | Parser interpretation |
| --- | ---: | --- |
| `AM` | 9,402,573 | Before noon |
| `PM` | 3,684,570 | After noon |
| `ÖÖ` | 741,707 | Turkish before-noon marker → AM |
| `ÖS` | 1,634,032 | Turkish after-noon marker → PM |
| `\u00c3\u0096\u00c3\u0096` | 730,642 | Observed encoding-damaged `ÖÖ` → AM |
| `\u00c3\u0096S` | 1,666,410 | Observed encoding-damaged `ÖS` → PM |
| `-` | 213,592 | Missing disconnection; leave unknown |

The escaped spellings identify exact Unicode code points in the CSV, avoiding misleading display of the encoding-damaged forms. The parser normalizes only these known time markers. It does not rewrite router names or the original file. Interpreting `ÖÖ`/`ÖS` as their standard Turkish AM/PM meanings is an explicit parsing assumption; upstream export documentation would confirm it. Locale normalization does not establish the timestamp timezone.

An English-only parser would miss a large part of the data. After the explicit mappings, **every connection timestamp parses**, and all remaining unparseable disconnections are exactly the `-` placeholders. Noon/midnight behavior was checked for all six marker variants, along with invalid clock/date inputs.

## Consequences for the group method

1. **Clean first.** Detect duplicates and conflicting device intervals before calculating occupancy or pair overlap. This audit deliberately does not equate row counts with occupancy.
2. **Handle missing ends as censored observations.** Exclude them from primary overlap-duration estimates; evaluate any imputation separately with flags and finite bounds.
3. **Use several time scales.** One-, five-, and ten-minute bins are reasonable experiments given the recorded resolution. Long associations and rounded handoffs can create spurious synchrony.
4. **Control dense-location coincidences.** Shared attendance at an AP may reflect a timetable or coverage footprint. Add synchronized transitions, matched controls, and minimum evidence duration.
5. **Separate sparse and well-observed devices.** Report abstentions and coverage; recurrence cannot be assessed for one-session IDs.
6. **Verify geography.** Suffixes such as `FASS` or `UM` are unverified naming hints. `@-` is missing hierarchy information, not one location. No verified coverage map was supplied for this analysis.
7. **Treat device counts as device counts.** No ownership merging or person-count calibration was performed.

## Limits of this audit

This is a streaming descriptive profile of all raw rows. It does **not** measure exact duplicates, per-device overlap, identifier resets, actual movement, AP coverage, social relationships, or group-detection accuracy. It does not identify actual groups. The profiler stores aggregate results rather than device identifiers or individual histories.

The final scan took approximately 55 seconds in this environment; that is a measured scan time, not a forecast for pair extraction or simulation. Both the JSON and the utility document the denominator used for each statistic. See [the method report](group-behavior-methods.md) for the proposed next stages and validation criteria.
