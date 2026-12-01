# Wi-Fi group-behavior analysis

For the next stage, start with [role-intent-improvement-plan.md](role-intent-improvement-plan.md): a Wi-Fi-only plan for recurring activities, campus-role hypotheses, stationary cohorts, knowledge graphs, and useful downstream prediction. Its [nine-paper literature review](../wifi-campus-role-intent-inference.md) compares alternative methods and their evidence.

The earlier [group-behavior-methods.md](group-behavior-methods.md) covers six selected papers, a proposed group-extraction algorithm, and a route from inferred episodes to simulation and animation.

| File | Purpose |
| --- | --- |
| [role-intent-improvement-plan.md](role-intent-improvement-plan.md) | Implementation stages, role ambiguity, temporal models, KG schema, and evaluation with logs alone |
| [../wifi-campus-role-intent-inference.md](../wifi-campus-role-intent-inference.md) | Nine-paper review of Wi-Fi validation, activity inference, KGs, weak supervision, and LLM alternatives |
| [group-behavior-methods.md](group-behavior-methods.md) | Literature extraction, proposed method, validation, implementation stages |
| [data-audit.md](data-audit.md) | Findings from scanning the supplied CSV and their implications |
| [data-profile.json](data-profile.json) | Full-file aggregate diagnostics and daily session-start counts |
| [profile_sessions.py](../../implementation/crowd-simulation-group-graph/profile_sessions.py) | Reproducible, read-only CSV profiler; standard library only |

This folder contains research and aggregate data-audit results. The profiler and graph code live in [the implementation folder](../../implementation/crowd-simulation-group-graph/README.md); the original CSV lives in `data/`. The graph outputs describe candidate Wi-Fi behavior proxies, not verified social relationships.

## Reproduce the data audit

From the repository root in PowerShell:

```powershell
$wifiCsv = Get-ChildItem -LiteralPath data -Filter '*SabanciWifiLogs.csv' | Select-Object -First 1
python implementation\crowd-simulation-group-graph\profile_sessions.py --input $wifiCsv.FullName --output research\crowd-simulation-group-behavior\data-profile.json
```

The wildcard avoids typing the decomposed Unicode accent in the filename. If more than one matching CSV exists, select the intended file explicitly. The profiler reads all rows and overwrites only the specified JSON report; it does not modify the CSV. It emits aggregate statistics without device identifiers or personal trajectories. Its counts describe raw records, not deduplicated physical occupancy.

Python 3.12.1 was used. No package installation or virtual environment was necessary. If later implementation needs third-party packages, create the environment **inside the implementation folder** first:

```powershell
python -m venv implementation\crowd-simulation-group-graph\venv
implementation\crowd-simulation-group-graph\venv\Scripts\python.exe -m pip install -r implementation\crowd-simulation-group-graph\requirements.txt
```

The second command is for a future dependency list; `requirements.txt` has not been created because the current work has no external dependencies. Calling the environment's interpreter directly avoids activation-policy issues.
