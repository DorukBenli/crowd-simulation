# Wi-Fi behavior detection methodology comparison and roadmap

**Date: 22 October 2026.** This analysis compares the completed rule-based implementation with alternative methods for detecting groups, classifying their behavior, and describing changes over time. The implemented **group-snapshot graph remains the fixed output structure**. The device-to-device view discussed separately is outside this plan.

The recommended progression is to establish independently reviewed evaluation examples, measure the existing rules, build a simple supervised classifier, and then test a temporal encoder. Temporal smoothing, learned relationship models, and LLM methods are additional experiments with specific purposes. Their value must be demonstrated against the simpler baselines on the same task.

The comparison comes first, followed by individual method explanations and an ordered roadmap. Current results below are measured repository outputs; advantages assigned to unimplemented methods are hypotheses to test.

## 1. What we have implemented

### 1.1 The graph structure stays unchanged

| Element | Fixed meaning |
| --- | --- |
| Node | One inferred group roster during one 30-minute window |
| Node attributes | Member device IDs, group size, time bounds, AP anchor when supported, behavior category, detector, supporting relationship score, observation diagnostics |
| Directed edge | A recorded relationship between group snapshots in adjacent windows |
| Node categories | Standing gathering, walking gathering, unclassified |
| Edge categories | Continuation, membership change, merging, dispersing |

Devices and APs remain attributes or references to supporting observations. A continuation edge means unchanged membership; the group's behavior label may change. Tracks restart across gaps and week boundaries. Group size counts devices, which need not correspond one-to-one to people.

The current [behavior graph](output/behavior-graph.json) uses the recurrence detector and contains **8,289 nodes and 7,205 edges**. Its [exporter](export_behavior_graph.py) can also select movement results. The two detectors remain separate alternatives.

Keeping the structure means preserving these entity and relationship meanings. In a classification experiment, we can hold the exact rosters, nodes, and links fixed and change only predicted labels in a separate result. In a later end-to-end detection experiment, inferred rosters and counts may differ, but the output still uses the same node and edge types. Existing graph files remain the reference baseline.

### 1.2 The completed processing pipeline

```mermaid
flowchart LR
    A[Connection intervals] --> B[Filtered device histories]
    B --> C[Device relationship evidence]
    C --> D[Group rosters]
    D --> E[Behavior labels and temporal events]
    E --> F[Group-snapshot graph]
```

The implementation validates intervals, partitions them by week, constructs five-minute AP states, marks conflicting or insufficient observations unknown, and suppresses one-bin runs. Two separate detectors then accept device relationships:

- **Movement:** coordinated AP changes and sufficient observed shared time.
- **Recurrence:** repeated co-presence and spatial, temporal, and participant-context similarity across the current week and two previous calendar weeks.

For each detector and half-hour, the grouping algorithm requires an accepted relationship between every member pair. A device appears in at most one output group within that detector/window. Group behavior and membership events are then assigned by explicit rules.

The project retains observations, histories, pair evidence, snapshots, and events. It has processed **9,036,763 source rows**, retaining **8,819,653 valid interval rows**, across **22 calendar weeks**, with **68,114 device identifiers** and **613 APs** in the catalogs. [Source manifest](output/full-graph/manifest.json).

### 1.3 What the completed results show

| Measure | Movement | Recurrence |
| --- | ---: | ---: |
| Accepted pair/week records | 23,809 | 433 |
| Group snapshots | 174,991 | 8,289 |
| Within-week tracks | 30,225 | 1,087 |
| Standing snapshots | 115,332 | 7,308 |
| Walking snapshots | 33,028 | 187 |
| Unclassified snapshots | 26,631 | 794 |
| Snapshots with at least three devices | 7,649 | 541 |
| Distinct device IDs in groups | 9,012 | 270 |
| Largest group | 12 devices | 6 devices |
| Merging / dispersing links | 298 / 360 | 8 / 10 |

