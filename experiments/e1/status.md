# E1 Status

- Current state: **All M0–M5 code complete and unit-tested (`44/44` tests passing); paused before full experiment execution per user instruction**
- Branch: `behavior-generation`
- Code modules implemented (`experiments/e1/`):
  - M0: `contracts.py`, `tracking.py`, `sources.py`, `sabanci_scene.py`, `masking.py`, `extraction.py`, `__main__.py`
  - M1: `formation.py`, `train.py`, `population.py`, `calibration.py`
  - M2: `candidates.py`, `allocation.py`, `benchmark.py`
  - M3: `baselines.py`, `timing_control.py`, `observation.py`, `metrics.py`, `references.py`, `uncertainty.py`
  - M4/M5: `runner.py`, `freeze.py`, `verify.py` (includes audits, independent numerical replay, reporting, and figure generation)
- Unit tests (`experiments/e1/tests/`): 17 test modules, `44/44` passing (`python -B -m unittest discover -s experiments/e1/tests`).
- Tasks `done` in `tasks.yaml`: `T-001`–`T-009`, `T-011`–`T-016` (15/21).
- Remaining execution & verification tasks (`pending` in `tasks.yaml`):
  - `T-010`: Run `python -B -m experiments.e1 benchmark --suite binding`
  - `T-017`: Run clean 12-cell 25% smoke stage (`run --stage smoke` + `verify --stage smoke`)
  - `T-018`: Run 60-cell full-density M4 FENS development pilot (`run --stage m4` + `verify --stage m4 --independent`) and update `decisions.md`
  - `T-019`: Freeze `prereg-e1-v1` (`freeze --name prereg-e1-v1`) and verify M5 dry run (`run --stage m5 --lock prereg-e1-v1 --dry-run`)
  - `T-020`: Execute locked 480-cell M5 evaluation (`run --stage m5 --lock prereg-e1-v1 --resume`) + independent replay (`verify --stage m5 --independent`)
  - `T-021`: Generate final report, evidence ledger, and figures (`report --stage m5`) and run all four repository test suites.
