# Full local graph extraction results

Completed on **22 October 2026**. The full source CSV was processed into a reusable, database-free graph dataset. Both extraction and verification finished successfully.

Start with [the dataset overview](output/full-graph/README.md), [manifest](output/full-graph/manifest.json), or [reading guide](LOCAL_GRAPH_GUIDE.md). The saved dataset occupies approximately **1.01 GB** in compressed CSV/JSON files, excluding the original CSV and the optional standalone week export.

## Coverage and retention

| Item | Result |
| --- | ---: |
| Source rows scanned | 9,036,763 |
| Valid input interval rows | 8,819,653 |
| Saved interval fragments, including boundary carry-in | 8,862,809 |
| Calendar weeks | 22 |
| Device identifiers in the catalog | 68,114 |
| Access points in the catalog | 613 |
| Saved qualifying co-presence pair/week records | 22,049,524 |

The calendar covers weeks starting 22 August 2016 through 16 January 2017, including empty and partial weeks. Missing/invalid disconnection times account for 213,592 excluded rows, overlong intervals for 3,155, and nonpositive intervals for 363. Devices with no usable interval remain in the catalog. Devices with valid intervals but no known filtered state remain in the weekly observation/state files.

All valid source fragments, filtered histories, qualifying co-presence evidence, accepted pair edges, group snapshots and temporal events are retained. The original CSV remains available for excluded rows and unused source fields. No database files or network service were created by this pipeline.

## Detector results

| Measure | Movement baseline | Recurring co-presence |
| --- | ---: | ---: |
| Accepted pair/week edges | 23,809 | 433 |
| Group snapshots | 174,991 | 8,289 |
| Contiguous within-week tracks | 30,225 | 1,087 |
| Standing-gathering snapshots | 115,332 | 7,308 |
| Walking-gathering snapshots | 33,028 | 187 |
| Unclassified snapshots | 26,631 | 794 |
| Snapshots with at least three devices | 7,649 | 541 |
| Maximum group size | 12 | 6 |
| Distinct device IDs appearing in groups | 9,012 | 270 |
| Merging events | 298 | 8 |
| Dispersing events | 360 | 10 |

A snapshot is one inferred group in one half-hour. Tracks restart across gaps and week boundaries. Pair/week records can refer to the same pair in several weeks. These quantities are not counts of unique people or verified social groups, and the two methods' totals should not be added as independent populations.

The movement detector's weekly pair counts, snapshot counts, track counts, category counts and temporal-event counts **match the previous full-dataset report in all 22 weeks**. The new exporter therefore preserves the original aggregate results while retaining the complete supporting graph.

There are **869 identical roster/window detections** in the two outputs. The recurrence detector has **7,420 roster/window detections without an identical baseline counterpart**, and covers **14,527 additional device/window combinations**. Some roster differences can reflect alternative partitions or subsets of the same observed population; they do not prove new real-world groups. The recurrence detector is a conservative supplement and covers substantially fewer devices overall.

Machine-readable comparisons are in [comparison.json](output/full-graph/comparison.json).

## A checked additional example

Snapshot `recurrence:2016-11-07:s000065` covers **8 November 2016, 08:00–08:30** and contains four devices. Each device has the same AP state in all six five-minute bins. All six pair relationships have qualifying co-presence on four or five days in the historical window. This exact roster/window is absent from the movement output.

The saved run-length histories independently satisfy the operational standing rule for this example. It establishes a repeated stationary association pattern, not a verified meeting, friendship, lecture, or role. The full roster, pair evidence and state-check result are saved in [review-example.json](output/full-graph/review-example.json).

## Validation and reproducibility

- Five automated test scenarios passed, covering stationary recovery, incidental encounter rejection, cross-week recurrence, time apart, conflicting/short observations, unsorted input, duplicates, boundaries, empty weeks, isolates, resume, query/export and corrupted-file rejection.
- Full structural verification passed for **200 registered data files and 31,461,117 records**. Checks include checksums, counts, references, state coverage, qualifying co-presence windows, all-pair group support and temporal membership changes. See [validation.json](output/full-graph/validation.json).
- A compatible performance optimization was introduced after eight completed weeks. It skips partner-set scoring only when the best possible score cannot pass the threshold. On the previously processed week of 10 October, all **1,771,175 candidate pairs** yielded identical accepted pairs, component scores and active windows. Both code revisions and their week provenance are recorded in the manifest; see [optimization-regression.json](output/full-graph/optimization-regression.json).
- Source identity, parameters, method versions and extraction-code fingerprints are retained. Stable device/AP identifiers connect the weekly partitions. Dataset files are complete; interrupted-run temporary files are absent.

These checks establish implementation and storage consistency. They do not measure behavioral precision/recall or validate the recurrence thresholds against independently observed social groups. Campus roles and semantic activities remain unassigned.

## Use the saved graph

The complete dataset is indexed by [manifest.json](output/full-graph/manifest.json). The [local graph guide](LOCAL_GRAPH_GUIDE.md) explains how to stream records by week/device and feed them into subsequent analyses without rereading the source CSV.

A self-contained example is already exported: [November 7 recurrence graph](output/november-07-recurrence.json). It contains all device states for that week, the AP catalog, accepted recurrence pair edges, every recurrence group snapshot and all temporal links. The partitioned dataset remains the full-semester artifact.
