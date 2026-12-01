"""Streaming, database-free files for the Wi-Fi temporal graph."""
import csv
import gzip
import hashlib
import json
from pathlib import Path


def digest(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def write_records(path, records):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    count = 0
    with gzip.open(temporary, 'wt', encoding='utf-8', compresslevel=1, newline='\n') as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')
            count += 1
    temporary.replace(path)
    return {'rows': count, 'bytes': path.stat().st_size, 'sha256': digest(path)}


def records(path):
    with gzip.open(path, 'rt', encoding='utf-8', newline='') as handle:
        for line in handle:
            yield json.loads(line)


class GraphDataset:
    """Read one partition at a time. No packages, server, or database required."""
    def __init__(self, path, allow_partial=False):
        self.path = Path(path)
        self.manifest = json.loads((self.path / 'manifest.json').read_text(encoding='utf-8'))
        if self.manifest['schema_version'] != 1:
            raise ValueError('Unsupported graph dataset schema')
        if not allow_partial and not self.manifest['complete']:
            raise ValueError('Dataset is incomplete; resume its extraction first')

    @property
    def weeks(self):
        return [w['week'] for w in self.manifest['weeks']]

    def catalog(self, kind):
        if kind not in ('devices', 'access_points'):
            raise ValueError('Catalog must be devices or access_points')
        return records(self.path / (kind + '.jsonl.gz'))

    def read(self, kind, week=None, method=None, device=None):
        if kind not in ('states', 'co_presence', 'pairs', 'snapshots', 'events'):
            raise ValueError('Unknown record kind')
        if kind in ('pairs', 'snapshots', 'events') and method not in ('movement', 'recurrence'):
            raise ValueError('Specify method=movement or recurrence')
        if week is not None and week not in self.weeks:
            raise ValueError('Week is not a completed partition')
        name = (method + '_' if kind in ('pairs', 'snapshots', 'events') else '') + kind + '.jsonl.gz'
        for selected in ([week] if week else self.weeks):
            for row in records(self.path / 'weeks' / selected / name):
                involved = {row.get('id'), row.get('source'), row.get('target')}
                involved.update(row.get('members', []))
                involved.update(row.get('added_members', []))
                involved.update(row.get('removed_members', []))
                if device is None or device in involved:
                    yield row

    def observations(self, week=None, device=None):
        if week is not None and week not in self.weeks:
            raise ValueError('Week is not a completed partition')
        for selected in ([week] if week else self.weeks):
            with gzip.open(self.path / 'weeks' / selected / 'observations.csv.gz', 'rt', encoding='utf-8', newline='') as handle:
                for row in csv.DictReader(handle):
                    if device is None or row['device'] == device:
                        for key in ('source_row', 'start_minute', 'end_minute', 'source_start_minute', 'source_end_minute'):
                            row[key] = int(row[key])
                        yield row
