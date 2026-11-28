# Named campus movements and assigned roles

Open the completed [Campus movement studio](output/campus/campus.html) in a browser. It is a self-contained local page: no server, API key or internet is required. The page contains 114 named assets and 42 places from the source router catalog.

## Use the mini simulation

1. Select **FENS** or **FASS**, or search a room such as **FASS 1086**. Classroom routes appear first; cafes, library routes, local movements and gate departures are also available.
2. Select a movement card. The route shows real place labels, with device/day support and place evidence below the map.
3. Choose a role: **Student**, **Professor**, **Staff**, **Visitor**, or all roles. At a classroom, students display **Attend class**, professors **Teach class**, and staff/visitors **Visit classroom**. These roles are assigned to new scenario agents; they do not identify original device holders.
4. Choose agents per role, duration scale and seed. **Selected route** puts the agents on the chosen pattern; **Campus mix** samples several saved patterns, using academic routes for student/professor scenarios.
5. Press **Play**, adjust playback speed, or scrub the timeline. **Reset** returns to the start. Click an agent or roster entry to inspect its current activity.
6. Download the selected semantic asset or the current scenario. The semantic asset embeds the original empirical movement asset, so it remains reusable without access to the raw Wi-Fi data.

The schematic groups named rooms by building; room spacing and travel lines are authored, not a floor plan. Its scroll area shows the rest of the campus groups. Tiny stable icon offsets make co-located agents distinguishable; they are not additional movement. Relative simulation minutes are used, not original wall-clock timestamps. Browser seeds use the documented Mulberry32 sampler; Python seeds use Python's sampler. Schedules match exactly when the same timing-sample index and controls are supplied; the same numeric seed is not promised to choose the same sample across the two generators.

## What the names mean

Examples actually present in the catalog:

- **Between classrooms:** FASS 1086 → FASS 1099.
- **Between classrooms:** FENS 1054 → FENS 1066 → FENS 1054 → FENS 1066.
- **Classroom visit — FASS 1086:** FENS outdoor → FASS 1086.
- **Classroom visit and return**, **Cafe visit**, **Library visit**, and **Departure through MAIN gate**.

Building/room names come from the AP catalog after removing hardware suffixes. FENS/FASS four-digit room codes use the classroom convention supplied by the user; explicit `Sinifici` and `Amfi` names provide additional classroom/theatre context. Other codes remain generic rooms unless names or overrides establish a function. Evidence sources appear in each asset and in the page's **Place evidence** section.

Multiple APs in the same canonical room share one place. Consecutive changes between them compile into one stay, with durations added and original step indices retained. The original movement sequence/support is preserved inside the semantic asset; no new physical transition or inflated support is invented.

## Rebuild the complete pipeline

From the repository root:

```powershell
.venv\Scripts\python.exe wifi/pipeline/behavior-library/run.py
```

This command starts from the raw CSV, verifies or creates extraction, mines movements, names routes and creates the simulation. It no longer depends on a historical movement run. See [the pipeline README](README.md) for input/configuration, output paths and resume rules. The `experiments/run_campus.py` helper is only for explicitly running the semantic stage on already generated inputs; it now defaults to the canonical output folders.

## Reuse a role-specific schedule

```powershell
.venv\Scripts\python.exe -m social_behaviors.campus instantiate --asset wifi/pipeline/behavior-library/output/campus/assets/pattern-ff01e35f9c46eac4-semantic.json --places wifi/pipeline/behavior-library/output/campus/places.json --role professor --seed 19 --time-scale 0.5 --output wifi/pipeline/behavior-library/output/campus/my-professor.json
```

Python:

```python
from social_behaviors.evidence import read_json
from social_behaviors.campus_assets import compile_agent

asset = read_json("path/to/semantic-asset.json")
places = read_json("path/to/places.json")["places"]
agent = compile_agent(asset, places, role="student", seed=19, time_scale=1,
                      travel_minutes=2, start_minute=0)
```

Roles change scenario activity names; they do not modify the observed route or stay-duration sample. Time scaling affects observed stays and authored travel. An explicit `sample_index` selects a particular stored joint timing vector. Consumers can execute the exported stay/move events in their own simulation/navigation engine.

## Correct a place or supply positions

`all-places.json` lists every canonical place ID. Supply an override JSON with a source/evidence note:

```json
{
  "places": {
    "fass-1086": {
      "label": "FASS 1086",
      "place_type": "classroom",
      "position": [100, 200],
      "evidence": "Replace with the reference for your room inventory and coordinates"
    }
  }
}
```

Use `run_campus.py --output NEW_DIRECTORY --overrides path/to/overrides.json`. The example coordinates above are placeholders, not measured campus coordinates. Unknown IDs, unsupported place types and unsourced overrides are rejected. Source labels remain available as router aliases.

## Output files and evaluation

| File | Purpose |
|---|---|
| `campus.html` | Offline mini simulation and semantic catalog |
| `catalog.json` / `assets/*-semantic.json` | Named asset index and portable semantic assets |
| `places.json` | Selected named places and schematic coordinates |
| `all-places.json` | All 590 resolved places, types and provenance |
| `scenario.json` | Reproducible Python-generated example with 32 assigned agents |
| `source-index.local.json` | Source AP audit mapping; not required for exported semantic replay |
| `results.json` | Naming ablations, held-out route coverage, reuse checks and code/data hashes |
| `verification.json` / `browser-checks.json` | Installed package, cross-runtime and browser checks |
| `campus-preview.png` | Reviewed rendered screenshot |

Generated experiment directories and browser profiles remain ignored by Git. The [final report](../../reports/behaviour-retargeting.md#earlier-pipeline-results) gives measured results and limitations. Semantic names are local, explicit rules; this extension made no LLM/API requests. The earlier LLM interpretation workflow remains available, but no new real routes were exported to it. Real attendance, occupations, travel speeds and coordinated group behavior are not established by the simulation.
