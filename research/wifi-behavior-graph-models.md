# A behavior-only Wi-Fi graph and learned detection models

Research date: **22 October 2026**. Status: literature review and experiment proposal. The behavior graph exporter is implemented; the learned models below have not been trained or evaluated on this dataset.

## Topic and decision

The task is to detect collective behavior from campus Wi-Fi association intervals and expose the result as one understandable graph. A single **behavior graph** is sufficient for the output: a node is an inferred group in one time window, and an edge describes how that group changes in the next window. Supporting observations remain in ordinary evidence files. They do not need to become additional node types in this output.

My recommended first learned model is a **small temporal encoder with a group classifier**, compared against the existing rules and a feature-based classifier. Add an LLM as a controlled alternative for interpreting structured evidence and verified contextual information. This is an engineering recommendation inferred from the papers below, not an experimentally established advantage on our Wi-Fi logs.

## 1. One graph for behavior

Define a directed graph G = (V, E):

- **Node v:** one group roster during one 30-minute interval. Attributes: member device IDs, interval, AP anchor when known, behavior label, observation quality, detector name, and supporting relationship score.
- **Edge (v, w):** a recorded relationship between snapshots in adjacent intervals. Attributes: continuation, membership change, merging, or dispersing; added and removed members; supporting evidence.
- **Node labels:** standing gathering, walking gathering, or unclassified. Merging and dispersing describe transitions and therefore belong on edges.

Device IDs and AP IDs are attributes here. There are no device nodes, AP nodes, device-pair edges, or membership edges in this output. Tracks still restart after gaps and at week boundaries. Wandering remains unsupported by the existing detector.

```mermaid
flowchart LR
    A["08:00–08:30: A, B; standing"] -->|"merging, if supported"| B["08:30–09:00: A, B, C; standing"]
    B -->|continuation| C["09:00–09:30: A, B, C; walking"]
    C -->|"dispersing, if supported"| D["09:30–10:00: A, B; unclassified"]
```

This is illustrative. Roster growth alone does not establish merging: the current rule additionally requires observed approach evidence. Continuation describes unchanged membership; behavior can change across a continuation edge.

The new [exporter](../implementation/crowd-simulation-group-graph/export_behavior_graph.py) projects existing results into this graph. It changes representation, not detection accuracy. It selects **one detector per export**. Movement and recurrence remain separate alternatives; combining their detections would require an explicit reconciliation policy for overlapping rosters and conflicting evidence.

```powershell
python implementation/crowd-simulation-group-graph/export_behavior_graph.py --method recurrence --output implementation/crowd-simulation-group-graph/output/behavior-graph.json
```

Omit `--week` for the full semester. Use `--method movement` and another output filename for the movement baseline. Existing output files are not overwritten. Source snapshot/event checksums, manifest fingerprint, taxonomy, parameters, and observation diagnostics accompany the export.

**The behavior graph is a result, not the complete input to a new detector.** Learning better detection still requires the saved observations or features derived from them. Learning only from final labels cannot recover groups the current detector never proposed.

## 2. Search summary

Search window: publications from **22 October 2021 to 22 October 2026**. TS2Vec is included by its AAAI 2022 publication date; its first preprint appeared in June 2021. Search directions stated before searching:

1. Wi-Fi association logs, group detection, and W4-Groups.
2. Self-supervised mobility/trajectory encoders for sparse Wi-Fi histories.
3. Time-series representation learning, TS2Vec, and time-frequency pretraining.
4. LLM time-series analysis, Time-LLM, and ablation evidence.
5. Temporal graph learning, DyGFormer, and Temporal Graph Benchmark.

Discovery used general web search, arXiv, domain-targeted Semantic Scholar search, and ACL Anthology. An attempted Semantic Scholar API citation-count lookup was inaccessible; reliable citation counts were therefore unavailable and are not fabricated. Selection is ranked by task relevance and methodological coverage rather than a claimed citation ranking. Primary paper HTML/PDF was used for all eight retained summaries, including method and result sections. This is a focused review, not an exhaustive systematic search.

