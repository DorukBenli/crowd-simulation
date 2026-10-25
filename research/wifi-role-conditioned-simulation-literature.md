# Research on Wi-Fi histories and role-conditioned behavior simulation

**Research date: 22 October 2026.**

The target is a behavioral simulation engine that decides where an agent goes, when it arrives, how long it stays, and which other agents it joins. The user's movement engine will handle navigation and collision avoidance. Campus roles such as student or professor are potential conditioning variables, with their evidential status made explicit.

**Read the [proposed method](evaluate-id/wifi-role-conditioned-simulation/proposal.md) first for the implementation plan.** This review supplies the evidence behind that design. Activity schedules, demographic conditioning, and coordinated encounters already have substantial prior art. The practical opportunity is to adapt them to sparse Wi-Fi observations while preserving uncertainty and independently testing role and group effects.

## Search and selection

The search window was **22 October 2021 to 22 October 2026**. Final publication dates are used where available; recent arXiv works are identified as preprints. Six search directions covered:

1. Wi-Fi histories to activity schedules, destination choice, and campus occupancy simulation.
2. Campus role inference and role-conditioned mobility.
3. Semi-Markov, hazard, and duration-aware activity generation.
4. Generative activity sequences, categorical trajectories, and diffusion.
5. LLM mobility agents grounded in observed histories.
6. Joint encounters, group scheduling, and simulation evaluation.

Sources included arXiv abstracts and full texts, ACL Anthology, NeurIPS proceedings, journal pages, and author/institutional repositories, discovered through general web search and targeted searches. Semantic Scholar searches and API metadata retrieval were attempted; usable, comparable citation counts were unavailable. Selection therefore prioritized direct relevance, accessible methods/results, and publication status rather than inventing a citation-based ranking.

**Sixteen named candidate works were shortlisted; eleven were retained below. Ten retained works had full methods/results inspected; R1 was accessible only as a primary repository abstract.** Broad search-result counts are not reported as an exhaustive systematic-review denominator. Three specialist reviews covered Wi-Fi/roles, statistical/neural generators, and LLM/group generation; the lead reconciled their evidence and independently checked the decisive claims. No experiments or model training were performed.

## Comparison before the individual papers

| Family | What it provides | What remains necessary here |
| --- | --- | --- |
| Campus occupancy simulation, R1–R2 | Arrival, destination, and stay schedules from Wi-Fi plus context | Our own AP mapping, sampling assumptions, and group mechanism |
| Wi-Fi measurement and role provenance, R3–R4 | Evidence about what network records can establish | Independent role/activity labels; explicit missingness |
| Duration-aware statistics, R5 | Interpretable state changes and stay lengths | Destination vocabulary and observation-aware fitting |
| Neural schedule generation, R6–R7 | Richer event sequences and optional attribute conditioning | Comparable baseline evaluation and usable semantic labels |
| Discrete diffusion, R8 | Joint generation of categorical event channels | Verified data access and duration definitions |
| LLM mobility, R9–R10 | Routine-based proposals or next-location prediction | Grounded semantics and full-schedule constraints |
| Encounter generation, R11 | Coordinating multiple residents in time and space | Transfer to noisy AP evidence and validated group semantics |

Paper metrics below are **not comparable across rows**: they concern different datasets, representations, and tasks.

## R1 Campus Wi-Fi to activity-based occupant plans

