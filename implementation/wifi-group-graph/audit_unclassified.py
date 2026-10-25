"""Explain snapshot abstentions without changing groups or literature labels."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

REASONS = {
    'partial_ap_divergence': 'Shared AP stay, interrupted by different AP observations for some members',
    'multiple_shared_aps': 'Group shares multiple APs, but unanimous matched-transition evidence is missing',
    'limited_observation': 'More than 20% of member-time observations are unknown',
    'insufficient_group_consensus': 'Pairwise evidence exists, but no AP is shared by everyone for 15 minutes',
}


def explain(node, states):
    start = node['window'] * 6
    columns = list(zip(*(states[m][start:start + 6] for m in node['members'])))
    common = Counter(v[0] for v in columns if v[0] >= 0 and len(set(v)) == 1)
    missing = sum(v.count(-1) for v in columns)
    unknown_fraction = missing / (6 * node['size'])
    dominant = max(common.values(), default=0)
    reason = None
    if node['category'] == 'unclassified':
        if unknown_fraction > 0.2:
            reason = 'limited_observation'
        elif len(common) >= 2:
            reason = 'multiple_shared_aps'
        elif dominant >= 3:
            reason = 'partial_ap_divergence'
        else:
            reason = 'insufficient_group_consensus'
    phases = []
    for offset, values in enumerate(columns):
        known = [v for v in values if v >= 0]
        status = ('unobserved' if not known else 'partly_observed' if len(known) < len(values)
                  else 'shared_ap' if len(set(known)) == 1 else 'different_aps')
        ap = known[0] if status == 'shared_ap' else -1
        if phases and (phases[-1]['status'], phases[-1]['ap_id']) == (status, ap):
            phases[-1]['end_bin'] += 1
        else:
            phases.append({'start_bin': start + offset, 'end_bin': start + offset + 1,
                           'status': status, 'ap_id': ap})
    return {'reason': reason, 'explanation': REASONS.get(reason, 'Current literature proxy rule satisfied'),
            'unknown_member_time_percent': round(100 * unknown_fraction, 2),
            'dominant_shared_ap_minutes': dominant * 5,
            'all_member_shared_minutes': sum(common.values()) * 5,
            'distinct_shared_aps': len(common),
            'low_observation_flag': unknown_fraction > 0.2,
            'phases': phases}


def audit(nodes, states, output, week):
    for node in nodes:
        node['diagnostics'] = explain(node, states)
    unknown = [n for n in nodes if n['category'] == 'unclassified']
    counts = Counter(n['diagnostics']['reason'] for n in unknown)
    def rate(items):
        count = sum(n['category'] == 'unclassified' for n in items)
        return {'snapshots': len(items), 'unclassified': count,
                'percent': round(100 * count / len(items), 2) if items else None}
    subsets = {'all': nodes, 'two_devices': [n for n in nodes if n['size'] == 2],
               'three_plus_devices': [n for n in nodes if n['size'] >= 3]}
    dates, tracks = defaultdict(list), defaultdict(list)
    for n in nodes:
        dates[n['start'][:10]].append(n); tracks[n['group_id']].append(n)
    scenarios = []
    for minutes in (20, 25):
        candidates = [n for n in unknown if n['diagnostics']['dominant_shared_ap_minutes'] >= minutes
                      and not n['diagnostics']['low_observation_flag']]
        scenarios.append({'dominant_stay_minutes': minutes, 'candidate_windows': len(candidates),
                          'three_plus_candidate_windows': sum(n['size'] >= 3 for n in candidates),
                          'hypothetical_unclassified_percent': round(100 * (len(unknown) - len(candidates)) / len(nodes), 2),
                          'applied': False})
    result = {'week': week, 'rates': {k: rate(v) for k, v in subsets.items()},
              'by_day': {k: rate(v) for k, v in sorted(dates.items())},
              'by_size': {str(k): rate([n for n in nodes if n['size'] == k]) for k in sorted({n['size'] for n in nodes})},
              'primary_reason_counts': dict(counts),
              'tracks_total': len(tracks), 'tracks_with_unclassified': sum(any(n['category'] == 'unclassified' for n in ns) for ns in tracks.values()),
              'classified_low_observation': dict(Counter(n['category'] for n in nodes if n['category'] != 'unclassified' and n['diagnostics']['low_observation_flag'])),
              'relaxation_scenarios_not_applied': scenarios,
              'focused_group': rate(tracks.get('g00296', [])),
              'label_changes': 0}
    output = Path(output)
    (output / 'unclassified_audit.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    rows = [{'snapshot_id': n['snapshot_id'], 'group_id': n['group_id'], 'start': n['start'], 'size': n['size'],
             **{k: v for k, v in n['diagnostics'].items() if k != 'phases'}} for n in unknown]
    with (output / 'unclassified_windows.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ['snapshot_id', 'reason'])
        writer.writeheader(); writer.writerows(rows)
    lines = ['# Why are groups unclassified?', '', f'Full audit of {week}; group membership and literature labels are unchanged.', '',
             '## How much?', '', '| Population | Unclassified / snapshots | Rate |', '| --- | ---: | ---: |']
    for label, values in result['rates'].items():
        lines.append(f"| {label.replace('_', ' ')} | {values['unclassified']:,} / {values['snapshots']:,} | {values['percent']}% |")
    focus = result['focused_group']
    lines += ['', f"The open example g00296 has {focus['unclassified']} / {focus['snapshots']} unclassified windows ({focus['percent']}%). It is more ambiguous than the overall extraction.", '',
              f"{result['tracks_with_unclassified']:,} of {len(tracks):,} tracks have at least one unclassified snapshot. A track can have both clearly supported and ambiguous phases.", '',
              'These are group-snapshot rates conditional on accepted groups, not rates over all devices or all real campus behavior. Larger groups are underrepresented by the conservative detector. Every snapshot is 30 minutes, so this is also a group-window-duration rate; overlapping groups are not independent samples.', '',
              '## What the unclassified windows contain', '',
              '| Primary diagnostic | Windows | Share of unclassified |', '| --- | ---: | ---: |']
    for reason, count in counts.most_common():
        lines.append(f'| {REASONS[reason]} | {count:,} | {100 * count / len(unknown):.1f}% |')
    lines += ['', 'The reason hierarchy is: >20% unknown member-time, then multiple fully shared APs, then one AP fully shared for at least 15 minutes with other observations outside it, then insufficient group consensus. Reasons are mutually exclusive triage labels; several issues may coexist. The 20% threshold is an inspection choice, not a calibrated quality boundary.', '',
              'The largest bucket is a window-resolution mismatch: the strict standing rule permits only one AP among every member’s known observations, while the walking rule requires a matched handoff for every pair. A 20-minute shared stay plus a few minutes of different associations can fail both. Different APs may reflect roaming, physical separation, or a weak candidate group; these data do not distinguish them.', '',
              '## Is it too much?', '',
              'The overall rate warrants diagnosis but does not by itself establish a failed method. The larger-group rate and the selected example deserve more attention. There is no defensible universal acceptable percentage without task requirements and independent labels. An extraction with zero unknowns could simply be overconfident.', '',
              'Missing evidence also affects windows that already have a label: ' + ', '.join(f'{k}: {v}' for k, v in result['classified_low_observation'].items()) + ' have more than 20% unknown member-time. Reducing abstentions alone would not solve this quality problem.', '',
              '## What changed now', '',
              '- Every review snapshot now has a reason, observation coverage, and contiguous five-minute evidence phases: shared AP, different APs, partly observed, or unobserved.',
              '- The focused Markdown report explains each unclassified window. The interactive viewer shows those reasons alongside its route timeline.',
              '- These phases describe associations, not new literature behavior classes. Standing/walking/merging/dispersing retain their existing meanings; wandering is not used as a fallback.', '',
              '## Candidate next change: separate phases before assigning one window label', '',
              'Keep 30-minute windows for detecting group membership, but describe behavior in contiguous shorter phases. Validate a sustained shared-AP phase as a standing-gathering proxy separately from an uncertain handoff or divergence. For walking, require a common ordered route with observed coverage across all members, allowing bounded handoff lag. Unknown phases remain unknown. This avoids forcing one label over a mixed half-hour.', '',
              'For comparison, the following sensitivity calculation relaxes only the standing rule by accepting a dominant shared AP with at most 20% unknown member-time:', '',
              '| Required common-AP time | Reassignment candidates | Candidates of size 3+ | Hypothetical overall unclassified rate |',
              '| --- | ---: | ---: | ---: |']
    for s in scenarios:
        lines.append(f"| {s['dominant_stay_minutes']} / 30 minutes | {s['candidate_windows']} | {s['three_plus_candidate_windows']} | {s['hypothetical_unclassified_percent']}% |")
    lines += ['', '**These reassignment scenarios were not applied.** They show how easily a percentage can be lowered by tolerating divergence, not improved accuracy. Validate on independently reviewed examples, stratifying pairs and 3+ groups, before changing the literature proxy labels. Preserve matched-time/occupancy controls and compare false standing/walking labels as well as abstention rate.', '',
              '## Daily rates', '', '| Day | Unclassified / snapshots | Rate |', '| --- | ---: | ---: |']
    for day, values in result['by_day'].items():
        lines.append(f"| {day} | {values['unclassified']} / {values['snapshots']} | {values['percent']}% |")
    lines += ['', 'Detailed data: [unclassified_windows.csv](unclassified_windows.csv), [unclassified_audit.json](unclassified_audit.json). [Open the group review](group_review.html).']
    (output / 'UNCLASSIFIED.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return result
