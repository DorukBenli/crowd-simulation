"""Stage D of the local group pipeline: split tracked groups into place segments.

Input: the result of groups.evaluate (normally variant v4, where only
coordinated episodes form groups). Output: one record per group track with
anonymous roles, place segments, membership events, censoring and context.
This is the `group-instances` layer of GROUP_OUTPUT_FORMAT.md: local analysis
and evaluation only, never a simulation input, never committed.

Rules (hand-set, fixed a priori):

  segment     a maximal run of a track's bins at one place_id (the place table
              decides whether several APs are one place), or at one zone /
              building when segmentation runs at that level; the segment's
              place type is the type of most of its bins. A run shorter than
              MIN_SEGMENT_BINS between two runs at the same place is absorbed
              (a radio handoff, not a visit).
  present     a role is present in a segment when it is in the roster in at
              least PRESENT_SHARE of the segment's observed bins; the segment
              size is the number of present roles (exact, not banded).
  events      join / leave: a role first / last seen after the track start /
              before its end, at that bin; move_together: consecutive
              segments sharing >= 2 present roles; split / merge from tracking.
  label       'scheduled' when at least half of the segment lies inside one
              cohort event at that place and every present role belongs to
              that event's cohort; otherwise 'coordinated'.
  censoring   start censored when formation was not observed; the last
              segment is censored when dissolution was not observed. Gaps
              between segments are recorded, unobserved bins included.
  context     starts_after_scheduled_end when a cohort event holding >= 2 of
              the first segment's roles ended at most AFTER_EVENT_BINS before
              the group's first bin. member_context: place type each role came
              from and went to, read from its pair episodes.
"""
import hashlib
import hmac
import secrets
from collections import Counter, defaultdict
from pathlib import Path

import build_graph as bg

MIN_SEGMENT_BINS = 2
PRESENT_SHARE = 0.5
AFTER_EVENT_BINS = 3        # 15 minutes
DAY_BINS = 24 * 60 // bg.BIN


def runs(rosters, place_id):
    """[(place_id, [(t, roster), ...])] in time order, short same-place interruptions absorbed."""
    out = []
    for t, roster, ap in rosters:
        p = place_id(ap)
        if out and out[-1][0] == p:
            out[-1][1].append((t, roster))
        else:
            out.append((p, [(t, roster)]))
    changed = True
    while changed:
        changed = False
        for i in range(1, len(out) - 1):
            if len(out[i][1]) < MIN_SEGMENT_BINS and out[i - 1][0] == out[i + 1][0]:
                out[i - 1] = (out[i - 1][0], out[i - 1][1] + out[i][1] + out[i + 1][1])
                del out[i:i + 2]
                changed = True
                break
    return out


