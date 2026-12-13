# E2 · Rolling-week stability

E2 compares earlier Sabancı Wi-Fi observations with the next week on a separate set of devices. The [report](implementation-report.md) covers the results, limitations and full reproduction procedure.

Run from the repository root with the local CSV under `data/`. Skip extraction if the verified device histories are already in `output/e2/`.

```powershell
python -B -m experiments.e2.extract
python -B -m experiments.e2
python -B -m experiments.e2.audit
```

Run the [tests](tests/) with `python -B -m unittest discover -s experiments/e2/tests`. To check the saved scores against local observations without rewriting results, use `python -B -m experiments.e2.verify`.

- [Protocol](plan.md) and [configuration](configs/e2.json)
- [Stability chart](results/stability.svg), [fold table](results/e2.csv) and [full results](results/e2.json)
- [Run history](registry.jsonl) and [evidence ledger](evidence-ledger.md)

Keep the raw CSV, local salt and individual histories outside version control.
