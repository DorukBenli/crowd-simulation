# E2 evidence ledger

| Claim | Type | Evidence and check |
|---|---|---|
| The six evaluation comparisons are chronological and use disjoint device IDs. | Observation | [Audit](experiments/results/audit.json) checks both directions, all 12 arm-weeks and membership in the observed arm-week. The local extraction manifest also checks the raw split. |
| 24,227 observed device IDs contribute 206,030 active device-days. | Observation | Sum the A/B observed device counts and inspect device_days in the [independent audit](experiments/results/audit.json). The raw split contains additional devices before filtering. |
| Group episodes recur at the reported rates in the next device cohort. | Observation | [Fold CSV](experiments/results/e2.csv), multi_segment_coverage and full_sequence_coverage. The [original miner](experiments/results/audit.json) agrees on all six library sizes and both coverages to three decimals. |
| Campus-wide occupancy profiles are within the historical median for all comparisons. | Observation | Filter the [fold CSV](experiments/results/e2.csv) to the unsuffixed occupancy_w1_min rows. The check concerns normalized profile shape. |
| Individual motif and dwell differences exceed that reference in both 7 November comparisons. | Observation | [Fold distances and reference ratios](experiments/results/e2.csv) for k=3 and [control observations](experiments/results/e2.json). |
| Frequency stability depends on which rare group sequences are pooled. | Diagnostic | [Fixed-vocabulary calculation](experiments/results/support-diagnostic.json) changes the denominator alone. It uses the same training arms and zero target-week information. |
| Bootstrap percentiles can be displaced from the point estimates. | Diagnostic | [Counts outside intervals](experiments/results/support-diagnostic.json). They do not justify formal claims of equivalence. |
| More training history causes higher generalization. | Unsupported | Training history and calendar week vary together. Only three dates and two related device splits are available. |
| These results establish friendships, unique people, cross-building transfer or animation quality. | Unsupported | No social labels, person-level ground truth, held-out building or simulation appear in E2. |

The [run registry](experiments/registry.jsonl) records the source, versions, method, seeds, timings, machine configuration and the unsuccessful infrastructure attempt. The [test log](experiments/logs/tests.txt) separates passed and skipped checks.
