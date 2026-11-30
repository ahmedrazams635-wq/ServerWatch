"""Human-readable report generation and logging setup."""

from __future__ import annotations

import logging
from pathlib import Path

from serverwatch.alerts import HealthReport
from serverwatch.monitor import SystemSnapshot

_STATUS_ICON = {"Healthy": "[OK]", "Warning": "[WARN]", "Critical": "[CRIT]"}


def configure_logging(log_file: str | Path = "serverwatch.log", level: int = logging.INFO) -> None:
    """Configure root logging to write to both a file and the console."""
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()

    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root.addHandler(console_handler)


def build_report_text(snapshot: SystemSnapshot, report: HealthReport) -> str:
    """Build a human-readable, multi-line health report."""
    lines: list[str] = []
    lines.append("=" * 50)
    lines.append("ServerWatch System Health Report")
    lines.append(f"Timestamp: {snapshot.timestamp}")
    lines.append(f"Overall status: {_STATUS_ICON[report.overall_status]} {report.overall_status}")
    lines.append("=" * 50)

    lines.append("")
    lines.append("-- CPU --")
    if snapshot.cpu_error:
        lines.append(f"  Unavailable: {snapshot.cpu_error}")
    else:
        lines.append(f"  Usage: {snapshot.cpu_percent:.1f}%")

    lines.append("")
    lines.append("-- Memory --")
    if snapshot.memory_error:
        lines.append(f"  Unavailable: {snapshot.memory_error}")
    else:
        lines.append(f"  Usage: {snapshot.memory_percent:.1f}%")
        lines.append(f"  Used: {snapshot.memory_used_gb:.2f} GB / {snapshot.memory_total_gb:.2f} GB")

    lines.append("")
    lines.append("-- Disk --")
    for disk in snapshot.disks:
        if disk.error:
            lines.append(f"  {disk.mountpoint}: Unavailable ({disk.error})")
        else:
            lines.append(
                f"  {disk.mountpoint}: {disk.percent:.1f}% used "
                f"({disk.used_gb:.2f} GB / {disk.total_gb:.2f} GB)"
            )

    lines.append("")
    lines.append("-- Alerts --")
    if not report.alerts:
        lines.append("  None")
    else:
        for alert in report.alerts:
            lines.append(f"  {_STATUS_ICON[alert.status]} ({alert.metric}) {alert.message}")

    lines.append("=" * 50)
    return "\n".join(lines)


def log_report(report_text: str, report: HealthReport, logger_name: str = "serverwatch.report") -> None:
    """Send the report to the configured logger at a level matching severity."""
    logger = logging.getLogger(logger_name)
    if report.overall_status == "Critical":
        logger.critical("\n%s", report_text)
    elif report.overall_status == "Warning":
        logger.warning("\n%s", report_text)
    else:
        logger.info("\n%s", report_text)
