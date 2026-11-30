"""Tests for serverwatch.alerts: config loading/validation and classification."""

from __future__ import annotations

import json

import pytest

from serverwatch.alerts import (
    CRITICAL,
    DEFAULT_CONFIG,
    HEALTHY,
    WARNING,
    ConfigError,
    evaluate,
    load_config,
)
from serverwatch.monitor import DiskInfo, SystemSnapshot


def make_snapshot(
    cpu=50.0,
    cpu_error=None,
    mem=50.0,
    mem_error=None,
    disks=None,
) -> SystemSnapshot:
    if disks is None:
        disks = [DiskInfo(mountpoint="/", total_gb=100.0, used_gb=50.0, percent=50.0)]
    return SystemSnapshot(
        timestamp="2026-01-01T00:00:00+00:00",
        cpu_percent=cpu,
        cpu_error=cpu_error,
        memory_percent=mem,
        memory_total_gb=10.0,
        memory_used_gb=5.0,
        memory_error=mem_error,
        disks=disks,
    )


# ---- config loading ----


def test_load_config_missing_file_returns_defaults(tmp_path):
    config = load_config(tmp_path / "does_not_exist.json")
    assert config == DEFAULT_CONFIG


def test_load_config_valid_overrides(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"cpu": {"warning": 60, "critical": 80}}))
    config = load_config(config_path)
    assert config["cpu"]["warning"] == 60
    assert config["cpu"]["critical"] == 80
    # untouched sections keep defaults
    assert config["memory"]["warning"] == DEFAULT_CONFIG["memory"]["warning"]


def test_load_config_invalid_json_raises(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text("{not valid json")
    with pytest.raises(ConfigError):
        load_config(config_path)


def test_load_config_warning_greater_than_critical_raises(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"cpu": {"warning": 95, "critical": 90}}))
    with pytest.raises(ConfigError):
        load_config(config_path)


def test_load_config_out_of_range_raises(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"cpu": {"warning": 50, "critical": 150}}))
    with pytest.raises(ConfigError):
        load_config(config_path)


def test_load_config_non_numeric_threshold_raises(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"cpu": {"warning": "high", "critical": 90}}))
    with pytest.raises(ConfigError):
        load_config(config_path)


def test_load_config_empty_mountpoints_raises(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"disk_mountpoints": []}))
    with pytest.raises(ConfigError):
        load_config(config_path)


def test_load_config_invalid_interval_raises(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"check_interval_seconds": -5}))
    with pytest.raises(ConfigError):
        load_config(config_path)


def test_load_config_top_level_not_object_raises(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps([1, 2, 3]))
    with pytest.raises(ConfigError):
        load_config(config_path)


# ---- classification / evaluate ----


def test_evaluate_all_healthy():
    snapshot = make_snapshot(cpu=10.0, mem=20.0)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == HEALTHY
    assert report.alerts == []


def test_evaluate_cpu_warning():
    snapshot = make_snapshot(cpu=75.0)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == WARNING
    assert any(a.metric == "cpu" for a in report.alerts)


def test_evaluate_cpu_critical():
    snapshot = make_snapshot(cpu=95.0)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == CRITICAL


def test_evaluate_memory_critical_overrides_cpu_healthy():
    snapshot = make_snapshot(cpu=10.0, mem=92.0)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == CRITICAL
    assert any(a.metric == "memory" and a.status == CRITICAL for a in report.alerts)


def test_evaluate_disk_warning():
    disks = [DiskInfo(mountpoint="/", total_gb=100.0, used_gb=85.0, percent=85.0)]
    snapshot = make_snapshot(disks=disks)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == WARNING


def test_evaluate_disk_critical():
    disks = [DiskInfo(mountpoint="/", total_gb=100.0, used_gb=97.0, percent=97.0)]
    snapshot = make_snapshot(disks=disks)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == CRITICAL


def test_evaluate_boundary_exactly_at_warning_threshold():
    # default cpu warning is 70.0; a value equal to the threshold should trigger it
    snapshot = make_snapshot(cpu=70.0)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == WARNING


def test_evaluate_boundary_just_below_warning_threshold():
    snapshot = make_snapshot(cpu=69.9)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == HEALTHY


def test_evaluate_boundary_exactly_at_critical_threshold():
    snapshot = make_snapshot(cpu=90.0)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == CRITICAL


def test_evaluate_cpu_error_produces_warning_alert_not_crash():
    snapshot = make_snapshot(cpu=None, cpu_error="Permission denied")
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == WARNING
    assert any("Permission denied" in a.message for a in report.alerts)


def test_evaluate_disk_error_produces_warning_alert_not_crash():
    disks = [DiskInfo(mountpoint="/missing", total_gb=0.0, used_gb=0.0, percent=0.0, error="No such mount")]
    snapshot = make_snapshot(disks=disks)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == WARNING
    assert any("No such mount" in a.message for a in report.alerts)


def test_evaluate_multiple_disks_worst_wins():
    disks = [
        DiskInfo(mountpoint="/", total_gb=100.0, used_gb=10.0, percent=10.0),
        DiskInfo(mountpoint="/data", total_gb=100.0, used_gb=96.0, percent=96.0),
    ]
    snapshot = make_snapshot(disks=disks)
    report = evaluate(snapshot, DEFAULT_CONFIG)
    assert report.overall_status == CRITICAL
