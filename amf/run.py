"""CLI entrypoint for executing Project A.M.F. autonomously."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from amf.config import FactoryConfig
from amf.orchestrator import FactoryOrchestrator
from amf.schemas import BandMessage

DEFAULT_GOAL = (
    "Build EXPOSURE, a local-first cybersecurity vulnerability manager with SQLite storage, "
    "an AST static security scanner, a REST API with security headers, a dark web dashboard, "
    "and automated unit + integration tests."
)


def _print_message(msg: BandMessage) -> None:
    print(f"[{msg.timestamp}] [{msg.role:<7}] {msg.sender}: {msg.text}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="amf.run",
        description="Run Project A.M.F. multi-agent software factory via BAND room protocol.",
    )
    parser.add_argument("--goal", default=DEFAULT_GOAL, help="Software objective to build.")
    parser.add_argument("--mode", choices=["demo", "llm"], default=None, help="Override AMF_MODE.")
    parser.add_argument("--transport", choices=["local", "webhook"], default=None, help="Override BAND_TRANSPORT.")
    parser.add_argument("--workspace", default=None, help="Override workspace output directory.")
    parser.add_argument("--logs-dir", default=None, help="Override logs output directory.")
    parser.add_argument("--max-retries", type=int, default=None, help="Max Builder<->Checker iterations.")
    parser.add_argument(
        "--demo-self-heal",
        action="store_true",
        help="Inject an unsafe helper on attempt 1 so CheckerAgent catches it and triggers BuilderAgent auto-fix.",
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress live room transcript.")
    args = parser.parse_args(argv)

    cfg = FactoryConfig.from_env()
    if args.mode:
        cfg.mode = args.mode
    if args.transport:
        cfg.transport = args.transport
    if args.workspace:
        cfg.workspace_dir = Path(args.workspace)
    if args.logs_dir:
        cfg.logs_dir = Path(args.logs_dir)
    if args.max_retries is not None:
        cfg.max_retries = args.max_retries
    if args.demo_self_heal:
        cfg.simulate_defect_once = True

    if not args.quiet:
        print("=" * 72)
        print("  PROJECT A.M.F. — Autonomous Multi-Agent Software Factory")
        print(f"  Room: {cfg.room_name} | Mode: {cfg.mode} | Transport: {cfg.transport}")
        print(f"  Workspace: {cfg.workspace_dir}")
        print("=" * 72)

    orchestrator = FactoryOrchestrator(
        config=cfg,
        on_message=None if args.quiet else _print_message,
    )
    report = orchestrator.run(goal=args.goal)
    chk = report.get("check") or {}

    if not args.quiet:
        print("-" * 72)
        status_label = "PASSED" if report["success"] else "FAILED"
        print(
            f"RESULT: {status_label} | Attempts: {report['attempts_used']} | "
            f"Tests: {chk.get('tests_passed', 0)}/{chk.get('tests_total', 0)} | "
            f"Blocking Sec Findings: {chk.get('blocking_count', 0)}"
        )
        print(f"Report saved to: {cfg.logs_dir / 'last_run_report.json'}")
        print(f"Room log saved to: {cfg.logs_dir / 'band_room.jsonl'}")
        print("-" * 72)

    return 0 if report["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
