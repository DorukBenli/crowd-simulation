"""Command-line entry point for E1 (Sabanci leave-one-building-out retargeting)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .contracts import load_config
from .sabanci_scene import build_static_scene, scene_audit
from .sources import audit_arm_disjointness, check_sources
from .tracking import log


def _cmd_check(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    preflight = check_sources(stage=args.stage, cfg=cfg, verify_all_digests=True)
    scene = build_static_scene(cfg=cfg, validate_snapshot=True)
    result = {
        "preflight": {k: v for k, v in preflight.items() if k != "staged"},
        "scene": scene_audit(scene),
    }
    if args.audit_disjoint:
        result["disjointness"] = audit_arm_disjointness(cfg=cfg)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0


def _cmd_fit(args: argparse.Namespace) -> int:
    from .train import cli_fit
    return cli_fit(args)


def _cmd_benchmark(args: argparse.Namespace) -> int:
    from .benchmark import cli_benchmark
    return cli_benchmark(args)


def _cmd_audit(args: argparse.Namespace) -> int:
    from .verify import cli_audit
    return cli_audit(args)


def _cmd_prepare(args: argparse.Namespace) -> int:
    from .runner import cli_prepare
    return cli_prepare(args)


def _cmd_run(args: argparse.Namespace) -> int:
    from .runner import cli_run
    return cli_run(args)


def _cmd_freeze(args: argparse.Namespace) -> int:
    from .freeze import cli_freeze
    return cli_freeze(args)


def _cmd_verify(args: argparse.Namespace) -> int:
    from .verify import cli_verify
    return cli_verify(args)


def _cmd_report(args: argparse.Namespace) -> int:
    from .verify import cli_report
    return cli_report(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -B -m experiments.e1", description=__doc__)
    parser.add_argument("--config", type=Path, default=None, help="Path to protocol JSON config")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Run read-only source, calendar, and static scene checks")
    p_check.add_argument("--stage", default="fit", choices=("fit", "smoke", "m4", "m5", "eval", "audit"))
    p_check.add_argument("--audit-disjoint", action="store_true", help="Also scan device keys for A/B overlap")
    p_check.set_defaults(func=_cmd_check)

    p_fit = sub.add_parser("fit", help="Fit one masked fold bundle")
    p_fit.add_argument("--region", required=True)
    p_fit.add_argument("--train-arm", required=True, choices=("A", "B"))
    p_fit.add_argument("--density", type=float, default=1.0)
    p_fit.add_argument("--sampling-seed", type=int, default=None)
    p_fit.add_argument("--force", action="store_true")
    p_fit.set_defaults(func=_cmd_fit)

    p_bench = sub.add_parser("benchmark", help="Run M2 binding benchmark suite")
    p_bench.add_argument("--suite", default="binding", choices=("binding",))
    p_bench.set_defaults(func=_cmd_benchmark)

    p_audit = sub.add_parser("audit", help="Run E1 leakage or parity audits")
    p_audit.add_argument("--suite", default="leakage", choices=("leakage", "parity"))
    p_audit.set_defaults(func=_cmd_audit)

    p_prep = sub.add_parser("prepare", help="Prepare pilot decision rule and stage manifest")
    p_prep.add_argument("--stage", required=True, choices=("m4", "smoke"))
    p_prep.set_defaults(func=_cmd_prepare)

    p_run = sub.add_parser("run", help="Execute a stage (smoke, m4, or locked m5)")
    p_run.add_argument("--stage", required=True, choices=("smoke", "m4", "m5"))
    p_run.add_argument("--lock", default=None, help="Protocol lock name required for m5")
    p_run.add_argument("--resume", action="store_true")
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--workers", type=int, default=1)
    p_run.set_defaults(func=_cmd_run)

    p_freeze = sub.add_parser("freeze", help="Freeze final protocol config and SHA-256 manifest")
    p_freeze.add_argument("--name", required=True, help="Lock name, e.g. prereg-e1-v1")
    p_freeze.set_defaults(func=_cmd_freeze)

    p_verify = sub.add_parser("verify", help="Verify stage completeness, audits, and optional replay")
    p_verify.add_argument("--stage", required=True, choices=("smoke", "m4", "m5"))
    p_verify.add_argument("--independent", action="store_true")
    p_verify.set_defaults(func=_cmd_verify)

    p_report = sub.add_parser("report", help="Generate final report and evidence ledger")
    p_report.add_argument("--stage", default="m5", choices=("m4", "m5"))
    p_report.set_defaults(func=_cmd_report)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
