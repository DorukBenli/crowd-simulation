# Movement-to-intent-to-behavior workflow: implementation and measured evaluation

Historical report. The runnable entry point and current outputs are documented in [README.md](README.md). Superseded generated run folders were removed on 2026-11-15; their old output links are archival references, not current paths.

## 1. Executive Summary

Implemented a runnable workflow using the existing behavior extractor: Wi-Fi graph or metric trajectories → numerical features/group candidates → movement/context baselines → optional `gpt-6-luna` semantic interpretation → versioned parametric motion assets → executable 2D rollouts. A standalone [demonstration](experiments/approved-wifi-workflow/demo.html) shows 14 examples. [Usage](../../implementation/social-behavior-library/LIBRARY.md) provides installation, one-command execution and designer controls.

All 39 tests pass. Existing planner behavior is preserved exactly on 12 baseline runs. Eight synthetic cases were actually interpreted by GPT-6 Luna in two controlled iterations; label agreement remained 5/8, below the context-rule baseline's 8/8. This proof of concept demonstrates workflow execution and controllability, **not improved semantic accuracy**. After explicit user approval of the six aggregate summaries, real Wi-Fi semantic interpretation also completed: six validated GPT-6 Luna outputs, all with high uncertainty, and corresponding reusable assets/rollouts. The earlier export blocker is resolved.

## 2. Problem Definition

The objective is reusable behavior authoring from movement evidence, not merely packaging code. Inputs are the existing schema-1 Wi-Fi group graph, or synchronized metric 2D tracks, with optional authored zone/schedule context. Outputs include features, baseline and LLM interpretations, evidence references, uncertainty/alternatives, recipes with parameter provenance, and synthetic movement. Existing membership plans remain accessible through the Python API and legacy-compatible CLI.

Wi-Fi graph data contain 8,289 group snapshots and 7,205 temporal links across the existing extraction. Standing/walking categories are AP association proxies. They do not provide meter speeds, interpersonal distances, social intent or demographic labels. Metric examples are explicitly synthetic. Success criteria: reproducible execution, validated interfaces, conservative API spending, artifact portability, mechanical fidelity/control and honest baseline comparison.

## 3. Related Work

The [eight-paper review](../../../research/behavior-library-2026-11-14.md) includes seven full-text reviews and one access-limited source. P1/P2 motivate separating trajectory evidence from semantic interpretations and context. P3 demonstrates learned mobility prediction but addresses different targets. P4 motivates explicit group representations. P5/P6 support separating event/semantic planning from physical execution. P7 motivates measuring fidelity and controllability separately. P8 provides Wi-Fi flow background; its full results were inaccessible, so no numerical claim is used from it.

These works do not establish the correctness of the present Wi-Fi social hypotheses. No novelty or reproduction claim is made. The implementation uses task-specific deterministic adapters, an existing planner and a simple authored motion executor rather than training the reviewed architectures.

## 4. Proposed Methodology

1. **Observe locally.** Validate the existing detector graph with the retained graph-fit logic. Select up to six stratified snapshots by proxy category and adjacent membership change. Keep graph/snapshot hashes as provenance. Expose saved extractor diagnostics locally, without identifiers in the API payload. For metric input, validate units, monotonic timestamps and a common time grid.
2. **Extract features.** Metric path length/time yields mean speed; intervals below 0.1 m/s contribute dwell time. Compute displacement, mean pair spacing and its change. Candidate group pairs meet distance ≤2 m and velocity difference ≤0.35 m/s for at least 80% of frames; connected components give group size. Observed population is separate from component size. These thresholds are authored engineering defaults.
3. **Infer hypotheses.** Rules identify dwell, walking, coordinated walking, convergence/divergence and unknown cases. Explicit stop/gate/departure context can support waiting; corridor/class-end context can support transitioning. Intent remains uncertain. Wi-Fi interpretations always have high uncertainty.
4. **Interpret semantically.** GPT-6 Luna receives only numeric aggregates, anonymous batch IDs, generated evidence references and allowlisted contextual enums. Responses use strict JSON schema. Validate record identity, evidence references and Wi-Fi uncertainty. Retain alternatives and suggested parameters. Schema/reference validity does not prove that every explanatory sentence is grounded.
5. **Create assets.** Versioned JSON stores category, semantic explanation, preconditions, trigger, controls, provenance, uncertainty and checksum. Metric summaries override suggested speed/dwell/spacing where available, with range-clamping provenance. Wi-Fi movement parameters remain authored suggestions. Initial mean spacing is calibrated to formation geometry and cohesion.
6. **Execute and vary.** The 2D executor has move/wait/formation states; controls include speed, dwell, population, spacing, cohesion, origin/destination, time step and duration. Gathering/dispersing scale formation radius. Unknown cases remain stationary. It does not perform obstacle avoidance, navigation mesh planning or skeletal animation. Existing eight membership operations are separately preserved and independently replay-validated.

