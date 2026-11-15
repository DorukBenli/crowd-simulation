# Wi-Fi project

Wi-Fi code, source data, generated results, and Wi-Fi-specific research are collected here.

| Folder | Contents |
| --- | --- |
| [implementation/wifi-group-graph/](implementation/wifi-group-graph/README.md) | Graph extraction, CSV profiler, offline viewer, tests, and implementation guides |
| [implementation/social-behavior-library/](implementation/social-behavior-library/README.md) | Reusable social behavior cards, Wi-Fi proxy statistics, geometry/schedule constraints, and validated scenario plans |
| [implementation/wifi-group-graph/output/](implementation/wifi-group-graph/output/) | Existing full dataset, graph exports, and generated viewer |
| [data/](data/) | Original `*SabanciWifiLogs.csv` source file |
| [research/](research/) | Wi-Fi literature reviews, proposals, and aggregate data-audit results |

Open [the offline behavior viewer](implementation/wifi-group-graph/behavior_viewer.html) to explore the existing results. Start with [the implementation README](implementation/wifi-group-graph/README.md) for usage, or [the research guide](research/wifi-group-behavior/README.md) for methodology and the data audit.

Run these commands from the repository root:

```powershell
python wifi/implementation/wifi-group-graph/read_graph.py
python -m unittest discover -s wifi/implementation/wifi-group-graph -p test_local_graph.py -v
node wifi/implementation/wifi-group-graph/verify_behavior_viewer.js
node wifi/implementation/wifi-group-graph/test_behavior_viewer_runtime.js
```

The exporter finds the source CSV in `wifi/data/` by default. Scripts resolve data and outputs relative to their own location, so their defaults also work from other working directories.

The source CSV and generated artifacts were moved without changing their contents. Existing manifests and cleanup records retain their original provenance, including historical paths and extraction-code hashes. For a new extraction, use a fresh output directory as described in [the dataset guide](implementation/wifi-group-graph/LOCAL_GRAPH_GUIDE.md).
