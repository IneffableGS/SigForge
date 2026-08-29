"""Offline tests for the operational alerting contract validation."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.application.alerts.engine import (  # noqa: E402
    REQUIRED_OPERATIONAL_ALERT_CATEGORIES,
    validate_alert_contract,
)


def test_contract_requires_heartbeat_and_kill_alert():
    config = {"reconciliation": True, "flat": True, "venue": True, "safety": True}
    missing = validate_alert_contract(config)
    assert "heartbeat" in missing
    assert "kill" in missing


def test_contract_ok_when_all_present():
    config = {c: True for c in REQUIRED_OPERATIONAL_ALERT_CATEGORIES}
    assert validate_alert_contract(config) == []


def test_contract_is_additive_no_semantics_change():
    # Extra categories must not be required, and an empty config lists all.
    assert validate_alert_contract({}) == list(REQUIRED_OPERATIONAL_ALERT_CATEGORIES)
    assert validate_alert_contract({"custom": True, **{c: True for c in REQUIRED_OPERATIONAL_ALERT_CATEGORIES}}) == []
