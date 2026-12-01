# Named places, movement semantics and role-based campus simulation

## Topic and search

Extend the existing empirical movement assets with router-derived building/room names, semantic movement labels and explicitly assigned student/professor simulation roles. Data are five-minute AP associations, not verified identities or lesson attendance. Preserve timing/order while producing an inspectable mini simulation.

Search date 2026-11-14; range 2022–2025. Queries: semantic trajectory annotation/place activity inference; place-aware mobility LLM agents; role-conditioned human mobility simulation; explainable movement-grounded interactive agents. General web/arXiv plus targeted Semantic Scholar and ACL searches were used; the latter two did not supply additional retained sources. Ten new candidates were screened; six retained, plus two already retrieved full-text sources from the immediately preceding pipeline research. Comparable citation counts were unavailable; rank by applicability and evidence access. Dropped: broad transportation review (indirect), ontology abstract (limited evidence), older multi-source annotation (date window), and a redundant text-framework paper. All eight retained sources have full text available in this session or the preceding reviewed report. No novelty claim.

## Papers

### S1. Semantic Trajectory Data Mining with LLM-Informed POI Classification

Yifan Liu, Chenchen Kuai, Xishun Liao, Haoxuan Ma, Brian Yueshuai He, Jiaqi Ma. arXiv:2405.11715, 2024. [Full text](https://arxiv.org/html/2405.11715).

LLMs assign candidate activity categories to POIs, then Bayesian inference combines POI and visit-time information. OSM evaluations use 500 manually labeled POIs each from Egypt/Los Angeles. GPT-4's Egypt result is 93.4% top-three accuracy but 74.7% Hit@1; LA is 91.4% top-three and 75.7% Hit@1. The distinction matters: a place permits several activities. The activity evaluation uses 362 people/2,007 activities and partially constructed POI associations, limiting transfer. Adapt the separation of place semantics from activity hypotheses. Do not treat a classroom name as proof of studying, teaching or occupation.

### S2. An unsupervised approach for semantic place annotation of trajectories based on the prior probability

Junyi Cheng, Xianfeng Zhang, Peng Luo, Jie Huang, Jianfeng Huang. *Information Sciences* 607, 1311–1327, 2022. [Full author preprint](https://arxiv.org/pdf/2204.09054), DOI 10.1016/j.ins.2022.06.034.

UPAPP combines spatial, duration and visiting-time probabilities; TF-IDF weights potential visits to estimate temporal priors. On Beijing trajectories from 709 volunteers, reported overall/average annotation accuracy is 0.712/0.720. The published discussion notes conditional-independence assumptions and ambiguous places. Here, the AP-to-name catalog gives a direct association, making geometric POI matching unnecessary. Timing can qualify a semantic hypothesis but does not identify a role. Method/results inspected in the full preprint and publisher-indexed text.

### S3. Exploring User Semantic Annotation from Trajectories in the Scenario of Shared Locations

Jens Golze, Monika Sester, Udo Feuerhake, Claus Brenner. *AGILE GIScience Series* 5, 25, 2024. [Full paper](https://agile-giss.copernicus.org/articles/5/25/2024/agile-giss-5-25-2024.pdf).

Uses HMM/Viterbi annotation and location agents to accommodate different activities at shared locations. Evaluation includes a synthetic three-user scenario and GPS locations. Table 5 gives location-0 Shop probability 0.86 and location-5 Work probability 0.92, while some leisure sites are mislabeled. These are example probabilities, not a population accuracy score. Stop clustering/position errors and sparse ground truth limit inference. Supports allowing both student and professor scenario roles for the same observed route, rather than assigning one real occupation from a location alone.

### S4. Generative Agents: Interactive Simulacra of Human Behavior

Joon Sung Park, Joseph C. O'Brien, Carrie J. Cai, Meredith Ringel Morris, Percy Liang, Michael S. Bernstein. UIST 2023. [Full text](https://arxiv.org/html/2304.03442).

Combines observation, memory retrieval, reflection and planning for 25 sandbox agents. In 100 sets of believability rankings, full-architecture TrueSkill mean is 29.89 versus 21.21 for the fully ablated condition. This measures perceived believability, not correspondence to real people. Retrieval failures and embellished memories remain. Adopt inspectable role/activity/location state and interactive playback; a full LLM memory society is unnecessary for replaying existing empirical assets. Scenario characters must be distinguished from original device holders.

### S5. Large Language Models as Urban Residents: An LLM Agent Framework for Personal Mobility Generation

Jiawei Wang, Renhe Jiang, Chuang Yang, Zengqing Wu, Makoto Onizuka, Ryosuke Shibasaki, Noboru Koshizuka, Chuan Xiao. arXiv:2402.14744, 2024. [Full text](https://arxiv.org/html/2402.14744).

LLMob identifies patterns with self-consistency and generates activities using retrieved motivations. Tokyo check-in evaluation separates spatial, temporal and semantic distributions. Normal-data/normal-trajectory DARD JSD is 0.125 for LLMob-E versus 0.318 for DiffTraj; spatial-distance JSD is worse (0.053 versus DeepMove 0.008). Different metrics expose different fidelity. Adopt evidence checks and separate semantic usability from movement fidelity; no claim that authored roles are learned demographics. External data/population differences limit transfer.

### S6. TrajLLM: A Modular LLM-Enhanced Agent-Based Framework for Realistic Human Trajectory Simulation

Chenlu Ju, Jiaxin Liu, Shobhit Sinha, Hao Xue, Flora Salim. arXiv:2502.18712, 2025. [Full text](https://arxiv.org/html/2502.18712).

Separates persona, activity, destination and memory modules; combines LLM activity generation with destination models and a web visualization. The demonstration shows one day for ten Tokyo agents with controls and live movement updates. It provides preliminary demonstration evidence, not a validated quantitative accuracy improvement to reuse here. Adapt module separation and role/activity display; retain observed routes and measured timing rather than generating unconstrained new routes. Demographic priors in that paper are external inputs, not inferred occupations from AP movement.

### S7. Exploring Human Mobility: A Time-Informed Approach to Pattern Mining and Sequence Similarity

Hao Yang, X. Angela Yao, Christopher C. Whalen, Noah Kiwanuka. IJGIS, 2025. [Full manuscript](https://pmc.ncbi.nlm.nih.gov/articles/PMC11906185/). Reused full-text review from the preceding movement-pattern research.

TiPam/T-LCS represent timestamped semantic sequences and regularity. Questionnaires help assign semantic places for 135 Kampala participants. A controlled time-shift comparison yields T-LCS 0.9704 while ordinary LCS stays 1.0. This is a designed similarity check, not activity accuracy. Preserve empirical timing and provenance when adding names; our router-derived semantics have different evidence from survey labels.

### S8. Learning Daily Human Mobility with a Transformer-Based Model

Weiying Wang, Toshihiro Osaragi. ISPRS IJGI 13(2), 35, 2024. [Full text](https://www.mdpi.com/2220-9964/13/2/35). Reused preceding full-text review.

Learns contextual daily mobility from person-trip surveys, training on 1978–1998 and evaluating 2008. Aggregate agreement initially hides errors in region order; correcting starting-location distributions improves sequence results. The two-region visitor fraction rises from 33% to 43% across the studied decades. Its survey context differs from our unlabeled device data. Keep the existing chronological movement benchmark separate from naming/role tests; a more readable simulation is not improved trajectory prediction.

## Synthesis and relevance

Directly join known AP names before using probabilistic semantics. Separate four layers: observed association, parsed place, activity hypothesis, assigned scenario role. Use local rules for deterministic names, explicit overrides for disputed room functions and role-specific scenario activities for students/professors. A mini simulation can faithfully replay a measured symbolic sequence while using authored geometry and travel times. Test that adding names/roles preserves source support and durations, and that co-located routers do not create false trips. Retain unknowns. An LLM may later help propose vocabulary but cannot supply verified room functions or occupational truth. Existing LLM functionality stays available; new real route exports are unnecessary for this implementation.
