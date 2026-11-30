"""Collects system resource metrics using psutil.

Each collector function is defensive: if a metric is unsupported on the
current platform or psutil raises a permission error, the function
returns None (or an explanatory value) instead of crashing the whole
monitoring run.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

import psutil

logger = logging.getLogger("serverwatch.monitor")


@dataclass
class DiskInfo:
    """Usage information for a single mounted disk partition."""

    mountpoint: str
    total_gb: float
    used_gb: float
    percent: float
    error: str | None = None


@dataclass
class SystemSnapshot:
    """A single point-in-time snapshot of system resource usage."""

    timestamp: str
    cpu_percent: float | None
    cpu_error: str | None
    memory_percent: float | None
    memory_total_gb: float | None
    memory_used_gb: float | None
    memory_error: str | None
    disks: list[DiskInfo] = field(default_factory=list)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_cpu_usage(interval: float = 1.0) -> tuple[float | None, str | None]:
    """Return (cpu_percent, error). cpu_percent is None if unavailable.

    ``interval`` is the sampling window passed to psutil.cpu_percent.
    A short blocking interval gives a much more accurate reading than
    interval=0 (which compares against the last call).
    """
    try:
        value = psutil.cpu_percent(interval=interval)
        return float(value), None
    except (psutil.Error, OSError) as exc:  # pragma: no cover - defensive
        logger.warning("CPU usage unavailable: %s", exc)
        return None, str(exc)


def get_memory_usage() -> tuple[float | None, float | None, float | None, str | None]:
    """Return (percent, total_gb, used_gb, error)."""
    try:
        vm = psutil.virtual_memory()
        total_gb = vm.total / (1024**3)
        used_gb = vm.used / (1024**3)
        return float(vm.percent), round(total_gb, 2), round(used_gb, 2), None
    except (psutil.Error, OSError) as exc:  # pragma: no cover - defensive
        logger.warning("Memory usage unavailable: %s", exc)
        return None, None, None, str(exc)


def get_disk_usage(mountpoints: list[str] | None = None) -> list[DiskInfo]:
    """Return disk usage for the given mountpoints (default: ["/"]).

    Any mountpoint that can't be read (missing, permission denied, or
    not mounted) is reported with an ``error`` instead of raising.
    """
    targets = mountpoints if mountpoints else ["/"]
    results: list[DiskInfo] = []
    for mp in targets:
        try:
            usage = psutil.disk_usage(mp)
            results.append(
                DiskInfo(
                    mountpoint=mp,
                    total_gb=round(usage.total / (1024**3), 2),
                    used_gb=round(usage.used / (1024**3), 2),
                    percent=float(usage.percent),
                )
            )
        except (OSError, psutil.Error) as exc:
            logger.warning("Disk usage unavailable for %s: %s", mp, exc)
            results.append(
                DiskInfo(
                    mountpoint=mp,
                    total_gb=0.0,
                    used_gb=0.0,
                    percent=0.0,
                    error=str(exc),
                )
            )
    return results


def collect_snapshot(
    mountpoints: list[str] | None = None, cpu_interval: float = 1.0
) -> SystemSnapshot:
    """Collect a full snapshot of CPU, memory and disk usage."""
    cpu_percent, cpu_error = get_cpu_usage(interval=cpu_interval)
    mem_percent, mem_total, mem_used, mem_error = get_memory_usage()
    disks = get_disk_usage(mountpoints)

    return SystemSnapshot(
        timestamp=_now_iso(),
        cpu_percent=cpu_percent,
        cpu_error=cpu_error,
        memory_percent=mem_percent,
        memory_total_gb=mem_total,
        memory_used_gb=mem_used,
        memory_error=mem_error,
        disks=disks,
    )
