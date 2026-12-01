# Crowd Simulation

Crowd Simulation turns campus wireless association logs into reusable movement patterns and simulates how people move between campus locations.

Record new findings in the [behaviour retargeting report](reports/behaviour-retargeting.md), alongside the pilot results and literature evidence. The [work-item TODO](behaviour-retargeting-todo.md) tracks implementation.

| Folder | Contents |
| --- | --- |
| [retarget/](retarget/README.md) | Fit the Sabancı device split, check route timing, and score schedules using the three campus observation rules |
| [pipeline/behavior-library/](pipeline/behavior-library/README.md) | Converts wireless association logs into movement assets, named routes and schedules for simulated roles |
| [Crowd Simulation group graph](implementation/wifi-group-graph/README.md) | Graph extraction, CSV profiler, offline viewer, tests, and implementation guides |
| [implementation/social-behavior-library/](implementation/social-behavior-library/README.md) | Reusable social behavior cards, statistics derived from device co-presence, geometry and scheduling constraints, and validated scenario plans |
| [Group graph outputs](implementation/wifi-group-graph/output/) | Earlier graph exports and generated viewer |
| [pipeline/behavior-library/output/](pipeline/behavior-library/output/) | Current extraction, behavior/movement pools, semantic assets and simulation |
| [data/](data/) | Original Sabancı wireless association logs |
| [research/](research/) | Literature reviews, proposals, and aggregate data audits for Crowd Simulation |

Open [the offline behavior viewer](implementation/wifi-group-graph/behavior_viewer.html) to explore the existing results. Start with [the implementation README](implementation/wifi-group-graph/README.md) for usage, or [the research guide](research/wifi-group-behavior/README.md) for methodology and the data audit.

For a new checkout, use the local directory name below. The pipeline and test suite use it to resolve imports and file paths.

```powershell
git clone https://github.com/DorukBenli/crowd-simulation.git wifi
```

Run these commands from the checkout root with Python 3.12. The diffusion sampler uses PyTorch, NumPy, SciPy and Pillow. The full-data pipeline uses the local CSV under `data/`.

```powershell
python -m retarget.campus_diffusion sample --start 521 1389 --end 1509 993 --draws 4 --seed 73
python pipeline/behavior-library/run.py --help
python implementation/wifi-group-graph/read_graph.py --dataset pipeline/behavior-library/output/extraction
python -m unittest discover -s implementation/wifi-group-graph -p test_local_graph.py -v
```

Historical examples that include the checkout name in a path or module name run from the parent directory. Run the retargeting tests from the checkout root with the following commands.

```powershell
Push-Location ..
try { python -m unittest discover -s wifi/retarget/tests -v } finally { Pop-Location }
```

The raw CSV, local extracts, device mappings and API state are available in the workstation copy and excluded from Git. The trained campus checkpoint and the walkway viewer are versioned. A fresh clone can sample routes with those two assets. Reproducing the full-data results also requires the local inputs.

The source CSV and generated artifacts were moved without changing their contents. Existing manifests and cleanup records retain their original provenance, including historical paths and extraction-code hashes. For a new extraction, use a fresh output directory as described in [the dataset guide](implementation/wifi-group-graph/LOCAL_GRAPH_GUIDE.md).