The formation's adjacent spacing is `spacing_m × (1.5 − cohesion)`. Initial calibration accounts for pairwise chord geometry; later designer changes intentionally vary spacing. LLM classification is visible alongside both baselines and is never treated as ground truth.

## 5. Implementation

Source: `wifi/implementation/social-behavior-library/social_behaviors/`.

| Module | Responsibility |
| --- | --- |
| `features.py` | Wi-Fi and metric adapters, context validation, group analysis |
| `semantics.py` | Movement/context rules, strict response schema, outbound projection |
| `llm.py` | Official SDK Responses call, caching, ledger, lock, bounded retries |
| `motion.py` | Motion recipe, integrity checks, designer variants and 2D executor |
| `workflow.py`, `demo.py` | End-to-end command, synthetic fixtures, evaluation, HTML/SVG report |
| `api.py`, retained planner/evidence/catalog modules | Portable scenario recipes and original group-event planning |

CLI entry points: `movement-behavior`, `behavior-rollout`, `social-behaviors`. Python 3.12.1 was used; runtime numerical processing is standard-library Python, with jsonschema for contracts and optional OpenAI/python-dotenv integration. Wheel and source distributions were built; wheel resources and workflow were tested from outside the checkout. No credentials or source graph data are packaged. Exact environment and source hashes are recorded under [experiments](experiments/README.md).

