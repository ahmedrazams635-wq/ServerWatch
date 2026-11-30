"""Tests for serverwatch.monitor, using mocked psutil calls."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import psutil
import pytest

from serverwatch.monitor import (
    collect_snapshot,
    get_cpu_usage,
    get_disk_usage,
    get_memory_usage,
)


def test_get_cpu_usage_normal():
    with patch("serverwatch.monitor.psutil.cpu_percent", return_value=42.5):
        value, error = get_cpu_usage(interval=0)
    assert value == 42.5
    assert error is None


def test_get_cpu_usage_handles_psutil_error():
    with patch("serverwatch.monitor.psutil.cpu_percent", side_effect=psutil.Error("boom")):
        value, error = get_cpu_usage(interval=0)
    assert value is None
    assert error is not None


def test_get_memory_usage_normal():
    fake_vm = MagicMock(percent=55.0, total=16 * 1024**3, used=8 * 1024**3)
    with patch("serverwatch.monitor.psutil.virtual_memory", return_value=fake_vm):
        percent, total_gb, used_gb, error = get_memory_usage()
    assert percent == 55.0
    assert total_gb == 16.0
    assert used_gb == 8.0
    assert error is None


def test_get_memory_usage_handles_error():
    with patch("serverwatch.monitor.psutil.virtual_memory", side_effect=OSError("denied")):
        percent, total_gb, used_gb, error = get_memory_usage()
    assert percent is None
    assert total_gb is None
    assert used_gb is None
    assert error is not None


def test_get_disk_usage_normal():
    fake_usage = MagicMock(total=100 * 1024**3, used=50 * 1024**3, percent=50.0)
    with patch("serverwatch.monitor.psutil.disk_usage", return_value=fake_usage):
        disks = get_disk_usage(["/"])
    assert len(disks) == 1
    assert disks[0].mountpoint == "/"
    assert disks[0].percent == 50.0
    assert disks[0].error is None


def test_get_disk_usage_handles_missing_mount():
    with patch("serverwatch.monitor.psutil.disk_usage", side_effect=OSError("no such mount")):
        disks = get_disk_usage(["/nonexistent"])
    assert len(disks) == 1
    assert disks[0].error is not None
    assert disks[0].percent == 0.0


def test_get_disk_usage_defaults_to_root_when_no_mountpoints_given():
    fake_usage = MagicMock(total=10 * 1024**3, used=1 * 1024**3, percent=10.0)
    with patch("serverwatch.monitor.psutil.disk_usage", return_value=fake_usage) as mock_disk:
        disks = get_disk_usage(None)
    mock_disk.assert_called_once_with("/")
    assert len(disks) == 1


def test_get_disk_usage_multiple_mountpoints():
    fake_usage = MagicMock(total=10 * 1024**3, used=1 * 1024**3, percent=10.0)
    with patch("serverwatch.monitor.psutil.disk_usage", return_value=fake_usage):
        disks = get_disk_usage(["/", "/data"])
    assert [d.mountpoint for d in disks] == ["/", "/data"]


def test_collect_snapshot_builds_full_snapshot():
    fake_vm = MagicMock(percent=30.0, total=10 * 1024**3, used=3 * 1024**3)
    fake_disk = MagicMock(total=100 * 1024**3, used=20 * 1024**3, percent=20.0)
    with (
        patch("serverwatch.monitor.psutil.cpu_percent", return_value=15.0),
        patch("serverwatch.monitor.psutil.virtual_memory", return_value=fake_vm),
        patch("serverwatch.monitor.psutil.disk_usage", return_value=fake_disk),
    ):
        snapshot = collect_snapshot(mountpoints=["/"], cpu_interval=0)

    assert snapshot.cpu_percent == 15.0
    assert snapshot.memory_percent == 30.0
    assert len(snapshot.disks) == 1
    assert snapshot.timestamp  # non-empty ISO timestamp string


@pytest.mark.parametrize("percent", [0.0, 50.0, 100.0])
def test_cpu_usage_boundary_values(percent):
    with patch("serverwatch.monitor.psutil.cpu_percent", return_value=percent):
        value, error = get_cpu_usage(interval=0)
    assert value == percent
    assert error is None
