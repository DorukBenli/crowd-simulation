"""Score sealed E1 predictions; no fitting, simulation, or registry writes."""
from itertools import combinations
from pathlib import Path
from statistics import median

from experiments.e1.contracts import enumerate_stage_cells
from experiments.e1.metrics import fixed_support_jsd, discrete_w1, _weighted_km_w1, timing_ablation_score
from experiments.e1.runner import (_load_gz_json, _restore_feature_from_storage,
    _load_or_extract_real_week_features, _write_csv)
from experiments.e1.sabanci_scene import build_static_scene
from experiments.e1.tracking import CACHE_DIR, digest_file, digest_json, load_json, save_json
from experiments.e1.uncertainty import compute_primary_contrasts_with_bootstrap
from experiments.measurements.pilot import _full, _measured
from experiments.measurements.sampling import count_vector, point_samples, jsd_rows

SEED, REPEATS = 701, 200
PRIMARY = ('B2', 'Ours-Individual')
FIELDS = ('motifs_all', 'dwell_overall', 'occupancy_all', 'volume', 'group_seq_all',
          'group_sizes', 'group_lifetimes', 'timing_vectors')
COORDINATION = ('Ours-Individual', 'Ours-Group', 'Ours-Shuffled')


def _count(feature, field='motifs_all'):
    return sum(feature[field].values())


def _matched(left, right, support, n, labels, left_label, right_label):
    if not n or _count(left) < n or _count(right) < n:
        return None
    x = point_samples(count_vector(left['motifs_all'], support), n, REPEATS, SEED, *labels, *left_label)
    y = point_samples(count_vector(right['motifs_all'], support), n, REPEATS, SEED, *labels, *right_label)
    return _measured(x, y)


def _budgets(folds, histories):
    observed = [f['real_feat'] for f in folds] + list(histories.values())
    ceiling = min((_count(x) for x in observed), default=0)
    def budget(methods):
        values = [ceiling]
        for fold in folds:
            for sims in fold['seeds'].values():
                for method in methods:
                    if method not in sims:
                        return None
                    values.append(_count(sims[method]))
        n = min(values)
        return n if n > 0 else None
    primary = budget(PRIMARY)
    # Secondary methods never determine the primary count.
    out = dict.fromkeys(PRIMARY, primary)
    for methods in (('B1',), ('B4',), ('Ours-Group', 'Ours-Shuffled')):
        n = budget(methods)
        if primary is None or n is None:
            n = None
        else:
            n = min(n, primary)
        out.update(dict.fromkeys(methods, n))
    return out


def _coordination(fold, seed, method, labels):
    """Compare all three on equal numbers of tracks within each paired seed."""
    sims, real = fold['seeds'][seed], fold['real_feat']
    sim = sims[method]
    gs = fold['group_support']
    full = fixed_support_jsd(sim['group_seq_all'], real['group_seq_all'], gs, smoothing=0)
    counts = [_count(x, 'group_seq_all') for x in [real, *(sims[m] for m in COORDINATION)]]
    n = min(counts) if method in COORDINATION else None
    matched = None
    if n:
        gx = point_samples(count_vector(sim['group_seq_all'], gs), n, REPEATS, SEED, *labels, 'group_sim', seed)
        gy = point_samples(count_vector(real['group_seq_all'], gs), n, REPEATS, SEED, *labels, 'group_observed')
        matched = float(jsd_rows(gx, gy, smoothing=0).mean())
    common = set.intersection(*({k for k, v in sims[m]['timing_vectors'].items() if len(v) >= 5}
                                for m in COORDINATION[1:]))
    timing = timing_ablation_score(sim['timing_vectors'], real['timing_vectors'],
                                   common_keys_override=common) if method in COORDINATION[1:] else {}
    return dict(group_n=n, group_matched_jsd=matched, group_full_jsd=full['value'],
                group_sim_oov=full['left_oov_share'], group_real_oov=full['right_oov_share'],
                group_size_w1=discrete_w1(sim['group_sizes'], real['group_sizes'])[0],
                group_lifetime_min=_weighted_km_w1(sim['group_lifetimes'], real['group_lifetimes'], 60)[0],
                timing_min=timing.get('value'), timing_reason=timing.get('null_reason'),
                timing_keys=timing.get('common_keys'), timing_excluded_mass=timing.get('excluded_real_mass'))


