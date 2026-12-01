"""Legacy CLI; installed users can run social-behaviors."""
from pathlib import Path
from social_behaviors.cli import main as _main


def main():
    return _main(default_graph=Path(__file__).resolve().parent.parent / 'crowd-simulation-group-graph/output/behavior-graph.json')


if __name__ == '__main__':
    main()
