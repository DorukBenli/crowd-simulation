# FENS historical-data oracle · 17 December 2026

Giving Individual the training arm's three October weeks with FENS visible improved motif shape, dwell and activity volume on the 7 November development week. Occupancy timing was slightly worse. This exploratory comparison isolates access to historical FENS data within the existing simulator; it does not identify the individual mechanisms behind the remaining deficit.

| Mean across directions and five paired seeds | Masked Individual | Oracle Individual | Matched real-week reference |
| --- | ---: | ---: | ---: |
| Motif JSD, bits | 0.08631 | 0.05149 | 0.02886 |
| Dwell W1, minutes | 1.381 | 0.638 | — |
| Occupancy W1, minutes | 33.62 | 36.58 | — |
| Device-minutes, simulated / observed | 0.491 | 0.812 | 1.0 |
| Motif windows, simulated / observed | 0.292 | 0.614 | 1.0 |

Relative to a ratio of one, 37.0% of the original device-minute deficit and 54.6% of the original window deficit remain, using the mean ratios in the table. The oracle's mean motif JSD is 1.78 times the real-week reference, down from 2.99 times for masked Individual. Approximately 39.4% of the original excess over that reference remains. These are descriptive differences, not confidence intervals or a causal decomposition.

The training fit used full-density October data from the designated training arm, with FENS unmasked. The original masked fit supplied the scene and capacities, AP observation weights, and group scoring support. The same November 7 evaluation arms, seeds, simulator and sensor were used. The original masked Individual vocabulary defined motif categories. All 20 distributions shared a 33,987-window sample size, 200 subsamples and the measurement replay's fixed seed; the matched real-week reference uses the same sample size. W1 and volume use full counts. The [cell table](results/oracle.csv) includes both directions and all seeds.

Predictions were sealed under private `output/v2/oracle`; all ten original masked predictions were checked against their sealed digests, and their full JSD and W1 scores independently reproduced the original M4 table to 1e-10. Fresh and cached real features were compared. The initial oracle fit failed at the masked-only capacity guard; the retry supplied the original masked scene, and the failed and completed fit and prediction attempts are recorded in [the registry](oracle-registry.jsonl). The isolation test runs with `python -m unittest experiments.v2.tests.test_oracle -v`. No held-out November evaluation outcomes were used.
