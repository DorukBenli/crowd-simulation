# Research-to-component mapping

See [review](../../../research/behavior-library-2026-11-14.md) for verified references and access limits.

| Technique / source | Purpose and evidence | Applicability / limitation | Decision |
| --- | --- | --- | --- |
| Alternative semantic interpretations, P1 | 100 qualitative samples, not accuracy | Keep intent uncertainty explicit; no occupation labels available | Adapt epistemic separation |
| POI context + Bayesian activity, P2 | Top-three differs substantially from top-one | Context belongs in explicit config; no metric POI dataset | Background |
| LLM check-in training, P3 | Gowalla Acc@1 11.87% | Different input/task and costly training | Reject for this conversion |
| Group representations, P4 | Seq-eth PW P/R 91.7/82.1 | Preserve rosters; coordinates unavailable for model | Retain existing group core |
| Event representation, P5 | Success 0.90 vs 0.82 without events | Supports independently checkable event layer, not social truth | Adapt separation already in code |
| Planner/motion separation, P6 | KIT-ML FID 0.217 | Event exports can feed future consumers; no skeletal generator here | Adapt interface boundary |
| Control-specific evaluation, P7 | Avoidance objectives trade off | Test duration/geometry separately from correctness | Adapt evaluation principle |
| Wi-Fi flow modeling, P8 | Two-year dataset; full results inaccessible | AP data is not metric trajectory evidence | Background only |

Proposed independently: Python packaging, facade API, asset envelope, canonical JSON checksum, compatibility shims, installation/parity tests. None are attributed as algorithms from these papers.
# Extension: reusable observed movement patterns

Source report: [eight-paper review](../../../research/reusable-movement-patterns-2026-11-14.md). Read before designing this extension. Historical analysis follows below.

| Technique | Source | Purpose / evidence | Decision and limitation |
|---|---|---|---|
| Temporal sequence patterns | P1 TiPam | Order and time distinguish routines; designed similarity tests, not role accuracy | Adapt timing/support; no semantic POI assumptions |
| Sequence support | P2 PrefixSpan | Efficient frequent-sequence mining | Adapt to bounded contiguous n-grams, not unrestricted subsequences |
| Parameterized primitives | P3/P4 robotics surveys | Separate stored demonstrations from reuse controls | Adopt slot binding/time scaling; reject metric DMP fit without coordinates |
| Chronological and sequence-sensitive evaluation | P5 daily Transformer | Aggregate agreement can hide order errors | Adopt later-week split and first-/second-order comparisons |
| Gap provenance | P6 event-log quality | Missing event/time information changes interpretation | Preserve unknown gaps; audit hypothetical bridging |
| Temporal profiles | P7 NMF | Adjacent time-structure approach, abstract-only | Background, no implemented baseline claim |
| Reconstruction versus transfer | P8 encoding comparison | Distinct evaluation questions, abstract-only | Test mechanics separately from behavioral validity |

# Named-campus extension: research decisions

See [semantic-campus review](../../../research/semantic-campus-movement-2026-11-14.md), read before design.

| Technique | Source | Purpose/evidence | Decision and limit |
|---|---|---|---|
| Place then activity annotation | S1 Liu et al. | POI top-three success differs materially from first-choice success | Adapt layered semantics; use explicit router catalog and retain ambiguity |
| Temporal place priors | S2 Cheng et al.; S7 Yang et al. | Timing informs place/activity interpretations | Keep observed timing; do not fit unsupported occupational inference |
| Shared-place activity ambiguity | S3 Golze et al. | Multiple roles can use the same location | Allow explicit student/professor scenario assignments on one route |
| Inspectable agent state | S4 Park et al.; S6 Ju et al. | Interactive roles, activities, destinations | Adapt mini-simulation UI; omit costly autonomous memory/planning |
| Grounding and multiple metrics | S5 Wang et al.; S8 Wang/Osaragi | Semantic realism and spatial fidelity can differ | Compare semantic coverage and mechanical fidelity separately |

