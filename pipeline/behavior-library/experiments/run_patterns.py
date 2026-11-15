"""Reproduce the fixed six-week experiment from any working directory.

Install the existing package first, then run this script with --output NEW_DIRECTORY.
"""
import argparse
from pathlib import Path
from social_behaviors.patterns import discover

ROOT = Path(__file__).resolve().parents[4]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=ROOT / 'wifi/pipeline/behavior-library/output/extraction')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    discover(args.dataset, args.output)
