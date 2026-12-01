# Crowd Simulation group graph

## Explore the behavior results

Open **[group-behavior.html](output/group-behavior.html)** in a current Chrome, Edge, or Firefox browser. This self-contained offline viewer embeds all **22 weeks**, with **174,991 movement snapshots** and **8,289 recurrence snapshots**, and defaults to recurrence in the week of 7 November 2016. No server or installation is required; the file is about 28 MB.

You can also open **[behavior_viewer.html](behavior_viewer.html)**: it takes you to the populated report and provides a direct link if your preview blocks automatic navigation.

- **Overview:** standing/stationary, walking, and unclassified counts; daily and semester distributions; separate method totals; membership events and explanations for unclassified results.
- **Explore groups:** filter by behavior, group size, event, day, coverage, relationship score, device ID, group ID, or AP name. Click a heatmap cell to select a half-hour.
- **Inspect a group:** read the label evidence, six five-minute AP observations per member, episode graph and playback, member histories, merging/dispersing evidence, accepted pair scores, and raw saved records. Download filtered CSV or an episode JSON with its surrounding evidence.
- **How labels work:** detector thresholds, behavior definitions, observation limitations, and dataset provenance.

Standing is still available in the current graph. The recurrence detector can admit stationary associations through repeated co-presence; the movement detector can assign standing labels to stationary phases of relationships that have qualifying handoffs. These are device-level Wi-Fi proxies, not verified human activities. Scores are relationship support, not calibrated confidence in a behavior.

The viewer keeps the implemented group-snapshot structure and displays the two detectors separately. Its build checks source fingerprints and counts; it does not run detection or change source files. To rebuild and verify the generated report:

```powershell
$graph = "implementation/crowd-simulation-group-graph"
$dataset = "pipeline/behavior-library/output/extraction"
python -B "$graph/build_behavior_viewer.py" --dataset $dataset
node "$graph/verify_behavior_viewer.js" "$graph/output/group-behavior.html" $dataset
node "$graph/test_behavior_viewer_runtime.js"
```

Python and Node use their standard libraries only. Verification compares embedded snapshots, temporal links, pairs, and member histories against the source dataset, reconstructs every behavior label, and exercises filter and application logic. The runtime harness checks logic without a browser; it does not verify visual layout. `output/group-behavior.build.json` records the generated file, source, and template fingerprints. Edit `behavior_viewer.template.html` and `behavior_viewer.js`, then rebuild. The template contains placeholders; `behavior_viewer.html` is the entry page and `output/group-behavior.html` is the self-contained report.

## Use the graph data directly

Start with the **[behavior-only graph](output/behavior-graph.json)**. It contains one node type: a group during one half-hour. Node labels describe standing, walking, or unclassified behavior. Edges describe continuation, membership change, merging, or dispersing between adjacent windows. Member devices and AP references are attributes, not extra nodes.

The supplied graph uses the **recurrence detector** across all 22 calendar weeks. It is a projection of the existing results, not a new learned detector. Select movement instead when you want that baseline. The two methods are never silently combined.

## Export behavior results

```powershell
python implementation/crowd-simulation-group-graph/export_behavior_graph.py --method recurrence --output implementation/crowd-simulation-group-graph/output/my-behavior-graph.json
```

Add `--week 2016-11-07` for one week. Use `--method movement` for the movement baseline. The exporter refuses to overwrite an existing file. Source checksums, taxonomy, parameters, and observation diagnostics are retained.

## Read the explanations

- [Social behavior library](../social-behavior-library/README.md): reuse this graph as empirical proxy support for eight authored social behaviors, with explicit geometry, schedule, size classes, and membership checks. This separate module does not modify detection results or claim observed conversations.
- [Methodology comparison and roadmap](METHODOLOGY_COMPARISON_AND_ROADMAP.md): current results, nine method comparisons, individual explanations, and an ordered evaluation plan with the graph structure held fixed.
- [Graph methodology and completed results](GRAPH_METHODOLOGY_AND_RESULTS.md): what the graph means and how existing detection works.
- [Encoder and LLM exploration](../../research/wifi-behavior-graph-models.md): eight papers, a recommended architecture, and an evaluation plan. Learned models are proposed, not trained.
- [Local evidence dataset guide](LOCAL_GRAPH_GUIDE.md): read observations, histories, pairs, and original results when detailed evidence is needed.
- [Full dataset validation and results](FULL_DATASET_RESULTS.md): completed run and checked coverage.
- [Extended methodological background](IMPLEMENTATION_GUIDE.md): detailed reasoning and clearly marked future role/activity proposals.

## Preserve and reuse the evidence

The validated dataset remains in `output/full-graph/`, indexed by [manifest.json](output/full-graph/manifest.json). Its observations support the behavior output but need not be displayed as additional graph layers. The source CSV, full evidence dataset, and current standalone week export are preserved.

```powershell
python implementation/crowd-simulation-group-graph/read_graph.py
python implementation/crowd-simulation-group-graph/read_graph.py --week 2016-11-07 --method recurrence --kind snapshots --limit 3
```

For a new extraction, use `export_dataset.py` with a fresh output directory. No packages, database, or network service are required for the current rule-based pipeline. `build_graph.py` retains the shared detector functions; its old pilot command is retired.

## Verification

```powershell
python -m unittest discover -s implementation/crowd-simulation-group-graph -p test_local_graph.py -v
```

The tests cover detection, persistence, resume, corruption, and behavior-only export. Dataset verification remains available through `read_graph.py --verify`.

## Cleanup

The obsolete single-week pilot outputs, compact weekly reports, three old viewer templates, their retired reporting scripts, and the superseded `RESULTS.md` and `GROUP_REVIEW.md` were removed on 22 October 2026. [Cleanup inventory](CLEANUP_2026-10-22.json) records their paths, sizes, and fingerprints. The historical dataset manifest continues to record the code used for its original extraction; the shared detection functions were preserved during retirement of the pilot CLI.