def scheduled(place, first, last, present, names, events):
    """Is at least half of the segment inside one cohort event whose cohort holds every present role?"""
    length = last - first + 1
    for a, b, cohort in events.get((place, first // DAY_BINS), ()):
        inside = min(b, last + 1) - max(a, first)
        if inside >= 0.5 * length and all(names[m] in cohort for m in present):
            return True
    return False


def after_event(first_bin, members, names, events_by_day):
    """Did a cohort event holding >= 2 of these members end shortly before first_bin?"""
    for a, b, cohort in events_by_day.get(first_bin // DAY_BINS, ()):
        if 0 <= first_bin - b <= AFTER_EVENT_BINS and sum(names[m] in cohort for m in members) >= 2:
            return True
    return False


def edge_places(companions):
    """(device, first bin) -> AP it came from; (device, end bin) -> AP it went to."""
    came, went = {}, {}
    for e in companions:
        for side in ('u', 'v'):
            d = e[side]
            if e[f'{side}_before_ap'] is not None:
                came.setdefault((d, e['start_bin']), e[f'{side}_before_ap'])
            if e[f'{side}_after_ap'] is not None:
                went.setdefault((d, e['end_bin']), e[f'{side}_after_ap'])
    return came, went


def segment_track(tr, place, names, events, events_by_day, came, went, area=None):
    area = area or (lambda ap: place[ap][0])
    place_id = area
    order = []
    for _, roster, _ in tr['rosters']:
        order.extend(sorted(m for m in roster if m not in order))
    role = {m: f'm{i}' for i, m in enumerate(order)}
    seen = defaultdict(list)
    for t, roster, _ in tr['rosters']:
        for m in roster:
            seen[m].append(t)

    segments = []
    ap_at = {t: ap for t, _, ap in tr['rosters']}
    for p, bins in runs(tr['rosters'], place_id):
        kind = Counter(place[ap_at[t]][1] for t, _ in bins).most_common(1)[0][0]
        count = Counter(m for _, r in bins for m in r)
        present = sorted((m for m, c in count.items() if c >= PRESENT_SHARE * len(bins)), key=order.index)
        first, last = bins[0][0], bins[-1][0]
        segments.append({
            'place_id': p, 'place_type': kind, 'start_bin': first, 'end_bin': last + 1,
            'minutes': (last + 1 - first) * bg.BIN, 'observed_bins': len(bins),
            'present': [role[m] for m in present], 'size': len(present),
            'label': 'scheduled' if scheduled(p, first, last, present, names, events) else 'coordinated',
            '_members': present})

    events_out = []
    for m in order:
        if seen[m][0] > tr['first']:
            events_out.append({'type': 'join', 'bin': seen[m][0], 'roles': [role[m]]})
        if seen[m][-1] < tr['last']:
            events_out.append({'type': 'leave', 'bin': seen[m][-1] + 1, 'roles': [role[m]]})
    for i in range(1, len(segments)):
        moved = set(segments[i - 1]['_members']) & set(segments[i]['_members'])
        if len(moved) >= 2:
            events_out.append({'type': 'move_together', 'bin': segments[i]['start_bin'],
                               'from_segment': i - 1, 'to_segment': i,
                               'roles': [role[m] for m in order if m in moved]})
    events_out.sort(key=lambda x: (x['bin'], x['type']))

    first_members = segments[0]['_members']
    before = {role[m]: place[came[m, seen[m][0]]][1] if (m, seen[m][0]) in came else 'unknown' for m in order}
    after = {role[m]: place[went[m, seen[m][-1] + 1]][1] if (m, seen[m][-1] + 1) in went else 'unknown'
             for m in order}
    origins = {came.get((m, seen[m][0])) for m in first_members}
    for i, s in enumerate(segments):
        s['censored'] = (i == len(segments) - 1 and not tr['dissolution_observed'])
        s['gap_minutes_before'] = 0 if i == 0 else (s['start_bin'] - segments[i - 1]['end_bin']) * bg.BIN
        del s['_members']
    return {
        'class': 'coordinated' if any(s['label'] == 'coordinated' for s in segments) else 'scheduled',
        'start_bin': tr['first'], 'end_bin': tr['last'] + 1, 'day': tr['first'] // DAY_BINS,
        'roles': [role[m] for m in order], 'segments': segments, 'membership_events': events_out,
        'split': tr['split_from'] is not None, 'merged': tr['merged_into'] is not None,
        'censored': {'start': not tr['formation_observed'], 'end': not tr['dissolution_observed']},
        'context': {
            'starts_after_scheduled_end': after_event(tr['first'], first_members, names, events_by_day),
            'arrived_together': len(origins) == 1 and None not in origins and len(first_members) >= 2,
        },
        'member_context': {'came_from': before, 'went_to': after},
        '_members': [names[m] for m in order],      # device ids, in memory only; see pseudonymize
    }


def segment_tracks(result, events, levels=None, level='place'):
    """events: groups.cohort_events(anchors, target week); levels: place_map.read_levels(), used when
    level is 'zone' or 'building'. Returns instance records in track order."""
    names, place = result['names'], result['place']
    area = None
    if level != 'place':
        if not levels:
            raise ValueError('zone / building segmentation needs a place table with levels')
        ap_name = result['ap_ids']
        area = lambda ap: levels.get(ap_name[ap], {}).get(level) or place[ap][0]
    by_day = defaultdict(list)
    for (_, day), evs in events.items():
        by_day[day].extend(evs)
    came, went = edge_places(result['companions'])
    return [dict(segment_track(tr, place, names, events, by_day, came, went, area), level=level)
            for tr in result['tracks']]


def load_salt(path):
    """A local random key, created once. Without it the pseudonyms cannot be linked to devices."""
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32))
        path.chmod(0o600)
    return bytes.fromhex(path.read_text().strip())


def pseudonymize(instances, salt, week):
    """Records for the local instance file: device ids replaced by keyed hashes (stable across weeks
    under one salt, so motif support can count distinct devices), plus the week."""
    out = []
    for r in instances:
        r = dict(r)
        r['week'] = week
        r['_keys'] = [hmac.new(salt, d.encode(), hashlib.sha256).hexdigest()[:16] for d in r.pop('_members')]
        out.append(r)
    return out


def summarize(instances):
    """Counts that show whether segmentation behaves: classes, segment counts, labels, events, censoring."""
    segs = [s for r in instances for s in r['segments']]
    events = Counter(e['type'] for r in instances for e in r['membership_events'])
    return {
        'instances': len(instances),
        'classes': dict(Counter(r['class'] for r in instances)),
        'segments_per_instance': dict(sorted(Counter(min(len(r['segments']), 5) for r in instances).items())),
        'segment_labels': dict(Counter(s['label'] for s in segs)),
        'segment_place_types': dict(Counter(s['place_type'] for s in segs).most_common()),
        'start_size': dict(sorted(Counter(min(r['segments'][0]['size'], 6) for r in instances).items())),
        'membership_events': dict(events),
        'censored_start_share': round(sum(r['censored']['start'] for r in instances) / max(1, len(instances)), 3),
        'censored_end_share': round(sum(r['censored']['end'] for r in instances) / max(1, len(instances)), 3),
        'starts_after_scheduled_end': sum(r['context']['starts_after_scheduled_end'] for r in instances),
        'arrived_together': sum(r['context']['arrived_together'] for r in instances),
    }
