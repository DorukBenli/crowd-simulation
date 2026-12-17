# Where FENS crossings disappear

**Observation preserved 10,190 of 10,193 assigned boundary transitions.** For seed 17 on 7 November, the simulated population had only 20.2% as many boundary transitions as the observed population even before Wi-Fi detection. The largest gap is already present by spatial assignment. This diagnostic cannot separate the effects of losing FENS routines during masking and choosing new locations for anonymous slots.

| Train → evaluate | Transition | Assigned | Exact match after detection | Observed target |
| --- | --- | ---: | ---: | ---: |
| A → B | Incoming | 2,490 | 2,490 | 12,471 |
| A → B | Outgoing | 2,453 | 2,451 | 12,662 |
| A → B | Internal | 7,693 | 7,688 | 14,517 |
| B → A | Incoming | 2,667 | 2,666 | 12,636 |
| B → A | Outgoing | 2,583 | 2,583 | 12,716 |
| B → A | Internal | 8,425 | 8,419 | 14,846 |

## Source, sampling and assignment

The [transition table](results/transitions.csv) separates the three October weeks from the one-week simulation. Before masking, October contained 499,614 campus transitions in A and 500,666 in B. Of these, 104,228 and 103,589 touched FENS. Masking removes all FENS stops before anonymization. The extracted templates contain 387,854 and 389,692 linked visit pairs campus-wide. They have lost building identity, so FENS direction is undefined at this stage. These are aggregate counts under different extraction conditions. They cannot be matched across masking by individual trajectory.

The simulated week sampled 128,498 and 131,073 template handoffs. Every offered handoff either received places or belonged to an unassigned day for which no feasible candidate existed. The latter accounted for zero and 25 handoffs respectively. Thus almost all handoffs remained somewhere on campus. How often they were placed across the FENS boundary is a separate question.

## Verification

The [replay](trace.py) joins each sampled template handoff to its assigned locations by synthetic agent, day and both visit intervals. A detected pair must have the same agent, day, start and end of both stays, and both places. All detected transitions had an exact match. The replay verified both original prediction digests and reproduced all saved regional transition and volume counts. Counts of adjacent transitions and overlapping two- to four-stop windows are different units.

An initial proxy counted same-day stays separated by at most ten minutes. That rule also links some distinct spans and overstated crossings at assignment by 1,457 across both directions. The exact table above supersedes that estimate. Both are preserved for inspection. Only seed 17 was traced in each direction. The observed targets and simulations represent different populations.

Run `python -B -m experiments.v2.trace` from the repository root with the original M4 private caches. The [initial replay](trace-registry.jsonl) and [exact replay](registry.jsonl) preserve the two analyses. Local intermediate summaries remain under `output/v2/trace`.