Fifteen named candidates were screened; eight retained. Seven were dropped from detailed review: **SML** (September 2021, outside the window); **TF-C** (less direct than the selected encoders for categorical AP histories); **TGB 2.0** (heterogeneous/knowledge-graph tasks less immediate); **TimeBench** (primarily textual temporal reasoning); **Time-RA** (anomaly diagnosis); **CaTS-Bench** (captioning); **A Picture is Worth A Thousand Numbers** (relevant visual alternative, but full PDF retrieval exceeded the tool's size limit, so no result claim is used).

## 3. Papers

### 3.1 W4-Groups: Modeling the Who, What, When and Where of Group Behavior via Mobility Sensing

**Akanksha Atrey, Camellia Zakaria, Rajesh Balan, Prashant Shenoy. PACM HCI / CSCW, 2024.** [Full text](https://arxiv.org/html/2312.15041v2).

**Problem and method:** Infer groups from coarse mobility observations. Construct sessions and pairwise co-occurrences; measure longer-term spatial, temporal, and social repeatability/variability; recursively form groups and apply similarity/duration acceptance. Location semantics support activity descriptions.

**Data and results:** The primary campus evaluation includes 72 participants over three weeks. Table 3 reports **93.49% accuracy, 97.37% precision, and 91.93% recall**, compared with 61.69% accuracy for session co-occurrence. Other evaluations use a second campus and Gowalla.

**Limitations:** The paper identifies sensitivity to history length and general thresholds for unusual groups. Its study and location context differ from ours; its results do not validate our simplified adaptation. **Relevance:** the closest direct group-detection reference and an essential non-neural comparator.

### 3.2 TS2Vec: Towards Universal Representation of Time Series

**Zhihan Yue, Yujing Wang, Juanyong Duan, Tianmeng Yang, Congrui Huang, Yunhai Tong, Bixiong Xu. AAAI, 2022.** [Full paper](https://arxiv.org/pdf/2106.10466), [publication record](https://ojs.aaai.org/index.php/AAAI/article/view/20881).

**Problem and method:** Learn reusable representations without classification labels. A dilated convolutional encoder and hierarchical contrastive objectives align timestamp representations across augmented contexts. Pooling produces representations for subsequences; an SVM evaluates classification.

**Data and results:** Section 3.1 reports average classification accuracy improvements of **2.4% on 125 UCR datasets and 3.0% on 29 UEA datasets**, using the authors' stated units. The paper also evaluates forecasting and anomaly detection.

**Limitations and transfer:** This is numerical time-series evidence, not a Wi-Fi group benchmark. Categorical AP embedding and missingness handling would be our adaptation. Treating another device's similar trajectory as a contrastive negative may undermine group similarity; that concern is our inference. **Relevance:** a small encoder baseline for observations before pair/group classification.

### 3.3 A Time Series is Worth 64 Words: Long-term Forecasting with Transformers

**Yuqi Nie, Nam H. Nguyen, Phanwadee Sinthong, Jayant Kalagnanam. ICLR, 2023.** [Full paper](https://arxiv.org/pdf/2211.14730).

**Problem and method:** Make Transformer time-series modeling more efficient. PatchTST embeds short contiguous patches, shares weights across independently processed channels, and supports masked-patch self-supervised pretraining.

**Data and results:** On the paper's long-horizon forecasting suite, including ETT, Weather, Traffic, Electricity, and ILI, PatchTST/64 reports an overall **21.0% MSE reduction and 16.7% MAE reduction** against its compared Transformer baselines. These are forecasting metrics, not classification accuracy.

**Limitations and transfer:** Channel-independent processing does not itself model relationships between people/devices. A group interaction module would be needed. Continuous-value reconstruction must be replaced by categorical prediction for AP IDs; this is our proposed adaptation. **Relevance:** useful for longer observation windows and masked pretraining, with a small plain Transformer as a simpler control.

### 3.4 Towards Better Dynamic Graph Learning: New Architecture and Unified Library

**Le Yu, Leilei Sun, Bowen Du, Weifeng Lv. NeurIPS, 2023.** [Full text](https://arxiv.org/html/2303.13047v3).

**Problem and method:** Learn from temporal interactions reproducibly. DyGFormer combines historical first-hop interactions, neighbor co-occurrence features, and patching. DyGLib provides standardized training and evaluation.

**Data and results:** Thirteen datasets include Wikipedia, Reddit, Social Evolution, and Contact. Table 1 gives Wikipedia transductive link-prediction **average precision 99.03 ± 0.02% with random negatives**, but **82.23 ± 2.54% with historical negatives**.

**Limitations:** The paper explains sensitivity to neighbor overlap and negative sampling; plausible past relationships can be difficult negatives. **Relevance:** a later option for learning changing device relationships. High link-prediction scores cannot establish standing/walking recognition. Its interaction graph would be a model input; the user-facing output can still be the single behavior graph.

### 3.5 Temporal Graph Benchmark for Machine Learning on Temporal Graphs

**Shenyang Huang, Farimah Poursafaei, Jacob Danovitch, Matthias Fey, Weihua Hu, Emanuele Rossi, Jure Leskovec, Michael Bronstein, Guillaume Rabusseau, Reihaneh Rabbany. NeurIPS Datasets and Benchmarks, 2023.** [Full paper](https://arxiv.org/pdf/2307.01026).

**Problem and method:** Evaluate temporal models under realistic negatives and chronological splits. TGB supplies nine datasets, link-ranking tasks, and node-affinity prediction, with 70/15/15 chronological splits.

**Results:** On tgbl-wiki, Table 2a reports test **MRR 0.749 ± 0.010 for NAT**, **0.396 ± 0.060 for TGN**, and **0.571 for time-window EdgeBank**. This illustrates the need for strong simple baselines; these MRR values are not comparable to DyGFormer's AP values above.

**Stated limitations:** The release focuses on streaming evaluation and covers five domains. **Relevance:** evaluation design, particularly historical negatives and temporal leakage control; it is not a behavioral-label dataset for this project.

### 3.6 Time-LLM: Time Series Forecasting by Reprogramming Large Language Models

**Ming Jin, Shiyu Wang, Lintao Ma, Zhixuan Chu, James Y. Zhang, Xiaoming Shi, Pin-Yu Chen, Yuxuan Liang, Yuan-Fang Li, Shirui Pan, Qingsong Wen. ICLR, 2024.** [Full text](https://arxiv.org/html/2310.01728v2).

**Problem and method:** Adapt a frozen language model to numeric forecasting. Train patch embeddings, a reprogramming layer using text prototypes, and an output projection; provide textual prefixes while keeping the LLM backbone frozen.

**Data and results:** On the forecasting suite, Table 1 reports **ETTh1 MSE 0.408**, compared with **0.413 for PatchTST**, averaged across horizons. The authors report an average **1.4% MSE reduction** relative to PatchTST.

**Limitations and transfer:** The objective predicts numeric values; it does not train group discovery or explanations. A Wi-Fi behavior classifier would require different inputs and heads. **Relevance:** demonstrates a technical route for connecting encoded observations to an LLM, with necessity of the LLM tested by the next paper.

### 3.7 Are Language Models Actually Useful for Time Series Forecasting?

**Mingtian Tan, Mike A. Merrill, Vinayak Gupta, Tim Althoff, Thomas Hartvigsen. NeurIPS, 2024.** [Full text](https://arxiv.org/html/2406.16964v2).

**Problem and method:** Test whether pretrained language backbones cause the gains of three LLM forecasters. Remove the LLM, substitute attention/Transformer blocks, randomize pretraining, and test sequence shuffling and few-shot settings.

**Data and results:** Across standard forecasting datasets, lightweight ablations often match or improve the originals. In the reproduced Time-LLM ETTh1 experiment, average **MSE is 0.417 with the LLM and 0.405 without it**. The original paper's 0.408 is separately reported; these are different experimental runs.

**Limitations:** Conclusions concern the tested forecasting architectures and protocols. They do not rule out benefits for textual context or multimodal explanation. **Relevance:** require an encoder-only ablation, compute measurements, and matched inputs before attributing benefit to an LLM.

### 3.8 Chat-TS: Enhancing Multi-Modal Reasoning Over Time-Series and Natural Language Data

**Paul Quinlan, Qingguo Li, Xiaodan Zhu. EACL, 2026.** [Full paper](https://aclanthology.org/2026.eacl-long.263.pdf).

**Problem and method:** Reason jointly about time series and text. Add discrete time-series tokens to a language model's vocabulary; pretrain token embeddings and instruction-tune with time-series and language examples. The work introduces TS-Instruct and its QA Gold evaluation.

**Results:** Table 1 reports TS reasoning performance **67.22 for Chat-TS versus 54.22 for its Llama-3.1-8B baseline**. MMLU-Pro scores are **0.356 and 0.3772**, respectively. The QA evaluation concerns time-series reasoning, not Wi-Fi behavior accuracy.

**Stated limitations:** Weak zero-shot classification, sometimes guessing or repeating classes, and unreliable time-series forecasting. The paper identifies GPT-family involvement in dataset generation. **Relevance:** a better conceptual match for evidence-plus-context reasoning than a forecasting-only adapter, but not an off-the-shelf solution to our labels.

## 4. Synthesis

Three distinct approaches emerge: **explicit mobility rules** establish pair/group evidence; **encoders** learn sequence or interaction representations; **LLMs** can combine observations with language and generate interpretations. None of the retrieved results establishes that a language model can infer our group behaviors accurately from these campus logs without adaptation and validation.

Time-LLM's gains and the later ablation findings need not be treated as a universal contradiction: their runs and controls differ. Together they justify testing the LLM contribution explicitly. Chat-TS studies a different target—reasoning with textual context—and still reports classification weaknesses. Likewise, temporal link-prediction success does not imply behavioral classification success.

Direct baseline: W4-Groups, with its differences from our implementation documented. Encoder baselines: a small temporal CNN/Transformer, TS2Vec-style representation learning, then masked-patch modeling. Advanced relationship option: DyGFormer. Evaluation guidance: TGB. LLM comparators: structured prompting first, then a learned adapter only if the smaller experiment warrants it.

The application gap is a properly evaluated connection between noisy categorical AP histories, group membership, behavioral states, and changes over time. This review identifies that unresolved task; it does not establish a novelty claim.

## 5. Proposed experiment for our data

### 5.1 Begin with two separately measured tasks

**Task A: behavior classification with a supplied roster.** Given the members and their observed sequences, predict standing, walking, or insufficient evidence, plus transitions for adjacent windows. This isolates classification quality from grouping errors. Existing rosters support a first pilot but cannot measure detection of missed groups.

**Task B: end-to-end group and behavior detection.** Generate candidate device pairs from observed AP/time overlap, learn pair compatibility, construct rosters, classify behavior, and connect snapshots. Evaluate missed groups using independently annotated candidate windows beyond the current accepted groups. Keep the current all-pair grouping algorithm fixed initially to isolate the effect of learned pair scores; later compare grouping changes separately.

The graph schema stays the same for both tasks. A future trained detector writes its predictions into the same node/edge structure with model/version provenance and calibration information.

### 5.2 Encode what is actually observed

For each device and five-minute bin, use a categorical AP embedding, time-of-day/day-of-week features, observed/unknown mask, elapsed time since last observation, and stable-run duration. AP identifiers are categories: their numeric order or hash distance is meaningless. Separate missing coverage from masked observations used for training.

Start with one day of context (288 bins), extracting a representation for each target half-hour; compare short context with longer history in an ablation. For retrospective detection, bidirectional context is permitted if declared. For prediction, every feature and encoder attention path must use only observations available at the cutoff. The existing full-day/full-week accepted labels and scores are retrospective and must not be used as causal prediction features.

One proposed architecture is:

```text
Saved device observations
    → categorical AP + time + missingness encoding
    → small temporal encoder
    → symmetric pair scorer and/or permutation-invariant group pooling
    → group-state head + adjacent-window event head
    → one behavior graph
```

For encoded vectors z_i and z_j, a symmetric pair head can use `[abs(z_i-z_j), z_i*z_j, shared-observation features]`. Group pooling must be invariant to roster ordering; mean/max pooling with pair summaries is a simple initial baseline. An event head can combine consecutive group representations, roster differences, and observed approach/departure evidence.

Pretrain with masked **categorical AP prediction** on known observations. Add contrastive learning only with transformations that preserve relevant timing; uncontrolled time warping or shuffled AP order can destroy coordinated movement. Do not assume different devices are valid negatives merely because their IDs differ.

### 5.3 Compare four model routes fairly

| Route | What it receives | What it tests |
| --- | --- | --- |
| Rules and small feature classifier | Shared-bin counts, transitions, coverage, roster deltas | Whether learning adds value beyond existing evidence rules |
| Temporal encoder | Encoded device histories with explicit masks | Whether sequence representations improve classification or pair scoring |
| LLM with structured evidence | The same observed facts serialized into a compact record; no existing answer label | Whether language reasoning improves decisions and explanations |
| Encoder plus LLM | Encoded observations plus verified location/context text | Whether learned modality alignment and actual context justify added complexity |

An LLM prompt should identify candidate members, time bounds, AP-state sequences or run-length summaries, shared bins, matched transitions, unknown coverage, and observed arrivals/departures. Request a schema-constrained label, evidence references, and an abstention reason. Compute counts in code. Verify referenced records and membership changes after generation.

For a pure explanation service, give the LLM the accepted label and ask it to explain the evidence, then score factual faithfulness. For a classifier comparison, **hide the existing label, detector score, rule-derived diagnostic reason, and any text revealing the answer**. These are different experiments.

AP names alone do not establish a lecture hall or a meeting's purpose. Richer activity claims require verified AP/location semantics and suitable labels. A model cannot recover physical proximity or personal intent that the observations do not establish. No device histories were sent to model services during this review.

### 5.4 Labels, splitting, and metrics

Use current labels only as explicitly marked weak supervision. Evaluate an independent review set that includes both accepted groups and rejected/unclassified candidate windows, crowded APs, short encounters, missing coverage, and disagreement between methods. Rare merging/dispersing examples need deliberate sampling. Log-based human review measures agreement about observable Wi-Fi patterns; claims about real social groups require independent observations or participant ground truth.

Split by contiguous weeks and whole episodes, not random snapshot rows. Reserve later weeks for testing and ensure overlapping input/history windows do not leak test observations into training. Fit preprocessing only on training data. Report a separate device-held-out experiment if the claim is generalization to unseen devices. Freeze any context retrieval corpus at the evaluation cutoff. Stronger prospective claims require recomputing the retrospective teachers.

Report pair precision/recall, group recovery on annotated windows, macro-F1 and per-class precision/recall for behavior, event F1 with a declared temporal tolerance, and abstention coverage versus error. For predictions interpreted as probabilities, evaluate calibration; the present relationship score is not a behavior probability. Report compute, latency, and memory beside quality. Use episode/day-block uncertainty intervals rather than treating adjacent half-hours as independent samples.

Required controls: rules; simple feature classifier; encoder without pretraining; pretrained encoder; LLM on identical evidence; hybrid without language backbone; hybrid without contextual text. A model trained and tested only against rule labels measures imitation. Improvement must be supported on independent labels, not by reproducing the teacher more confidently.

### 5.5 What is complete and what comes next

Complete: one behavior-graph export, preservation of the validated evidence dataset, cleanup of superseded artifacts, and this sourced proposal. No learned-model result is claimed. The next experiment is **Task A with a small encoder and a simple feature baseline**, preceded by a defined annotation protocol and split manifest. LLM reasoning is a comparison arm with explicit evidence inputs; end-to-end learned grouping follows only after classification and label quality are understood.
