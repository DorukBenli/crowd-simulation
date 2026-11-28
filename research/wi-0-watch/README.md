# WI-0 weekly literature watch

The watch searches public arXiv and Crossref metadata for new work on campus crowd sensing, indoor mobility transfer and crowd retargeting. It also searches by the individual authors of Nomad, CrowdMirage and Gen-C. Each run writes a dated JSON file under [runs/](runs/) with candidate titles, author names, source links and the query coverage.

The [initial review](../../reports/behaviour-retargeting.md#initial-literature-watch) records the disposition of all 66 candidates from the first sweep, the papers that affect the novelty claim and a follow-up identified on a monitored author's publication list.

On this workstation the Windows scheduled task `AgenticResearch-Wifi-WI0-LiteratureWatch` runs Mondays at 09:00 Istanbul time. It runs with the signed-in user's limited privileges and writes locally. Windows can catch up after a missed start when the user is available.

To run the same check manually from the repository root:

```powershell
.\.venv\Scripts\python.exe -B wifi\research\wi-0-watch\watch.py
```

**Queries.** The three arXiv topic queries cover cs.GR, cs.LG, cs.SI and cs.CY. The three arXiv author queries run across subject areas. Crossref searches three topic titles and each of the 14 unique author names individually. The dated log records the exact queries and intervals, provider hit totals, rows inspected, any result caps and errors. A source can expose abbreviated names or omit abstracts. An exact full-name match can also pick up a namesake, so check affiliation and coauthors when reviewing a candidate.

**Coverage.** The initial window covers the preceding 28 days. Later runs overlap the last successful query by seven days. arXiv uses submission date and Crossref uses DOI creation date, so a newly registered work may have an earlier publication date. Each query inspects up to 100 results. `query_cap_reached` indicates more matches were available, and `status: failed` records gaps. A failed query keeps its previous successful date for the next run. The process returns exit code 1 if any query failed.

**Review.** Open each candidate’s primary source. Enter the evidence location, target data, held-out unit, timing or occupancy result, and release status into the WI-0 evidence matrix when relevant. Normalised titles deduplicate records within and across runs. The local `watch.sqlite3` index can be rebuilt from the dated JSON logs on the next run. To inspect the timer from PowerShell, run `Get-ScheduledTaskInfo -TaskName AgenticResearch-Wifi-WI0-LiteratureWatch`.
