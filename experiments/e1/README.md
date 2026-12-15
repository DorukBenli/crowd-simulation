# E1 | Sabancı leave-one-building-out retargeting

**Ready for implementation by Neon.** Planning only. All 21 tasks are pending. The first milestone is a leak-free masked source view. The existing code for E2 stays under [experiments/e2](../e2/README.md).

## Prompt to give Neon

> Implement E1 in this workspace on the current `behavior-generation` branch. Read `experiments/e1/plan.md` in full, then `experiments/e1/tasks.yaml` and `experiments/e1/configs/protocol-draft.json`. These are the scoped handoff. Older project documents provide background. Use this plan where their scopes differ.
>
> Start with T-001 through T-004. Write the one-bin spatial masking test before changing extraction. Demonstrate that ordinary Wi-Fi gaps behave as before and a masked visit cannot link stays, pairs or groups. Check the 194-zone scene and one real unmasked week against E2. The proposed E1 commands do not exist yet. Implement them and their tests as you proceed.
>
> Continue through M1–M5 in dependency order, recording verified results and resumable checkpoints. Run locally, preserve E2 and keep sensitive artifacts in ignored storage. Use 25% only for a matched smoke test. Use full arm density for scientific runs. Write the decision rule before M4 scoring and lock the final protocol before M5. Keep failed cases and negative findings. No oracle or other deferred work. Do not push, publish or message anyone.
>
> Report changed paths, exact commands run, passed and failed tests, actual run counts, numerical findings with limitations, deviations and the next unfinished task if any. Do not report a planned command or a dry run as a completed experiment.

## How to use the files

- [Implementation plan](plan.md) covers the data path, algorithms, failure cases, experiment contracts, scoring, run order and audit. Section 10 contains earlier unmasked diagnostics for troubleshooting only.
- [Task board](tasks.yaml) lists dependencies, deliverables, acceptance criteria and future verification commands. Task-relative module paths are under `experiments/e1/`. Run shell commands from the repository root. Update status only with evidence. Keep a short `status.md` as work proceeds.
- [Draft protocol](configs/protocol-draft.json) supplies initial values and enumerates the comparison matrix. Its `locked` flag is false. The scope is agreed. Proposed thresholds and proxy assumptions need to be recorded and checked during development. Preserve the draft and write an independently hashed final config.

| Tasks | Work | Exit evidence |
|---|---|---|
| T-001–004 | M0 inputs, scene, masking | Leak and parity tests |
| T-005–007 | M1 population | Unique formation and weekly participant ledgers |
| T-008–010 | M2 binding | Feasibility, recovery, overflow and full-scale measurements |
| T-011–016 | M3 baselines, observation, evaluation and runner | Paired fixtures, isolation audit and repeatable tiny run |
| T-017–018 | M4 FENS | 12 smoke and 60 development method-weeks, kept separate |
| T-019–021 | M5 four buildings | Protocol lock, 480 planned method-week statuses, audit and report |

## First checks available immediately

~~~powershell
git status --short --branch
git rev-parse --short HEAD
Get-Content -LiteralPath experiments/e1/plan.md -Encoding UTF8
Get-Content -LiteralPath experiments/e1/tasks.yaml -Encoding UTF8
Get-Content -LiteralPath experiments/e1/configs/protocol-draft.json -Encoding UTF8
Test-Path -LiteralPath output/e2/source.json
Test-Path -LiteralPath output/e2/places.csv
python -B -c "import numpy, scipy; from scipy.optimize import milp; print(numpy.__version__, scipy.__version__)"
~~~

Use the existing local workspace with verified Sabancı data. The handoff contains no raw or pseudonymous records. A clean checkout alone will not include the local data. Do not transfer them to an external service.