**Martín Mosteiro-Romero, Clayton Miller, Matias Quintana, Adrian Chong, Rudi Stouffs.** *Leveraging campus-scale Wi-Fi data for activity-based occupant modeling in urban energy applications.* CISBAT 2023; *Journal of Physics: Conference Series* 2600, 132008. [Primary abstract](https://ink.library.smu.edu.sg/cis_research/607/), [DOI](https://doi.org/10.1088/1742-6596/2600/13/132008). **Access: abstract only; PDF retrieval failed.**

**Method and data:** campus observations cover 120 buildings and 10,300 devices. Building uses supply activity types for an agent model.

**Reported demonstration:** a workweek of plans for 27,604 undergraduates, 8,304 graduates, and 12,018 employees. These are generated population counts, not accuracy results.

**Limits:** the abstract calls the plans plausible and identifies sampling rules and off-peak coverage as improvement areas. The detailed algorithm, role provenance, and numerical validation remain unverified. This is direct precedent for the overall task, not evidence that occupations can be recovered from unlabeled movement.

## R2 Campus arrivals and duration-based occupancy simulation

**Huiqiao Hou, Jacek Pawlak, Aruna Sivakumar.** *Integrating activity-based transport and building occupancy models for campus-scale energy management.* *Environment and Planning B* 53(3), 571–591, 2026; first online 20 May 2025. [Full text and DOI](https://journals.sagepub.com/doi/10.1177/23998083251343715). **Access: full text.**

**Method:** log-logistic first arrivals feed building assignment and a nested hazard model of duration/destination. Inputs combine UK time-use diaries and Imperial College Wi-Fi, October–November 2021.

**Results:** 220,886 first-arrival observations; the arrival goodness-of-fit test reports **p > .05** (Estimation results, Table 2/Figure 4). This is not held-out predictive accuracy or proof of equivalent distributions.

**Limits:** Table 1 already contains authenticated user categories; simulated role proportions come from observed shares. The combined-source demonstration has limited representativeness and does not model social group membership. It supplies a useful architectural precedent, not a professor classifier.

## R3 Roles supplied by authentication categories

**Camellia Zakaria, Amee Trivedi, Emmanuel Cecchet, Michael Chee, Prashant Shenoy, Rajesh Balan.** *Analyzing the Impact of COVID-19 Control Policies on Campus Occupancy and Mobility via WiFi Sensing.* *ACM Transactions on Spatial Algorithms and Systems* 8(3), article 22, 2022. [DOI](https://doi.org/10.1145/3516524), [author full text](https://nczakaria.github.io/paper/TSAS21_covid.pdf). **Access: full text.**

**Method/data:** reconstruct occupancy and transitions from production Wi-Fi sessions at SMU, NUS, and UMass. Section 3.3 distinguishes students from faculty/staff using login types.

**Results:** occupancy fell by **over 90% at SMU from PS0 to PS3**, and **98% at NUS by lockdown** (Section 4.2/Figure 6). These are observed occupancy changes, not classification accuracies.

**Limits:** overlapping coverage and multiple devices complicate person-level interpretation. No movement-only role classifier or professor-specific accuracy is established. The useful transfer is the provenance of role labels.

## R4 Independent attendance checks expose Wi-Fi missingness

**Vedant Das Swain, Hyeokhyen Kwon, Sonia Sargolzaei, Bahador Saket, Mehrab Bin Morshed, Kathy Tran, Devashru Patel, Yexin Tian, Joshua Philipose, Yulai Cui, Thomas Plötz, Munmun De Choudhury, Gregory D. Abowd.** *Leveraging WiFi network logs to infer student collocation and its relationship with academic performance.* *EPJ Data Science* 12, 22, 2023. [Full text](https://link.springer.com/article/10.1140/epjds/s13688-023-00398-2). **Access: full text.**

**Method:** infer dwelling and overlapping stays, with gap-bridging heuristics and known classroom context.

**Results:** attendance validation uses 46 students and 34 lectures: precision **.89**, recall **.75**, F1 **.81** (Section 3.4). Completely missing student/lecture logs were excluded from these performance calculations; **93%** of those missing cases actually had recorded attendance.

**Limits:** known students, room mappings, and attendance records provide validation. Results do not transfer automatically to unknown roles or arbitrary meetings. Missing connectivity cannot be treated as departure.

## R5 Explicit duration modeling as the statistical foundation

**Rohit Dube, Natarajan Gautam, Amarnath Banerjee, Harsha Nagarajan.** *Hierarchical Semi-Markov Models with Duration-Aware Dynamics for Activity Sequences.* arXiv:2509.18414v1, 22 September 2025. [Full text](https://arxiv.org/html/2509.18414v1). **Access: full text; preprint.**

**Method/data:** time-conditioned transitions and elapsed-duration hazards, with hierarchical pooling; 252,808 ATUS diaries from 2003–2024, at ten-minute resolution.

**Results:** held-out weighted one-step NLL falls from **0.438585 to 0.426483** after adding durations; top-1 accuracy changes from **90.2689% to 90.2733%** (performance table in Section 4.2). Employment conditioning does not improve the duration-aware baseline.

**Limits:** the random respondent split tests population interpolation, not future campus shifts. Out-of-home activities are aggregated. High next-slot accuracy includes persistence; it is not accuracy at actual activity changes. Useful for duration modeling and testing whether roles add information.

## R6 Event and duration generation with a VAE

**Fred Shone, Tim Hillel.** *Synthesising activity participations and scheduling with deep generative machine learning.* *Transportation Research Part C* 179, 105273, 2025. [DOI](https://doi.org/10.1016/j.trc.2025.105273), [inspected full text](https://arxiv.org/html/2501.10221v2). **Access: full text.**

**Method/data:** a variational autoencoder learns activity-category/duration sequences from 59,265 filtered 2023 UK National Travel Survey diaries.

**Results:** continuous RNN duration earth-mover distance is **0.016 days**, versus **0.034** for discrete CNN; start-time distances are **0.016 versus 0.018** (Table 8; five runs).

**Limits:** locations and demographic conditioning are excluded; travel is absorbed into preceding activities. The reported 90/10 train-validation protocol does not establish independent test performance. [Official Caveat code](https://github.com/big-ucl/caveat) is available; current conditional examples should not be confused with the paper's evaluated setting.

## R7 Attribute-conditioned activity generation with a Transformer

**Xishun Liao, Qinhua Jiang, Brian Yueshuai He, Yifan Liu, Chenchen Kuai, Jiaqi Ma.** *Deep Activity Model: A Generative Deep Learning Approach for Human Mobility Pattern Synthesis.* *IEEE Transactions on Intelligent Transportation Systems* 27(6), 6519–6536, 2026. [DOI](https://doi.org/10.1109/TITS.2026.3678542), [inspected revision](https://arxiv.org/html/2405.17468v3). **Access: full text, August 2026 revision.**

**Method:** attribute-conditioned autoregressive activity/start/end generation; spatial assignment uses additional geographic inputs.

**Results:** on the base 2017 US NHTS benchmark, duration JSD is **.002 versus LSTM .003**, start-time **.003 versus .019**. LSTM is better on transition-matrix error: **.377 versus .643** (Table V).

**Limits:** survey attributes and land-use information exceed current Wi-Fi inputs. Person/household and temporal split separation are unclear. Abstract/body traffic-validation descriptions differ; those traffic numbers are not used here. This supports testing conditional models, not assuming universal superiority.

## R8 Discrete diffusion for semantic event channels

**Rongchao Xu, Lin Jiang, Dahai Yu, Ximiao Li, Taichi Liu, Desheng Zhang, Yuan Tian, Guang Wang.** *MobiDiff: Semantic-Aware Multi-Channel Discrete Diffusion for Human Mobility Data Generation.* arXiv:2607.08357v1, 9 July 2026. [Full text](https://arxiv.org/html/2607.08357v1). **Access: full text; preprint.**

**Method:** jointly denoise region, location, category, time, and inter-event-gap channels.

**Results:** Boston check-in interval JSD **.0186 versus SynHAT .0584**; spatial-radius JSD is worse, **.1996 versus .0007** (Table 2).

**Limits:** the original check-in provider/dates are unspecified. Inter-event gaps are not stays; its trajectory-duration metric lacks a precise definition. Sequence length is sampled from the training distribution, and geographic/category consistency uses mappings. No role conditioning is demonstrated. Reproduction and input availability need checking before adoption.

## R9 LLM routine generation grounded in histories

**Jiawei Wang, Renhe Jiang, Chuang Yang, Zengqing Wu, Makoto Onizuka, Ryosuke Shibasaki, Noboru Koshizuka, Chuan Xiao.** *Large Language Models as Urban Residents: An LLM Agent Framework for Personal Mobility Generation.* NeurIPS 2024. [Full paper](https://proceedings.neurips.cc/paper_files/paper/2024/file/e142fd2b70f10db2543c64bca1417de8-Paper-Conference.pdf). **Access: full text.**

**Method/data:** LLMob retrieves historical routines and generates structured plans; evaluation uses 100 Tokyo users with semantic venue histories.

**Results:** normal-period daily-routine JSD **.125 versus DiffTraj .318**; spatial-temporal visit JSD **.559** is worse than TrajGAIL **.489** (Table 2).

**Limits:** agent interactions are excluded. Evaluation uses one dataset and GPT-3.5; underlying data are not released. Generated motivations/personas are not independently verified occupations. Opaque AP identifiers lack its venue semantics.

## R10 Tool-assisted next-location prediction

**Jie Feng, Yuwei Du, Jie Zhao, Yong Li.** *AgentMove: A Large Language Model based Agentic Framework for Zero-shot Next Location Prediction.* NAACL 2025, 1322–1338. [Full paper](https://aclanthology.org/2025.naacl-long.61.pdf). **Access: full text.**

**Method/data:** combine personal memory, urban knowledge, and a location-transition graph on Foursquare and Shanghai ISP traces; locations include categories, coordinates, and addresses.

**Results:** São Paulo Acc@1 **.230 versus .220** for the strongest baseline; Tokyo **.185** loses to GETNext **.205** (Table 1).

**Limits:** predicting one destination does not establish full-day schedule quality. Its collective graph links locations, not people or group membership. Useful as a bounded prediction comparator only after supplying comparable inputs. The baseline called “LLM-Mob” is distinct from R9's LLMob.

## R11 Coordinating encounters across generated residents

**Chao Li, Renhe Jiang, Chuan Xiao, Jiawei Wang.** *Encounter-Driven City-Scale Human Mobility Generation with Large Language Models.* arXiv:2610.17672v1, 13 October 2026. [Full text](https://arxiv.org/html/2610.17672v1). **Access: full text; recent preprint.**

**Method:** EncounterMob proposes participant–time–venue encounters and jointly revises them with individual trajectories through an LLM critic.

**Results:** Japan/NYC participant×time×venue JSD is **.35742/.32079**, versus ELLMob **.59938/.55025** (Table 2). Cohorts contain 1,049/226 residents.

**Limits:** encounters are same-venue/time-bin co-presence, not confirmed interaction. Selection favors repeated encounters; physical feasibility and true role recovery are unverified. It is the closest group-generation comparator and prevents claiming that coordinated LLM schedules are a new idea by themselves.

## Candidates omitted from the retained set

| Candidate | Screening decision |
| --- | --- |
| [Time-varying Markov activity sequences, 2024](https://doi.org/10.1016/j.tbs.2023.100711) | Abstract accessible, full article retrieval failed; R5 provides inspected duration-aware methods/results. No numerical results borrowed. |
| [ABIT weekly activity model, 2024](https://doi.org/10.1016/j.trpro.2024.02.062) | Abstract screened; broader transport-demand architecture, less direct than R2 for these campus inputs. |
| [W4-Groups, 2024](https://arxiv.org/abs/2312.15041) | Abstract screened; relevant to upstream group detection, already distinct from the requested schedule-generation task. |
| [Generative Agents, 2023](https://arxiv.org/abs/2304.03442) | Abstract screened; broad believable-agent architecture, with R9–R11 closer to observed mobility and quantitative generation. |
| [HSMM human–robot collaboration, 2022](https://doi.org/10.1016/j.jmsy.2021.12.001) | Abstract screened; assembly-task behavior rather than campus mobility. |

## Synthesis and implications for this project

The evidence supports generating **event schedules**, then handing their execution to a movement engine. It also motivates three distinctions: observed connectivity versus physical activity, next-location prediction versus complete schedule synthesis, and independently known roles versus generated personas. Each distinction changes the evaluation target.

The recommended starting comparison is conditional day resampling versus a time-conditioned duration/destination model. Add group coordination as a controlled treatment, keeping the individual model and feasibility rules fixed. Neural generators become useful comparators after the event representation and held-out evaluation work. An LLM can propose or explain plans, but its contribution must be measured after giving simpler baselines the same context and constraints.

Marginal realism is insufficient. Matching activity durations or popular destinations can coexist with wrong time/location combinations or absent recurring groups. Evaluate individual schedules, aggregate occupancy, and joint group events separately. Numerical findings here establish useful precedents, not expected performance on the repository's data.

**The proposed research contribution is provisional:** determine whether observation-aware group scheduling improves future campus co-presence patterns without damaging individual schedules, and whether independently validated roles add information beyond neutral routine profiles. The [method proposal](evaluate-id/wifi-role-conditioned-simulation/proposal.md) specifies those tests, the engine interface, and the implementation gates.
