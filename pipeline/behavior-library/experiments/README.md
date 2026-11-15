# Verification and historical experiments

The canonical complete workflow is now [../run.py](../README.md), with all generated results under [../output](../output/). It replaces the former sequence of separately named workflow/movement/campus runs.

`run_patterns.py` and `run_campus.py` are optional single-stage helpers; their defaults point to the canonical extraction/movement outputs. `verify_parity.py` checks the generated behavior graph against `baseline/results.json`; this small fixture remains versioned. `verify_campus.py --run wifi/pipeline/behavior-library/output/campus` checks semantic assets and Python/JavaScript parity. `verify_campus_browser.py --run wifi/pipeline/behavior-library/output/campus` checks interaction in an isolated local Edge profile. Verification tools write local results; package verification should use a fresh destination for its professor schedule output.

The old generated run folders, distribution wheels and installation probes were removed after the replacement pipeline was verified. Historical research/experiment reports remain as dated records. Prior LLM evaluation, audit and saved workflow records are retained under `../api-state/approved-run-*.json` along with the expense ledger/cache; they are ignored by Git. No new API requests were made during consolidation. Do not delete the ledger to reset a spending limit.
