# Complete local Wi-Fi evidence dataset

For the simple behavior output, use [the behavior graph](output/behavior-graph.json) and [export_behavior_graph.py](export_behavior_graph.py). That graph contains only group snapshots and temporal events. This guide describes the more detailed supporting evidence files.

The full-dataset entry point is **`export_dataset.py`**. It reads the original CSV and saves reusable graph data in local files. It does not create or connect to a database, install packages, or send data to a service. Python 3.12's standard library is sufficient.

The default destination is `output/full-graph/`. Start with [the generated overview](output/full-graph/README.md) and [manifest.json](output/full-graph/manifest.json). The original CSV and earlier pilot/report folders remain separate.

The completed run's counts, method comparison and validation are recorded in [FULL_DATASET_RESULTS.md](FULL_DATASET_RESULTS.md).

## Run, resume, and verify

From the repository root:

```powershell
python implementation/crowd-simulation-group-graph/export_dataset.py
python implementation/crowd-simulation-group-graph/read_graph.py --verify
```

All calendar weeks between the earliest valid connection timestamp and the last relevant observation are included, including empty weeks. There is no week selection or example-only export in this entry point. Input rows need not be sorted. Sessions crossing a week boundary appear as clipped fragments in both weeks, with the same source-row reference and original interval endpoints.

For another input or experiment, use a different destination:

```powershell
python implementation/crowd-simulation-group-graph/export_dataset.py --input path/to/sessions.csv --output path/to/new-graph
```

After interruption **following completed staging**, resume with the same arguments plus `--resume`:

```powershell
python implementation/crowd-simulation-group-graph/export_dataset.py --resume
```

Resume checks the input hash, extraction-code hashes, parameters, catalog checksums, observation files, and completed weekly files. It skips completed weeks and rebuilds any unfinished week. If the initial CSV staging pass was interrupted, choose a new output folder. Existing nonempty destinations are otherwise refused; the command does not silently overwrite an old experiment. A completed manifest is written only after all weeks finish. `validation.json` records the separate structural verification and the manifest hash it verified.

A developer resuming after a reviewed, compatible code optimization can explicitly supply `--resume-code-update-reason "reason"`. This records both code revisions and the revision used for each week. It cannot bypass an input or parameter mismatch, or revise an already completed dataset. Use a fresh output folder for methodological changes. The initial full run used this mechanism for a mathematically equivalent score upper-bound optimization, checked against a previously completed real-data week; its comparison is recorded in `optimization-regression.json`.

Verification can run in a second terminal while extraction continues:

```powershell
python implementation/crowd-simulation-group-graph/read_graph.py --follow-verify
```

It checks each completed partition once, then rechecks their file hashes before certifying the completed dataset. While extraction is incomplete, it writes `validation-progress.json`; only the final verification writes `validation.json` with `complete: true`.

## What is saved

```text
full-graph/
  manifest.json
  staging.json
  README.md
  validation.json                 # created by --verify
  devices.jsonl.gz
  access_points.jsonl.gz
  weeks/
    2016-11-07/
      observations.csv.gz
      states.jsonl.gz
      co_presence.jsonl.gz
      movement_pairs.jsonl.gz
      movement_snapshots.jsonl.gz
      movement_events.jsonl.gz
      recurrence_pairs.jsonl.gz
      recurrence_snapshots.jsonl.gz
      recurrence_events.jsonl.gz
      summary.json
    ...
```

`jsonl.gz` is gzip-compressed JSON Lines: one ordinary JSON object per line. `csv.gz` is gzip-compressed CSV. Python can read both directly; conventional archive tools can decompress them. They are portable data files, not database files.

