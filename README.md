# Wi-Fi project

Record new findings in the [behaviour retargeting report](reports/behaviour-retargeting.md), alongside the pilot results and literature evidence. The [work-item TODO](behaviour-retargeting-todo.md) tracks implementation.

| Folder | Contents |
| --- | --- |
| [retarget/](retarget/README.md) | Fit the Sabancı device split, check route timing, and score schedules using the three campus observation rules |
| [pipeline/behavior-library/](pipeline/behavior-library/README.md) | Complete raw Wi-Fi to reusable movement assets, named routes and role-assigned simulation |
| [implementation/wifi-group-graph/](implementation/wifi-group-graph/README.md) | Graph extraction, CSV profiler, offline viewer, tests, and implementation guides |
| [implementation/social-behavior-library/](implementation/social-behavior-library/README.md) | Reusable social behavior cards, Wi-Fi proxy statistics, geometry/schedule constraints, and validated scenario plans |
| [implementation/wifi-group-graph/output/](implementation/wifi-group-graph/output/) | Earlier graph exports and generated viewer |
| [pipeline/behavior-library/output/](pipeline/behavior-library/output/) | Current extraction, behavior/movement pools, semantic assets and simulation |
| [data/](data/) | Original `*SabanciWifiLogs.csv` source file |
| [research/](research/) | Wi-Fi literature reviews, proposals, and aggregate data-audit results |

Open [the offline behavior viewer](implementation/wifi-group-graph/behavior_viewer.html) to explore the existing results. Start with [the implementation README](implementation/wifi-group-graph/README.md) for usage, or [the research guide](research/wifi-group-behavior/README.md) for methodology and the data audit.

Run these commands from the repository root:

```powershell
.venv\Scripts\python.exe wifi/pipeline/behavior-library/run.py
python wifi/implementation/wifi-group-graph/read_graph.py --dataset wifi/pipeline/behavior-library/output/extraction
python -m unittest discover -s wifi/implementation/wifi-group-graph -p test_local_graph.py -v
node wifi/implementation/wifi-group-graph/verify_behavior_viewer.js
node wifi/implementation/wifi-group-graph/test_behavior_viewer_runtime.js
```

The exporter finds the source CSV in `wifi/data/` by default. The unified pipeline resolves its input, implementation code and outputs relative to the project, so it also works from other working directories. Use the explicit dataset path above when inspecting its extraction with `read_graph.py`.

The source CSV and generated artifacts were moved without changing their contents. Existing manifests and cleanup records retain their original provenance, including historical paths and extraction-code hashes. For a new extraction, use a fresh output directory as described in [the dataset guide](implementation/wifi-group-graph/LOCAL_GRAPH_GUIDE.md).
