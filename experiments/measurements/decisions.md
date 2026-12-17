# Development choices on 16 December 2026

The [project decision log](../../project/status.md) records the agreed direction. The [execution plan](plan.md) records the choices used to investigate it. These choices apply to the development replay and remain proposals for v2.

- Use a rolling two-week E2 history to retain a chronological control on the first date. Freeze categories on the target fold's source pool. Use the same direction throughout.
- Before scoring, replace the proposed E2 minimum over all sides with 90% of the historical minimum. This prevents test volume from setting a historical score. Insufficient bootstrap draws stay missing. The [observed valid counts](results/e2-matched.csv) show the trade-off.
- Protect the primary FENS comparison from low-volume secondary methods. Give the smaller samples separate equal-sized references and preserve every full count. The [sampling tests](tests/test_pilot.py) verify the rule.
- Keep the original runner outputs available for v1 and put corrected analyses in a separate replay. Version the real feature cache so old files can remain in place. The [registry](registry.jsonl) records both runs of each scorer.

## 16 December follow-up after the measurement audit

For a given contrast, require every fold and building included in the point estimate to contribute to each valid bootstrap draw. A draw that loses a contributing unit changes the weighting of the comparison. The [opposing-effects test](../e1/tests/test_primary_uncertainty.py) reproduces this error. The project decision on eligibility and missing results for the future four-building verdict remains open.

Apply the group sequence scorer's existing requirement for a known training sequence to each matched subsample. Discard the paired target draw when its training draw has only the pooled category. If no valid pairs remain, the group estimate is undefined. The [sparse fixtures](../e2/tests/test_matched.py) cover both partial and complete loss of support.
