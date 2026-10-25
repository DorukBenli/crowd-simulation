# Paper Summaries: WiFi Session Data for Crowd Simulation and Animation

These summaries follow the 15 main paper entries in the [source research report](wifi-session-driven-crowd-simulation-and-animation.md), preserving their order. Methods, results, and limitations were checked against locally available full-text extractions for 14 papers. P2 is explicitly limited to its abstract and publisher previews. Publication records were used to distinguish journal dates from preprint versions. Summarized on 5 October 2026.

## P1. CrowdTelescope: Wi-Fi-positioning-based multi-grained spatiotemporal crowd flow prediction for smart campus

**Authors:** Shiyu Zhang, Bangchao Deng, Dingqi Yang.  
**Year / Venue:** 2023, CCF Transactions on Pervasive Computing and Interaction; first published online in December 2022.  
**Source:** [Full article](https://pmc.ncbi.nlm.nih.gov/articles/PMC9742642/), retrieved through [Europe PMC XML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC9742642/fullTextXML).

CrowdTelescope addresses two obstacles to using campus WiFi records for crowd forecasting: connection logs contain devices that do not represent moving people, and one person may carry several devices. It filters problematic traces, then compares device pairs at several spatial and temporal resolutions to identify likely common ownership. A convolutional neural network learns these comparisons, allowing related traces to be merged despite differences in connection timing or access point selection. The resulting mobility traces feed graph neural networks that predict crowd flows across a hierarchy of buildings, floors, and access points. Spatial relationships between locations therefore contribute to forecasting alongside historical flow patterns.

The University of Macau dataset contains approximately 52 million raw connection records. On balanced device-pair classification tests, the ownership classifier achieves 90.37% accuracy, compared with 89.01% for the strongest single-resolution baseline (Table 2). The flow experiments also favor models that incorporate location relationships. However, WiFi users do not cover the entire population, and ownership inference can merge companions or split one person's devices. Training the ownership classifier requires labeled examples. For the supplied session logs, the paper supports coarse mobility extraction and forecasting; it does not demonstrate recovery of exact walking paths or body poses.

## P2. A hierarchical Wi-Fi log data processing framework for human mobility analysis in multiple real-world communities

**Authors:** Yuqiu Yuan, Lei Zhu, Mohini Joshi.  
**Year / Venue:** 2025, Travel Behaviour and Society, volume 39, article 100985.  
**Source:** [Publisher abstract and section previews](https://www.sciencedirect.com/science/article/abs/pii/S2214367X25000031), [DOI](https://doi.org/10.1016/j.tbs.2025.100985).  
**Reading basis:** Abstract only, supplemented by publisher section previews; full text unavailable.

This paper addresses the difficulty of extracting comparable mobility information from WiFi networks with different configurations and log formats. Raw messages may include invalid events and rapid switching between nearby access points, which can be mistaken for physical movement. The authors propose a hierarchical processing framework organized around a Point–Line–Plane concept. The accessible description begins with archiving client communication actions and constructing access-point-level activity, then derives location sequences and arrival/departure information for broader mobility analysis. Its central contribution is a common processing structure that accounts for differences between networks before comparing their inferred travel patterns.

The framework is applied to three North Carolina communities: a university campus, Wilson, and Holly Springs. The previews describe comparisons of daily and hourly client counts, spatial activity, stop duration, travel duration, and visited locations, alongside network characteristics. They mention field validation but do not expose enough detail to verify numerical accuracy or the complete validation protocol. Consequently, no quantitative performance claim is made here. For this project, the paper provides directly relevant preprocessing context, while the accessible evidence leaves the accuracy of individual movement reconstruction unresolved.

## P3. Monitoring Large Crowds With WiFi: A Privacy-Preserving Approach

**Authors:** Jean-François Determe, Sophia Azzagnuni, Utkarsh Singh, François Horlin, Philippe De Doncker.  
**Year / Venue:** 2022, IEEE Systems Journal, 16(2), pp. 2148–2159; initial preprint in 2020.  
**Source:** [Full author manuscript, arXiv:2010.10370v2](https://arxiv.org/html/2010.10370v2), [journal DOI](https://doi.org/10.1109/JSYST.2021.3139756).

This paper estimates crowd size by passively detecting the bursts of WiFi probe requests that devices transmit while discovering networks. The system converts the observed burst rate into an estimated number of people using a calibration factor. It combines anonymizing sensors, centralized processing, and a mathematical model that describes how the count estimate concentrates around its expected value under the model's assumptions. The authors also explain the counting algorithm's computational requirements and the practical deployment of the sensor system. Its purpose is aggregate monitoring of populated spaces, rather than tracking identifiable individuals through a building.

Validation uses nine weeks of library measurements compared with a camera-based counter. With one calibration factor for the full period, root mean squared error is 120.9 people and mean absolute percentage error is 12.7%, against an average camera count of 824 (Section V.E). Weekly calibration gives somewhat lower errors. Interpretation depends on coverage: WiFi sensors observe only three of eight floors, so extrapolation to the whole library contributes uncertainty. Coarsely chosen signal-strength thresholds also affect results. The study demonstrates the need to calibrate wireless observations against independent counts; its probe-request estimator cannot be transferred unchanged to authenticated connection-session logs.

## P4. Text-Guided Synthesis of Crowd Animation / TextCrowd

**Authors:** Xuebo Ji, Zherong Pan, Xifeng Gao, Jia Pan.  
**Year / Venue:** 2024, SIGGRAPH Conference Papers.  
**Source:** [Full author paper](https://mlzg.github.io/Publications/Sig24_TextCrowd/paper.pdf), [project](https://mlzg.github.io/Publications/Sig24_TextCrowd/).

TextCrowd turns a written crowd scenario and an annotated environment map into group navigation. An LLM first converts the script into structured instructions for each group. Two diffusion models then generate where agents should start and finish, and a velocity field describing how they should move across the map. Individual agents follow that field while a reciprocal velocity-obstacle simulator handles local avoidance. Generating a shared field lets many agents use the same navigation plan instead of requiring a separate expensive generative-model call for every movement update.

The models are trained and evaluated on constructed environments and instructions. In the single-group test, the paper's strict trajectory-following success rate falls from 97.8% with no additional environmental entities to 83.0% with five (Table 2). These are thresholded measures of group path following, not body-animation accuracy. The reported computation separates map generation, taking under six seconds per map set, from simulation updates, taking under one millisecond in the tested setup. The authors identify limited environmental complexity, missing communication and time-dependent actions, and lengthy scripts for complex scenes as shortcomings. The method generates group routes; conditioning it on observed WiFi flows would require an additional integration step.

## P5. CrowdMoGen: Event-Driven Collective Human Motion Generation

**Authors:** Yukang Cao, Xinying Guo, Mingyuan Zhang, Haozhe Xie, Chenyang Gu, Ziwei Liu.  
**Year / Venue:** 2026, International Journal of Computer Vision, volume 134, article 29.  
**Source:** [Revised author manuscript, arXiv:2407.06188v2](https://arxiv.org/html/2407.06188v2), [journal record](https://link.springer.com/article/10.1007/s11263-025-02677-z). Results below refer to the May 2025 manuscript.

CrowdMoGen generates coordinated body motions for groups responding to a described scene or event. Its first stage uses an LLM to organize people into groups, assign activities, and specify spatial controls. Knowledge of the SMPL human skeleton helps translate those plans into joint trajectories. A diffusion transformer then synthesizes full-body motion while repeatedly incorporating the text and joint controls during generation. This separates deciding what groups should do from producing the detailed movement needed to enact those decisions. The zero-shot claim concerns crowd planning without a dedicated collective-motion dataset; the motion generator still requires training.

Evaluation uses HumanML3D and KIT-ML, plus a user study of scene planning. In the HumanML3D pelvis-control experiment, average control error is 0.0196 m, compared with 0.0338 m for OmniControl, while the foot-skating ratio is higher: 0.0762 versus 0.0547 (Table 1). Thus, better spatial adherence does not imply improvement on every motion-quality measure. The authors acknowledge that rare or complex events can confuse the planner and that incorporating physical scene information remains difficult. CrowdMoGen provides a way to synthesize event-related motion, but the experiments do not validate behavior or pose reconstruction from WiFi sessions.

## P6. Gen-C: Populating Virtual Worlds with Generative Crowds

**Authors:** Andreas Panayiotou, Panayiotis Charalambous, Ioannis Karamouzas.  
**Year / Venue:** 2026, Proceedings of the ACM on Computer Graphics and Interactive Techniques; initial preprint in 2025.  
**Source:** [Full author manuscript, arXiv:2504.01924v4](https://arxiv.org/html/2504.01924v4), [publication record](https://arxiv.org/abs/2504.01924v4), [DOI](https://doi.org/10.1145/3804500).

Gen-C focuses on activities such as waiting, meeting, sitting, and interacting with objects. It represents a crowd scenario as a graph that unfolds over time, encoding agents' actions, locations, and relationships. An LLM creates initial synthetic scenarios, from which two variational graph autoencoders learn complementary representations: one captures graph connections, while the other captures action and location features. New scenarios are sampled from these learned representations using text and structural conditions. Navigation and assigned animations then turn the plans into a rendered simulation, separating high-level behavior generation from physical movement.

Experiments use constructed University Campus and Train Station datasets. For the campus scenario, divergence between generated and reference action-transition distributions is 0.250, compared with 0.584 for random perturbation; lower values indicate a closer match (Table 2). These results support learning the synthetic scenarios' behavioral patterns, while a limited comparison with real station video provides only an initial check of real-world grounding. The system uses a fixed action vocabulary and manually specified duration distributions, lacks long-term intentions, and cannot switch actions midway through execution. It therefore offers a representation for crowd activity planning, with remaining uncertainty about how faithfully those plans reproduce measured human behavior.

## P7. Trace and Pace: Controllable Pedestrian Animation via Guided Trajectory Diffusion

**Authors:** Davis Rempe, Zhengyi Luo, Xue Bin Peng, Ye Yuan, Kris Kitani, Karsten Kreis, Sanja Fidler, Or Litany.  
**Year / Venue:** 2023, CVPR.  
**Source:** [Full conference paper](https://openaccess.thecvf.com/content/CVPR2023/papers/Rempe_Trace_and_Pace_Controllable_Pedestrian_Animation_via_Guided_Trajectory_Diffusion_CVPR_2023_paper.pdf), [full text with supplementary material](https://arxiv.org/html/2304.01893).

Trace and Pace connects editable pedestrian paths to physically simulated body movement. TRACE is a diffusion model that generates trajectories using motion history, nearby pedestrians, and environmental context. During generation, guidance encourages paths to meet objectives such as reaching waypoints, staying with a group, or avoiding obstacles. PACER is a reinforcement-learning controller that makes a simulated humanoid follow those paths while producing locomotion learned from motion data. The system repeatedly replans as the character moves, and PACER's learned value function can help TRACE favor trajectories that the body controller can execute successfully.

Experiments cover synthetic ORCA trajectories, real pedestrian datasets, and animated humanoids with bodies and motions based on AMASS. In the flat 30-character crowd experiment, adding agent-avoidance guidance reduces the failure rate from 0.087 to 0.013; procedural trajectories give 0.127 (Table 3). Failure includes falling or colliding with obstacles or other agents. TRACE nevertheless takes approximately one to three seconds to sample a trajectory for one character. The authors also report difficulties balancing multiple guidance objectives and limited locomotion diversity. The paper demonstrates a concrete route-to-animation connection, while conversion of coarse WiFi associations into suitable spatial constraints remains outside its evaluation.

## P8. Implicit Behavioral Alignment of Language Agents in High-Stakes Crowd Simulations / PersonaEvolve

**Authors:** Yunzhe Wang, Gale Lucas, Burcin Becerik-Gerber, Volkan Ustun.  
**Year / Venue:** 2025, EMNLP, pp. 30681–30698.  
**Source:** [ACL publication](https://aclanthology.org/2025.emnlp-main.1562/), [full author manuscript](https://arxiv.org/html/2509.16457).

PersonaEvolve addresses a gap between the aggregate behavior of LLM-controlled agents and a chosen reference distribution. After running a simulation, an LLM classifier assigns each agent's trajectory to a behavior category. The algorithm identifies categories that occur too often or too rarely, then rewrites selected agents' personas to encourage a closer match in the next run. The intended mechanism is to change behavior through character descriptions rather than direct commands. This optimization loop treats crowd calibration as matching the frequencies of observable behavioral outcomes.

The evaluation uses an 80-agent Unity crisis simulation and expert-elicited frequencies for six response categories. For Gemini 2.5 Flash, KL divergence falls from 6.854 without steering to 0.027 with PersonaEvolve, compared with 0.140 under explicit instructions (Table 1; means over five seeds). However, explicit instructions achieve lower KL divergence for GPT-4.1-mini, so superiority is model-dependent. Repeated simulations incur substantial API cost, and persona rewriting can drift into overt behavioral directives. Most importantly, the reference consists of expert expectations rather than tracked individuals. The results establish improved agreement with that reference distribution, without establishing the correctness of each simulated person's decisions or transfer to ordinary campus mobility.

## P9. Large-Scale Multi-Character Interaction Synthesis

**Authors:** Ziyi Chang, He Wang, George Alex Koulieris, Hubert P. H. Shum.  
**Year / Venue:** 2025, SIGGRAPH Conference Papers.  
**Source:** [Full author manuscript, arXiv:2505.14087v1](https://arxiv.org/html/2505.14087v1), [DOI](https://doi.org/10.1145/3721238.3730750).

This paper addresses coordinated interactions in which several animated people must both perform together and change partners, as in a dance scene. Because suitable multi-character training data are scarce, it divides the crowd into pairs and reuses a pretrained two-person diffusion model. Motion is generated in successive segments conditioned on earlier movement. A reinforcement-learning planner chooses how characters should regroup, while guidance encourages spatial separation between groups. The implemented transition-planning neighborhood contains four characters, allowing pairwise motion generation to support interactions across a larger scene.

Generated dance and boxing scenarios are evaluated using transition smoothness and distances between characters' hips. The reported transition-smoothness score is 0.071, compared with 0.117 for an adapted InterGen baseline that uses random regrouping; lower is better (Table 1). Original InterGen scores a similar 0.073 but exhibits substantial overlap, illustrating why smoothness alone does not establish good interaction animation. The approach remains an approximation built from pairs, and its quality depends on the pretrained interaction model and imperfect spatial control. It is relevant to animating coordinated social actions once those actions have been specified; the paper does not infer interaction types or partner relationships from WiFi co-presence.

## P10. OmniControl: Control Any Joint at Any Time for Human Motion Generation

**Authors:** Yiming Xie, Varun Jampani, Lei Zhong, Deqing Sun, Huaizu Jiang.  
**Year / Venue:** 2024, ICLR; initial preprint in 2023.  
**Source:** [Full paper, arXiv:2310.08580](https://arxiv.org/html/2310.08580), [official implementation](https://github.com/neu-vi/OmniControl).

OmniControl generates motion from text while allowing selected body joints to be placed at specified positions and times. This makes it possible to request more precise actions than a text prompt alone can express, such as moving a hand toward a particular location. Its spatial guidance measures constraint errors in global coordinates and steers diffusion toward the requested positions. A learned realism-guidance component adjusts the rest of the body so that satisfying one joint's constraints does not destroy the coherence of the full motion. One model can accommodate different controlled joints and sparse control frames.

Experiments use HumanML3D and KIT-ML. On HumanML3D pelvis control, average spatial error is 0.0338 m versus 0.4417 m for PriorMDM, and foot-skating ratio is 0.0547 versus 0.0897 (Table 1). These results average five control densities over 196-frame sequences and use ground-truth trajectories as controls. Remaining weaknesses include foot skating, costly diffusion inference, and unnatural results when joint constraints conflict. For the WiFi project, the contribution is controllable motion synthesis after spatial constraints have been established. Its centimeter-scale control errors do not establish equivalent position accuracy from uncertain router associations.

## P11. Social Diffusion: Long-term Multiple Human Motion Anticipation

**Authors:** Julian Tanke, Linguang Zhang, Amy Zhao, Chengcheng Tang, Yujun Cai, Lezi Wang, Po-Chen Wu, Juergen Gall, Cem Keskin.  
**Year / Venue:** 2023, ICCV.  
**Source:** [Full conference paper](https://openaccess.thecvf.com/content/ICCV2023/papers/Tanke_Social_Diffusion_Long-term_Multiple_Human_Motion_Anticipation_ICCV_2023_paper.pdf).

Social Diffusion forecasts several people's body motions while preserving interactions between them. A diffusion model receives observed motion histories, and temporal convolutional networks learn how movement evolves. An order-independent aggregation mechanism shares information across people, so one person's forecast can respond to what others are doing without depending on their arbitrary ordering in the input. The paper also introduces the Symbolic Social Cues Protocol, which evaluates transitions between interaction states such as speaking turns and attention changes. This supplements measures of individual motion quality with a measure of group-level social plausibility.

Evaluation covers CMU-Mocap, MuPoTS-3D, 3DPW, and a Haggling dataset of conversational interactions. In the Haggling experiment, the model observes the first 10% of each sequence and predicts the remaining 90%. Its average-aggregation variant obtains a social-cue score of 0.3252, compared with 0.4839 for the MRT baseline; lower indicates closer agreement with reference interaction patterns (Table 4). The evidence is strongest for the evaluated interaction settings, and the social-cue protocol depends on task-specific state definitions. Crucially for this project, the method requires body-motion history. WiFi association sessions do not supply that history, so the method cannot directly reconstruct conversations or gestures from the provided schema.

## P12. RoHM: Robust Human Motion Reconstruction via Diffusion

**Authors:** Siwei Zhang, Bharat Lal Bhatnagar, Yuanlu Xu, Alexander Winkler, Petr Kadlecek, Siyu Tang, Federica Bogo.  
**Year / Venue:** 2024, CVPR, pp. 14606–14617.  
**Source:** [Full conference paper](https://openaccess.thecvf.com/content/CVPR2024/papers/Zhang_RoHM_Robust_Human_Motion_Reconstruction_via_Diffusion_CVPR_2024_paper.pdf), [full text with supplementary material](https://arxiv.org/html/2401.08570).

RoHM reconstructs complete human motion when initial body estimates are noisy or partly hidden, including estimates obtained from ordinary or depth-assisted video. It separates the problem into a diffusion model for the body's global trajectory and another for pose relative to the body root. A conditioning module reconnects the two, and repeated refinement improves their consistency. Observation guidance encourages agreement with available measurements, while foot-contact information helps reduce implausible movement. This division allows the system to fill missing motion and remove noise without treating global travel and local articulation as identical problems.

Experiments use AMASS, PROX, and EgoBody. In AMASS's lower-body-occlusion test at noise level 3, RoHM obtains 57.4 mm global mean per-joint position error on hidden joints, compared with 167.9 mm for HuMoR (Table 1). These errors are measured against known motion under a specified corruption process. RoHM does not run online at real-time frame rates, and the authors report difficulties with unusual body shapes or poses and unreliable occlusion information. Its relevance is robust completion when actual body observations exist. The results cannot establish pose-reconstruction accuracy from WiFi sessions, which lack the joint measurements used in these experiments.

## P13. Resolving Collisions in Dense 3D Crowd Animations

**Authors:** Gonzalo Gomez-Nogales, Melania Prieto-Martin, Cristian Romero, Marc Comino-Trinidad, Pablo Ramon, Anne-Hélène Olivier, Ludovic Hoyet, Miguel A. Otaduy, Julien Pettre, Dan Casas.  
**Year / Venue:** 2024, ACM Transactions on Graphics / SIGGRAPH Asia.  
**Source:** [Full author paper](https://dancasas.github.io/docs/gomez-nogales_TOG2024.pdf), [project](https://mslab.es/projects/Dense3DCrowds/).

This paper corrects body intersections that remain after a crowd's navigation paths and character animations have already been generated. Avoiding collisions between simplified navigation agents does not prevent animated shoulders, arms, or torsos from overlapping. The method adds volumetric proxies to SMPL bodies and simulates contacts between articulated characters. A proportional–derivative controller keeps the corrected bodies near their input animation while allowing them to respond to contact. It therefore acts as an additional animation layer that adjusts poses while seeking to preserve the crowd's intended movement.

Evaluation uses stationary dancing crowds and moving walking crowds at several densities, including up to 6.66 characters per square meter. Quantitative tests show reduced body overlap, and the perceptual study reports significantly higher overall realism for corrected animations in both settings, with p < 0.001 (Section 4.4.4). These findings concern geometric and perceived animation quality. The authors acknowledge residual intersections and other artifacts, including unbalanced motion, when corrections become large. Excessive initial overlap or substantial deviation from the guide animation can yield implausible results. For the proposed crowd pipeline, the paper explains why plausible navigation must still be checked at the level of complete animated bodies.

## P14. Environment-aware Motion Matching

**Authors:** Jose Luis Ponton, Sheldon Andrews, Carlos Andujar, Nuria Pelechano.  
**Year / Venue:** 2025, ACM Transactions on Graphics, 44(6), article 232 / SIGGRAPH Asia.  
**Source:** [Full author manuscript](https://arxiv.org/html/2510.22632), [institutional PDF](https://espace2.etsmtl.ca/id/eprint/33210/1/Andrews-S-2025-33210.pdf), [official Unity implementation](https://github.com/UPC-ViRVIG/Environment-aware-Motion-Matching).

Environment-aware Motion Matching selects motion-capture poses that fit both a desired trajectory and the character's surroundings. Conventional motion matching searches for animation that resembles the current pose and intended movement, but can ignore whether the body intersects obstacles. This method adds projected body-shape features, represented with ellipses, and penalties for environmental collisions. Its search balances pose continuity, route following, and clearance, allowing characters to turn or sidestep through narrow spaces. Search optimizations exploit similarity between nearby animation frames to make these extra environmental checks practical.

In the dense-obstacle benchmark, average intersection duration decreases from 0.88 seconds with standard motion matching to 0.08 seconds, while mean path deviation increases from 0.09 m to 0.14 m (Table 1). Average search cost is 0.80 ms versus 0.22 ms for the baseline; search runs every ten frames, so this is not total crowd-rendering time. The improvement therefore involves additional computation and some departure from the requested path. Discrete pose sampling can miss brief collisions, the body approximation omits detailed mesh geometry, and results depend on the available motion database. The method offers a practical animation component whose route adjustments would need to respect the simulation's spatial constraints.

## P15. DensePose From WiFi

**Authors:** Jiaqi Geng, Dong Huang, Fernando De la Torre.  
**Year / Venue:** arXiv preprint, initially submitted 31 December 2022; identifier arXiv:2301.00250.  
**Source:** [Full paper](https://arxiv.org/html/2301.00250), [arXiv record](https://arxiv.org/abs/2301.00250).

DensePose From WiFi investigates whether radio measurements can estimate the visible arrangement of human body surfaces. Its input is channel state information: detailed amplitude and phase measurements describing how WiFi signals propagate between antennas. After cleaning the phase measurements, neural networks encode the radio observations and translate them into image-like features. DensePose and keypoint prediction components then estimate people and body-surface correspondences. Training uses synchronized video to generate supervisory labels and transfer visual features, although prediction uses WiFi input alone. The output describes body surfaces in an image domain rather than directly supplying animation-rig joint rotations.

The dataset synchronizes 100 Hz radio measurements with 20-frame-per-second video. DensePose average precision using geodesic point similarity is 45.3 under the same-layout protocol, falling to 25.4 for the final model under a different-layout protocol (Tables 2 and 8). This drop demonstrates sensitivity to changes in the physical arrangement. The authors also identify rare poses and scenes containing three or more people as difficult, while the evaluation labels come from image models rather than manual annotation. For the supplied project, the input requirement is decisive: connection times, router names, traffic rates, operating systems, and device identifiers do not contain these radio measurements.
