"""Tests for unified OperationalStatus (ops display layer)."""

from __future__ import annotations

from sigforge.ops.status import (
    OperationalStatus,
    feishu_color,
    map_capital_status,
    map_emergency_status,
    map_legacy_status,
    map_position_status,
    map_recovery_status,
    map_runtime_status,
    normalize_status,
    status_zh,
)


def test_operational_status_values():
    assert OperationalStatus.PASS.value == "PASS"
    assert OperationalStatus.INFO.value == "INFO"
    assert OperationalStatus.WARNING.value == "WARNING"
    assert OperationalStatus.BLOCKED.value == "BLOCKED"
    assert OperationalStatus.ERROR.value == "ERROR"


def test_feishu_colors_unified():
    assert feishu_color(OperationalStatus.PASS) == "green"
    assert feishu_color(OperationalStatus.INFO) == "blue"
    assert feishu_color(OperationalStatus.WARNING) == "orange"
    assert feishu_color(OperationalStatus.BLOCKED) == "red"
    assert feishu_color(OperationalStatus.ERROR) == "red"
    assert feishu_color("PASS") == "green"
    assert feishu_color("INFO") == "blue"
    assert feishu_color("WARNING") == "orange"
    assert feishu_color("BLOCKED") == "red"
    assert feishu_color("ERROR") == "red"


def test_legacy_aliases_normalize():
    assert map_legacy_status("GREEN") == OperationalStatus.PASS
    assert map_legacy_status("YELLOW") == OperationalStatus.WARNING
    assert map_legacy_status("RED") == OperationalStatus.ERROR
    assert map_legacy_status("CLEAR") == OperationalStatus.PASS
    assert map_legacy_status("MATCH") == OperationalStatus.PASS
    assert map_legacy_status("OK") == OperationalStatus.PASS
    assert map_legacy_status("SUCCESS") == OperationalStatus.PASS
    assert normalize_status("green") == OperationalStatus.PASS


def test_subsystem_mappers():
    assert map_recovery_status(synced=True, mismatch=False, failed=False) == OperationalStatus.PASS
    assert map_recovery_status(synced=False, mismatch=True, failed=False) == OperationalStatus.BLOCKED
    assert map_recovery_status(synced=False, mismatch=False, failed=True) == OperationalStatus.ERROR

    assert map_position_status(matched=True) == OperationalStatus.PASS
    assert map_position_status(matched=False) == OperationalStatus.BLOCKED

    assert map_capital_status(kind="within") == OperationalStatus.PASS
    assert map_capital_status(kind="testnet_over_live_ref") == OperationalStatus.INFO
    assert map_capital_status(kind="soft_limit") == OperationalStatus.WARNING
    assert map_capital_status(kind="hard_limit") == OperationalStatus.BLOCKED
    assert map_capital_status(kind="unknown") == OperationalStatus.ERROR

    assert map_emergency_status("CLEAR") == OperationalStatus.PASS
    assert map_emergency_status("TRIGGERED") == OperationalStatus.BLOCKED
    assert map_emergency_status("UNKNOWN") == OperationalStatus.ERROR

    assert map_runtime_status(ok=True) == OperationalStatus.PASS
    assert map_runtime_status(ok=False, soft=True) == OperationalStatus.WARNING
    assert map_runtime_status(ok=False, soft=False) == OperationalStatus.ERROR


def test_status_zh_explanations():
    assert "正常" in status_zh(OperationalStatus.PASS)
    assert "观察" in status_zh(OperationalStatus.INFO)
    assert "关注" in status_zh(OperationalStatus.WARNING)
    assert "阻止" in status_zh(OperationalStatus.BLOCKED)
    assert "异常" in status_zh(OperationalStatus.ERROR)