API controls: fixed requested model, standard processing, no tools, no server response storage, 2,400 maximum output tokens, batches of four records, two attempts maximum, 45-second request timeout, bounded exponential backoff. A persistent lock protects a shared spend ledger; reservations are written before calls. Unknown charges retain full reservation. The reserve uses serialized input bytes plus framing allowance, doubled input pricing and the output cap. Published standard prices checked on 2026-11-14 are $0.10/M input and $0.50/M output. [Official model documentation](https://developers.openai.com/api/docs/models/gpt-6-luna?trk=public_post_comment-text). Usage-derived charges are estimates, not invoice actuals; caching discounts are conservatively ignored.

## 6. Experimental Setup

- **Planner parity:** original campus/compact configurations × authored-only/evidence model × seeds 7, 19, 41. Same full graph and configs before/after packaging. Primary criterion: identical canonical output hashes; no accuracy inference.
- **Semantic comparison:** eight deterministic, authored synthetic cases: dwelling, waiting, walking, walking together, gathering, dispersing, transitioning and unknown. Labels belong to the fixture; they are not independent human annotations. Compare movement-only, movement/context rules and actual LLM outputs. Macro-F1 includes the eight fixture labels. This is an engineering regression suite, not a held-out scientific benchmark.
- **Group evaluation:** candidate pair precision/recall against authored synthetic pairs in those scenes.
- **Fidelity:** compare generated mean speed, dwell and mean pair spacing for four simple stationary/straight-motion examples. No Wi-Fi metric fidelity score is computed.
- **Controls:** fixed template-derived walking-group recipe, varying speed, cohesion or target geometry one at a time. Waiting recipe dwell varied separately. All rollouts seed 7.
- **Resources:** CPU-only, no training/GPU. Local final cached workflow runtime approximately 0.37 seconds; live runtimes are recorded in their respective JSON files. Memory usage was not instrumented. API ceiling $2 total in the shared ledger.

## 7. Results

| Semantic method | Correct / 8 | Accuracy | Macro-F1 |
| --- | ---: | ---: | ---: |
| Movement-only rules | 6 | 0.750 | 0.667 |
| Rules + authored context | 8 | 1.000 | 1.000 |
| GPT-6 Luna, initial input contract | 5 | 0.625 | 0.521 |
| GPT-6 Luna, corrected population contract | 5 | 0.625 | 0.521 |

The context baseline improves fixture agreement by 25 percentage points over movement-only (33.3% relative accuracy increase). This reflects the fixture's construction and is not evidence of real-world improvement. GPT-6 Luna did not improve agreement. It preferred dwelling for slowly converging/diverging entities and walking together over the contextual transitioning label. These disagreements expose both threshold ambiguity and the difference between movement and purpose.

Group pair counts: TP=6, FP=0, FN=0; precision/recall both 1.0 on eight synthetic scenes. This tiny, constructed test does not establish performance on observed groups. Successful model results passed schema/evidence-reference validation; this is not a measured hallucination rate.

Four simple fidelity cases have zero measured mean-speed and dwell error. After spacing calibration, maximum pair-spacing error is about `7.4e-7 m`, consistent with six-decimal coordinate rounding. Before correction, spacing errors reached 0.53333 m. Complex shape, convergence timing, collisions, and physical plausibility were not established by this result.

| Control experiment | Speed (m/s) | Mean pair spacing (m) |
| --- | ---: | ---: |
| Fixed template control baseline | 1.000 | 1.066666 |
| Speed doubled | 2.000 | 1.066666 |
| Cohesion 0.7 → 1.0 | 1.000 | 0.666667 |
| Origin/destination retargeted and path rotated | 1.000 | 1.066666 |

Requested waiting durations 5/10 s produce measured dwell 5/10 s. These demonstrate parameter mechanics and synthetic retargeting, not transfer to real airport/campus populations. Twelve original planner runs remain hash-identical and valid. All 39 tests pass, including budget/cache/error cases and asset integrity.

Actual successful API usage including the approved Wi-Fi experiment: 10,308 input tokens and 2,718 output tokens; usage-derived estimated cost **$0.0023898**. The six Wi-Fi summaries added 2,474 input and 760 output tokens, estimated **$0.0006274**. Two initial connection failures retain **$0.0068996** in unknown reservations. Total ledger accounting is **$0.0092894**, below $2. The approved run reused two synthetic caches and made two new Wi-Fi requests (four plus two records); its runtime was 25.34 seconds. Invoice actual cost is unavailable.

### Approved real-Wi-Fi experiment

The six summaries yielded three `dwelling` and three `unknown` hypotheses. All six outputs passed schema/evidence-reference validation and retained high uncertainty. Agreement with the contextual rule baseline was 2/6; this is method agreement, **not accuracy**, because real intent labels are unavailable. The LLM generally declined to infer gathering/dispersal solely from roster growth/shrinkage. Numeric speed, spacing and dwell controls in these assets remain authoring suggestions, not recovered Wi-Fi measurements. All 14 final assets passed integrity checks and reproduced their saved rollouts. See [Wi-Fi audit](experiments/approved-wifi-workflow/wifi-audit.json) and the [updated demo](experiments/approved-wifi-workflow/demo.html).

## 8. Iterative Improvements

The first live run exposed population/component ambiguity. Adding `observed_entities` corrected the contract and subsequent explanation references to population, but did not change 5/8 agreement. Retain the truthful contract without an accuracy claim.

Spacing evaluation exposed an unintended interaction between measured spacing and LLM cohesion suggestions. Calibrating formation spacing reduced errors to rounding scale while preserving speed/dwell. Control evaluation then used a fixed template recipe because the LLM had already suggested maximum cohesion; setting it to the same maximum would have been a no-op. These are implementation/evaluation corrections, not changes to the dataset or claimed learned improvements. See [iteration log](iteration-log.md).

## 9. Discussion

The usable deliverable is an inspectable workflow with portable recipes and parameter controls. Research supports separating evidence, interpretation and execution; measured results support mechanical reproducibility and simple synthetic controls. They do not support LLM superiority, calibrated intent confidence or research novelty. One command produces 14 examples and reusable assets, a practical setup proxy; no designer productivity study was conducted.

## 10. Limitations

Real-data external interpretation completed after the user explicitly approved the six aggregate summaries; the earlier automatic-review export restriction is resolved. All six returned high uncertainty and passed structural/reference validation. This specific sample contains three standing-gathering proxies and three unclassified proxies, with no walking-category snapshot, so it does not cover the whole detector taxonomy. Real intent/group annotations, demographics, schedules, metric campus geometry and a second real environment are absent. The Wi-Fi module samples six representative snapshots rather than reconstructing complete intents across the full semester. Source-specific precision is preserved.

The synthetic examples are small and aligned with authored rules; no held-out generalization claim is warranted. Mean-speed reuse is not a full trajectory/dwell-distribution model; physical shape and social-force realism remain unvalidated. The executor lacks collision avoidance and skeletal animation. Human explanation groundedness and utility were not evaluated. Following/leader roles, recurring-event intent and learned demographic categories are not implemented. The computer-use native pipe was unavailable, so no rendered-browser visual QA is claimed; HTML/SVG artifacts and their underlying data were generated and structurally checked.

## 11. Conclusion

The requested workflow is implemented and locally executable, including real official-SDK GPT-6 Luna calls on synthetic inputs and six approved Wi-Fi aggregates, cached structured semantic output, budget accounting, reusable parameterized assets, 2D execution and measured comparisons. Existing extraction/planning behavior is preserved. The requested approved real-Wi-Fi aggregate experiment is complete; no export approval blocker remains. Stronger research claims require independent annotations, more realistic metric inputs, human explanation review and real cross-environment evaluation.

## References

- [P1] Yuxiao Luo, Zhongcai Cao, Xin Jin, Kang Liu, Ling Yin. 2024. *Deciphering Human Mobility: Inferring Semantics of Trajectories with Large Language Models*. [arXiv](https://arxiv.org/html/2405.19850v1).
- [P2] Yifan Liu, Chenchen Kuai, Haoxuan Ma, Xishun Liao, Brian Yueshuai He, Jiaqi Ma. ITSC 2024. *Semantic Trajectory Data Mining with LLM-Informed POI Classification*. [arXiv](https://arxiv.org/html/2405.11715v1).
- [P3] Letian Gong et al. NeurIPS 2024. *Mobility-LLM: Learning Visiting Intentions and Travel Preferences from Human Mobility Data with Large Language Models*. [Full text](https://arxiv.org/html/2411.00823v1).
- [P4] Inhwan Bae, Jin-Hwi Park, Hae-Gon Jeon. ECCV 2022. *Learning Pedestrian Group Representations for Multi-modal Trajectory Prediction*. [Full text](https://www.ecva.net/papers/eccv_2022/papers_ECCV/papers/136820263.pdf).
- [P5] Donggeun Lim, Jinseok Bae, Inwoo Hwang, Seungmin Lee, Hwanhee Lee, Young Min Kim. ICCV 2025. *Event-Driven Storytelling with Multiple Lifelike Humans in a 3D Scene*. [Full text](https://arxiv.org/html/2507.19232v1).
- [P6] Yukang Cao, Xinying Guo, Mingyuan Zhang, Haozhe Xie, Chenyang Gu, Ziwei Liu. 2024 preprint, reviewed v1. *CrowdMoGen: Zero-Shot Text-Driven Collective Motion Generation*. [Full text](https://arxiv.org/html/2407.06188v1).
- [P7] Davis Rempe, Zhengyi Luo, Xue Bin Peng, Ye Yuan, Kris Kitani, Karsten Kreis, Sanja Fidler, Or Litany. CVPR 2023. *Trace and Pace: Controllable Pedestrian Animation via Guided Trajectory Diffusion*. [Full text](https://xbpeng.github.io/projects/Trace_Pace/Trace_Pace_2023.pdf).
- [P8] Chunhua Chen, Yuxin Yang, Hao Yuan, Longbiao Chen, Leye Wang, Bingqing Qu, Dingqi Yang. IMWUT 8(4), 158, 2024. *Animating the Crowd Mirage: A WiFi-Positioning-Based Crowd Mobility Digital Twin for Smart Campuses*. [DOI](https://doi.org/10.1145/3699792). Abstract/first-page access only.