There are **869 identical roster/window detections** across the two methods. Recurrence produces **7,420 detections without an identical movement counterpart**. This establishes different coverage, not higher accuracy. The totals cannot be added as independent real-world groups. [Comparison results](output/full-graph/comparison.json).

Structural validation passed for **200 registered data files and 31,461,117 records**. The checks establish consistency of saved evidence and references. Independent behavioral precision, recall, and calibration remain unmeasured. The existing five automated test scenarios also exercise detection and storage behavior, including the behavior-only export. [Validation record](output/full-graph/validation.json), [tests](test_local_graph.py).

These findings set the priorities: measure false and missed detections, investigate the limited recovery of larger groups, and distinguish uncertainty from classification error. The small number of recurrence merging/dispersing links makes a complex event classifier a later step.

## 2. Comparison of methodologies

All approaches below can feed the same group-snapshot output. They differ in which processing stage they improve. Cost estimates are relative engineering expectations for this project, not measured runtimes.

| Method and status | Main stage addressed | Potential contribution | Main requirement or limitation | Roadmap role |
| --- | --- | --- | --- | --- |
| **1. Movement rules - implemented** | Pair acceptance, followed by existing group/behavior rules | Explicit coordinated-movement evidence | Stationary-only relationships cannot qualify; AP roaming can resemble movement | Retain as baseline |
| **2. Recurrence rules - implemented** | Pair acceptance, followed by the same group/behavior rules | Repeated stationary associations | Strict thresholds and history requirements restrict coverage; shared routines can resemble groups | Retain as baseline; tune on validation data |
| **3. Simple co-presence - proposed control** | Candidate pairs and rosters | Measures the value of screening beyond shared AP occupancy | Crowded APs and coincidental overlap create false groups | Implement early; low cost |
| **4. Feature-based supervised model - proposed** | Initially node behavior; later pair/event classification | Learns combinations of interpretable evidence | Needs reviewed labels; cannot recover information omitted from features | First learned baseline; low to medium cost |
| **5. Hidden-state temporal model - proposed** | Behavior continuity within existing tracks | Reduces unsupported label switching | Can smooth away real changes; needs meaningful state interpretation | Conditional experiment; low to medium cost |
| **6. Temporal encoder - proposed** | Initially node behavior; later pair compatibility | Learns patterns from AP sequences and missingness | Needs task-specific categorical inputs and independent evaluation | Main neural experiment; medium cost |
| **7. Temporal graph model - proposed** | Changing device relationships and group recovery | Uses interaction history and surrounding participants | More complex training; link prediction is not behavior recognition | Later, if grouping is the bottleneck; medium to high cost |
| **8. LLM on structured evidence - proposed** | Behavior decisions or explanations for supplied candidates | Combines explicit evidence and textual context | May infer unsupported semantics; requires strict evaluation and evidence checks | Bounded comparison; cost depends on model and input length |
| **9. Encoder plus LLM - proposed** | Joint sequence and context reasoning | Connects learned temporal features with language | Requires alignment/training data and proof of added value | Conditional later experiment; high cost |

**Priority:** compare both existing detectors with the simple control and a feature-based classifier before attributing value to a larger model. Test the encoder next. Use an HMM when temporal instability is the observed problem, a temporal graph model when membership recovery is the problem, and LLM methods when contextual reasoning or explanations are part of the target.

