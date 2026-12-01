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

Run these commands in the standalone repository with Python 3.12. The diffusion sampler uses PyTorch, NumPy, SciPy and Pillow. The full-data pipeline uses the local CSV under `data/`.

```powershell
python -m retarget.campus_diffusion sample --start 521 1389 --end 1509 993 --draws 4 --seed 73
python pipeline/behavior-library/run.py --help
python implementation/wifi-group-graph/read_graph.py --dataset pipeline/behavior-library/output/extraction
python -m unittest discover -s implementation/wifi-group-graph -p test_local_graph.py -v
```

Historical examples that start with `wifi/` or `python -m wifi.retarget` use the directory containing this checkout as their working directory. For the retargeting test suite, run the following from this repository, with a checkout named `wifi`.

```powershell
Push-Location ..
try { python -m unittest discover -s wifi/retarget/tests -v } finally { Pop-Location }
```

The raw CSV, local extracts, device mappings and API state are available in the workstation copy and excluded from Git. The trained campus checkpoint and the walkway viewer are versioned. A fresh clone can sample routes with those two assets. Reproducing the full-data results also requires the local inputs.

The source CSV and generated artifacts were moved without changing their contents. Existing manifests and cleanup records retain their original provenance, including historical paths and extraction-code hashes. For a new extraction, use a fresh output directory as described in [the dataset guide](implementation/wifi-group-graph/LOCAL_GRAPH_GUIDE.md).
