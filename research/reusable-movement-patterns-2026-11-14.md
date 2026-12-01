# Reusable movement patterns from sparse location sequences

## Topic and search

Continue `wifi/pipeline/behavior-library`: extract recurring ordered movement patterns with empirical timing, then export and instantiate them as reusable behavior assets. Available observations are five-minute AP associations, not continuous trajectories or verified student/professor roles.

Search date: 2026-11-14. Queries: (1) frequent time-aware human mobility sequence mining; (2) routine discovery sparse Wi-Fi location sequences; (3) trajectory motifs reusable movement primitives; (4) process discovery event logs missing timestamps; (5) contextual activity inference mobility patterns. General web and arXiv supplied the useful primary sources; targeted Semantic Scholar and ACL searches added no retained paper. Twelve candidates were screened, eight retained by relevance and access; comparable citation counts were unavailable. Coverage is 2022–2026, plus explicitly foundational PrefixSpan (2001). Dropped: older routine-predictability work outside the date window, redundant routine/anomaly abstracts, a redundant neural-DMP survey, and a procurement case study with weaker transfer to this task.

## Papers

### P1 — Exploring Human Mobility: A Time-Informed Approach to Pattern Mining and Sequence Similarity

Hao Yang, X. Angela Yao, Christopher C. Whalen, Noah Kiwanuka. *International Journal of Geographical Information Science* 39(3), 627–651, 2025 (online 2024). [Full author manuscript](https://pmc.ncbi.nlm.nih.gov/articles/PMC11906185/), DOI 10.1080/13658816.2024.2427258. Full methods/results read.

Problem: location order alone misses temporal regularity. TiPam mines timestamped patterns; T-LCS penalizes time differences; OPTICS groups sequences and individuals. Kampala CDR data plus questionnaires yield semantic sequences for 135 participants. For a controlled time-shifted sequence, T-LCS similarity is 0.9704 versus LCS 1.0; this is a designed comparison, not real activity-label accuracy. Temporal clusters differ across weekdays/weekends. Limitations: sparse observations, questionnaire-dependent place semantics, and no real ground truth for similarity. Adopt the need for timing and support; do not reproduce its imputed homes, semantic labels or clustering claims in our AP dataset.

### P2 — PrefixSpan: Mining Sequential Patterns Efficiently by Prefix-Projected Pattern Growth

Jian Pei, Jiawei Han, Behzad Mortazavi-Asl, Helen Pinto, Qiming Chen, Umeshwar Dayal, Mei-Chun Hsu. ICDE 2001, 215–224. [Full paper](https://hanj.cs.illinois.edu/pdf/span01.pdf). Foundational exception; full algorithm and experimental discussion read.

Problem: candidate generation makes frequent sequential mining expensive. PrefixSpan recursively projects a sequence database by frequent prefixes and counts support over sequences. Experiments compare scalability/runtime with GSP and FreeSpan on synthetic workloads; no numerical runtime is transcribed because figure values were not reliably extractable. It mines subsequences, which may skip intervening events. Our bounded contiguous route mining adapts support counting, but is not an implementation or reproduction of PrefixSpan. Contiguity is a task-specific constraint to avoid inventing transitions over missing observations.

### P3 — Dynamic Movement Primitives in Robotics: A Tutorial Survey

Matteo Saveriano, Fares J. Abu-Dakka, Aljaž Kramberger, Luka Peternel. *IJRR* 42(13), 1133–1184, 2023. [Author preprint](https://arxiv.org/pdf/2102.03861), DOI 10.1177/02783649231201196. Published article dated within window; full preprint read.

DMPs encode demonstrated continuous motion in stable dynamical systems, permitting goal and duration changes and primitive composition. This is a tutorial/review, not a new accuracy benchmark; no pooled numerical improvement applies. Coordinate demonstrations and task-specific stability assumptions matter. The useful design principle is separating a learned motion representation from parameters used at execution. Direct DMP fitting is inappropriate for categorical AP observations lacking metric positions.

### P4 — Movement Primitives in Robotics: A Comprehensive Survey

Nolan B. Gutierrez, Joseph M. Cloud, William J. Beksi. arXiv:2601.02379, 2026. [Full text](https://arxiv.org/html/2601.02379). Full representation/learning overview read; preprint status.

Reviews movement-primitive representations including DMPs, probabilistic primitives and learned alternatives, their training and generalization. This is a survey rather than a single benchmark; no common accuracy or speed figure is transferable. It supports explicit distinctions between demonstrations, learned parameters and generated trajectories. For this task, the observations can ground symbolic route/timing primitives; geometry supplied during reuse must be recorded separately. That adaptation is an engineering inference, not a published claim about Wi-Fi data.

### P5 — Learning Daily Human Mobility with a Transformer-Based Model

Weiying Wang, Toshihiro Osaragi. *ISPRS International Journal of Geo-Information* 13(2), 35, 2024. [Full text](https://www.mdpi.com/2220-9964/13/2/35). Methods and results read.

Learns daily regional mobility with contextual embeddings and a Transformer, comparing an LSTM using person-trip surveys from 1978–1998 and predictions for 2008. Five-minute daily sequences allow aggregate and order-sensitive comparisons. Initially, plausible aggregate statistics conceal poor region-order predictions; correcting the starting-location distribution improves sequence results. Reported proportion visiting two regions rises from 33% to 43% across 1978–2008. Limitations include limited responsiveness of trip-count distributions and need for further datasets. Adopt chronological evaluation and sequence-sensitive metrics; reject a large neural generator as unnecessary for this first auditable asset workflow.

### P6 — Event Log Data Quality Issues and Solutions

Dušanka Dakić, Darko Stefanović, Teodora Vučković, Marina Žižakov, Branislav Stevanov. *Mathematics* 11(13), 2858, 2023. [Full text](https://www.mdpi.com/2227-7390/11/13/2858). Methods/results read.

Surveys event-log quality problems and preprocessing practices. Of 404 contacted people, 207 complete the survey and 202 responses remain after experience screening. Missing timestamps are perceived as the most important problem; 33.7% recommend repair techniques for that issue. These are practitioner opinions, not experimentally validated repair accuracy. Sampling is predominantly European (71%). The transfer here is explicit provenance and gap handling, not evidence that imputation works for this dataset.

### P7 — Exploring 2-D temporal patterns of individual mobility using non-negative matrix factorization

Biao Yin, Fabien Leurent, Paolo Chevalier, Liu Liu. *Transportation Research Procedia* 78, 87–94, 2024. [Publisher abstract](https://www.sciencedirect.com/science/article/pii/S2352146524000656), DOI 10.1016/j.trpro.2024.02.012.

**Abstract-only: full text unavailable through the retrieved publisher endpoint.** Uses NMF to explore departure-time/distance structure in three months of Paris mobile-phone journeys. Abstract reports five temporal profile types. No accuracy, uncertainty or runtime is inferred from unavailable results. This supports examining temporal variation as adjacent work; a factorized profile does not directly specify a replayable ordered route. Do not adopt a numerical baseline from this abstract.

### P8 — Comparison of Motion Encoding Frameworks on Human Manipulation Actions

Lennart Jahn, Florentin Wörgötter, Tomas Kulvicius. arXiv:2211.13024, 2022; revision 2024. [Primary abstract](https://arxiv.org/abs/2211.13024).

**Abstract-only: full PDF exceeded retrieval size and experimental HTML was unavailable.** Compares DMP, time-based GMR, SEDS, ProMP and OCP on reconstruction, encoding and generalization, with 7,652 examples of nine manipulation actions from 12 people. No superiority ranking or accuracy is asserted without the results. The relevant evaluation distinction is reconstruction versus generalization; manipulating a saved recipe is not proof of behavioral transfer to a new population.

## Synthesis and applicability

Sequence mining supplies interpretable order and support; mobility research makes temporal context and held-out sequence validation essential; process mining emphasizes that observation gaps affect interpretation; robotics motivates reusable parameters but requires richer coordinates for geometric motion. These studies address different observation scales, so their numerical results cannot be pooled or compared with our AP prediction scores.

Implement bounded contiguous AP patterns with repeated-location structure, empirical joint observed-stay vectors, independent-device/day support and explicit uncertainty. Export location slots and rebind them to authored environments. Compare first-order and second-order AP prediction on later weeks, plus catalog coverage and observed-duration error. This is a practical adaptation; no novelty claim, occupational inference or validated lecture classification is made.
