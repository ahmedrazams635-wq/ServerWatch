"""Threshold-based health classification and alert generation."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from serverwatch.monitor import SystemSnapshot

logger = logging.getLogger("serverwatch.alerts")

HEALTHY = "Healthy"
WARNING = "Warning"
CRITICAL = "Critical"

_VALID_STATUSES = (HEALTHY, WARNING, CRITICAL)

DEFAULT_CONFIG: dict[str, Any] = {
    "cpu": {"warning": 70.0, "critical": 90.0},
    "memory": {"warning": 75.0, "critical": 90.0},
    "disk": {"warning": 80.0, "critical": 95.0},
    "disk_mountpoints": ["/"],
    "check_interval_seconds": 60,
}


class ConfigError(ValueError):
    """Raised when the configuration file is missing or invalid."""


@dataclass
class Alert:
    metric: str
    status: str
    value: float | None
    message: str


@dataclass
class HealthReport:
    overall_status: str
    alerts: list[Alert]


def _validate_thresholds(name: str, section: Any) -> tuple[float, float]:
    if not isinstance(section, dict):
        raise ConfigError(f"'{name}' section must be an object with warning/critical keys")
    try:
        warning = float(section["warning"])
        critical = float(section["critical"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"'{name}' thresholds must have numeric 'warning' and 'critical'") from exc

    for label, val in (("warning", warning), ("critical", critical)):
        if not 0 <= val <= 100:
            raise ConfigError(f"'{name}.{label}' must be between 0 and 100 (got {val})")
    if warning > critical:
        raise ConfigError(f"'{name}.warning' ({warning}) must not exceed '{name}.critical' ({critical})")
    return warning, critical


def load_config(path: str | Path) -> dict[str, Any]:
    """Load and validate configuration from a JSON file.

    Falls back to ``DEFAULT_CONFIG`` (with a warning) if the file is
    missing. Raises ``ConfigError`` if the file exists but contains
    invalid JSON or invalid threshold values, so bad config is never
    silently used.
    """
    path = Path(path)
    if not path.exists():
        logger.warning("Config file %s not found; using default thresholds", path)
        return json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy

    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Could not read config file {path}: {exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Config file {path} is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ConfigError("Config file must contain a JSON object")

    config: dict[str, Any] = json.loads(json.dumps(DEFAULT_CONFIG))

    for section in ("cpu", "memory", "disk"):
        if section in data:
            config[section]["warning"], config[section]["critical"] = _validate_thresholds(
                section, data[section]
            )

    if "disk_mountpoints" in data:
        mountpoints = data["disk_mountpoints"]
        if not isinstance(mountpoints, list) or not all(isinstance(m, str) for m in mountpoints):
            raise ConfigError("'disk_mountpoints' must be a list of strings")
        if not mountpoints:
            raise ConfigError("'disk_mountpoints' must not be empty")
        config["disk_mountpoints"] = mountpoints

    if "check_interval_seconds" in data:
        try:
            interval = float(data["check_interval_seconds"])
        except (TypeError, ValueError) as exc:
            raise ConfigError("'check_interval_seconds' must be numeric") from exc
        if interval <= 0:
            raise ConfigError("'check_interval_seconds' must be positive")
        config["check_interval_seconds"] = interval

    return config


def _classify(value: float | None, warning: float, critical: float) -> str:
    """Classify a single metric value against its thresholds."""
    if value is None:
        return HEALTHY  # unavailable metrics don't trigger alerts
    if value >= critical:
        return CRITICAL
    if value >= warning:
        return WARNING
    return HEALTHY


def _worse(a: str, b: str) -> str:
    rank = {HEALTHY: 0, WARNING: 1, CRITICAL: 2}
    return a if rank[a] >= rank[b] else b


def evaluate(snapshot: SystemSnapshot, config: dict[str, Any]) -> HealthReport:
    """Evaluate a snapshot against configured thresholds and build alerts."""
    alerts: list[Alert] = []
    overall = HEALTHY

    cpu_warn, cpu_crit = config["cpu"]["warning"], config["cpu"]["critical"]
    cpu_status = _classify(snapshot.cpu_percent, cpu_warn, cpu_crit)
    overall = _worse(overall, cpu_status)
    if snapshot.cpu_error:
        alerts.append(Alert("cpu", WARNING, None, f"CPU metric unavailable: {snapshot.cpu_error}"))
        overall = _worse(overall, WARNING)
    elif cpu_status != HEALTHY:
        alerts.append(
            Alert("cpu", cpu_status, snapshot.cpu_percent, f"CPU usage at {snapshot.cpu_percent:.1f}%")
        )

    mem_warn, mem_crit = config["memory"]["warning"], config["memory"]["critical"]
    mem_status = _classify(snapshot.memory_percent, mem_warn, mem_crit)
    overall = _worse(overall, mem_status)
    if snapshot.memory_error:
        alerts.append(Alert("memory", WARNING, None, f"Memory metric unavailable: {snapshot.memory_error}"))
        overall = _worse(overall, WARNING)
    elif mem_status != HEALTHY:
        alerts.append(
            Alert(
                "memory",
                mem_status,
                snapshot.memory_percent,
                f"Memory usage at {snapshot.memory_percent:.1f}%",
            )
        )

    disk_warn, disk_crit = config["disk"]["warning"], config["disk"]["critical"]
    for disk in snapshot.disks:
        if disk.error:
            alerts.append(
                Alert("disk", WARNING, None, f"Disk {disk.mountpoint} unavailable: {disk.error}")
            )
            overall = _worse(overall, WARNING)
            continue
        disk_status = _classify(disk.percent, disk_warn, disk_crit)
        overall = _worse(overall, disk_status)
        if disk_status != HEALTHY:
            alerts.append(
                Alert(
                    "disk",
                    disk_status,
                    disk.percent,
                    f"Disk {disk.mountpoint} usage at {disk.percent:.1f}%",
                )
            )

    assert overall in _VALID_STATUSES
    return HealthReport(overall_status=overall, alerts=alerts)
