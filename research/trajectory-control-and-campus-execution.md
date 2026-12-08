# Trajectory control and execution on the corrected campus

The noon experiment asks whether a learned path choice changes the timing of an otherwise identical campus routine. A model can draw plausible short walks while a class still arrives late or loses its shared lunch break. The literature below informed the choice to record route geometry, queue service, individual arrivals and the overlap of group stays on the same clock.

## Search record, 7 December 2026

Queries covered “scene-conditioned pedestrian trajectory diffusion”, “goal-conditioned pedestrian route sampling” and “joint multi-agent forecasting and collision guidance”, followed by title and benchmark searches. Searches covered arXiv, the CVF proceedings, Semantic Scholar and ACL Anthology through web search. CVF full papers and an arXiv full-text version supplied the results below. The screening window was December 2021 through December 2026. Of 15 individually screened candidates, eight directly covered scene conditioning, joint metrics, computation or language control. Selection prioritized relevance. Comparable citation counts were unavailable. Seven were set aside: AgentFormer and Y-Net fell outside the window, SocialVAE and SingularTrajectory overlapped with the retained forecasting comparisons, GSMNet concerned forecasting scale, and DiffMOT and MotionStreamer concerned tracking and pose generation.

## Pedestrian motion and scene constraints

### Trace and Pace — Davis Rempe and colleagues, CVPR 2023

TRACE conditions on the map and other agents, uses guidance during denoising, and replans alongside a physics-based humanoid controller. On synthetic ORCA-Maps, obstacle guidance reduced the obstacle collision rate from 0.050 to 0.014. The agent collision rate in that same row remained 0.124. One constraint can improve while another still fails. These experiments concern navigation and character control. Campus timetable retention requires a separate measurement. [Paper, §4 and Table 1](https://openaccess.thecvf.com/content/CVPR2023/papers/Rempe_Trace_and_Pace_Controllable_Pedestrian_Animation_via_Guided_Trajectory_Diffusion_CVPR_2023_paper.pdf)

### Stochastic Trajectory Prediction via Motion Indeterminacy Diffusion — Tianpei Gu and colleagues, CVPR 2022

MID encodes observed pedestrian histories and social interactions, then uses a Transformer to reverse a noise process over futures. The authors report average best-of-20 displacement and final displacement errors of 0.21 and 0.38 m on ETH/UCY. Their results also show dependence on dataset size. A hindsight choice among twenty futures cannot tell an executor which branch one person will take. [Paper, §§3–4 and Table 2](https://openaccess.thecvf.com/content/CVPR2022/papers/Gu_Stochastic_Trajectory_Prediction_via_Motion_Indeterminacy_Diffusion_CVPR_2022_paper.pdf)

### MUSE-VAE — Mihee Lee and colleagues, CVPR 2022

The multi-scale variational model predicts coarse goals and finer path points conditioned on the scene, and evaluates both geometric error and environment compliance. On Stanford Drone Dataset, with 20 draws, 3.2 s of history and a 4.8 s forecast, it reports 6.36 pixels minimum ADE and 11.10 pixels minimum FDE. These image-coordinate scores depend on the scene scale. For campus evaluation, scoring executable paths in metres requires scene-native coordinates. [Paper, §4 and Table 2](https://openaccess.thecvf.com/content/CVPR2022/papers/Lee_MUSE-VAE_Multi-Scale_VAE_for_Environment-Aware_Long_Term_Trajectory_Prediction_CVPR_2022_paper.pdf)

### Leapfrog Diffusion Model for Stochastic Trajectory Prediction — Weibo Mao and colleagues, CVPR 2023

LED learns an initializer that produces correlated intermediate samples and skips early reverse-diffusion steps. It reports ETH/UCY average best-of-20 ADE/FDE of 0.21/0.33 m. On the NBA benchmark, five leapfrog steps took about 46 ms versus 886 ms for 100 standard steps in their setup. That timing includes a different model and hardware from the campus experiment. A local benchmark must also include route search and queue execution. [Paper, §4 and Tables 4 and 6](https://openaccess.thecvf.com/content/CVPR2023/papers/Mao_Leapfrog_Diffusion_Model_for_Stochastic_Trajectory_Prediction_CVPR_2023_paper.pdf)

## Joint outcomes and the scenario interface

### Joint Metrics Matter — Erica Weng and colleagues, ICCV 2023

Choosing the best future independently for each person can combine predictions from mutually inconsistent scenes. The authors train a joint variant of AgentFormer and score complete scene samples. On ETH/UCY their model achieves average joint ADE/FDE of 0.357/0.672 m. Their joint scores still require observed future positions. On synthetic appointments, a measurable counterpart is the intersection of roster members’ realised stays in one shared run. [Paper, §§3–5 and Table 1](https://openaccess.thecvf.com/content/ICCV2023/papers/Weng_Joint_Metrics_Matter_A_Better_Standard_for_Trajectory_Forecasting_ICCV_2023_paper.pdf)

### Socially-Informed Reconstruction for Pedestrian Trajectory Forecasting — Haleh Damirchi and colleagues, WACV 2025

The authors add social reconstruction and difficulty-dependent augmentation, report distributional scores, and re-evaluate comparison methods with single-pedestrian scenes included. Average single-sample ADE/FDE on ETH/UCY was 0.54/1.12 m. Scene eligibility changed the comparison. This supports using identical schedules, rosters and endpoint pairs in a campus planner comparison and reporting the outcome of the selected draw. [Paper, §5 and Tables 1–4](https://openaccess.thecvf.com/content/WACV2025/papers/Damirchi_Socially-Informed_Reconstruction_for_Pedestrian_Trajectory_Forecasting_WACV_2025_paper.pdf)

### MotionDiffuser — Chiyu “Max” Jiang and colleagues, CVPR 2023

The model diffuses a compressed joint trajectory representation, conditions on scene context, and accepts differentiable inference-time costs. On the Waymo Open Motion Dataset interactive test split it reports scene-level minimum ADE/FDE of 0.86/1.95, aggregated across object types and forecast horizons. Road traffic and the benchmark’s sampling rule limit comparison with pedestrian routes. Its guidance ablations motivate exposing the same event information to both campus planners. [Paper, §4 and Tables 1–2](https://openaccess.thecvf.com/content/CVPR2023/papers/Jiang_MotionDiffuser_Controllable_Multi-Agent_Motion_Prediction_Using_Diffusion_CVPR_2023_paper.pdf)

### LangTraj — Wei-Jer Chang and colleagues, ICCV 2025

LangTraj conditions joint traffic simulation on natural language and evaluates text controllability alongside closed-loop realism on Waymo-derived data. On InterDrive the authors report that text conditioning retained a meta-realism score of 0.72 and reduced minADE by 13.6%. Their discussion identifies kinematics as a remaining weakness. For the campus pilot, a bounded instruction can be translated into a saved change to service capacity, then replayed identically for each planner. The effect of that design is independently testable. [Full text, §§5–6](https://arxiv.org/html/2504.11521v1)

## Implications for this checkout

TRACE and MUSE-VAE supply geometry and execution comparisons. MID and LED supply short-horizon forecasting and compute comparisons. The joint-evaluation papers explain why selecting a different favourable draw for each group member would overstate performance. MotionDiffuser and LangTraj supply evidence about control in a different domain. None of the eight reports a held-out test of transferring five-minute campus routines and retaining group dwell after FIFO entrance service.

The paired noon run therefore uses a graph baseline, a learned route choice, fixed schedules, common events and a shared clock. It measures peak queue length, lateness and shared dwell. Predicting human branch preferences would additionally require independent walks with observed branch and arrival times.