def score(cfg, runs_root, cache_root, results, *, stage='m5', pilot_draws=20):
    cells = enumerate_stage_cells(cfg, stage)
    expected = {'m4': 60, 'm5': 480}[stage]
    if len(cells) != expected or len({c.cell_id for c in cells}) != expected:
        raise ValueError('Unexpected matrix')
    scene = build_static_scene(cfg=cfg)
    fits, folds, histories = {}, {}, {}
    for cell in cells:
        f = cell.fold
        fit_key = (f.region, f.train_arm)
        if fit_key not in fits:
            lock = cfg['lock_manifest']['fold_bundles'][f'{f.region}__{f.train_arm}']
            key = lock['bundle_key']
            folder = CACHE_DIR / f'{f.region}_{f.train_arm}_d100_{key}'
            bundle = _load_gz_json(folder / 'bundle.json.gz')
            support = bundle['individual_support']
            group = bundle['group_model']['structural_support']
            if (bundle['bundle_key'] != key or bundle['region'] != f.region or
                bundle['train_arm'] != f.train_arm or bundle['train_weeks'] != list(f.train_weeks) or
                digest_json(support) != lock['individual_support_sha256'] or
                digest_json(group) != lock['group_structural_support_sha256']):
                raise ValueError(f'Frozen support mismatch: {fit_key}')
            fits[fit_key] = (support, group, key)
            del bundle
        support, group, key = fits[fit_key]
        fold_key = (f.region, f.eval_week, f.train_arm, f.eval_arm)
        if fold_key not in folds:
            real = _load_or_extract_real_week_features(f.eval_arm, f.eval_week, f.region, 1.0, None,
                         set(group), scene, cfg, stage=stage, cache_root=Path(cache_root))
            real = {k: real[k] for k in (*FIELDS, 'devices', 'per_device_indiv', 'per_device_occ')}
            for profiles in real['per_device_occ'].values():
                profiles.pop('weekday', None)
                profiles.pop('weekend', None)
            folds[fold_key] = dict(zip(('region', 'eval_week', 'train_arm', 'eval_arm'), fold_key),
                                   individual_support=support, group_support=group, real_feat=real, seeds={})
            for arm in ('A', 'B'):
                for week in cfg['calendar']['train_weeks']:
                    hk = (f.region, arm, week)
                    if hk not in histories:
                        h = _load_or_extract_real_week_features(arm, week, f.region, 1.0, None, set(),
                                   scene, cfg, stage=stage, cache_root=Path(cache_root))
                        histories[hk] = {k: h[k] for k in FIELDS[:3]}
                        del h
        directory = Path(runs_root) / stage / cell.cell_id
        done = load_json(directory / 'done.json')
        path = directory / 'region_features.json.gz'
        if (done['status'] != 'completed' or done['cell'] != cell.to_dict() or
            done['cache_key']['bundle_key'] != key or digest_file(path) != done['prediction_sha256']):
            raise ValueError(f'Invalid sealed prediction: {cell.cell_id}')
        sim = _restore_feature_from_storage(_load_gz_json(path))
        folds[fold_key]['seeds'].setdefault(f.seed, {})[cell.method] = {k: sim[k] for k in FIELDS}
    fold_list = list(folds.values())
    floor = cfg['eligibility']['minimum_observed_device_days_per_region_arm_week']
    eligible_folds = [f for f in fold_list if f['real_feat']['volume']['active_in_r_device_days'] >= floor]
    budgets = _budgets(eligible_folds, histories)
    _write_csv(Path(results) / 'eligibility.csv', [
        dict(region=f['region'], eval_week=f['eval_week'], eval_arm=f['eval_arm'],
             device_days=f['real_feat']['volume']['active_in_r_device_days'], floor=floor,
             eligible=f['real_feat']['volume']['active_in_r_device_days'] >= floor) for f in fold_list])
    rows, controls = [], []
    for cell in cells:
        f = cell.fold
        fold = folds[(f.region, f.eval_week, f.train_arm, f.eval_arm)]
        sim, real = fold['seeds'][f.seed][cell.method], fold['real_feat']
        n = budgets[cell.method]
        labels = (f.region, f.eval_week, f.train_arm, f.eval_arm)
        full = _full(sim, real, fold['individual_support'])
        matched = _matched(sim, real, fold['individual_support'], n, labels, ('sim', f.seed), ('observed',))
        v, rv = sim['volume'], real['volume']
        row = dict(cell_id=cell.cell_id, region=f.region, eval_week=f.eval_week,
                   train_arm=f.train_arm, eval_arm=f.eval_arm, seed=f.seed, method=cell.method,
                   status='completed', eligible=rv['active_in_r_device_days'] >= floor,
                   exclusion_reason='below_device_day_floor' if rv['active_in_r_device_days'] < floor else None,
                   prediction_sha256=load_json(Path(runs_root)/stage/cell.cell_id/'done.json')['prediction_sha256'],
                   n=n, matched_jsd=matched, full_jsd=full[0], dwell_min=full[1], occupancy_min=full[2])
        for name in ('active_in_r_device_days', 'in_r_device_minutes', 'primary_window_count',
                     'primary_window_all_in_r', 'primary_window_crossing', 'detected_group_count'):
            row['sim_'+name], row['real_'+name] = v[name], rv[name]
        row['vol_ratio_device_minutes'] = v['in_r_device_minutes']/rv['in_r_device_minutes'] if rv['in_r_device_minutes'] else None
        row['vol_ratio_primary_window_count'] = v['primary_window_count']/rv['primary_window_count'] if rv['primary_window_count'] else None
        row.update(_coordination(fold, f.seed, cell.method, labels))
        row['missing_primary'] = ','.join(k for k in ('matched_jsd', 'dwell_min', 'occupancy_min')
                                          if row[k] is None)
        rows.append(row)
    for fold in fold_list:
        labels = (fold['region'], fold['eval_week'], fold['train_arm'], fold['eval_arm'])
        for n in sorted({v for v in budgets.values() if v is not None}):
            for w1, w2 in combinations(cfg['calendar']['train_weeks'], 2):
                for a, b in cfg['directions']:
                    x = histories[(fold['region'], a, w1)]
                    y = histories[(fold['region'], b, w2)]
                    full = _full(x, y, fold['individual_support'])
                    match = _matched(x, y, fold['individual_support'], n, (fold['region'], fold['train_arm'], 'history'), (a,w1), (b,w2))
                    controls.append(dict(region=fold['region'], eval_week=fold['eval_week'], train_arm=fold['train_arm'],
                        eval_arm=fold['eval_arm'], left_arm=a, left_week=w1, right_arm=b, right_week=w2,
                        n=n, full_jsd=full[0], matched_jsd=match, dwell_min=full[1], occupancy_min=full[2]))
    for row in rows:
        ref = [c['matched_jsd'] for c in controls if c['region'] == row['region'] and c['eval_week'] == row['eval_week'] and c['train_arm'] == row['train_arm'] and c['n'] == row['n'] and c['matched_jsd'] is not None]
        row['matched_reference'] = median(ref) if len(ref) == 6 else None
        row['matched_ratio'] = row['matched_jsd'] / row['matched_reference'] if row['matched_jsd'] is not None and row['matched_reference'] else None
    results = Path(results)
    _write_csv(results / 'cells.csv', rows)
    _write_csv(results / 'controls.csv', controls)
    bootstrap = compute_primary_contrasts_with_bootstrap(eligible_folds, window_count=budgets['B2'],
                         draws=1000 if stage == 'm5' else pilot_draws,
                         seed=SEED, repeats=REPEATS, inner_repeats=8)
    if budgets['B2'] is None:
        # None means full-count mode to the library; do not mislabel it as matched.
        for fold in bootstrap['folds']:
            fold['contrasts']['motif'].update(point_delta=None, seed_deltas=[None]*fold['n_seeds'], ci_95=None, valid_bootstrap_draws=0)
        for group in bootstrap['buildings'].values():
            group['motif'].update(mean_delta=None, ci_95=None, valid_bootstrap_draws=0)
        bootstrap['pooled']['motif'].update(pooled_mean_delta=None, ci_95=None, valid_bootstrap_draws=0)
    save_json(results / 'bootstrap.json', bootstrap)
    return rows, bootstrap
