"""Read-only full-file Wi-Fi session profile; Python standard library only.

Outputs aggregate diagnostics, never device IDs or individual session histories.
"""
import argparse
import csv
import json
import math
import time
from collections import Counter
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo


PACIFIC, CAMPUS = ZoneInfo('America/Los_Angeles'), ZoneInfo('Europe/Istanbul')


@lru_cache(maxsize=None)
def _pacific_hour_to_campus(year, month, dom, hour):
    """Campus-time minute (ordinal * 1440 + clock) for the start of a US Pacific clock hour."""
    moment = datetime(year, month, dom, hour, tzinfo=PACIFIC).astimezone(CAMPUS)
    return moment.date().toordinal() * 1440 + moment.hour * 60 + moment.minute


@lru_cache(maxsize=65536)
def parse_minute(value):
    """Return campus (Europe/Istanbul) minutes: Gregorian ordinal day * 1440 + clock minute.

    The export uses two clocks. Turkish \u00d6\u00d6/\u00d6S rows (to 19 Oct 2016) are campus
    time. English AM/PM rows (from 19 Oct 2016) are US Pacific time: every
    negative-duration session ends in the 01:00 hour of 6 Nov 2016 (US fall
    back), and their daily activity profile matches Turkish rows only after a
    -10 h (PDT) / -11 h (PST) shift. The repeated 01:00 hour is read as PDT.
    """
    day, clock, period = value.strip().split()
    english = period in ('AM', 'PM')
    period = {'\u00d6\u00d6': 'AM', '\u00d6S': 'PM',
              '\u00c3\u0096\u00c3\u0096': 'AM', '\u00c3\u0096S': 'PM'}.get(period, period)
    month, dom, year = map(int, day.split('/'))
    hour, minute = map(int, clock.split(':'))
    if not (1 <= hour <= 12 and 0 <= minute < 60 and period in ('AM', 'PM')):
        raise ValueError('Unexpected clock format')
    hour = hour % 12 + 12 * (period == 'PM')
    if english:
        return _pacific_hour_to_campus(year, month, dom, hour) + minute
    return date(year, month, dom).toordinal() * 1440 + hour * 60 + minute


def format_minute(value):
    if value is None:
        return None
    days, minutes = divmod(value, 1440)
    return (datetime.combine(date.fromordinal(days), datetime.min.time()) + timedelta(minutes=minutes)).isoformat()


