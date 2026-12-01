# From campus Wi-Fi behavior to routines and role hypotheses

Research date: **18 October 2026**, Europe/Istanbul. Scope confirmed by the user: **Wi-Fi logs only for now**. This extends [the group-behavior research](crowd-simulation-group-behavior/group-behavior-methods.md) and [the implemented detector](../implementation/crowd-simulation-group-graph/README.md). The accompanying [improvement plan](crowd-simulation-group-behavior/role-intent-improvement-plan.md) specifies the proposed implementation and evaluation.

## Topic and recommendation

The objective is to turn device associations and extracted group behaviors into useful explanations: recurring student-like schedules, possible teaching routines, regular work-like presence, service-route-like activity, and recurring cohorts. The user's 50-minute session, 10-minute break, 50-minute session is a useful pattern hypothesis. It is not yet a verified timetable for these logs.

**Recommended approach: infer observable episodes and recurring routines first; represent their evidence in a temporal knowledge graph; compare duration-aware sequence inference with simple rules and routine clustering.** Treat occupational interpretations as competing hypotheses until independently checked. With no room map, timetable, or role labels, neither a KG nor a neural model can establish that an AP is a dormitory or that a recurring participant is a professor. This is a conclusion about identifiability from the supplied schema, not a reported result of one paper.

The intended outputs have different units:

| Output | Unit | Example |
| --- | --- | --- |
| Observation | Device/AP/time | Recorded association at AP A |
| Episode | Minutes to hours | Recurrent shared-association block; observed departure-and-return motif |
| Routine | Device across days/weeks | Repeated scheduled blocks plus an overnight anchor |
| Role hypothesis | Device history | Student-compatible; teaching-compatible; several plausible alternatives |
| Forecast | Future observation | Next AP or next recurring event participation |

An activity describes what might be happening now; a role describes a longer-term affiliation; intent is a proposed purpose or future destination. These are separate prediction problems. A person may simultaneously be a student, university employee, teaching assistant, and campus resident.

## Search summary

The six search directions, stated before searching, were:

1. Campus Wi-Fi association logs for student/staff/lecturer role inference.
2. Mobility trajectories, stay semantics, activity and trip-purpose inference.
3. Duration-aware activity recognition and hidden semi-Markov models.
4. Mobility knowledge graphs and probabilistic relational reasoning.
5. Weak supervision and noisy labeling functions for activity inference.
6. Temporal graphs, recurring cohorts, and joint activity inference.

Searches used these phrases and variants such as `WiFi logs lecture attendance`, `mobility knowledge graph trip purpose`, `human mobility hidden semi Markov`, and `temporal heterogeneous graph activity prediction`. General web discovery was followed by primary publisher, author, institutional-repository, arXiv, and ACL Anthology retrieval. ACL-specific searches covered all six directions; most campus, duration, and graph queries returned unrelated language/video work. Direct arXiv and Semantic Scholar API searches were attempted for each direction, but this environment refused their connections. Browser-based Semantic Scholar API lookups also failed. Citation counts therefore remained unavailable and were **not treated as zero**; selection used relevance, methodological diversity, and inspectable evidence instead.

The publication window was **18 October 2021–18 October 2026**. Publication year refers to the cited venue version where available: the IOHMM journal issue is 2022 although its inspected preprint is from 2021; BoxWRENCH appeared at NeurIPS 2024 and its inspected arXiv version is from 2025. No older foundational paper receives a main subsection.

**Focused screening: 21 named candidates, 9 retained, 12 dropped.** This counts the focused comparison set below, not every result returned by broad searches. Eight retained papers had full-text methods/results inspected; Mobilytics was accessible only through its institutional abstract. This is a targeted review, not an exhaustive systematic review.

| ID | Retained paper | Relevance and reading basis |
| --- | --- | --- |
| R1 | Wi-Fi student collocation, 2023 | Direct observation/validation baseline; full publisher text, sections 3–4 |
| R2 | STKG activity locations, 2024 | Graph representation of recurring stays; full manuscript, sections 4–6 |
| R3 | Mobilytics, 2024 | Closest KG-to-purpose architecture; abstract only |
| R4 | Unsupervised HSMM activity classification, 2022 | Explicit duration modeling; full paper, sections 2–4 |
| R5 | Interpretable IOHMM mobility prediction, 2022 | Useful downstream task; full author preprint, sections III–V |
| R6 | BoxWRENCH, 2024 | Weak-label baselines and evaluation; full manuscript, sections 3–5 |
| R7 | NeuPSL, 2023 | Soft relational constraints; full proceedings paper, sections 4–6 |
| R8 | TSI-LLM, 2024 | Direct occupation/activity hypothesis generation; full manuscript, sections III–VI |
| R9 | TravelBehaviorQA, 2026 | Evidence-grounded narrative evaluation; full proceedings paper, sections 4–5 and limitations |

