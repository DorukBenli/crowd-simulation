# E2 status

Implementation complete. Scientific outcome mixed. All seven tasks are complete. No unresolved blockers. No research skill invocations.

The six rolling comparisons, 20 historical controls, 500 draws per comparison, independent numerical checks, original group miner checks and deterministic scoring replay all completed. See [the handoff](implementation-report.md) for results and limitations, [the verification log](experiments/logs/tests.txt) and [the run registry](experiments/registry.jsonl). The after-run group sequence diagnostic is separate from the primary result.

The original CSV and private data under output/e2 remain local. To rescore from these verified histories, run `python -B -m crowd_simulation.retarget.e2` from the repository root, followed by the audit, diagnostic and figure commands in the report. To regenerate from scratch, first run `python -B -m crowd_simulation.retarget.e2_data`. No further execution is required for E2.
