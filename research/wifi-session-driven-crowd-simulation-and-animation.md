# WiFi session data for crowd behavior, simulation, and 3D animation

## Topic

Use WiFi router connection records to extract evidence about movement, stays, and crowd flows, then use AI—generative motion models, LLM planners, or a combination—to drive existing 3D character assets. The supplied data are association sessions with the columns `router_name, connect_at, disconnect_at, kbps, os, device_id`. This review therefore prioritizes WiFi log processing and coarse mobility inference, then connects that literature to behavior generation, pedestrian trajectory planning, full-body animation, and general crowd animation. Raw channel state information (CSI) sensing is included only as background to clarify which WiFi results apply to this dataset.

**Research date:** 4 October 2026, Europe/Istanbul. **Main conclusion:** these records can ground a simulation at router/area and session-time resolution. Detailed paths, poses, gestures, and social intentions must be generated or supported by additional observations; they are not recorded in these six columns. This is an inference from the data schema and the input requirements of the reviewed methods, rather than a claim that a particular reconstruction model has already been validated on this dataset.

## Search summary

### Queries and sources

The initial six search directions were:

1. WiFi probe requests, CSI, and access-point logs for crowd counting, trajectories, and activity recognition.
2. WiFi sensing for human pose estimation and motion reconstruction.
3. Data-driven crowd simulation from sparse observations.
4. Generative models for crowd trajectories and multi-person motion.
5. LLM-controlled crowd behavior and embodied agents.
6. Crowd animation, locomotion, and collision avoidance for 3D characters.

Each direction was searched through the **arXiv API**, **Semantic Scholar API**, general web search, and **ACL Anthology** domain searches. API searches used the shorter equivalents `WiFi crowd counting`, `WiFi human pose estimation`, `crowd simulation sparse observations`, `generative crowd motion diffusion`, `large language model crowd simulation`, and `crowd animation collision avoidance`. After the CSV clarification, targeted searches added `WiFi access point association logs mobility trajectory reconstruction crowd simulation` and `WiFi connection session logs campus human mobility behavior dwell time`, followed by exact-title searches and publisher/author links.

**Date filter:** 4 October 2021 through 4 October 2026, inclusive. Publication dates were checked against the paper or publisher, since indexing dates can refer to an earlier preprint. In particular, Monitoring Large Crowds has a 2020 preprint but a 2022 journal publication; CrowdTelescope appeared online in 2022 and in a 2023 issue. No out-of-window foundational paper receives a main paper subsection.

**Screening:** 66 distinct API discovery records plus 20 additional distinct candidates from targeted discovery = **86 candidates screened by title/metadata and, for the focused shortlist, abstract**. **15 retained**; **14 full texts read**, with one publisher preview explicitly marked below. Some broad API matches were unrelated physics/astronomy or language papers and were rejected at metadata screening. This is a targeted literature review, not an exhaustive systematic review.

**Ranking:** relevance to the supplied session logs and the eventual animation pipeline came first; observed citation count and availability of inspectable methods/results broke ties. Broadly cited motion papers did not displace the more directly relevant WiFi association-log papers. Semantic Scholar search requests were intermittently rate-limited, but a later batch metadata request succeeded for 14 selected papers. Social Diffusion's citation count remained unavailable and was not treated as zero.

| Priority within the project | Paper | Semantic Scholar citations observed on 4 Oct 2026 | Reading evidence |
| --- | --- | ---: | --- |
| Direct WiFi baseline | CrowdTelescope | 18 | Full publisher article via Europe PMC XML |
| Direct preprocessing reference | Hierarchical Wi-Fi log framework | 7 | Publisher abstract and section preview; full text unavailable |
| Count-calibration background | Monitoring Large Crowds With WiFi | 24 | Full author manuscript, arXiv v2 |
| Group navigation baseline | Text-Guided Synthesis / TextCrowd | 12 | Full author PDF |
| Collective motion baseline | CrowdMoGen | 5 | Full revised author manuscript, arXiv v2 |
| High-level behavior baseline | Gen-C | 4 | Full author manuscript, arXiv v4 |
| Trajectory-to-body baseline | Trace and Pace | 191 | Full CVPR paper |
| Behavioral calibration reference | PersonaEvolve / PEvo | 6 | Full arXiv manuscript; ACL publication metadata |
| Interaction animation reference | Large-Scale Multi-Character Interaction Synthesis | 7 | Full SIGGRAPH author manuscript |
| Sparse spatial motion control | OmniControl | 288 | Full ICLR paper through arXiv |
| Social-motion background | Social Diffusion | Unavailable | Full ICCV paper |
| Noisy motion completion background | RoHM | 57 | Full CVPR paper |
| General crowd animation | Resolving Collisions in Dense 3D Crowd Animations | 7 | Full author PDF |
| General crowd animation / engine integration | Environment-aware Motion Matching | 3 | Full institutional-repository PDF |
| WiFi sensing boundary | DensePose From WiFi | 38 | Full arXiv paper |

Citation counts belong to the retrieved Semantic Scholar records; they may combine preprint and journal versions and are not comparable measures of technical quality. The batch endpoint was `https://api.semanticscholar.org/graph/v1/paper/batch`; discovery used `/graph/v1/paper/search` and `https://export.arxiv.org/api/query`.