| File/layer | Meaning and retained information |
| --- | --- |
| Manifest | Input fingerprint, extraction-code fingerprints, exact parameters, methods, taxonomy, completion, all weekly summaries and file checksums/counts |
| Device catalog | Every nonempty device ID from structurally valid input rows, including devices with no usable interval; stable pseudonym, raw-row/valid-row counts, internal lexical ordering rank |
| AP catalog | Stable AP identifier, original AP name, raw-row count; names are not automatically interpreted as rooms |
| Observations | Every valid input interval fragment, including duplicates, with device/AP references, clipped endpoints, original endpoints, and CSV row reference |
| States | Every device with a valid interval in the week, including isolates and all-unknown histories; full-week run-length encoding of filtered AP states and unknown gaps |
| Co-presence | Every pair with at least 15 shared binned minutes at one AP in a half-hour; current-week shared-time bitset, supporting windows/days and APs, even when recurrence rejects the pair |
| Movement pairs | All accepted baseline pair edges, daily support summaries, and all active half-hours with their scores and movement evidence |
| Recurrence pairs | All accepted recurrent pair edges, spatial/temporal/social similarity components, supporting duration/days, history bounds and all active half-hours |
| Snapshots | All groups, full rosters, method, times, AP anchor, behavior proxy, score and observation diagnostics |
| Events | All predecessor/successor relationships, continuation/change/merging/dispersing labels and membership deltas |

Invalid intervals are excluded with counted reasons. Their original rows remain in the source CSV. Traffic rate and operating system are not copied into graph observations because neither detector uses them; source-row references allow retrieving them later. Duplicate valid observations remain available in the observation files but are deduplicated for inference. Conflicting intervals also remain available, although their affected filtered states are unknown.

Device/AP IDs are deterministic hashes of the original identifiers. They remain stable across weeks and parameter experiments. Pseudonyms do not establish different people or provide irreversible anonymization. `sort_index` is internal to this input catalog and preserves the original baseline's device tie-break order; use `id`, not `sort_index`, for joins.

Group and snapshot IDs include **method + week + local ID**. A group ID is a contiguous within-week episode, not a permanent social-group identity. No automatic social-group match across week boundaries is asserted.

## Reading the graph later

Inspect totals or a few recurrent group snapshots:

```powershell
python implementation/crowd-simulation-group-graph/read_graph.py
python implementation/crowd-simulation-group-graph/read_graph.py --week 2016-11-07 --method recurrence --kind snapshots --limit 3
```

Read one device's states or groups using its catalog/snapshot pseudonym:

```powershell
python implementation/crowd-simulation-group-graph/read_graph.py --kind states --device DEVICE_ID --limit 22
python implementation/crowd-simulation-group-graph/read_graph.py --kind snapshots --method recurrence --device DEVICE_ID --limit 10
```

Replace `DEVICE_ID` with an actual saved identifier. Queries stream records; they do not rerun extraction. For events, the simple device filter selects devices in membership deltas, not every continuing group member. To follow all events involving a device, select its snapshot IDs and match the event endpoints.

CLI query results include the partition's `week`. The Python `read()` API returns raw file records: when reading states or co-presence across several weeks, iterate `graph.weeks` and call `read(..., week=week)` so you retain the reference week for relative bin indices.

For another script in this directory, or after adding this directory to Python's import path:

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path("implementation/crowd-simulation-group-graph").resolve()))
from graph_files import GraphDataset

graph = GraphDataset("implementation/crowd-simulation-group-graph/output/full-graph")
for group in graph.read("snapshots", method="recurrence"):
    if group["size"] >= 3 and group["category"] == "standing_gathering":
        print(group["start"], group["members"], group["ap_id"])

# One partition, observations included; no need to load the whole semester.
for observation in graph.observations(week="2016-11-07"):
    pass  # Feed valid device/AP interval edges into your next analysis.
