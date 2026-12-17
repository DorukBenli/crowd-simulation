# E1 v2 execution status

17 December 2026 · Implementation complete · Scientific outcome mixed · Registered verdict inconclusive

- Tasks 06, 07 and 10 are verified. [All 60 development rows](results/volume.csv) reconcile, [two exact transition replays](trace.md) reproduce the sealed detector counts, and [gate fixtures](tests/test_decision.py) cover failures separately.
- The [scoring pilot](results/pilot-check.json) reproduced 240 corrected M4 values. The independent replay covered all 30 rows of the first fold and the 10 paired seeds. The final suites passed 228 checks, including four new public-result checks.
- Tasks 08 and 09 are complete. [Ten oracle pairs](oracle.md) support keeping the masked model for evaluation. The [oracle registry](oracle-registry.jsonl) includes the rejected fit, the two isolated fit successes and completed predictions.
- Task 11 is complete. The [registration](configs/prereg-e1-v2.json) was frozen at 07:19:57 UTC. The dry run produced [480 unique IDs](results/dry-run.json). The v1 register and private outputs remain separate.
- Task 12 ran from 07:20:22 to 10:22:06 UTC. All 480 predictions and the [independent audit](results/audit.json) completed. No cases were excluded. The [draw diagnostic](results/draw-support.csv) explains the incomplete motif interval.
- Task 13 is complete. See the [technical handoff and reproduction commands](implementation-report.md), [registry](registry.jsonl), [task board](tasks.yaml) and [next research decision](../../project/status.md). No execution blockers remain.