**Dropped, in one line:** older DeepCount/CrossCount/Wi-Mose work fell outside the date window; GoPose and WiFlexFormer require CSI absent from this CSV; probe-fingerprint counting and privacy-only work were less direct than association-log mobility; DiffTraj needs GPS trajectory training data; InterGen overlapped with the retained interaction methods; robot navigation, video-only synthesis, and unrelated API matches did not directly address animating these assets; additional LLM evacuation papers and the RL survey were deprioritized for the 15-paper cap and/or unavailable full text.

## What the supplied CSV can support

The example rows, sorted by connection time, form this **device association sequence**:

| Device | Router | Connected interval on 26 Nov 2016 | Recorded duration |
| --- | --- | --- | ---: |
| 58267 | `FASS_1099_3c:25@FASS` | 02:01–02:13 | 12 minutes |
| 58267 | `FASS_2015_3d:3d@FASS` | 02:13–02:54 | 41 minutes |
| 58267 | `Main_Gate_e4:b0@Main` | 02:54–03:15 | 21 minutes |

Those durations are **association durations**, not verified physical dwell times. Adjacent disconnect/connect timestamps give no observed travel duration: they can reflect roaming between overlapping coverage areas. The sequence is useful evidence for coarse routing, but the user may have moved inside a coverage area throughout a session. The 2016 observation dates do not conflict with reviewing recent methods; they do require checking whether assumptions about network configuration and device behavior transfer to this historical dataset.

| Field or derived signal | Supported use | Uncertainty / additional requirement |
| --- | --- | --- |
| `router_name` | AP identity; potentially a building/zone hierarchy | Need a verified router-to-coordinate, floor, coverage, and walkable-area map. Names alone do not establish room or floor. |
| `connect_at`, `disconnect_at` | Session ordering, durations, overlap, temporal occupancy proxies | Confirm timezone, timestamp precision, missing-event policy, roaming and timeout semantics. |
| `device_id` | Link sessions for a device if IDs persist | A device is not necessarily a person; IDs may reset and people may carry several devices. |
| `kbps` | Network usage covariate | Zero traffic does not establish absence, stillness, or a particular activity. |
| `os` | Device-class covariate, useful for assessing sampling differences | It does not establish age, personality, intention, or motion style. |
| Router transitions | Area-level origin–destination flow and possible route choices | Handoffs can occur without physical movement; disconnected movement is unobserved. |
| Concurrent sessions | Connected-device occupancy proxy | Need calibration to estimate people, and deduplication of overlapping sessions. |
| Repeated similar device traces | Hypothesis of companions or multiple devices carried together | Co-movement does not identify a social relationship or prove common ownership. |

These are proposed interpretations of the schema, supported by the problems documented in CrowdTelescope and the hierarchical processing paper [P1–P2]. No full CSV or router map was supplied or analyzed in this review.

## Papers

### P1. CrowdTelescope: Wi-Fi-positioning-based multi-grained spatiotemporal crowd flow prediction for smart campus

