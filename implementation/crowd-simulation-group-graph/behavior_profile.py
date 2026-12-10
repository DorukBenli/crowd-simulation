"""Stage I of the local group pipeline: a size-conditioned group behavior profile.

Input: the local instance files of segments.py (one per training week) and the
weekly exposure files of groups.py --exposure. Output: group-behavior-profile.json,
P(behavior | group size, place type, context), next to the motif library (which
is not changed). No device id, pseudonym, AP name or place id is exported.

Unit of counting. Not overlapping motif windows and not only segment
boundaries: in the real instances most join / leave events fall inside a
segment (same place). Each instance is cut into spells:

  roster      a role is in the group from its join bin (or the instance
              start) to its leave bin (or the instance end); first / last
              seen, as tracked.
  spell       a maximal run of one segment with an unchanged roster. A spell
              ends at a membership change, at a place change or at the end of
              the instance. Its dwell is its length; its next event is what
              ends it. Staying together is the dwell, never a next event.
  next event  move_together            place change, same roster
              move_with_membership_change  place change, roster changes too
              join / leave / join_and_leave  same place, roster changes
              split            a leaver starts a split-off instance there *
              absorbs_group    a joiner comes from an instance that merges here *
              dissolve         observed end of the group
              merges_into_group  the instance ends by merging into another *
              (* unvalidated: from tracking flags, see UNVALIDATED_EVENTS)
              censored         end not observed (kept apart: reported as
                               censored_share, never in the probabilities)
  sizes       current_size = roster size during the spell; initial_size =
              roster size of the first spell. Sizes are kept exact; size_band
              (2, 3, 4, 5, 6+) is a backoff level and a reporting label.

Distributions (each with counts, explicit denominators and support):

  formation_rate      observed new groups (start observed, not split off) per
                      100 non-grouped device-hours; founding_member_rate counts
                      their members over the same denominator
  join_rate           devices that join an existing group (not by merge) per
                      100 non-grouped device-hours, by the place they join at
  initial_size        roster size of observed new groups
  next_event          by current size and context (the semi-Markov step)
  next_event_by_initial_size  the same, by initial and current size band
  size_transition     current size -> next size, 'end' or 'unchanged' (a
                      place-only move) over every observed spell ending;
                      probabilities_given_change drops 'unchanged'
  spell_dwell         minutes to the next event (right-censored at unobserved
                      ends; first spells of start-censored instances excluded)
  place_dwell         minutes of a whole segment (shared stay at one place)
  lifetime            minutes of an instance with an observed start
  place_sequence      place types of whole instances with an observed start,
                      with the structural motif id when the motif library has it

  non_grouped exposure = all device-hours present (groups.exposure) minus the
  device-hours inside group spells, by place type x hour band x day type. A
  device outside every detected group is non_grouped, not known to be alone.

Backoff. Each distribution is exported at several levels, most specific first:
size x place_type x hour_band x day_type x label -> size x place_type x
hour_band x day_type -> size x place_type -> size -> size_band -> all. Support counts
roster-days of whole instances (all members of the instance x date), so the
spells of one group-day count once. A row is
exported only when it reaches the support floor of the motif library (roster-days,
distinct members, distinct dates); its counts still feed the coarser levels.
A user reads the most specific exported row that matches.

Use with the motif library: drive one group either by a whole motif or step by
step with this profile, never both, or join / leave are produced twice.

    python3 implementation/crowd-simulation-group-graph/behavior_profile.py \\
        --instances output/group-trial/provisional-zone/instances-*.jsonl.gz \\
        --exposure output/group-trial/provisional-zone/exposure-*.json \\
        --motifs output/group-trial/provisional-zone/group-motifs.json \\
        --output output/group-trial/provisional-zone/group-behavior-profile.json
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import build_graph as bg
import groups as gr
import motifs as mo

SCHEMA_VERSION = 1
SIZE_BANDS = (2, 3, 4, 5, '6+')
MOVE_EVENTS = ('move_together', 'move_with_membership_change')
MEMBERSHIP_EVENTS = ('join', 'leave', 'join_and_leave', 'split', 'absorbs_group')
END_EVENTS = ('dissolve', 'merges_into_group')
NEXT_EVENTS = MOVE_EVENTS + MEMBERSHIP_EVENTS + END_EVENTS
CENSORED = 'censored'
# Tracking-level events not yet validated (most split-off instances start where another instance merges
# away). Flagged in every output until the controlled benchmark checks them.
UNVALIDATED_EVENTS = ('split', 'absorbs_group', 'merges_into_group')
QUANTILES = (0.1, 0.25, 0.5, 0.75, 0.9)
DAY_BINS = mo.DAY_BINS
CONTEXT_LEVELS = (
    ('size', 'place_type', 'hour_band', 'day_type', 'label'),
    ('size', 'place_type', 'hour_band', 'day_type'),
    ('size', 'place_type'),
    ('size',),
    ('size_band',),
    (),
)
PLACE_LEVELS = (('place_type', 'hour_band', 'day_type'), ('place_type',), ())


def size_band(n):
    return n if n < 6 else '6+'


def context(bin_):
    band, dt = mo.context_of(bin_)
    return {'hour_band': band, 'day_type': dt}


def roster_spans(r):
    """role -> [enter_bin, exit_bin) from the tracked first / last seen bins."""
    span = {x: [r['start_bin'], r['end_bin']] for x in r['roles']}
    for e in r['membership_events']:
        for x in e['roles']:
            if e['type'] == 'join':
                span[x][0] = e['bin']
            elif e['type'] == 'leave':
                span[x][1] = e['bin']
    return span


def links(records):
    """Split-off starts and merge ends per week, by member key: what a leave / join turns into."""
    split_starts, merge_ends = defaultdict(set), defaultdict(set)
    for r in records:
        if r['split']:
            for k in r['_keys']:
                split_starts[r['week'], k].add(r['start_bin'])
        if r['merged']:
            for k in r['_keys']:
                merge_ends[r['week'], k].add(r['end_bin'])
    return split_starts, merge_ends


def spells(r, split_starts=None, merge_ends=None):
    """The spells of one instance, in time order. Each: start / end bin, segment index, roles, place
    type, label, next event, joining / leaving roles and whether the dwell start is observed."""
    split_starts, merge_ends = split_starts or {}, merge_ends or {}
    span = roster_spans(r)
    key_of = dict(zip(r['roles'], r.get('_keys', r['roles'])))
    segs = r['segments']
    out = []
    for i, s in enumerate(segs):
        lo, hi = s['start_bin'], s['end_bin']
        inner = sorted({b for a, z in span.values() for b in (a, z) if lo < b < hi})
        bounds = [lo] + inner + [hi]
        for k in range(len(bounds) - 1):
            a, b = bounds[k], bounds[k + 1]
            roles = [x for x in r['roles'] if span[x][0] <= a < span[x][1]]
            if b < hi:                               # membership change inside the segment
                window, moved = (b, b), False
            elif i < len(segs) - 1:                  # place change
                window, moved = (b, segs[i + 1]['start_bin']), True
            else:
                window, moved = None, False
            joins = leaves = []
            if window is not None:
                joins = [x for x in r['roles'] if window[0] <= span[x][0] <= window[1] and x not in roles]
                leaves = [x for x in roles if window[0] <= span[x][1] <= window[1]]
            if window is None:
                event = ('merges_into_group' if r['merged'] else
                         CENSORED if r['censored']['end'] else 'dissolve')
            elif moved:
                event = 'move_with_membership_change' if joins or leaves else 'move_together'
            elif any(window[0] <= t <= window[1] for x in leaves for t in split_starts.get((r['week'], key_of[x]), ())):
                event = 'split'
            elif any(window[0] <= t <= window[1] for x in joins for t in merge_ends.get((r['week'], key_of[x]), ())):
                event = 'absorbs_group'
            elif joins and leaves:
                event = 'join_and_leave'
            else:
                event = 'join' if joins else 'leave'
            after = None
            if window is not None:
                after = len([x for x in r['roles'] if span[x][0] <= window[1] < span[x][1]])
            out.append({'segment': i, 'start_bin': a, 'end_bin': b, 'roles': roles, 'size': len(roles),
                        'place_type': s['place_type'], 'label': s['label'], 'event': event,
                        'joins': joins, 'leaves': leaves, 'size_after': after,
                        'start_observed': not (i == 0 and k == 0 and r['censored']['start'])})
    return out


def start_kind(r):
    if r['split']:
        return 'split_off'
    return 'unobserved' if r['censored']['start'] else 'formed'


def place_sequence(r):
    types = [s['place_type'] for s in r['segments']]
    return types if len(types) <= mo.MAX_SEGMENTS else types[:mo.MAX_SEGMENTS] + ['...']


class Table:
    """Outcome counts (or values) per context at every backoff level, with roster-day support."""

    def __init__(self, levels):
        self.levels = levels
        self.cells = {lv: defaultdict(lambda: {'outcomes': Counter(), 'values': [], 'roster_days': set(),
                                               'members': set(), 'dates': set()}) for lv in levels}

    def add(self, ctx, members, date, outcome=None, value=None):
        for lv in self.levels:
            c = self.cells[lv][tuple(ctx[f] for f in lv)]
            if outcome is not None:
                c['outcomes'][outcome] += 1
            if value is not None:
                c['values'].append(value)
            c['roster_days'].add((members, date))
            c['members'] |= members
            c['dates'].add(date)

    def rows(self, floor, describe):
        out = []
        for lv in self.levels:
            for key, c in sorted(self.cells[lv].items(), key=lambda kv: json.dumps(kv[0], default=str)):
                support = {'roster_days': len(c['roster_days']), 'devices': len(c['members']),
                           'dates': len(c['dates'])}
                if (support['roster_days'] < floor['roster_days'] or support['devices'] < floor['devices']
                        or support['dates'] < floor['dates']):
                    continue
                out.append({'level': '+'.join(lv) or 'all', 'context': dict(zip(lv, key)),
                            **describe(c), 'support': support})
        return out


def outcome_distribution(c):
    """Every next event is listed, zeros included; probabilities are over observed endings and sum to 1."""
    counts = c['outcomes']
    censored = counts.get(CENSORED, 0)
    total = sum(counts.values())
    observed = total - censored
    probabilities = {e: counts[e] / observed for e in NEXT_EVENTS} if observed else {}
    return {'count': total, 'observed_endings': observed, 'censored': censored,
            'censored_share': round(censored / total, 4) if total else None,
            'counts': {e: counts[e] for e in NEXT_EVENTS},
            'probabilities': {e: round(p, 4) for e, p in probabilities.items()},
            'probability_sum': round(sum(probabilities.values()), 6) if observed else None,
            'unvalidated_event_probability': round(sum(probabilities.get(e, 0) for e in UNVALIDATED_EVENTS), 4)
            if observed else None,
            'probability_denominator': 'observed_endings (count - censored)'}


def transition_distribution(c):
    """Next size over every observed spell ending ('unchanged' = place-only move), plus the same
    probabilities given that the roster changed or the group ended."""
    counts = c['outcomes']
    total = sum(counts.values())
    changed = total - counts.get('unchanged', 0)
    keyed = sorted(counts, key=lambda e: -counts[e])
    return {'count': total, 'roster_changes_or_ends': changed, 'counts': {str(e): counts[e] for e in keyed},
            'probabilities': {str(e): round(counts[e] / total, 4) for e in keyed},
            'probability_denominator': 'observed spell endings (censored excluded)',
            'probabilities_given_change': {str(e): round(counts[e] / changed, 4) for e in keyed
                                           if e != 'unchanged'} if changed else {},
            'given_change_denominator': 'observed spell endings that change the roster or end the group'}


def plain_distribution(c):
    counts = c['outcomes']
    total = sum(counts.values())
    keyed = sorted(counts, key=lambda e: -counts[e])
    return {'count': total, 'counts': {str(e): counts[e] for e in keyed},
            'probabilities': {str(e): round(counts[e] / total, 4) for e in keyed},
            'probability_denominator': 'count'}


def pooled_distribution(c, min_count):
    """plain_distribution with outcomes seen fewer than min_count times pooled into 'other' (no rare
    sequence of one group is exported)."""
    counts = Counter()
    for e, n in c['outcomes'].items():
        counts[e if n >= min_count else 'other'] += n
    return plain_distribution({'outcomes': counts})


def quantile(sorted_values, q):
    return sorted_values[min(len(sorted_values) - 1, int(q * len(sorted_values)))]


def duration_distribution(c):
    values = c['values']                     # (minutes, observed end)
    ended = sorted(m for m, observed in values if observed)
    censored = len(values) - len(ended)
    return {'count': len(values), 'observed': len(ended), 'censored': censored,
            'censored_share': round(censored / len(values), 3) if values else None,
            'kaplan_meier_median_minutes': gr.kaplan_meier_median(values),
            'observed_quantiles_minutes': {f'p{int(q * 100)}': quantile(ended, q) for q in QUANTILES} if ended else {},
            'note': 'quantiles over observed ends only; the Kaplan-Meier median also uses censored ones'}


def add_hours(target, ptype, first_bin, end_bin, devices):
    """Add device-hours of [first_bin, end_bin) to target[ptype][(hour_band, day_type)], like groups.exposure."""
    for t in range(first_bin, end_bin):
        if t <= gr.GAP_BINS:
            continue
        target[ptype][mo.context_of(t)] += devices * bg.BIN / 60


def build(records, exposure=None, library=None, floor=None):
    """records: pseudonymized instances; exposure: motifs.combine_exposure() over the same weeks (or None);
    library: exported structural motifs (or None). Returns the profile dict."""
    floor = floor or {'roster_days': mo.MIN_ROSTER_DAYS, 'devices': mo.MIN_DEVICES, 'dates': mo.MIN_DATES}
    split_starts, merge_ends = links(records)
    library_ids = {m['id'] for m in library or ()}
    initial_levels = (('initial_size_band', 'size_band'), ('initial_size_band',), ())
    tables = {
        'next_event': Table(CONTEXT_LEVELS),
        'next_event_by_initial_size': Table(initial_levels),
        'size_transition': Table((('size',), ('size_band',))),
        'spell_dwell': Table(CONTEXT_LEVELS),
        'place_dwell': Table(CONTEXT_LEVELS),
        'lifetime': Table((('initial_size', 'place_type', 'hour_band', 'day_type'), ('initial_size', 'place_type'),
                           ('initial_size',), ('initial_size_band',), ())),
        'initial_size': Table(PLACE_LEVELS),
        'place_sequence': Table((('initial_size',), ('initial_size_band',))),
    }
    formations, founders, joiners = Table(PLACE_LEVELS), Table(PLACE_LEVELS), Table(PLACE_LEVELS)
    grouped_hours = defaultdict(Counter)
    starts, diagnostics = Counter(), Counter()
    by_size = defaultdict(lambda: {'instances': 0, 'spells': 0, 'roster_days': set()})
    sequence_motif = {}

    for r in records:
        date = (r['week'], r['day'])
        members = frozenset(r['_keys'])
        sp = [x for x in spells(r, split_starts, merge_ends)]
        if not sp:
            continue
        initial = sp[0]['size']
        kind = start_kind(r)
        starts[kind, size_band(initial)] += 1
        first_ctx = {'place_type': sp[0]['place_type'], **context(r['start_bin'])}
        by_size[size_band(initial)]['instances'] += 1
        by_size[size_band(initial)]['roster_days'].add((members, date))
        if kind == 'formed' and r['start_bin'] > gr.GAP_BINS:
            formations.add(first_ctx, members, date, outcome='formed')
            founders.add(first_ctx, members, date, outcome='founding_member', value=initial)
            tables['initial_size'].add(first_ctx, members, date, outcome=size_band(initial) if initial >= 6 else initial)
        if kind != 'unobserved':
            minutes = (r['end_bin'] - r['start_bin']) * bg.BIN
            tables['lifetime'].add({**first_ctx, 'initial_size': initial, 'initial_size_band': size_band(initial)},
                                   members, date, value=(minutes, not r['censored']['end']))
            seq = place_sequence(r)
            tables['place_sequence'].add({'initial_size': initial, 'initial_size_band': size_band(initial)},
                                         members, date, outcome=' > '.join(seq))
            if library_ids and len(r['segments']) <= mo.MAX_SEGMENTS:
                d = mo.describe(r, 0, len(r['segments']) - 1, 'structural')
                mid = mo.motif_id({'mode': 'structural', **d['key']})
                if mid in library_ids:
                    sequence_motif.setdefault(' > '.join(seq), Counter())[mid] += 1

        segment_size = {}
        for s in sp:
            if s['size'] < 2:
                diagnostics['spells_below_two_roles'] += 1
                continue
            segment_size.setdefault(s['segment'], s['size'])
            ctx = {'size': s['size'], 'size_band': size_band(s['size']), 'place_type': s['place_type'],
                   'label': s['label'], **context(s['start_bin'])}
            tables['next_event'].add(ctx, members, date, outcome=s['event'])
            tables['next_event_by_initial_size'].add(
                {'initial_size_band': size_band(initial), 'size_band': size_band(s['size'])},
                members, date, outcome=s['event'])
            if s['event'] != CENSORED:
                after = ('end' if s['event'] in END_EVENTS else 'unchanged' if s['event'] == 'move_together'
                         else size_band(s['size_after']))
                tables['size_transition'].add(ctx, members, date, outcome=after)
            if s['start_observed']:
                tables['spell_dwell'].add(ctx, members, date,
                                          value=((s['end_bin'] - s['start_bin']) * bg.BIN, s['event'] != CENSORED))
            add_hours(grouped_hours, s['place_type'], s['start_bin'], s['end_bin'], s['size'])
            by_size[size_band(s['size'])]['spells'] += 1
            if s['event'] != 'absorbs_group':
                for x in s['joins']:
                    joined_at = r['segments'][s['segment'] + 1] if s['event'] in MOVE_EVENTS else r['segments'][s['segment']]
                    jctx = {'place_type': joined_at['place_type'], **context(roster_spans(r)[x][0])}
                    joiners.add(jctx, members, date, outcome='join')
        for i, seg in enumerate(r['segments']):
            if i not in segment_size or (i == 0 and r['censored']['start']):
                continue
            ctx = {'size': segment_size[i], 'size_band': size_band(segment_size[i]), 'place_type': seg['place_type'],
                   'label': seg['label'], **context(seg['start_bin'])}
            observed = not seg['censored']
            tables['place_dwell'].add(ctx, members, date, value=(seg['minutes'], observed))

    profile = {
        'next_event': tables['next_event'].rows(floor, outcome_distribution),
        'next_event_by_initial_size': tables['next_event_by_initial_size'].rows(floor, outcome_distribution),
        'size_transition': tables['size_transition'].rows(floor, transition_distribution),
        'spell_dwell': tables['spell_dwell'].rows(floor, duration_distribution),
        'place_dwell': tables['place_dwell'].rows(floor, duration_distribution),
        'lifetime': tables['lifetime'].rows(floor, duration_distribution),
        'initial_size': tables['initial_size'].rows(floor, plain_distribution),
        'place_sequence': tables['place_sequence'].rows(floor, lambda c: pooled_distribution(c, floor['roster_days'])),
    }
    for row in profile['place_sequence']:
        row['motif_ids'] = {seq: sequence_motif[seq].most_common(1)[0][0]
                            for seq in row['counts'] if seq in sequence_motif and seq != 'other'}
    if exposure is not None:
        profile['formation_rate'] = rates(formations, exposure, grouped_hours, floor, 'formed')
        profile['founding_member_rate'] = rates(founders, exposure, grouped_hours, floor, 'founding_member',
                                                weight=True)
        profile['join_rate'] = rates(joiners, exposure, grouped_hours, floor, 'join')
    all_events = tables['next_event'].cells[()][()]['outcomes'] if () in tables['next_event'].cells[()] else Counter()
    summary = {
        'instances': len(records),
        'linking': {
            'split_off_instances': sum(r['split'] for r in records),
            'split_events_linked_to_a_split_off_instance': all_events['split'],
            'merged_instances': sum(r['merged'] for r in records),
            'absorbs_group_events_linked_to_a_merged_instance': all_events['absorbs_group'],
            'note': 'split and merge come from tracking flags. A split-off instance is linked only when one of '
                    'its members leaves a continuing instance at its start (same place); unlinked ones often '
                    'start where another instance ends (a roster reshuffle), or split at a place change '
                    '(counted as move_with_membership_change)'},
        'start_kinds': {f'{k}|{b}': n for (k, b), n in sorted(starts.items(), key=lambda kv: str(kv[0]))},
        'by_size_band': {str(b): {'instances_by_initial_size': v['instances'], 'spells_at_current_size': v['spells'],
                                  'roster_days_by_initial_size': len(v['roster_days'])}
                         for b, v in sorted(by_size.items(), key=lambda kv: SIZE_BANDS.index(kv[0]))},
        'diagnostics': dict(diagnostics),
        'support_floor': floor,
    }
    return profile, summary


def rates(table, exposure, grouped_hours, floor, outcome, weight=False):
    """Count per 100 non-grouped device-hours, at the place levels of a Table."""
    rows = []
    for lv in table.levels:
        for key, c in sorted(table.cells[lv].items(), key=lambda kv: json.dumps(kv[0], default=str)):
            support = {'roster_days': len(c['roster_days']), 'devices': len(c['members']), 'dates': len(c['dates'])}
            if (support['roster_days'] < floor['roster_days'] or support['devices'] < floor['devices']
                    or support['dates'] < floor['dates']):
                continue
            ctx = dict(zip(lv, key))
            total = grouped = 0.0
            for ptype, cells in exposure.items():
                if 'place_type' in ctx and ptype != ctx['place_type']:
                    continue
                for (band, dt), hours in cells.items():
                    if ctx.get('hour_band', band) == band and ctx.get('day_type', dt) == dt:
                        total += hours
                        grouped += grouped_hours[ptype][band, dt]
            non_grouped = max(0.0, total - grouped)
            count = sum(c['values']) if weight else c['outcomes'][outcome]
            rows.append({'level': '+'.join(lv) or 'all', 'context': ctx, 'count': count,
                         'all_device_hours': round(total, 1), 'grouped_device_hours': round(grouped, 1),
                         'non_grouped_device_hours': round(non_grouped, 1),
                         'per_100_non_grouped_device_hours': round(100 * count / non_grouped, 4) if non_grouped else None,
                         'support': support})
    return rows


def preview_rows(profile):
    """next_event rows at the size and size+place_type levels, flat, for a quick look."""
    for row in profile['next_event']:
        if row['level'] not in ('size', 'size_band', 'size+place_type'):
            continue
        p = row['probabilities']
        yield {'level': row['level'], 'size': row['context'].get('size', row['context'].get('size_band')),
               'place_type': row['context'].get('place_type', 'any'), 'spells': row['count'],
               'observed_endings': row['observed_endings'], 'censored_share': row['censored_share'],
               **{(f'{e}_unvalidated' if e in UNVALIDATED_EVENTS else e): p.get(e, 0.0) for e in NEXT_EVENTS},
               'probability_sum': row['probability_sum'],
               'roster_days': row['support']['roster_days'], 'devices': row['support']['devices'],
               'dates': row['support']['dates']}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--instances', type=Path, nargs='+', required=True)
    parser.add_argument('--exposure', type=Path, nargs='+', help='Weekly exposure files for the same weeks')
    parser.add_argument('--motifs', type=Path, help='Structural motif library, to name place sequences')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--preview', type=Path, help='Optional CSV of next-event rows by size')
    parser.add_argument('--min-roster-days', type=int, default=mo.MIN_ROSTER_DAYS)
    args = parser.parse_args()
    records = mo.read(args.instances)
    weeks = sorted({r['week'] for r in records})
    exposure = None
    if args.exposure:
        exposure, exposure_weeks = mo.combine_exposure([json.loads(p.read_text()) for p in args.exposure])
        if sorted(exposure_weeks) != weeks:
            raise SystemExit(f'Exposure weeks {exposure_weeks} differ from instance weeks {weeks}')
    library = None
    if args.motifs:
        lib = json.loads(args.motifs.read_text())
        if lib.get('key_mode') != 'structural':
            raise SystemExit('--motifs must be a structural motif library')
        library = lib['motifs']
    floor = {'roster_days': args.min_roster_days, 'devices': mo.MIN_DEVICES, 'dates': mo.MIN_DATES}
    profile, summary = build(records, exposure, library, floor)
    out = {'schema_version': SCHEMA_VERSION, 'kind': 'group_behavior_profile', 'train_weeks': weeks,
           'size_bands': [str(b) for b in SIZE_BANDS], 'next_events': list(NEXT_EVENTS),
           'unvalidated_events': {'events': list(UNVALIDATED_EVENTS),
                                  'reason': 'derived from tracking split / merge flags; most split-off instances start '
                                            'where another instance merges away (a roster reshuffle). Do not drive '
                                            'simulation behavior with them until the controlled benchmark validates '
                                            'them.'},
           'backoff_levels': {'context': ['+'.join(lv) or 'all' for lv in CONTEXT_LEVELS],
                              'place': ['+'.join(lv) or 'all' for lv in PLACE_LEVELS]},
           'summary': summary, **profile}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')
    if args.preview:
        rows = list(preview_rows(profile))
        with args.preview.open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
