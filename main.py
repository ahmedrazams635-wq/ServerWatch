#!/usr/bin/env python3
"""ServerWatch CLI entry point.

Examples:
    python main.py                      # one-time check using config.json
    python main.py --watch              # repeated monitoring
    python main.py --watch --interval 30  # override check interval
    python main.py --config myconf.json
"""

from __future__ import annotations

import argparse
import sys
import time

from serverwatch.alerts import ConfigError, evaluate, load_config
from serverwatch.monitor import collect_snapshot
from serverwatch.reporter import build_report_text, configure_logging, log_report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="serverwatch",
        description="Monitor CPU, memory and disk usage and report system health.",
    )
    parser.add_argument(
        "--config", default="config.json", help="Path to the JSON config file (default: config.json)"
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Run repeated monitoring instead of a single one-time check.",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=None,
        help="Seconds between checks in --watch mode (overrides config.json).",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=None,
        help="Number of checks to run in --watch mode (default: run forever).",
    )
    parser.add_argument(
        "--log-file", default="serverwatch.log", help="Path to the log file (default: serverwatch.log)"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress the printed report; only write to the log file.",
    )
    return parser.parse_args(argv)


def run_one_check(config: dict, quiet: bool) -> str:
    snapshot = collect_snapshot(mountpoints=config["disk_mountpoints"])
    report = evaluate(snapshot, config)
    text = build_report_text(snapshot, report)
    log_report(text, report)
    if not quiet:
        print(text)
    return report.overall_status


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging(args.log_file)

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    interval = args.interval if args.interval is not None else config["check_interval_seconds"]

    if not args.watch:
        run_one_check(config, args.quiet)
        return 0

    checks_run = 0
    try:
        while True:
            run_one_check(config, args.quiet)
            checks_run += 1
            if args.count is not None and checks_run >= args.count:
                break
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nServerWatch stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