def quantiles(counter):
    count = sum(counter.values())
    if not count:
        return {}
    targets = {q: max(1, math.ceil(q * count)) for q in (.25, .5, .75, .9, .95, .99)}
    result, seen = {}, 0
    for value, frequency in sorted(counter.items()):
        seen += frequency
        for q, rank in targets.items():
            if str(q) not in result and seen >= rank:
                result[str(q)] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error('Input and output must differ')
    started = time.perf_counter()
    required = ['router_name', 'connect_at', 'disconnect_at', 'kbps', 'os', 'device_id']
    counts, missing, routers, devices, operating_systems, suffixes = (Counter() for _ in range(6))
    durations, by_day, session_counts, periods, placeholders = (Counter() for _ in range(5))
    first_start = last_start = earliest = latest = previous_start = None
    with args.input.open('r', encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != required:
            raise ValueError(f'Unexpected schema: {reader.fieldnames!r}')
        for row in reader:
            counts['rows'] += 1
            if None in row or any(row.get(k) is None for k in required):
                counts['malformed_rows'] += 1
                continue
            for key in required:
                if not row[key].strip():
                    missing[key] += 1
                elif row[key].strip() == '-':
                    placeholders[key] += 1
            for key in ('connect_at', 'disconnect_at'):
                periods[row[key].rsplit(' ', 1)[-1]] += 1
            router, device = row['router_name'].strip(), row['device_id'].strip()
            if router:
                routers[router] += 1
                suffixes[router.rsplit('@', 1)[-1] if '@' in router else '(no @)'] += 1
            if device:
                devices[device] += 1
            operating_systems[row['os'].strip() or '(blank)'] += 1
            try:
                rate = float(row['kbps'])
                if not math.isfinite(rate):
                    counts['nonfinite_kbps'] += 1
                elif rate < 0:
                    counts['negative_kbps'] += 1
                elif rate == 0:
                    counts['zero_kbps'] += 1
            except ValueError:
                counts['invalid_kbps'] += 1
            start = end = None
            try:
                start = parse_minute(row['connect_at'])
            except (ValueError, OverflowError):
                counts['unparseable_connect_at'] += 1
            try:
                end = parse_minute(row['disconnect_at'])
            except (ValueError, OverflowError):
                counts['unparseable_disconnect_at'] += 1
            if start is not None:
                earliest = start if earliest is None else min(earliest, start)
                by_day[date.fromordinal(start // 1440).isoformat()] += 1
            if end is not None:
                latest = end if latest is None else max(latest, end)
            if start is None or end is None:
                counts['unparseable_timestamp_rows'] += 1
                continue
            counts['parseable_timestamp_rows'] += 1
            if first_start is None:
                first_start = start
            last_start = start
            if previous_start is not None and start < previous_start:
                counts['adjacent_start_time_decreases'] += 1
            previous_start = start
            duration = end - start
            if duration < 0:
                counts['negative_duration_rows'] += 1
                continue
            durations[duration] += 1
            if duration == 0:
                counts['zero_duration_rows'] += 1
            if duration > 1440:
                counts['duration_over_24h_rows'] += 1
            if duration > 10080:
                counts['duration_over_7d_rows'] += 1
            if counts['rows'] % 1000000 == 0:
                print(f"Scanned {counts['rows']:,} rows", flush=True)
    for n in devices.values():
        session_counts[n] += 1
    expected_counts = ['malformed_rows', 'invalid_kbps', 'nonfinite_kbps', 'negative_kbps', 'zero_kbps',
                       'unparseable_timestamp_rows', 'negative_duration_rows', 'zero_duration_rows',
                       'duration_over_24h_rows', 'duration_over_7d_rows', 'adjacent_start_time_decreases',
                       'unparseable_connect_at', 'unparseable_disconnect_at']
    for key in expected_counts:
        counts.setdefault(key, 0)
    result = {
        'input_file': args.input.name,
        'input_bytes': args.input.stat().st_size,
        'scope': 'All CSV data rows; no deduplication or per-device interval union performed',
        'timestamp_interpretation': 'Naive M/D/YYYY h:mm; AM/PM, Turkish OO/OS (O with umlaut), and observed Latin-1 mojibake variants normalized; Turkish-marker rows are campus time, English AM/PM rows are US Pacific converted to Europe/Istanbul',
        'counts': dict(counts),
        'missing_by_column': {key: missing[key] for key in required},
        'dash_placeholders_by_column': {key: placeholders[key] for key in required},
        'timestamp_suffix_counts': dict(periods),
        'unique_nonempty_device_ids': len(devices),
        'unique_nonempty_router_names': len(routers),
        'earliest_connect_at': format_minute(earliest),
        'latest_disconnect_at': format_minute(latest),
        'first_row_connect_at': format_minute(first_start),
        'last_parseable_row_connect_at': format_minute(last_start),
        'distinct_connection_dates': len(by_day),
        'nonnegative_session_duration_minutes': {
            'count': sum(durations.values()),
            'min': min(durations) if durations else None,
            'max': max(durations) if durations else None,
            'nearest_rank_quantiles': quantiles(durations),
        },
        'sessions_per_device_nearest_rank_quantiles': quantiles(session_counts),
        'device_ids_with_one_session': session_counts[1],
        'os_row_counts': dict(operating_systems.most_common()),
        'router_suffix_row_counts_unverified_geography': dict(suffixes.most_common()),
        'top_15_routers_by_session_rows': dict(routers.most_common(15)),
        'session_starts_by_date': dict(sorted(by_day.items())),
        'not_measured': ['exact duplicate rows', 'per-device overlapping sessions', 'physical occupancy',
                         'device ownership', 'group memberships', 'AP geometry', 'ID persistence'],
        'elapsed_seconds': round(time.perf_counter() - started, 2),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('counts', 'unique_nonempty_device_ids',
          'unique_nonempty_router_names', 'earliest_connect_at', 'latest_disconnect_at',
          'nonnegative_session_duration_minutes', 'elapsed_seconds')}, indent=2))


if __name__ == '__main__':
    main()
