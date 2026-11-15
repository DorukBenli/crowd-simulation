"""Advanced single-stage helper. Use ../run.py for the complete raw-input pipeline."""
import argparse
from pathlib import Path
from social_behaviors.campus import build_campus
from social_behaviors.evidence import read_json

ROOT = Path(__file__).resolve().parents[4]
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--dataset', type=Path, default=ROOT / 'wifi/pipeline/behavior-library/output/extraction')
    parser.add_argument('--movement-run', type=Path, default=ROOT / 'wifi/pipeline/behavior-library/output/movements')
    parser.add_argument('--overrides', type=Path)
    parser.add_argument('--academic-per-length', type=int, default=4)
    args = parser.parse_args()
    build_campus(args.dataset, args.movement_run, args.output,
                 overrides=read_json(args.overrides) if args.overrides else None,
                 academic_per_length=args.academic_per_length)
