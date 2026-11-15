"""Fixed chronological evaluation of local movement patterns."""
from collections import Counter
from statistics import median

from .evidence import require
from .pattern_data import windows


def validate_split(train_weeks, test_weeks):
    require(train_weeks and test_weeks, 'Train and test weeks are required')
    require(len(set(train_weeks)) == len(train_weeks) and len(set(test_weeks)) == len(test_weeks),
            'Duplicate weeks')
    require(max(train_weeks) < min(test_weeks), 'All held-out weeks must follow all training weeks')


def evaluate(dataset, test_weeks, model, catalogs):
    """All catalogs use the same cases. Exact-route coverage; overlap-weighted timing MAE."""
    validate_split(model['config']['train_weeks'], test_weeks)
    stats, predictions, denominator, eligible_days = Counter(), Counter(), Counter(), Counter()
    hit_occ = {label: Counter() for label in catalogs}
    hit_days = {label: Counter() for label in catalogs}
    used = {label: set() for label in catalogs}
    errors = {label: Counter() for label in catalogs}
    position_medians = {}
    for catalog in catalogs.values():
        for route, item in catalog.items():
            if route not in position_medians:
                position_medians[route] = [
                    median(values) if values else model['ap_dwell'].get(ap, model['global_dwell'])
                    for i, ap in enumerate(route)
                    for values in [[s['durations_minutes'][i] for s in item['samples'] if not s['censored'][i]]]]
    for _, _, spans in dataset.days(test_weeks, stats):
        available, hits = set(), {label: set() for label in catalogs}
        for span in spans:
            for i in range(2, len(span)):
                target = span[i][0]
                first = model['first'].get(span[i - 1][0], model['global_next'])
                key = (span[i - 2][0], span[i - 1][0])
                second = model['second'].get(key, first)
                predictions['n'] += 1
                predictions['first_order_correct'] += first == target
                predictions['second_order_correct'] += second == target
                predictions['second_order_context_seen'] += key in model['second']
                predictions['first_order_context_unseen'] += span[i - 1][0] not in model['first']
        for route, events in windows(spans, model['config']['max_length']):
            length = len(route)
            denominator[length] += 1
            available.add(length)
            for label, catalog in catalogs.items():
                if route not in catalog:
                    continue
                used[label].add(route)
                hits[label].add(length)
                hit_occ[label][length] += 1
                for i, event in enumerate(events):
                    if event[3]:
                        continue
                    observed = (event[2] - event[1]) * 5
                    errors[label]['n'] += 1
                    errors[label]['global_absolute_error'] += abs(observed - model['global_dwell'])
                    errors[label]['ap_absolute_error'] += abs(observed - model['ap_dwell'].get(event[0], model['global_dwell']))
                    errors[label]['pattern_absolute_error'] += abs(observed - position_medians[route][i])
        eligible_days.update(available)
        for label in catalogs:
            hit_days[label].update(hits[label])
    def ratio(numerator, total):
        return numerator / total if total else None
    result = {'test_weeks': sorted(test_weeks), 'stats': dict(stats),
              'next_ap_prediction': {**predictions,
                 'first_order_accuracy': ratio(predictions['first_order_correct'], predictions['n']),
                 'second_order_accuracy': ratio(predictions['second_order_correct'], predictions['n']),
                 'second_order_context_coverage': ratio(predictions['second_order_context_seen'], predictions['n'])},
              'catalogs': {}}
    for label, catalog in catalogs.items():
        counts = Counter(map(len, catalog))
        result['catalogs'][label] = {
            'asset_count': len(catalog), 'assets_seen_in_test': len(used[label]),
            'reuse_fraction': ratio(len(used[label]), len(catalog)),
            'by_length': {str(length): {
                'asset_count': counts[length], 'test_occurrences': denominator[length],
                'matched_occurrences': hit_occ[label][length],
                'occurrence_coverage': ratio(hit_occ[label][length], denominator[length]),
                'eligible_device_days': eligible_days[length], 'matched_device_days': hit_days[label][length],
                'device_day_coverage': ratio(hit_days[label][length], eligible_days[length])}
                for length in range(2, model['config']['max_length'] + 1)},
            'timing': {'evaluation': 'uncensored positions of matched overlapping windows; occurrence-weighted',
                'positions': errors[label]['n'],
                'global_median_mae_minutes': ratio(errors[label]['global_absolute_error'], errors[label]['n']),
                'ap_median_mae_minutes': ratio(errors[label]['ap_absolute_error'], errors[label]['n']),
                'pattern_position_median_mae_minutes': ratio(errors[label]['pattern_absolute_error'], errors[label]['n'])}}
    return result
