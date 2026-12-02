"""Check a saved WI-3 aggregate motif JSON before release review."""

import argparse
import json
from pathlib import Path

from .motif_library import validate_export


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def validate_file(path):
    with path.open(encoding="utf-8-sig") as handle:
        library = json.load(handle, object_pairs_hook=unique_fields)
    validate_export(library)
    return len(library["motifs"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="Path to the aggregate motifs JSON")
    args = parser.parse_args()
    try:
        count = validate_file(args.file)
    except (OSError, ValueError, RecursionError):
        parser.exit(1, "Rejected: unreadable file, invalid JSON or invalid aggregate motif schema.\n")
    print(f"Validated {count} aggregate motifs.")


if __name__ == "__main__":
    main()