```

The reader refuses incomplete datasets by default. A developer deliberately inspecting a partial run can construct `GraphDataset(path, allow_partial=True)` and read the completed weeks listed in its manifest.

To create one self-contained JSON graph for a selected week and method:

```powershell
python implementation/crowd-simulation-group-graph/read_graph.py --week 2016-11-07 --method recurrence --export-week implementation/crowd-simulation-group-graph/output/november-07-recurrence.json
```

That JSON contains device nodes with full state histories, the AP catalog, pair edges, group nodes with membership lists, and temporal edges. The export refuses to overwrite an existing file. The partitioned dataset remains the primary artifact; combining the whole semester into one JSON object is unnecessary.

## How the two detectors differ

**Movement** preserves the existing daily shared-handoff detector and its grouping/label rules. The original thresholds remain: two matched handoffs per day, at least 15 shared binned minutes, overlap at least 0.4, and average overlap/synchrony at least 0.5. It captures moving relationships and their stationary phases.

**Recurrence** adds AP-level recurring co-presence without requiring handoffs. Its historical context is the current calendar week plus the preceding two calendar weeks by default. Empty weeks count toward the history horizon. It uses the same filtered observations and complete-link grouping, so outputs can be compared directly.

For each AP and half-hour, candidate members need at least three known five-minute bins there; a pair must share at least three of the same bins. Only those qualifying co-presence bins contribute to the new detector's shared-time features. This is a binned duration, not an exact 15-minute continuous stay. Candidate generation uses an AP/window index, with **no occupancy cap, random sampling, or top-k truncation**. Dense APs still incur quadratic pair comparisons, exposed in weekly diagnostics.

For a candidate pair, across the history:

- `spatial = count(APs with qualifying shared presence) / count(APs visited by either device)`.
- `temporal = qualifying_shared_bins / (known_bins_device_A + known_bins_device_B - qualifying_shared_bins)`.
- `social = Jaccard(other co-presence partners of A, other co-presence partners of B)`. The two devices are excluded from each other's partner sets; if both sets are empty, this component is zero.
- `score = (spatial + temporal + social) / 3`.

All known observations, including time spent alone, enter the temporal denominator. Historical evidence comes from saved co-presence records **before acceptance**, so a new relationship can accumulate support over multiple weeks.

Default acceptance requires at least **three distinct observed days**, **45 shared binned minutes**, and **score >= 0.5**. Each accepted edge is active only in current-week windows with qualifying co-presence. These thresholds are unvalidated research choices; parameters are saved and overridable. The recurring group partition still requires every member pair to have an active accepted edge.

Standing and membership-change rules remain the original operational proxies. A recurrence group receives a walking label only when every member pair also has accepted movement-detector handoff evidence in that window. Otherwise, mixed movement can remain unclassified. The same devices can appear under both methods; the results are separate alternatives, not independent populations to add together.

### Relation to W4-Groups

[W4-Groups (CSCW 2024)](https://arxiv.org/html/2312.15041v2) combines session co-occurrence with longer-term spatial, temporal and social similarity. This implementation adopts that general structure. It is **not a reproduction of the published algorithm or its results**: it uses categorical APs, our existing five-minute filtering, simplified similarities, explicit repeat-day gates, half-hour windows and conservative complete-link partitions. It does not implement the paper's location-semantic activity mapping, recursive connected-component group construction, or duration-dependent acceptance rule. The adaptation addresses stationary recurring cohorts with the fields available here; it does not establish state-of-the-art accuracy.

## Time, uncertainty, and downstream use

Observation endpoints are integer minutes: `Gregorian date.toordinal() * 1440 + clock_minutes`. State runs use `[start_bin, end_bin_exclusive, ap_id_or_null]`, with five-minute bins from Monday 00:00. Each state's runs cover all 2,016 bins of its week. Snapshot times are ISO strings in the recorded clock, with no verified timezone conversion. Bitsets use bit zero for the first bin/window; `int(value, 16)` reads the serialized hexadecimal form.

Both detectors are **retrospective**. Movement screening uses a whole day; recurrence uses the whole current week and previous weeks. Scores attached to early windows may therefore depend on later observations. These graph features must not be used as causal forecasting inputs without recomputation using only prior information.

The graph supports co-presence/routine analysis, downstream model preparation and later simulation work. It does not provide physical coordinates, walking speed, verified friendships, lecture attendance, occupational roles, or animated trajectories. Recurrent occupancy can reflect common timetables, shared ownership, or busy locations. Structural verification checks saved evidence and references, not those real-world interpretations.

## Verification and comparison

`test_local_graph.py` exercises stationary-group recovery, incidental encounter rejection, cross-week recurrence, time spent apart, conflicting/short observations, unsorted inputs, duplicate intervals, boundary carry-in, empty weeks, isolates, interrupted-run recovery and corrupted-file detection.

```powershell
python -m unittest discover -s implementation/crowd-simulation-group-graph -p test_local_graph.py -v
```

The full-data verifier checks every registered data-file checksum/count, device/AP references, source-row references, complete state coverage, co-presence window support, pair-supported group membership, temporal adjacency and membership deltas. The weekly comparison reports exact roster/window overlap and added device/window coverage. These are coverage comparisons; they do not measure precision or recall against independently labeled behavior.
