# Evidence ledger

| Claim | Type | Evidence and scope |
| --- | --- | --- |
| Every M4 method-seed row fell below 0.5 for windows. Forty fell below 0.5 for minutes. | Observation | [60 reconciled rows](results/volume.csv) from [original cells](../e1/results/m4-cells.csv) and [long metrics](../e1/results/m4-metrics.csv). The [test](tests/test_volume.py) checks both bounds and the partition. |
| The observation stage kept 10,190 of 10,193 assigned boundary transitions. | Observation | [Stage counts](results/transitions.csv), [exact matching procedure](trace.md), seed 17 only in each direction on November 7. |
| Observation loss alone cannot explain the pilot boundary deficit. | Interpretation | The bound schedules already have about one fifth of the observed crossings. The [same trace](trace.md) leaves masking versus spatial assignment unresolved. |
| Revised scoring reproduced 240 development values and the three pooled differences. | Numerical check | [Pilot audit](results/pilot-check.json), [prior values](../measurements/results/e1-cells.csv). The smoke bootstrap used 20 draws only to check execution. |
| The gate is conjunctive and ignores secondary distances. | Implementation | [Decision procedure](decision.py), [separate failure tests](tests/test_decision.py) and [protocol](decisions.md). |
| Allowing training-arm FENS data improved both volume ratios and two distances but worsened occupancy W1. | Development observation | [Ten paired cases](results/oracle.csv) and [settings and residual gaps](oracle.md). Masked scene, support and sensor retained. |
| The revised design covers 480 unique cases in a separate run. | Protocol check | [Timestamped registration](configs/prereg-e1-v2.json), [matrix](results/dry-run.json), [checks](tests/test_protocol.py). This enumeration alone provides no results. |
| All 480 predictions completed. All 16 folds were eligible. | Observation | [Cells](results/cells.csv), [eligibility](results/eligibility.csv), [audit](results/audit.json) and [execution registry](registry.jsonl). |
| All three pooled differences favored Individual. Occupancy improved only in FASS and FENS. | Observation | [Building and pooled results](results/primary.csv), [leave-one-building-out comparisons](results/bootstrap.json). |
| The registered verdict is inconclusive. There were 12 window and six minute failures, and four CP draws below the common sample count. | Rule application and diagnostic | [Decision](results/decision.json) and [resampled totals](results/draw-support.csv). No change to the sample count after scoring. |
| Group increased detected counts and had a small average structural advantage. Timing could only be compared in 47 of 80 pairs. | Secondary observation | [Paired results](results/coordination.csv) and [method means](results/methods.csv). No membership ground truth or causal identification. |