**Dropped, one line:** WRENCH overlaps with the newer BoxWRENCH; Detecting Events and Groups at a Campus by Using WLAN Connection Log and Real-Time Prediction of Classroom Usage Using Wi-Fi Traffic and Time Information Data lacked inspectable full methods/results; ST-GraphRL and DyH2N emphasize representation/prediction rather than role validation; STIRM uses video; SocialFormer, HDGT, and HGS target driving; the neuro-fuzzy/HMM cellphone study and campus COVID-policy study precede the window; VAE-HMM activity-sequence generation addresses synthesis rather than the needed inference.

## Papers

### R1. Leveraging WiFi network logs to infer student collocation and its relationship with academic performance

**Vedant Das Swain et al.; EPJ Data Science 12, 22; 2023.** [Full article](https://link.springer.com/article/10.1140/epjds/s13688-023-00398-2).

**Problem and method.** Derives collocation from managed-network logs and checks classroom presence against attendance records. It uses known participants, AP-to-room information, lecture schedules, and interval processing. The attendance validation covers 46 consenting students in two sections over approximately 14 weeks and 34 lectures per section.

**Results.** Section 3.4 reports presence precision **0.89**, recall **0.75**, and F1 **0.81**. These results exclude student-lecture cases with no Wi-Fi observations. Among those missing-observation cases, **93%** were recorded present by the instructor.

**Limitations.** AP association is an imperfect room sensor. The sample already consists of identified students; this does not demonstrate student-versus-staff classification. Attendance and group information are additional inputs absent here.

**Transfer.** Reuse its observation-model reasoning and independent attendance validation. Missing Wi-Fi evidence must remain unknown. Source inspection: methods and performance passages, not just the abstract.

### R2. A spatiotemporal knowledge graph-based method for identifying individual activity locations from mobile phone data

**Jian Li, Tian Gan, Weifeng Li, Yuhang Liu; arXiv:2410.13912; 2024 preprint.** [Full manuscript](https://arxiv.org/pdf/2410.13912).

**Problem and method.** Separates repeated activity locations that spatial clustering can merge. An RDF graph represents stays, spatial adjacency, and recurring time overlap; a derived weighted graph is partitioned using Fast Unfolding/Louvain community detection. Its cellular-data preprocessing uses ten-minute slots and 500-metre grids.

**Results.** Evaluated on **10,000 sampled users** from Shanghai data. The authors report an additional **45%** of longest-daytime-stay locations constrained to a reasonable spatial range, and roughly **10–20%** better temporal-variance behavior than baselines. These are spatial/temporal consistency results, not verified activity or occupation accuracy; the all-location proportion ordering in section 6.1 is internally difficult to reconcile and should not be reused as a precise advantage.

**Limitations.** Regularity and compactness are proxy validation. Cellular-scale geography does not transfer directly to APs.

**Transfer.** Link recurring stays by time as well as sensor identity. Do not interpret graph communities as named rooms or roles.

### R3. Mobilytics: Mobility Analytics Framework for Transferring Semantic Knowledge

**Shreya Ghosh, Soumya K. Ghosh, Sajal K. Das, Prasenjit Mitra; IEEE Transactions on Mobile Computing; 2024.** [Institutional abstract](https://scholarsmine.mst.edu/comsci_facwork/1773/), [publisher DOI](https://doi.org/10.1109/TMC.2024.3413589).

**Access: abstract only.** The repository download and full-text route did not yield an inspectable manuscript.

**Problem and method.** Combines GPS trajectories, people/place relationships, a mobility KG, deep learning, and cross-region knowledge transfer to infer trip purpose and annotate POIs when labels are scarce. Architectural details could not be verified.

**Results.** The abstract reports approximately **18–30%** improvement over baselines across five regions and a scalability analysis involving **10,000 simulated users**. It does not expose sufficient metric definitions or per-dataset results to translate these into accuracy points or forecast our performance.

**Limitations.** Full experiments and limitations remain unverified. Its GPS/POI inputs contain semantics missing from categorical AP logs.

**Transfer.** A highly relevant architecture to investigate if contextual data become available; insufficient evidence to make its particular neural implementation the first baseline.

### R4. Unsupervised Classification of Human Activity with Hidden Semi-Markov Models

**Francesca Cavallo, Christofer Toumazou, Konstantin Nikolic; Applied System Innovation 5(4), 83; 2022.** [Full published paper](https://repository.uwl.ac.uk/id/eprint/9657/1/asi-05-00083-v3.pdf).

**Problem and method.** Uses an unsupervised Bayesian HDP-HSMM to infer activity states from UK Biobank accelerometry. State durations are explicit, with Poisson durations/Gamma priors, rather than being determined only by self-transitions. Model selection compares observation features and prior strengths.

**Results.** The best configuration reports average correlation around **0.4** with reference activities and **0.8** for overall physical activity. These are correlations in activity-time estimates, not classification accuracies. Reference activities come from a previously supervised processing pipeline.

**Limitations.** Fine activity distinctions are substantially weaker than aggregate activity agreement. Observations are accelerometer measurements, not network associations.

**Transfer.** Explicit duration is a good mechanism to test session/break motifs. An HSMM applied to Wi-Fi would need different emissions, missingness handling, and duration distributions; its states would initially represent association patterns.

### R5. Individual Mobility Prediction in Mass Transit Systems Using Smart Card Data: An Interpretable Activity-Based Hidden Markov Approach

**Baichuan Mo, Zhan Zhao, Haris N. Koutsopoulos, Jinhua Zhao; IEEE Transactions on Intelligent Transportation Systems 23(8); 2022.** [Journal metadata](https://dspace.mit.edu/entities/publication/410786ad-7bc8-40c9-b95d-1fa929f77b94), [inspected author preprint](https://arxiv.org/pdf/2101.03996).

**Problem and method.** An input-output HMM models latent activities and predicts activity duration and the next trip's origin. Covariates condition transitions/emissions; activity names are assigned manually after examining learned patterns.

**Results.** The preprint evaluates **500 Hong Kong MTR users**, each with at least **300 active days**. For middle-activity duration prediction, mean test **R² is 0.692**, versus **0.687** for LSTM and **0.563** for linear regression.

**Limitations.** Its randomly held-out days are different from a strictly future-block evaluation. It targets frequent users; labels such as home/work are interpretations, not independently verified roles. Transit records miss other activity.

**Transfer.** Evaluate whether inferred routines improve next-observation prediction. Prefer pooled models initially because this Wi-Fi dataset has many sparse devices.

### R6. Stronger Than You Think: Benchmarking Weak Supervision on Realistic Tasks

**Tianyi Zhang, Linrong Cai, Jeffrey Li, Nicholas Roberts, Neel Guha, Jinoh Lee, Frederic Sala; NeurIPS Datasets and Benchmarks; 2024.** [Proceedings record](https://proceedings.neurips.cc/paper_files/paper/2024/hash/dd26d03d50af993ed052578c730e9729-Abstract-Datasets_and_Benchmarks_Track.html), [inspected manuscript](https://arxiv.org/html/2501.07727v1).

**Problem and method.** BoxWRENCH compares noisy labeling functions, aggregation methods, and downstream learning on difficult, imbalanced text tasks. It includes majority vote and learned label models, plus supervised-only and continuous-fine-tuning baselines.

**Results.** On ChemProt, revised labeling functions change coverage from **0.86 to 0.8102** and precision on covered examples from **0.55 to 0.6321**. Better coverage alone is therefore not the goal. Many settings need **1,000+** clean labels for supervised learning to match weak supervision, but this is task-dependent.

**Limitations.** Mainly text classification and particular pretrained end models. It does not show that label-free occupational heuristics are correct.

**Transfer.** Encode campus hypotheses as functions that can abstain, measure conflicts, and compare against simple aggregation. Correlated rules derived from the same trace are not independent corroboration.

### R7. NeuPSL: Neural Probabilistic Soft Logic

**Connor Pryor, Charles Dickens, Eriq Augustine, Alon Albalak, William Yang Wang, Lise Getoor; IJCAI; 2023.** [Full proceedings paper](https://www.ijcai.org/proceedings/2023/0461.pdf).

**Problem and method.** Integrates neural predictions with weighted logical/arithmetic constraints using deep hinge-loss Markov random fields. Joint inference minimizes an energy over continuous truth values; learning adjusts neural and rule parameters.

**Results.** Table 1 reports Cora accuracy **81.22 ± 0.79%** for NeuPSL with label and feature propagation, versus **79.52 ± 1.13%** for GCN. Cora inference times are **4.07 ± 0.14 s** and **1.31 ± 0.01 s**, respectively. The speed advantage emphasized elsewhere is against DeepStochLog, not GCN.

**Limitations.** Evaluations cover digit reasoning, Sudoku, and citation classification, not campus behavior. Rules need appropriate semantics; relational homophily can be false.

**Transfer.** Useful later for soft compatibility constraints across episodes, recurring events, and routine profiles. Co-attendance should never force identical roles: an instructor and students can attend the same event. Soft truth values are not automatically calibrated role probabilities.

### R8. Deciphering Human Mobility: Inferring Semantics of Trajectories with Large Language Models

**Yuxiao Luo, Zhongcai Cao, Xin Jin, Kang Liu, Ling Yin; IEEE MDM; 2024.** [Full author manuscript](https://arxiv.org/html/2405.19850v1), [publication record](https://ieeexplore.ieee.org/document/10591679/).

**Problem and method.** TSI-LLM explicitly produces occupation categories, activity sequences, and trajectory descriptions. It augments trajectories with times, distances, and sampled POI categories, then prompts GPT-4 for three plausible interpretations.

**Results.** Inspects **100 anonymous Shenzhen samples**, using **24 hourly slots** and **15 sampled POI categories per region**. The results section illustrates plausibility through an example; it reports **no quantitative occupation accuracy or activity F1**. The conclusion calls for quantitative evaluation.

**Limitations.** Plausibility is not correctness. POI semantics are unavailable in the current CSV, and hourly representation cannot resolve a ten-minute break.

**Transfer.** Useful as an explanation/hypothesis baseline after structured evidence extraction. It does not justify sending raw AP sequences to an LLM and accepting confident occupational labels.

### R9. TravelBehaviorQA: A Benchmark Dataset for Behavioral Interpretation of GPS Trajectories

**Dongyang Zhen, Niping Duan, Huan Zhou, Qingbin Cui; Findings of ACL; 2026.** [Full paper](https://aclanthology.org/2026.findings-acl.1604.pdf).

**Problem and method.** Converts GeoLife trajectories into segmented trips, POI context, inferred modes, and factual/narrative questions. Evaluates exact-match factual answers and narrative factual agreement, ordering, and contradiction.

**Results.** Contains **143,238 QA pairs**, **68 users**, and **6,305 user-days**. Table 4 reports deterministic accuracy **0.65** for Claude Sonnet 4.5 and **0.58** for GPT-5.2. GPT-5.2's reference-based narrative contradiction rate is **0.15**.

**Limitations.** One GPS source, preprocessing-dependent annotations, and LLM-assisted QA construction. Human assessment checks a sample; the complete corpus is not independently observed activity truth. Narrative metrics compare reference answers rather than directly establishing latent purpose.

**Transfer.** Separate numerical evidence checks from narrative explanation checks. A fluent account of a campus day is an additional output to verify, not the evidence that validates a role hypothesis.

## Synthesis and method choice

| Approach | Useful with only these logs? | What it contributes | Decision |
| --- | --- | --- | --- |
| Duration/recurrence rules | Yes | Transparent motif detection and baseline scores | Implement first |
| NMF, mixture models, sequence clustering | Yes | Repeated routine profiles without assuming named occupations | Implement as a parallel baseline |
| HMM/HSMM/IOHMM | Yes, with enough observations | Temporal consistency, durations, next-observation prediction | Main learned baseline |
| Temporal KG | Yes, as evidence storage | Links device histories, episodes, APs, recurring events, provenance | Build a small graph view over tables |
| Soft logic/factor graph | Yes for structural hypotheses; labels needed for validated roles | Combines uncertain evidence and soft constraints | Compare after the simple baselines |
| Heterogeneous GNN/hypergraph | Representation learning is possible | Learns relational embeddings; may improve observable forecasting | Later experiment, only if simpler models plateau |
| LLM inference | Structured hypothesis generation only | Explanations and alternative interpretations | Optional, no default occupational authority |

The comparison is our proposed adaptation, not a head-to-head experimental result. A KG is a representation; soft logic is an inference mechanism; a GNN is a learned representation/prediction model. They can be combined, but using a graph does not itself add missing geographic or occupational evidence.

Three distinctions matter across the literature. First, direct campus studies use contextual information that generic trajectory papers often take for granted. Second, latent-state and KG methods can produce stable clusters without establishing their semantic names. Third, LLM papers range from qualitative demonstrations to quantitative benchmarks; their claims cannot be compared as equivalent classification results. R8's plausible occupation stories and R9's measurable narrative failures make independent validation especially important.

For this project, R1 is the strongest direct observation baseline; R4 and R5 motivate the temporal model; R2 motivates the evidence representation; R6 and R7 motivate cautious rule combination. R3 is a promising later reference requiring fuller inspection. R8 and R9 define an optional explanation experiment and its evaluation limits.

The unresolved engineering/research questions are whether duration modeling survives network artifacts, whether recurrent event membership improves forecasting beyond individual habits, whether group relationships remain useful after controlling for a shared schedule, and how often occupational hypotheses are observationally indistinguishable. This review makes no novelty claim. The [implementation plan](crowd-simulation-group-behavior/role-intent-improvement-plan.md) turns these questions into experiments that can begin with the current CSV.
