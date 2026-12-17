"""FENS development oracle: unmask only October fitting, retain M4 sensor and scene."""
import csv
import math
from pathlib import Path
from statistics import median
from unittest.mock import patch

from experiments.e1.contracts import enumerate_stage_cells, load_config
from experiments.e1.runner import predict_single_cell, _load_gz_json, _restore_feature_from_storage
from experiments.e1.tracking import CACHE_DIR, RUNS_DIR, RESULTS_DIR, digest_file, digest_json, load_json, log, track_run
from experiments.e1.train import fit_fold_bundle
from experiments.measurements.pilot import _load_inputs, _full, _measured, _references
from experiments.measurements.sampling import count_vector, point_samples
from experiments.measurements.tracking import REPEATS, SEED

ROOT = Path('output/v2/oracle')
REGISTRY = Path('experiments/v2/oracle-registry.jsonl')
RESULT = Path('experiments/v2/results/oracle.csv')


def generation_bundle(oracle, masked):
    """Keep the masked scene and observation weights, with oracle routines and demand."""
    result = dict(oracle)
    for key in ('scene', 'ap_weights_by_place', 'group_model'):
        result[key] = masked[key]
    return result


def main():
    cfg = load_config()
    cells = [c for c in enumerate_stage_cells(cfg, 'm4') if c.method == 'Ours-Individual']
    if len(cells) != 10:
        raise ValueError('Expected ten Individual development cells')
    for arm in ('A', 'B'):
        subset = [c for c in cells if c.fold.train_arm == arm]
        done = load_json(RUNS_DIR / 'm4' / subset[0].cell_id / 'done.json')
        key = done['cache_key']['bundle_key']
        masked = _load_gz_json(CACHE_DIR / f'FENS_{arm}_d100_{key}' / 'bundle.json.gz')
        log(f'Fitting oracle arm {arm}')
        # The capacity estimator rejects FENS observations by design. Use the
        # already-frozen masked scene so the oracle changes only its fit.
        with patch('experiments.e1.train.region_aps', return_value=set()), \
             patch('experiments.e1.train.estimate_proxy_capacities', return_value=masked['scene']):
            oracle, _ = fit_fold_bundle(region='FENS', train_arm=arm, cfg=cfg,
                                        cache_root=ROOT / 'cache', registry_path=REGISTRY)
        bundle = generation_bundle(oracle, masked)
        del oracle, masked
        for cell in subset:
            log(f'Predicting oracle {cell.cell_id}')
            predict_single_cell(cell, bundle, cfg, runs_root=ROOT / 'runs', registry_path=REGISTRY)
        del bundle
    score(cfg, cells)


def score(cfg, cells):
    with track_run(task_id='oracle-score', purpose='Score paired FENS development oracle', stage='m4',
                   config_digest=digest_json(cfg), input_digest=digest_json([c.cell_id for c in cells]),
                   registry_path=REGISTRY) as entry:
        _score(cfg, cells)
        entry['output_digests'] = {'oracle_csv': digest_file(RESULT)}


def _score(cfg, cells):
    with (RESULTS_DIR / 'm4-cells.csv').open(encoding='utf-8', newline='') as h:
        originals = {r['cell_id']: r for r in csv.DictReader(h)}
    summary = load_json(RESULTS_DIR / 'm4-summary.json')
    folds, history = _load_inputs(cfg, originals, summary)
    sims = {}
    for c in cells:
        folder = ROOT / 'runs' / 'm4' / c.cell_id
        done = load_json(folder / 'done.json')
        path = folder / 'region_features.json.gz'
        if done['status'] != 'completed' or digest_file(path) != done['prediction_sha256']:
            raise ValueError('Oracle prediction is not sealed')
        sims[c.cell_id] = _restore_feature_from_storage(_load_gz_json(path))
    n = min([sum(f['real_feat']['motifs_all'].values()) for f in folds] +
            [sum(f['seeds'][s]['Ours-Individual']['motifs_all'].values()) for f in folds for s in f['seeds']] +
            [sum(x['motifs_all'].values()) for x in sims.values()])
    if n < 1:
        raise ValueError('No common motif window budget')
    references = {f['train_arm']: median(p['matched_jsd'] for p in _references(
        cfg, f, history, summary['references'][f"FENS__{f['train_arm']}"]['summary'], n)) for f in folds}
    rows = []
    for c in cells:
        f = next(f for f in folds if f['train_arm'] == c.fold.train_arm)
        real, support = f['real_feat'], f['individual_support']
        labels = (f['region'], f['eval_week'], f['train_arm'], f['eval_arm'])
        obs = point_samples(count_vector(real['motifs_all'], support), n, REPEATS, SEED, *labels, 'observed')
        for method, sim in [('masked', f['seeds'][c.fold.seed]['Ours-Individual']), ('oracle', sims[c.cell_id])]:
            sample = point_samples(count_vector(sim['motifs_all'], support), n, REPEATS, SEED, *labels, 'sim', c.fold.seed)
            full, dwell, occ = _full(sim, real, support)
            if method == 'masked':
                original = originals[c.cell_id]
                for value, name in zip((full, dwell, occ), ('primary_shape_jsd', 'dwell_w1_min', 'occupancy_w1_min')):
                    if not math.isclose(value, float(original[name]), abs_tol=1e-10, rel_tol=0):
                        raise ValueError(f'Original score mismatch: {c.cell_id} {name}')
            sv, rv = sim['volume'], real['volume']
            row = dict(train_arm=c.fold.train_arm, eval_arm=c.fold.eval_arm, seed=c.fold.seed, method=method,
                       matched_n=n, matched_jsd=_measured(sample, obs), matched_real_reference=references[f['train_arm']],
                       full_jsd=full, dwell_w1=dwell, occupancy_w1=occ)
            for k in ('in_r_device_minutes', 'primary_window_count', 'active_in_r_device_days'):
                row['sim_' + k], row['real_' + k] = sv[k], rv[k]
                row[k + '_ratio'] = sv[k] / rv[k] if rv[k] else None
            rows.append(row)
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    with RESULT.open('w', encoding='utf-8', newline='') as h:
        writer = csv.DictWriter(h, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    log(f'Wrote {len(rows)} comparisons; common motif count {n}')


if __name__ == '__main__':
    main()
