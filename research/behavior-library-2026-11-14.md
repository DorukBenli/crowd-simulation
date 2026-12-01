# Reusable movement-derived behavior library

## Topic and search

Convert the existing Wi-Fi graph and authored social behavior planner into a portable library, preserving evidential limits. Search date: 2026-11-14; window November 2021–November 2026. Queries: semantic trajectory interpretation; group-aware pedestrian simulation; reusable behavior representations; language-guided crowd simulation; Wi-Fi mobility inference. General web and arXiv full text were used, with targeted Semantic Scholar and ACL Anthology discovery. Citation counts were not reliably available; ranking prioritizes relevance and accessible primary evidence instead. Twelve named candidates screened, eight retained below. Dropped: GROVE (additional overlapping planning framework), CrowdTelescope (overlap with CrowdMirage), TravelBehaviorQA and MobQA (future semantic evaluation rather than packaging). No novelty claim.

## Papers

### [P1] Deciphering Human Mobility: Inferring Semantics of Trajectories with Large Language Models
Yuxiao Luo, Zhongcai Cao, Xin Jin, Kang Liu, Ling Yin. 2024 preprint. [Full text](https://arxiv.org/html/2405.19850v1).
TSI-LLM formats spatial/temporal chains and POI context for GPT-4, producing alternative occupation/activity interpretations and descriptions. Method and results read. Shenzhen trajectories: 100 samples inspected; the paper presents a qualitative example, not validated classification accuracy. The input length is 24 hourly records. Quantitative evaluation is explicitly left open. Relevance: keep interpretations distinct from observations; do not add demographic inference without labels.

### [P2] Semantic Trajectory Data Mining with LLM-Informed POI Classification
Yifan Liu, Chenchen Kuai, Haoxuan Ma, Xishun Liao, Brian Yueshuai He, Jiaqi Ma. ITSC 2024. [Full text, reviewed v1](https://arxiv.org/html/2405.11715v1).
LLM POI annotation feeds Bayesian stay-point activity inference. Method and tables II–IV read. On manually labeled Egypt/LA POIs, GPT-4 top-three accuracy is 93.4%/91.4%; top-one hit rates are 74.7%/75.7%. Nonmandatory activity Acc@3 falls from 88.4% at 5 m noise to 84.2% at 20 m. These are POI/GPS results, not Wi-Fi social-intent accuracy. Missing POI features and ambiguous activities limit inference. Relevance: explicit context contracts and uncertainty; no direct implementation needed for packaging.

### [P3] Mobility-LLM: Learning Visiting Intentions and Travel Preferences from Human Mobility Data with Large Language Models
Letian Gong et al. NeurIPS 2024. [Full text](https://arxiv.org/html/2411.00823v1).
Visiting-intention memory, travel-preference prompts and partially frozen/LoRA-adapted LLMs support check-in prediction. Methods and table 1 read. Gowalla next-location Acc@1 is 11.87% versus DeepMove 10.51%; four datasets and five repeated runs are used. Prediction and user-link tasks do not validate explanations or reusable social assets. Requires training and check-in features not provided here. Decision: background only; retain deterministic existing core.

### [P4] Learning Pedestrian Group Representations for Multi-modal Trajectory Prediction
Inhwan Bae, Jin-Hwi Park, Hae-Gon Jeon. ECCV 2022. [Full text](https://www.ecva.net/papers/eccv_2022/papers_ECCV/papers/136820263.pdf).
GP-Graph learns group assignments and uses group pooling with intra/inter-group interaction graphs. Methods and tables 1–2 read. On Seq-eth, unsupervised GP-Graph pairwise group precision/recall are 91.7/82.1%; supervised variant 91.1/84.1%. Large-group assignment and recall remain limitations. Relevance: preserve group identity and validate roster operations; do not replace existing Wi-Fi detection with a metric-trajectory predictor.

### [P5] Event-Driven Storytelling with Multiple Lifelike Humans in a 3D Scene
Donggeun Lim, Jinseok Bae, Inwoo Hwang, Seungmin Lee, Hwanhee Lee, Young Min Kim. ICCV 2025. [Full text](https://arxiv.org/html/2507.19232v1).
Separates semantic scene interpretation, event planning and execution. Methods and section 4 read. Benchmark starts from 40 test cases; table 1 GPT-4o success/execution rates are 0.90/0.98, compared with 0.82/0.92 without events. Benchmark-specific success is not real-world social truth. Adapt the architectural principle of explicit, independently validated events, already present in this repository; do not import their model.

### [P6] CrowdMoGen: Zero-Shot Text-Driven Collective Motion Generation
Yukang Cao, Xinying Guo, Mingyuan Zhang, Haozhe Xie, Chenyang Gu, Ziwei Liu. 2024 preprint (reviewed v1). [Full text](https://arxiv.org/html/2407.06188v1).
An LLM crowd planner assigns groups/activities; a joint-conditioned diffusion generator and inverse-kinematics guidance produce motions. Methods and table 2 read. KIT-ML (table caption spells KIL-ML) FID 0.217 and top-three R-precision 0.777. These motion metrics do not evaluate intent recovery from Wi-Fi. Model and skeletal prerequisites exceed this conversion. Relevance: leave a clear event-level boundary for future motion consumers.

### [P7] Trace and Pace: Controllable Pedestrian Animation via Guided Trajectory Diffusion
Davis Rempe, Zhengyi Luo, Xue Bin Peng, Ye Yuan, Kris Kitani, Karsten Kreis, Sanja Fidler, Or Litany. CVPR 2023. [Author-hosted full text](https://xbpeng.github.io/projects/Trace_Pace/Trace_Pace_2023.pdf).
TRACE guides trajectories with waypoint, speed, group and avoidance controls; PACER executes them with a physics controller. Sections 3–4 and tables read. On ORCA-Maps obstacle avoidance, TRACE obstacle collision rate is 0.014 versus VAE 0.018; agent collisions remain 0.124 versus 0.116 in that single-objective setting. Shows why distinct controls require distinct metrics. Needs metric geometry, training and animation infrastructure. Adopt evaluation separation, not diffusion implementation.

### [P8] Animating the Crowd Mirage: A WiFi-Positioning-Based Crowd Mobility Digital Twin for Smart Campuses
Chunhua Chen, Yuxin Yang, Hao Yuan, Longbiao Chen, Leye Wang, Bingqing Qu, Dingqi Yang. IMWUT 8(4), article 158, 2024. [Primary author PDF](https://www.fst.um.edu.mo/personal/wp-content/uploads/2024/10/2024_UbiComp_CrowdMirage.pdf), [DOI](https://doi.org/10.1145/3699792).
Access limitation: primary indexed abstract/first page retrieved; full PDF fetch returned 503. Abstract describes noisy-log filtering, cross-grained flow prediction, conditional diffusion simulation and evaluation on two years of campus Wi-Fi logs. No numerical performance is reported here because results tables were inaccessible. Background on the distinction between crowd flow and individual metric motion; no implementation decision depends on inaccessible results.

## Synthesis and relevance

Seven full texts and one abstract/first-page source were reviewed. Semantic plausibility, prediction accuracy, group detection, motion fidelity and execution validity are different endpoints; the papers do not establish that packaging improves any scientific accuracy. The strongest baseline for this task is the existing validated planner. Preserve its proxy labels, uncertain semantics and transition rules; add a portable, versioned asset envelope and independently validate it. This is task-specific software engineering, not a new research method. Installation, exact output parity, replay integrity and controlled parameter changes are suitable acceptance criteria. LLM and motion modules remain future optional consumers requiring separate data and evaluation.

## Confirmed workflow application
The user subsequently clarified the full workflow scope. P1/P2 motivate separate movement/context/semantic contracts; P4 motivates group feature retention; P5/P6 motivate a semantic-plan versus motion-execution boundary; P7 motivates independent fidelity/control measurements. Implemented a small hybrid proof of concept using gpt-6-luna plus local rules and an authored 2D executor, rather than training any reviewed model. Actual experiments, failures and the absence of demonstrated LLM improvement are in the final report.