The existing recurrence detector is inspired by W4-Groups, but differs in its features, fixed windows, and all-pair grouping. A fuller W4-Groups comparison is a useful relationship-detection reference, not a reason to assume that our adaptation already reproduces the paper. [W4-Groups](https://arxiv.org/html/2312.15041v2).

## 3. Methods explained one by one

### 3.1 Movement-based rules

**How it works now.** A pair must make at least two matching directed AP changes during a supported day, share at least 15 binned minutes, have same-AP overlap of at least 0.4, and obtain a movement score of at least 0.5. The score averages overlap and handoff synchrony. Accepted pairs become active in qualifying half-hours, after which the all-pair grouping rule constructs rosters. [Implementation and definitions](GRAPH_METHODOLOGY_AND_RESULTS.md#23-method-a-accept-relationships-through-coordinated-movement).

**Example.** Devices A and B both move from AP-X to AP-Y and later to AP-Z at similar times. If the shared-time conditions pass, the detector can recognize their relationship. A stationary phase between those changes can still receive a standing label.

**What it does well and misses.** Its decision can be traced to specific observed transitions. However, a group that stays at one AP all day has no qualifying handoffs. Changes caused by network roaming can also resemble physical movement. A poor observation for one member can break the all-pair requirement and fragment a larger group.

**Roadmap use.** Preserve the current parameters as a frozen baseline. Evaluate threshold variants separately, selecting them on validation data. Future encoders must be compared against this baseline on moving groups, not only on predominantly stationary samples. The full-day screening makes the current method retrospective.

### 3.2 Recurring co-presence rules

**How it works now.** Candidate pairs share at least three five-minute bins at one AP in a half-hour. Acceptance uses the current week and previous two calendar weeks: at least three distinct qualifying days, 45 shared binned minutes, and mean spatial/temporal/social-context similarity of at least 0.5. Accepted relationships are active only in current-week windows with qualifying co-presence. [Implementation and definitions](GRAPH_METHODOLOGY_AND_RESULTS.md#24-method-b-accept-relationships-through-recurring-co-presence).

**Example.** A and B repeatedly spend the same morning period at AP-X over several days. They can qualify without moving together. Merely returning three times is insufficient if the remaining observed histories make their similarity too low.

**What it does well and misses.** It addresses the movement detector's stationary-only gap, but repeated co-presence can reflect a common timetable or busy coverage area. It can also reject genuine groups whose members spend substantial time apart. Recurrence supports an association claim; it does not establish friendship or a shared purpose.

**Roadmap use.** Evaluate history length, component weights, and acceptance thresholds on reviewed examples. W4-Groups motivates richer recurrence/variability features and duration-dependent acceptance, but its session-based grouping differs from ours. Keep any such adaptation separately identified. Recurrence group formation is independent of movement acceptance, although its walking-label check reuses accepted movement evidence. [W4-Groups, sections 3.3-4.4](https://arxiv.org/html/2312.15041v2).

### 3.3 Simple co-presence as a control

**Proposed operation.** Use the existing filtered histories. Accept a pair in a half-hour when it shares at least three bins at one AP, without movement or multi-day recurrence screening. Reuse the same all-pair grouping, node-label rules, and temporal-link rules. This isolates the value of the relationship screening stage.

**Example.** A and B overlap at AP-X for three retained bins on a single day. The control accepts the pair, even if they have never previously shared a location. It should therefore have different coverage from the recurrence detector.

**Expected tradeoff.** This is a transparent, inexpensive control, but even a complete set of pairwise overlaps can reflect unrelated devices at a crowded AP. If a control performs similarly on an independent test set, the more elaborate screening needs justification. If screening improves precision at a recall cost, that tradeoff becomes measurable.

**Output and evaluation.** It still produces group snapshots, not AP-occupancy nodes. Compare group recovery and false detections within AP occupancy bands. Preserve the existing standing check for simultaneous all-member support. Unanimous handoff evidence remains necessary for the current walking label, so this control does not independently test a new behavior classifier.

### 3.4 Feature-based supervised classification

**Proposed operation.** Train logistic regression as a simple reference and a gradient-boosted tree classifier as a nonlinear alternative. Initially supply the same group rosters to all classifiers and predict the node's behavior from observed features: all-member common-AP bins, pairwise overlap summaries, matched transitions, AP diversity, known observation fraction, roster size, and local occupancy. Gradient boosting provides a standard supervised approach for tabular features. [Official method documentation](https://scikit-learn.org/stable/modules/ensemble.html#histogram-based-gradient-boosting).

**Example.** Two candidate groups have the same total shared time, but one has stable all-member AP agreement and the other has missing observations and inconsistent transitions. A classifier can learn how these features interact, rather than assigning identical importance to a single threshold.

**What changes.** The first experiment changes classification only. It does not claim to discover missed groups. Pair acceptance and event classification can be separate later tasks with their own labels and metrics.

**Requirements and limitations.** Training on rule-generated labels alone teaches rule imitation. Use reviewed labels for evaluation, exclude fields that reveal the existing answer, and inspect errors by group size and observation quality. Feature importance describes a model's use of inputs, not a causal explanation of behavior. Keep the existing relationship `score` meaning intact; store learned probabilities and calibration results in a separate evaluation artifact.

### 3.5 Hidden-state temporal modeling

**Proposed operation.** A hidden Markov model (HMM) represents behavior as a latent state that evolves through a track. Observed feature vectors provide evidence for each state; learned transition probabilities express which state changes are common. State-sequence decoding combines local evidence with temporal continuity. These are standard HMM components. [HMM tutorial](https://hmmlearn.readthedocs.io/en/stable/tutorial.html).

**Example.** A group has strong standing evidence in two windows, with one poorly observed window between them. A temporal model can assess whether the uncertainty reflects missing evidence or an actual behavior change. It must still allow an unclassified output when support is inadequate.

**How it fits the graph.** Apply the model along the existing within-week track paths, resetting at gaps. Do not treat branching membership links as one ordinary sequence, and do not fill a gap by inventing a new snapshot. Use a separate decision rule for whether the posterior evidence supports a label.

**Requirements and limitations.** Unsupervised hidden states do not automatically mean standing or walking; semantic interpretation requires labels or constrained emissions. Strong persistence can hide genuine transitions. Test this method only if the baseline audit finds harmful label switching. Evaluate transition timing as well as node accuracy. Offline smoothing can use later observations; an online version must use filtering with past evidence only.

### 3.6 Temporal encoders

**Proposed operation.** Map each device's AP sequence to a learned vector. Inputs combine categorical AP embeddings, time features, an observation mask, and time since the last observation. Begin with a small temporal convolutional network or Transformer. Pool member representations in a way that is unchanged by roster ordering, then classify the supplied group.

Two useful pretraining references are TS2Vec, which learns representations through hierarchical contrastive objectives, and PatchTST, which uses sequence patches and supports masked pretraining. Neither is an already validated Wi-Fi group detector. [TS2Vec](https://arxiv.org/pdf/2106.10466), [PatchTST](https://arxiv.org/pdf/2211.14730).

**Example.** Groups with identical aggregate AP-change counts may differ in the order and synchrony of those changes. An encoder can retain that sequence information. A proposed start is one day of context, producing a representation for each target half-hour, with shorter-context controls.

**Training plan.** Compare training from scratch with masked AP prediction on training-period observations, then fine-tune on reviewed labels. Predict categorical AP IDs rather than treating their numbers or hashes as coordinates. Keep naturally unknown bins distinct from known bins deliberately hidden during pretraining. Contrastive augmentations must preserve the timing relevant to coordinated movement.

**Limitations and next step.** Sequence similarity does not by itself establish a group or give an unsupervised cluster a behavioral meaning. The initial experiment holds membership fixed. A later symmetric pair scorer can use device representations to improve group formation, while retaining the same graph output. Encoder gains must survive comparison with the feature classifier, particularly on held-out times and devices.

### 3.7 Temporal graph learning

**Proposed operation.** Learn representations from time-stamped device interactions, their attributes, and their history. A model predicts pair compatibility; the existing grouping algorithm then constructs rosters, and a classifier assigns behavior. The interaction network is an internal model input. The exported graph continues to contain group snapshots and temporal events.

DyGFormer is a relevant reference: it models historical interactions using neighbor co-occurrence information and sequence patching. It is designed for dynamic graph tasks, so predicting behavior in this project still needs task-specific labels and heads. [DyGFormer](https://arxiv.org/html/2303.13047v3).

**Example.** Two devices have a brief overlap today, but their earlier interactions and recurring surrounding participants differ from those of a coincidental pair. A temporal interaction model can test whether this history improves pair decisions beyond the recurrence score.

**Requirements and limitations.** Rejected pairs are not automatically negative ground truth. Include reviewed hard examples from the same AP and plausible historical interactions, rather than only easy random pairs. Temporal Graph Benchmark motivates chronological evaluation and realistic negative sampling. [TGB](https://arxiv.org/pdf/2307.01026).

**Roadmap use.** Pursue this route if independently evaluated group membership is the main limitation. Keep grouping fixed while comparing learned pair scores first. Replacing grouping and classification simultaneously would make it difficult to identify the cause of a gain. Link-prediction accuracy alone is insufficient: measure resulting roster recovery and behavior quality.

### 3.8 LLM reasoning over structured evidence

**Proposed operation.** Provide a candidate roster, time bounds, compact observed AP histories, shared-bin counts, handoff evidence, and missingness to an LLM. Ask for one allowed category, referenced evidence, and an abstention reason. Compute numerical summaries in code and validate returned references and category names.

**Example.** An input reports that all members share AP-X in six bins, with no observed AP changes. The model can explain the standing proxy. If several members are unobserved, it should identify the uncertainty instead of inventing a meeting, lecture, or friendship.

**Two experiments must remain separate.** For classification, hide the existing label, relationship score, label-derived diagnostics, and other answer-revealing text. For explanation, supply the label and assess whether the explanation accurately describes its evidence. A fluent explanation is not evidence of better detection.

**Why compare it.** Language models may help when verified textual context matters. Chat-TS studies joint time-series and language reasoning, while also reporting weak zero-shot classification. This motivates evaluation rather than assuming that general language ability transfers automatically. [Chat-TS](https://aclanthology.org/2026.eacl-long.263.pdf).

**Roadmap use.** Run a bounded comparison on the same reviewed candidates used by the smaller models. Measure label quality, unsupported claims, evidence-reference accuracy, abstention, latency, and cost. Keep AP names opaque unless verified location semantics are deliberately supplied to a separate context-enabled experiment.

### 3.9 Encoder and LLM hybrid

**Proposed operation.** A temporal encoder represents observed sequences; a learned adapter or discrete tokenization connects those representations to an LLM. The LLM also receives the task description and, where available, verified contextual text. The final prediction is converted into the same node/edge categories as the other methods.

Time-LLM demonstrates adaptation of encoded numeric sequences to a frozen language backbone for forecasting. Chat-TS demonstrates an alternative based on time-series tokens and instruction tuning. These provide architectural ideas, not ready-made group classifiers. [Time-LLM](https://arxiv.org/html/2310.01728v2), [Chat-TS](https://aclanthology.org/2026.eacl-long.263.pdf).

**Example.** An encoder captures a complex shared AP sequence, while verified building descriptions provide context for a constrained explanation. That additional context must contribute to a defined task; it does not justify inferring personal intentions from AP records.

**What must be demonstrated.** Compare the hybrid with the encoder alone, the LLM on structured evidence, the hybrid without contextual text, and an adapter with a small non-language prediction head. A forecasting ablation study found that removing or replacing language backbones often preserved or improved performance; that result motivates these controls but does not rule out language-based context reasoning. [LLM forecasting ablations](https://arxiv.org/html/2406.16964v2).

**Roadmap use.** Proceed only after a smaller experiment identifies a useful language/context contribution and suitable training examples exist. If the encoder alone meets the behavior task, a hybrid may add training and inference cost without improving the output.

## 4. Roadmap and decision points

### Phase 1 - Establish the evaluation foundation

Keep the current datasets, detector parameters, and graph outputs as reference artifacts. Define separate targets for **group membership**, **standing/walking evidence**, and **merging/dispersing evidence**. Treat unclassified as a meaningful abstention outcome, not a class whose frequency should simply be minimized.

Create an annotation protocol and begin with a small double-reviewed pilot, for example 50 candidate windows with their surrounding observations. Sample accepted, rejected, and unclassified candidates, detector disagreements, crowded APs, and larger rosters. Use the pilot to refine ambiguous definitions before expanding the benchmark. Keep whole episodes together during selection and splitting.

**Deliverables:** annotation instructions, reviewed pilot, disagreement log, candidate sampling manifest, chronological split manifest, and a report of both current detectors on the resulting evaluation set.

**Decision point:** if reviewers cannot reliably distinguish the operational categories from the available evidence, revise the label definitions or collect better observations before scaling model training. Log-based review validates observable patterns; claims about real social behavior require independent ground truth.

### Phase 2 - Measure simple baselines

Implement the co-presence control and a common evaluation harness. Build the feature classifier for supplied rosters. Tune rule thresholds only on training/validation data; retain the unchanged current settings as the named reference. Evaluate movement and recurrence separately rather than assuming one is universally preferable.

**Deliverables:** baseline comparison, a reusable observed-feature table, per-class errors, coverage/error curves, and separate result files mapped to the existing graph schema.

**Decision point:** establish which errors dominate. Wrong rosters suggest a grouping problem; correct rosters with wrong states suggest a classification problem; unsupported switches suggest a continuity problem. Choose subsequent experiments accordingly.

### Phase 3 - Test the temporal encoder

Train a small encoder on the same supplied-roster task. Compare no pretraining, masked AP pretraining, and a carefully specified contrastive variant. Hold grouping, window length, and evaluation candidates fixed for this comparison. Add temporal smoothing only if Phase 2 identified label instability.

**Deliverables:** trained encoder baseline, training configuration, pretraining ablations, temporal/device generalization results, and measured compute. Output predictions in a separate graph result or evaluation file without overwriting the baseline graph.

**Decision point:** continue if the encoder delivers a meaningful held-out improvement over the strongest simple classifier, with acceptable cost and no material loss in rare-class precision or uncertainty handling. A positive training result alone is insufficient.

### Phase 4 - Improve membership or context where needed

If missed or fragmented groups remain the dominant error, compare a learned pair scorer and then a temporal graph model while keeping the grouping rule fixed. If contextual interpretation is valuable, run the structured-evidence LLM comparison on the same benchmark. These are independent branches; neither is automatically required after the encoder.

**Deliverables:** either a group-recovery experiment with downstream behavior results, or an LLM classification/explanation evaluation with verified evidence references and cost measurements.

**Decision point:** promote a relationship model only on improved group recovery, and an LLM only on the task it demonstrably improves. Explanation quality and classification quality remain separate results.

### Phase 5 - Consider the hybrid and event learning

Build an encoder-LLM hybrid only if earlier experiments show both a useful sequence representation and a useful contribution from language/context. Train a separate event classifier only when reviewed merging/dispersing examples are sufficient. The current recurrence output's **8 merging and 10 dispersing links** are sparse proxy detections, not a ready-made neural training set. Movement outputs provide additional review candidates, not automatic ground truth.

**Deliverables:** component ablations for any hybrid, a class-balanced event evaluation, calibration analysis, and failure examples.

**Decision point:** reject added complexity that does not improve a defined held-out task. Preserve explicit evidence requirements and abstention where approach or departure is unobserved.

### Phase 6 - Select and document a reproducible method

Choose the least complex method that meets the predeclared quality and cost requirements. Freeze its preprocessing, model/version, thresholds, context policy, and output mapping. Produce a separate graph artifact with the same structure and compare it to the existing baseline.

**Deliverables:** final method card, reproducible training/inference commands, source-data and split fingerprints, performance by subgroup, resource measurements, and a compatible graph export. The existing exporter currently accepts only movement and recurrence; support for learned results is planned work, not an existing capability.

**Decision point:** require reproducible held-out results and schema/reference checks before adopting a new method. Retain the old graph so that comparisons remain auditable.

## 5. Evaluation rules shared by every method

### 5.1 Separate the questions being measured

| Question | Evaluation design | Main measures |
| --- | --- | --- |
| Is the supplied group's behavior classified correctly? | Hold rosters, windows, and candidate selection fixed | Macro-F1, per-class precision/recall, confusion matrix, abstention coverage and error |
| Are the correct members grouped together? | Include independently reviewed windows beyond accepted baseline groups | Pair precision/recall, roster matching at a declared overlap threshold, missed/fragmented groups, candidate recall |
| Are changes over time recognized? | Review adjacent-window events independently of node labels | Per-event precision/recall/F1, timing error, unsupported approach/departure claims |
| Are explanations faithful? | Compare every factual claim with referenced observations | Supported-claim rate, valid references, invented activities, correct abstention |
| Is added complexity worthwhile? | Use the same evaluation samples and record resources | Quality at matched coverage, latency, compute, memory, model/service cost |

Do not assess missed-group recovery only on rosters the current detector already accepted. For fair classification comparisons, use identical rosters and observation access. For end-to-end comparisons, report the candidate-generation restrictions of each method as well as its final scores.

### 5.2 Control time leakage and weak-label leakage

Split by chronological blocks and whole episodes. Fit preprocessing and self-supervised pretraining on training-period data unless a separate transductive setting is explicitly declared. Keep validation and test observations out of training-window context, feature fitting, and weak-label generation. Compare a device-held-out split separately if generalization to unseen devices is a target.

The current movement detector uses full-day evidence; recurrence uses the full current week. Their early-window outputs can depend on later observations. The first study should be explicitly **retrospective behavior detection**. Any real-time prediction study must recompute features and teacher labels using only information available at the cutoff. A time-based train/test split alone does not remove within-day or within-week lookahead.

Existing category fields, label-derived diagnostics, and explanations can reveal the target. Exclude them from classifier inputs. Store rule-generated labels as weak labels with their provenance. Agreement with those labels measures imitation; independent reviewed labels are required to test improvement.

### 5.3 Preserve uncertainty and output meaning

Retain unknown observation masks. A missing device is not evidence of departure. A stable AP is not a precise physical position. Evaluate how often a model abstains and whether its retained predictions are trustworthy; fewer unclassified nodes is not automatically better.

The current `score` is supporting relationship evidence, not a calibrated probability of a behavior. Learned probabilities should be recorded separately until a documented schema policy exists. Do not silently change the meaning of an existing field. Model results can carry their provenance in companion evaluation files while keeping the current graph contract intact.

Use episode/day-block uncertainty estimates rather than treating adjacent half-hours as independent examples. Report performance by group size, AP occupancy, observation quality, and detector disagreement. If rare-event sample counts cannot support a confident comparison, report that task as unresolved rather than declaring a model winner.

### 5.4 Decide promotion criteria before testing

Before opening the held-out test results, specify the primary metric, the minimum useful improvement, any allowable decline in rare-class precision, the required coverage, and the resource budget. Set these from the annotation pilot and application requirements rather than selecting them after seeing which model wins.

A new method should satisfy all four conditions: a meaningful improvement on independent labels; robustness across relevant subgroups; evidence-consistent abstention and explanations; and a reproducible result within the available compute budget. If a simpler method performs equivalently within uncertainty, prefer it.

## 6. Scope and supporting material

This document records a roadmap. It does not change the graph, rerun detection, train a model, or claim a new accuracy result. The work already completed provides a reusable evidence dataset, two rule-based detectors, and a consistent graph output. The next concrete deliverable is the reviewed evaluation set and baseline harness.

- [Current methodology and results](GRAPH_METHODOLOGY_AND_RESULTS.md): complete detector definitions and limitations.
- [Local evidence dataset guide](LOCAL_GRAPH_GUIDE.md): saved observations, identifiers, queries, and provenance.
- [Completed extraction and validation](FULL_DATASET_RESULTS.md): measured coverage and verification.
- [Eight-paper model exploration](../../research/wifi-behavior-graph-models.md): paper-by-paper methodology, datasets, numerical results, limitations, and search scope. The current comparison draws on that review rather than ranking unrelated benchmark scores together.

The literature supports architectural options and evaluation practices. None of those papers' numerical results is an accuracy estimate for these campus logs. In particular, next-value forecasting, link prediction, natural-language reasoning, and group-behavior recognition are different targets.