**Authors:** Shiyu Zhang, Bangchao Deng, Dingqi Yang. **Venue/year:** CCF Transactions on Pervasive Computing and Interaction, 5:31–44, 2023; online 12 December 2022. **Sources:** [publisher DOI](https://doi.org/10.1007/s42486-022-00121-6), [full article](https://pmc.ncbi.nlm.nih.gov/articles/PMC9742642/). Full-text XML was retrieved through the [Europe PMC endpoint](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC9742642/fullTextXML).

**What it does:** extracts human mobility traces from noisy WiFi association records and predicts crowd flows at building, floor, and AP levels. This is the closest retained match to the supplied data.

**Methodology:** filters nonmobile/shared devices and problematic accounts; represents device pairs at three spatial and four temporal granularities; classifies common ownership with a CNN using intersection/union features; integrates device traces; applies spatiotemporal GNNs to hierarchical crowd-flow prediction.

**Datasets/results:** University of Macau data contain **52,174,535 raw records**, **48,565 devices**, and **29,743 accounts** (Table 1). Device-pair classification accuracy is **0.9037**, versus **0.8901** for the best single-granularity feature setting (Table 2). In Table 3, MTGNN obtains building-level **MAE 7.722, RMSE 15.481, WMAPE 0.094** and AP-level **MAE 0.314**.

**Limitations:** the authors discuss incomplete WiFi population coverage and false ownership merges/splits. Their supervised ownership component needs labels unavailable in the supplied schema. AP traces and crowd-flow forecasts do not supply body animation.

### P2. A hierarchical Wi-Fi log data processing framework for human mobility analysis in multiple real-world communities

**Authors:** Yuqiu Yuan, Lei Zhu, Mohini Joshi. **Venue/year:** Travel Behaviour and Society, 39, article 100985, April 2025. **Sources:** [publisher preview](https://www.sciencedirect.com/science/article/abs/pii/S2214367X25000031), [DOI](https://doi.org/10.1016/j.tbs.2025.100985).

**Access limitation:** the abstract and section previews were retrieved, along with Crossref author metadata. The complete methods/results text and PDF were unavailable. This entry is deliberately limited to the accessible material.

**What it does:** proposes a common processing framework for heterogeneous WiFi communication logs to derive travel activity and compare mobility across communities.

**Methodology available in the preview:** archives client communication actions, constructs AP-level activity, and aggregates activity through a hierarchical “Point–Line–Plane” framework. It addresses invalid messages and the ping-pong effect of switching APs.

**Datasets/results:** applies the framework to **three North Carolina communities**: a university campus, Wilson, and Holly Springs. The accessible text describes temporal/spatial comparisons and effects of network settings. **No numerical accuracy, error, or improvement metric could be verified.** Three sites are a dataset scope, not an accuracy result.

**Limitations:** detailed author-stated limitations cannot be checked without the full text. **Inferred relevance:** this is a strong preprocessing reference for `connect_at`/`disconnect_at`, but the preview does not establish accurate individual path reconstruction or animation.

### P3. Monitoring Large Crowds With WiFi: A Privacy-Preserving Approach

**Authors:** Jean-François Determe, Sophia Azzagnuni, Utkarsh Singh, François Horlin, Philippe De Doncker. **Venue/year:** IEEE Systems Journal, 16(2):2148–2159, 2022. **Sources:** [journal DOI](https://doi.org/10.1109/JSYST.2021.3139756), [full author manuscript, arXiv:2010.10370v2](https://arxiv.org/pdf/2010.10370v2). The journal publication is in-window despite the 2020 initial preprint.

**What it does:** estimates crowd counts from passively detected probe-request bursts and develops a probabilistic accuracy model.

**Methodology:** relates probe-burst arrival rates to population through extrapolation factors, derives a concentration bound, and implements an aggregate counting system. It validates estimates against a camera-based library counter.

**Datasets/results:** nine weeks of library observations. The aggregated comparison reports **RMSE 120.9 people** and **MAPE 12.7%**, with mean camera counts **824**. Weekly calibration yields average **RMSE 111.1** and **MAPE 11.7%** (Table 2).

**Limitations:** the authors discuss partial-floor coverage, extrapolation, and coarsely tuned RSSI thresholds. Probe requests are different observations from authenticated connection sessions, so the reported estimator cannot be applied unchanged to this CSV.

**Relevance:** background for calibrating device-derived signals to population counts. It is not a baseline for reconstructing individual trajectories or motion.

### P4. Text-Guided Synthesis of Crowd Animation / TextCrowd

**Authors:** Xuebo Ji, Zherong Pan, Xifeng Gao, Jia Pan. **Venue/year:** SIGGRAPH 2024 Conference Papers. **Sources:** [project](https://mlzg.github.io/Publications/Sig24_TextCrowd/), [full paper](https://mlzg.github.io/Publications/Sig24_TextCrowd/paper.pdf), [DOI](https://doi.org/10.1145/3641519.3657516).

**What it does:** generates group-level crowd navigation in a supplied environment from a text script.

**Methodology:** GPT-4 canonicalizes descriptions into structured group instructions. Two conditional diffusion models generate start/goal distributions and velocity fields; an RVO simulator supplies local navigation. Training uses **57,600** constructed environment/instruction/field tuples.

**Results:** on its synthetic test scenarios, one group with no additional environmental entities beyond start/goal obtains **ATD 1.519 pixels, strict success rate 0.978, relaxed success rate 0.981**; with five entities, strict success falls to **0.830** (Table 2, 1024×1024 maps). The paper reports **<6 seconds** to infer the map set and **<1 ms per simulation timestep**. In its 12-person comparison, **10 preferred** this method.

**Limitations:** authors note insufficient open-world complexity, missing richer communication/time-dependent behaviors, and lengthy scripts for complex scenes.

**Relevance:** a strong group-flow baseline. Conditioning fields on observed WiFi counts and transitions would be an adaptation; WiFi grounding and full-body pose synthesis are not demonstrated here.

### P5. CrowdMoGen: Event-Driven Collective Human Motion Generation

**Authors:** Yukang Cao, Xinying Guo, Mingyuan Zhang, Haozhe Xie, Chenyang Gu, Ziwei Liu. **Venue/year:** International Journal of Computer Vision, 134, article 29, 2026. **Sources:** [publisher](https://link.springer.com/article/10.1007/s11263-025-02677-z), [full author manuscript, arXiv:2407.06188v2](https://arxiv.org/pdf/2407.06188v2), [project](https://yukangcao.github.io/CrowdMoGen/).

**Version note:** the arXiv landing page retains the earlier title “Zero-Shot Text-Driven Collective Motion Generation”; the downloaded May 2025 revised manuscript uses the journal title. Results below are from that manuscript, not an independently retrieved journal PDF.

**What it does:** combines LLM crowd planning with spatially controlled collective body-motion generation.

**Methodology:** a planner organizes groups and event responses using an SMPL joint prior. A diffusion transformer incorporates joint controls through InputMixing and ControlAttention, with keypoint/foot-skating losses and inverse-kinematics guidance.

**Datasets/results:** HumanML3D and KIT-ML. HumanML3D pelvis-control results are **FID 0.132**, **top-3 R-precision 0.784**, **average control error 0.0196 m**; the foot-skating ratio is **0.0762** (Table 1). Text-only HumanML3D FID is **0.112** (Table 3); these are different protocols.

**Limitations:** the authors report difficulty interpreting rare/complex events and incorporating scene information. “Zero-shot” concerns crowd planning, not absence of motion-model training. No WiFi-log-conditioned experiment is reported.

### P6. Gen-C: Populating Virtual Worlds with Generative Crowds

**Authors:** Andreas Panayiotou, Panayiotis Charalambous, Ioannis Karamouzas. **Venue/year:** Proceedings of the ACM on Computer Graphics and Interactive Techniques, 2026; initial preprint 2025. **Sources:** [arXiv:2504.01924v4](https://arxiv.org/abs/2504.01924v4), [full manuscript](https://arxiv.org/pdf/2504.01924v4), [DOI](https://doi.org/10.1145/3804500).

**What it does:** generates high-level activities and interactions for virtual crowds, beyond path following.

**Methodology:** LLMs bootstrap scenarios represented as time-expanded graphs. Two variational graph autoencoders model structure and node action/location features; text and scalar conditions guide generation. Navigation and manually assigned Unity animations execute the plans.

**Datasets/results:** constructed **University Campus** and **Train Station** scenarios. University Campus action-transition **KLD is 0.250**, versus **0.584** for random perturbation; location-transition **KLD is 0.135**, versus **0.566** (Table 2). The scalability test requests **20–160 agents**, across **50 seeds** per setting. A roughly **30-minute** train-station video comparison is explicitly a limited sanity check.

**Limitations:** authors identify manually sampled action durations, fixed action vocabulary, missing long-term intentions, and no mid-action switching. Distribution comparisons largely use synthetic reference scenarios, not measured individual mobility.

**Relevance:** a useful behavior-planning reference whose manually specified dwell durations could instead be calibrated to WiFi session evidence. That substitution remains an inference/adaptation.

### P7. Trace and Pace: Controllable Pedestrian Animation via Guided Trajectory Diffusion

**Authors:** Davis Rempe, Zhengyi Luo, Xue Bin Peng, Ye Yuan, Kris Kitani, Karsten Kreis, Sanja Fidler, Or Litany. **Venue/year:** CVPR 2023. **Sources:** [full paper](https://openaccess.thecvf.com/content/CVPR2023/papers/Rempe_Trace_and_Pace_Controllable_Pedestrian_Animation_via_Guided_Trajectory_Diffusion_CVPR_2023_paper.pdf), [project](https://research.nvidia.com/labs/toronto-ai/trace-pace/), [arXiv:2304.01893](https://arxiv.org/abs/2304.01893).

**What it does:** connects controllable pedestrian paths to physically simulated full-body locomotion.

**Methodology:** TRACE generates trajectories with diffusion guidance for waypoints, obstacles, and social groups. PACER is an RL humanoid controller with an adversarial motion prior. Closed-loop replanning links trajectory and animation; the controller's value function can guide path generation.

**Datasets/results:** ORCA synthetic trajectories, ETH/UCY, nuScenes, and AMASS-based bodies/motions. In the flat **30-character** crowd test, failure rate is **0.013** with agent-avoidance guidance versus **0.087** without guidance and **0.127** with procedural trajectories (Table 3). Failure includes falling or collisions; it is not solely a collision rate. Tests use **600 ten-second rollouts** per setting.

**Limitations:** the authors report **1–3 seconds per character** for TRACE sampling and identify real-time sampling as future work.

**Relevance:** the clearest end-to-end locomotion baseline once router observations have been converted into uncertain spatial constraints.

### P8. Implicit Behavioral Alignment of Language Agents in High-Stakes Crowd Simulations / PersonaEvolve

**Authors:** Yunzhe Wang, Gale Lucas, Burcin Becerik-Gerber, Volkan Ustun. **Venue/year:** EMNLP 2025, pp. 30681–30698. **Sources:** [ACL publication](https://aclanthology.org/2025.emnlp-main.1562/), [full arXiv:2509.16457 manuscript](https://arxiv.org/pdf/2509.16457).

**What it does:** adjusts LLM agent personas to align aggregate simulated behavior with an expert reference distribution.

**Methodology:** summarizes simulated trajectories into six behavior classes, identifies over/underrepresented classes, rewrites personas, and repeats simulation. Evaluation uses an **80-civilian-agent** Unity active-shooter simulation and expert-elicited behavior frequencies.

**Results:** Table 1 reports Gemini 2.5 Flash **KL divergence 0.027 ± 0.007** with PEvo, versus **6.854 ± 2.488** without steering and **0.140 ± 0.069** with explicit instructions, over five seeds. Improvements are model-dependent: explicit instructions outperform PEvo for GPT-4.1-mini on KL (**0.031** versus **0.101**).

**Limitations:** authors identify API cost and limited testing across contexts. The reference is expert-elicited, not measured campus behavior. Aggregate distribution fit does not validate individual actions.

**Relevance:** a calibration pattern for aligning generated crowds to observed occupancy/transition/dwell distributions. WiFi does not provide labels for the paper's six crisis behaviors, so neither those labels nor the published headline improvement should be transferred directly.

### P9. Large-Scale Multi-Character Interaction Synthesis

**Authors:** Ziyi Chang, He Wang, George Alex Koulieris, Hubert P. H. Shum. **Venue/year:** SIGGRAPH 2025 Conference Papers. **Sources:** [arXiv:2505.14087](https://arxiv.org/abs/2505.14087), [full paper](https://arxiv.org/pdf/2505.14087v1), [DOI](https://doi.org/10.1145/3721238.3730750).

**What it does:** generates coordinated interactions and transitions between partners without a large multi-character interaction dataset.

**Methodology:** divides characters into pairs, reuses a pretrained two-person interaction diffusion model, and generates groups autoregressively. A reinforcement-learning policy plans regrouping, with smoothness/diversity rewards and guidance on intergroup hip distances. The implemented planning neighborhood contains four characters.

**Datasets/results:** builds on two-person interaction data/models and evaluates generated dance and boxing scenarios. Table 1 reports **transition smoothness 0.071**, versus **0.117** for the adapted InterGen baseline and **0.073** for original InterGen; reported average hip distance is **1.963**, versus **1.578** and **0.567**, respectively. These are the paper's generated-scenario metrics, not crowd-count or sensor-reconstruction benchmarks.

**Limitations:** authors identify the pairwise approximation, imperfect control without conditioned multi-character data, and dependence on the pretrained pair model.

**Relevance:** background for adding interactions to animated assets when interactions are requested or independently evidenced. Router co-presence alone does not establish dancing, boxing, or changing partners.

### P10. OmniControl: Control Any Joint at Any Time for Human Motion Generation

**Authors:** Yiming Xie, Varun Jampani, Lei Zhong, Deqing Sun, Huaizu Jiang. **Venue/year:** ICLR 2024; preprint 2023. **Sources:** [full arXiv:2310.08580 paper](https://arxiv.org/pdf/2310.08580), [official implementation](https://github.com/neu-vi/OmniControl).

**What it does:** generates text-conditioned full-body motion while satisfying sparse spatial constraints on arbitrary joints.

**Methodology:** analytic spatial guidance operates in global coordinates; learned realism guidance repairs whole-body coherence. Together they balance spatial control and plausible motion.

**Datasets/results:** HumanML3D and KIT-ML. On HumanML3D pelvis control, **FID 0.218**, **average error 0.0338**, and **foot-skating ratio 0.0547**, versus PriorMDM **FID 0.475**, **average error 0.4417**, and **skating 0.0897** (Table 1; average spatial error is in meters). The protocol averages five control densities over **196-frame** sequences and uses ground-truth spatial controls.

**Limitations:** authors discuss remaining foot skating, costly diffusion inference, and unnatural motion from conflicting joint constraints.

**Relevance:** suitable for turning generated paths and optional gestures into body animation. A router name must first become a map-based position distribution or region constraint; it is not itself a joint-control input. Uncertain AP observations differ from the paper's accurate controls.

### P11. Social Diffusion: Long-term Multiple Human Motion Anticipation

**Authors:** Julian Tanke, Linguang Zhang, Amy Zhao, Chengcheng Tang, Yujun Cai, Lezi Wang, Po-Chen Wu, Juergen Gall, Cem Keskin. **Venue/year:** ICCV 2023. **Sources:** [full paper](https://openaccess.thecvf.com/content/ICCV2023/papers/Tanke_Social_Diffusion_Long-term_Multiple_Human_Motion_Anticipation_ICCV_2023_paper.pdf), [official implementation](https://github.com/jutanke/social_diffusion).

**What it does:** forecasts several people's motions while preserving plausible social interactions.

**Methodology:** motion-history-conditioned diffusion uses temporal convolutional networks and order-invariant aggregation across people. A Symbolic Social Cues Protocol (SSCP) evaluates patterns such as speaking turns and attention shifts.

**Datasets/results:** CMU-Mocap, MuPoTS-3D, 3DPW, and Haggling. Haggling uses **135 training / 40 test sequences**, at **30 Hz**. Over the long forecast, the average-aggregation variant obtains **NDMS 0.2297**, versus MRT **0.1015**, and **SSCP 0.3252**, versus **0.4839** (Table 4; higher NDMS/lower SSCP is better). Evaluation uses the first 10% as observation and forecasts the remaining 90%.

**Limitations:** its input is observed body motion. **Inferred applicability limit:** WiFi sessions do not supply motion history, speech, gaze, or conversational roles, so this cannot directly recover social behavior from the CSV. It is background for generative interpersonal animation and its evaluation.

### P12. RoHM: Robust Human Motion Reconstruction via Diffusion

**Authors:** Siwei Zhang, Bharat Lal Bhatnagar, Yuanlu Xu, Alexander Winkler, Petr Kadlecek, Siyu Tang, Federica Bogo. **Venue/year:** CVPR 2024, pp. 14606–14617. **Sources:** [publication](https://openaccess.thecvf.com/content/CVPR2024/html/Zhang_RoHM_Robust_Human_Motion_Reconstruction_via_Diffusion_CVPR_2024_paper.html), [full paper](https://openaccess.thecvf.com/content/CVPR2024/papers/Zhang_RoHM_Robust_Human_Motion_Reconstruction_via_Diffusion_CVPR_2024_paper.pdf).

**What it does:** reconstructs complete plausible motion from noisy/occluded body estimates, originally from monocular RGB(-D) observations.

**Methodology:** separate diffusion networks model global trajectory and local pose. An iterative conditioning module reconnects them, with observation and foot-contact guidance.

**Datasets/results:** AMASS, PROX, EgoBody. In AMASS's **Occ-L., noise level 3** setup, occluded-joint global MPJPE is **57.4 mm**, versus HuMoR **167.9 mm**; all-joint GMPJPE is **34.8 mm**, versus **88.0 mm** (Table 1). The paper reports being **30 times faster than HuMoR** when excluding initialization.

**Limitations:** authors state that it is not online at real-time framerates, and identify richer environment conditioning and hands/faces as future work.

**Relevance:** useful evidence for separate trajectory/pose modeling and handling uncertain observations. Its millimeter errors rely on body-observation inputs; they do not establish that AP session logs can reconstruct poses with similar accuracy.

### P13. Resolving Collisions in Dense 3D Crowd Animations

**Authors:** Gonzalo Gomez-Nogales, Melania Prieto-Martin, Cristian Romero, Marc Comino-Trinidad, Pablo Ramon, Anne-Hélène Olivier, Ludovic Hoyet, Miguel A. Otaduy, Julien Pettre, Dan Casas. **Venue/year:** ACM Transactions on Graphics / SIGGRAPH Asia, 2024. **Sources:** [project](https://mslab.es/projects/Dense3DCrowds/), [full author PDF](https://dancasas.github.io/docs/gomez-nogales_TOG2024.pdf), [DOI](https://doi.org/10.1145/3687266).

**What it does:** corrects body intersections remaining after a crowd's paths and body animations have been produced.

**Methodology:** augments SMPL characters with volumetric proxies, simulates articulated contacts, and couples bodies to input animation with a PD controller. It works as an additional animation layer.

**Datasets/results:** generated stationary dancing and nonstationary walking crowds; **30 participants**, **five densities**, **four viewpoints**. For overall realism, the method effect is **F(1,29)=67.79, p<0.001** for stationary crowds and **F(1,29)=168.44, p<0.001** for moving crowds (§4.4.4). The study includes densities up to **6.66 characters/m²**.

**Limitations:** authors note that corrective motion can violate gravity or introduce foot sliding; large initial overlaps or excessive deviations from the guide animation can produce implausible results.

**Relevance:** important general crowd-animation reference. Collision-free 2D roots do not ensure collision-free articulated bodies, particularly when WiFi occupancy is used to populate dense areas.

### P14. Environment-aware Motion Matching

**Authors:** Jose Luis Ponton, Sheldon Andrews, Carlos Andujar, Nuria Pelechano. **Venue/year:** ACM Transactions on Graphics, 44(6), article 232 / SIGGRAPH Asia 2025. **Sources:** [full institutional-repository PDF](https://espace2.etsmtl.ca/id/eprint/33210/1/Andrews-S-2025-33210.pdf), [official Unity implementation](https://github.com/UPC-ViRVIG/Environment-aware-Motion-Matching), [DOI](https://doi.org/10.1145/3763334).

**What it does:** selects full-body motion-capture animation while adapting both pose and trajectory to obstacles and nearby agents.

**Methodology:** adds projected body/environment features and collision penalties to motion matching, with optimized search. Body shape is represented through ellipses; root motion and pose are coupled rather than independently replayed.

**Datasets/results:** custom motion database and Unity navigation/obstacle scenarios. In the dense-obstacle ablation benchmark, feature search costs **0.80 ± 0.16 ms**, versus standard motion matching **0.22 ± 0.05 ms**. Average obstacle-intersection duration falls from **0.88 ± 0.64 s** to **0.08 ± 0.05 s**, while path error rises from **0.09 ± 0.04 m** to **0.14 ± 0.07 m** (Table 1). Search runs every ten frames; this is not whole-crowd rendering time.

**Limitations:** authors report discrete-sampling collision leakage, skeleton-based geometry, and no separate multi-agent scalability analysis.

**Relevance:** a practical general animation baseline for existing rigged assets and generated routes, including a conventional alternative to diffusion-based body animation.

### P15. DensePose From WiFi

**Authors:** Jiaqi Geng, Dong Huang, Fernando De la Torre. **Venue/year:** arXiv preprint, submitted 31 December 2022; ID arXiv:2301.00250. **Sources:** [record](https://arxiv.org/abs/2301.00250), [full paper](https://arxiv.org/pdf/2301.00250).

**What it does:** predicts image-domain human body segmentation and dense body-surface correspondence from WiFi CSI.

**Methodology:** sanitizes CSI phase, encodes amplitude and phase, translates radio features into image-like features, and trains dense pose/keypoint heads with camera-derived supervision and feature transfer.

**Datasets/results:** the paper's synchronized CSI/video dataset uses **100 Hz CSI** and **20 FPS video**. Under the same-layout protocol, **DensePose dpAP·GPS is 45.3** and **dpAP·GPS@50 is 76.7** (Table 2). Under the different-layout protocol, the final WiFi model's **dpAP·GPS is 25.4** (Table 8).

**Limitations:** authors identify rare poses, three-or-more-person scenes, and unseen layouts as difficult. DensePose UV correspondences are not directly animation-rig joint rotations.

**Relevance:** background only. The user's connection-session CSV contains neither the raw CSI nor synchronized pose supervision required here; these scores cannot be used to justify body-pose recovery from it.

## Synthesis

### Four connected research layers

**1. WiFi evidence → coarse mobility.** P1 and P2 directly address association-log cleaning, device/session biases, and mobility representations. P3 contributes count calibration from a different WiFi observation type. Their outputs concern devices, users, areas, and flows—not joint rotations. P1's device ownership accuracy also shows why merging several devices into one person requires its own validation.

**2. Coarse mobility/context → behavior and routes.** P4 generates group navigation fields; P6 generates action/location graphs; P8 adjusts aggregate behavior distributions. They use different representations, but all can inform a planner situated above locomotion. A useful interface for this project is an area/time itinerary with constraints and confidence, rather than an unrestricted prose description of what each device's owner supposedly did. This interface is a proposed adaptation, not a published result on the supplied logs.

**3. Routes/constraints → articulated motion.** P7 explicitly connects paths to physics-based locomotion. P5 and P10 offer text plus joint/trajectory controls. P9 and P11 contribute interactions and social-motion consistency. P12 demonstrates why noisy observations and global/local motion should be handled deliberately. These models supply motion priors; they do not convert absent pose evidence into measured facts.

**4. Articulated motion → convincing rendered crowd.** P13 addresses physical contacts after navigation and animation. P14 couples environmental avoidance with motion selection. Both are useful even if no generative model is used for body motion. They also make clear that root trajectories, body contacts, and rendered perception are separate evaluation targets.

### Results that need different interpretations

- **Different definitions of success:** CrowdTelescope's classification/flow errors, TextCrowd's synthetic route success, OmniControl's spatial error, and the dense-crowd paper's perceptual statistics evaluate different tasks. Ranking all of them by a single “accuracy” number would be misleading.
- **Real-time simulation versus real-time generation:** P4 distinguishes seconds spent generating fields from milliseconds spent advancing agents; P7 still reports seconds per character for planning. P14 measures animation search cost, not scene rendering or unlimited-agent performance. Generating plans ahead of playback is a plausible engineering choice, not proof of a live end-to-end system.
- **Aggregate fit versus individual reconstruction:** P6 largely matches constructed scenario distributions; P8 uses expert behavior frequencies. Matching either reference does not establish recovery of actual WiFi users' movements or intentions.
- **Model-dependent LLM benefits:** P8's table shows that explicit prompting is better for some models/metrics even though the paper emphasizes aggregate improvement. Its headline percentage should not be read as uniform superiority. P6 likewise argues for a learned generator rather than relying on direct LLM output at every scale.
- **Constraint fidelity versus motion/environment quality:** P10 still has foot skating; P14 reduces obstacle intersections with increased path deviation. The project will need to allow reasonable motion adjustments while preserving the sensor evidence at its actual resolution.
- **WiFi sensing is not one interchangeable modality:** P15 uses high-rate amplitude/phase measurements, whereas P1 uses association events. Neither the sensing input nor the output metric transfers automatically between them.

### Open gaps indicated by the retained literature

These are integration and evaluation gaps observed in this reviewed set, **not a novelty assessment**:

1. A validated link from association-session uncertainty to controllable trajectory and body-motion generation. The WiFi papers and animation papers typically stop on opposite sides of this interface.
2. Coverage-aware spatial constraints instead of treating router coordinates as exact person locations. This also needs treatment of sticky associations, AP overlap, ping-pong handoffs, and movement while disconnected.
3. Multiple plausible animations per observed itinerary, with agreement on coarse evidence but variation in unobserved detail.
4. Calibration to measured dwell and transition distributions rather than to LLM-generated behavior labels alone. Gen-C explicitly identifies limited real-world grounding and manually specified durations.
5. Long observation windows combined with short motion clips, without accumulating route drift, timing violations, or repeated visible animation loops.
6. Joint validation of device-to-person assumptions, behavior realism, animation contacts, and computational cost. Improvements at one layer need not carry through the whole pipeline.

## Relevance to the idea

### Baselines and reading order

| Role | Most useful papers | How they would be used |
| --- | --- | --- |
| Extract evidence from this CSV | P1 CrowdTelescope; P2 hierarchical framework | Session cleanup, device traces, zone hierarchy, occupancy/flow summaries |
| Generate group movement | P4 TextCrowd | Map-compatible navigation fields conditioned on observed area-level constraints |
| Generate high-level behavior | P6 Gen-C; P8 PEvo | Structured action plans and calibration of their measurable aggregate properties |
| Generate routes and locomotion together | P7 Trace and Pace | Waypoint/region guidance linked to full-body character control |
| Generate controlled body motion | P5 CrowdMoGen; P10 OmniControl | Motion synthesis from planned paths and explicitly requested actions |
| Add richer interpersonal animation | P9 large-scale interactions; P11 Social Diffusion | Interaction synthesis when behavior is authored or independently supported |
| Handle noisy motion observations later | P12 RoHM | Relevant if camera/keypoint/motion observations become available |
| Improve general crowd animation | P13 collision correction; P14 environment-aware motion matching | Articulated contact handling and environment-aware playback |
| Understand population/measurement limits | P3 monitoring; P15 DensePose | Count calibration background and the boundary between logs and CSI |

The first five papers to read for this project are **P1, P2, P7, P6, and P4**, followed by P5/P10 for generated body motion and P13/P14 for animation quality. This ordering reflects the supplied data and desired assets, rather than citation counts alone.

### A literature-grounded pipeline for this dataset

The following is a suggested integration of the reviewed ideas. **It has not been implemented or experimentally validated in this review.**

```mermaid
flowchart LR
    A[WiFi connection sessions] --> B[Clean and order device traces]
    M[Router map and walkable scene] --> C[Area visits and uncertain transitions]
    B --> C
    C --> D[Constrained behavior and route planning]
    D --> E[Locomotion and full-body animation]
    E --> F[Rig retargeting and contact correction]
    F --> G[Animated 3D crowd]
    C --> V[Compare simulated and observed sessions]
    G --> V
```

1. **Clean sessions before asking an LLM to interpret behavior.** Parse the explicit month/day/year timestamps, verify timezone, remove invalid/duplicate intervals, audit concurrent sessions and ID stability, and inspect rapid AP oscillation. Preserve the original sessions alongside cleaned traces. Thresholds in P1 were specific to its campus; do not transplant its “fewer than ten APs per week” rule without examining this dataset.
2. **Create a router/scene lookup.** Store verified AP identity, zone/building/floor, world coordinates, approximate coverage, and entrances/walkable connectivity. Start at the spatial level the map actually supports. For example, `@FASS` may be a useful grouping label, but it needs verification before it becomes a scene location.
3. **Extract measurable behaviors.** Summarize association-duration distributions, repeat visits, time-dependent connected-device counts, AP/zone transition frequencies, and intervals without observations. Distinguish evidence of a transition from an interpretation such as “going to class.” Do not translate `kbps=0` into “standing still.”
4. **Generate constrained itineraries and paths.** Keep router/zone/time evidence as constraints, allow several routes through the scene, and use coverage regions rather than forced exact coordinates where appropriate. An LLM can produce a structured plan; a simulator or trajectory model must enforce map connectivity, feasible speed, and avoidance. High-level actions can be authored or sampled as plausible embellishment with their generated status retained.
5. **Animate the assets.** Convert the path and state into locomotion plus transitions between motion clips or generated motions. P7/P14 are useful alternatives for locomotion; P5/P10 add generative control. Map model skeletons to the asset rigs, reconcile coordinate systems and root scale, preserve foot contacts, and correct articulated overlaps. These are required integration tasks; the papers do not provide a universal one-command retargeter for arbitrary assets.
6. **Preserve time and uncertainty.** The 41-minute example session should not become a 41-minute straight-line walk or a verified 41-minute sitting animation. It is evidence of association over that interval. Plan activity over long windows, then produce and blend short animation segments; retain several plausible versions when the observations are insufficient.

A compact representation between inference and animation could contain `device_id`, `zone_sequence`, `association_intervals`, `possible_routes`, `generated_actions`, and `confidence`. Observed intervals and generated actions should remain distinguishable in this representation so later evaluation is possible.

For comparison, a useful initial baseline would replay cleaned area itineraries through a walkable scene using conventional navigation and motion matching. A second baseline could learn transition probabilities and duration distributions from the sessions, producing new itineraries with those measured statistics. LLM planning or diffusion generation can then be evaluated against these simpler baselines for measurable improvements in diversity, constraint agreement, and visual quality. These are proposed project baselines, not published experimental findings.

### Evaluation appropriate to the observations

| Layer | What to measure | Required reference |
| --- | --- | --- |
| Data processing | Invalid/overlapping sessions; stability under cleanup and handoff thresholds | Raw CSV plus documented router/network semantics |
| Observation agreement | AP/zone occupancy proxy error; interval and transition consistency | Held-out sessions and a defined association/coverage observation model |
| Population inference | Error in converting devices to people | Independent counts or a verified device-ownership sample |
| Mobility realism | Dwell distributions, origin–destination frequencies, route feasibility, uncertainty coverage | Held-out session statistics; map; finer tracking if available |
| Generated behavior | Distribution fit for observable behaviors, plus a separate review of authored/generated activities | WiFi-derived statistics and explicit behavioral annotations when available |
| Body animation | Foot sliding, body/scene penetration, discontinuities, diversity, perceptual quality | Motion/geometry checks and a viewer study; measured poses only if separately collected |
| Performance | Planning latency, animation cost, memory, and cost at the intended crowd size | Target hardware and full asset/scene configuration |

When several routers cover the same location, a forward observation model can compare simulated positions to the likelihood of their recorded associations, rather than demanding a particular interpolated path. This is an inferred evaluation approach. Without such a model or finer tracking, **individual path error and joint-pose accuracy cannot be verified against this CSV**. An attractive rendering and a good replay of connected-device counts answer different questions.

### Information needed before implementation

The next technical decisions depend on a router-to-scene map; timezone and session-event semantics; duration/coverage of the full CSV; persistence and ownership meaning of `device_id`; the number and rigs of the 3D assets; the target engine; and whether the objective is historical replay, plausible resimulation, prediction, or interactive content generation. The report does not assume these answers. It also does not treat the source paper results as measurements on the supplied data.

## Retrieval and evidence notes

- Abstracts/publication records were retrieved first, followed by full PDFs or repository XML. Method and result sections were read for every full-text entry. Numerical claims include dataset/protocol and table/section locators above.
- Publisher versions of P2 and P5 were inaccessible in full; P2 remains a preview-only entry, while P5 uses the explicitly identified revised author manuscript. Other blocked download routes were replaced by available author or institutional copies.
- Some PDF tables were omitted by layout-mode text extraction; their values were verified again using ordinary PDF text extraction. P1's tables were read from structured XML.
- Retrieved PDFs and intermediate extraction files were kept in temporary storage, outside the research repository. This report contains paraphrases and source links, not redistributed papers.
- Unstated applicability limits and proposed integrations are marked as inferred. No claim of novelty is made, and no experiments have been run on the user's CSV.
