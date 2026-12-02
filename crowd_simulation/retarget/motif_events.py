"""Rerun both legacy detectors with fold-local history and link their Wi-Fi proxies."""

from collections import Counter, defaultdict
from datetime import date, timedelta
from types import SimpleNamespace

from .detector_check import bg, rg
from graph_files import write_records
from .motif_library import motif_id, occurrences


def detect_week(rows, ap_codes, registry, week, history, directory, operation_rules):
    """Only retained AP bins enter the detector or its retrospective denominators."""
    names = {code: ap for ap, code in ap_codes.items()}
    sessions = {row["id"]: [(a * bg.BIN, b * bg.BIN, ap_codes[ap])
                            for a, b, ap in row["runs"] if ap in ap_codes] for row in rows}
    stats = Counter()
    states, masks, transitions = bg.make_states(sessions, stats, contiguous_handoffs=True)
    _, movement = bg.pair_evidence(transitions, masks, 15, 0.5, stats)
    pairs = rg.co_presence(masks, names, stats)
    # Historical co-presence rows can include a member absent this week.
    # Stable identifiers are used as detector keys throughout the fold.
    aliases = {p: p for p in sessions}
    for _, past_people in history:
        aliases.update((p, p) for p in past_people)
    _, recurrence = rg.detect(pairs, masks, names, aliases, [path for path, _ in history],
                              movement, SimpleNamespace(recurrence_days=3, recurrence_minutes=45,
                                                        recurrence_threshold=0.5))
    write_records(directory / "states.jsonl.gz",
                  (dict(id=p, known_bins=bits.bit_count(), visited_aps=sorted(names[a] for a in per_ap))
                   for p, (bits, per_ap) in masks.items()))
    write_records(directory / "co_presence.jsonl.gz", rg.presence_records(pairs, aliases))
    monday = date.fromisoformat(week)
    events = []
    for method, activity in (("movement", movement), ("recurrence", recurrence)):
        snapshots, links = bg.group_snapshots(activity, masks, states, monday.toordinal() * 1440)
        by_id = {node["snapshot_id"]: node for node in snapshots}

        def event(node, kind, category, previous=None):
            window = node["window"]
            start = window % 48 * 30
            ap = names.get(node["ap_id"])
            roster = node["members"]
            before = previous["members"] if previous else []
            result = dict(detector=method, week=week, group=node["group_id"],
                        snapshot=node["snapshot_id"], previous_snapshot=previous["snapshot_id"] if previous else None,
                        date=(monday + timedelta(days=window // 48)).isoformat(),
                        start_minute=start, end_minute=start + 30,
                        roster=roster, previous_roster=before,
                        anchor_place=registry["ap_map"].get(ap), category=category,
                        evidence="wifi_proxy", authored_operations=operation_rules.get((kind, category), []),
                        member_motifs={p: [] for p in roster})
            if previous:
                old_window = previous["window"]
                result["previous_date"] = (monday + timedelta(days=old_window // 48)).isoformat()
                result["previous_start_minute"] = old_window % 48 * 30
                result["previous_member_motifs"] = {p: [] for p in before}
            return result

        events.extend(event(node, "nodes", node["category"]) for node in snapshots)
        events.extend(event(by_id[link["target"]], "edges", link["category"], by_id[link["source"]])
                      for link in links)
    return events, set(masks)


def attach_member_motifs(events, templates, types, accepted):
    by_member_day = defaultdict(list)
    for event in events:
        for prefix in ("", "previous_") if event["previous_snapshot"] else ("",):
            window = event[prefix + "start_minute"] // 30
            for person, references in event[prefix + "member_motifs"].items():
                by_member_day[person, event[prefix + "date"]].append((window, references))
    for template in templates:
        person = template["identity"]
        relevant = by_member_day.get((person, template["date"]))
        if not relevant:
            continue
        # Bucket by window to avoid scanning a full day of events per occurrence.
        by_window = defaultdict(list)
        for window, references in relevant:
            by_window[window].append(references)
        for span_index, stays in enumerate(template["spans"]):
            for key, first, stop in occurrences(stays, types):
                name = motif_id(key)
                if name not in accepted:
                    continue
                for window in range(stays[first][1] // 6, (stays[stop - 1][2] - 1) // 6 + 1):
                    for references in by_window.get(window, ()):
                        references.append(dict(motif=name, span=span_index, first_stay=first))
