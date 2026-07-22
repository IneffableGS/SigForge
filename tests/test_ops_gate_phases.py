"""Task C2: phased ops gate tests."""

from __future__ import annotations

import sqlite3
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.ops_gate import (
    evaluate_ops_gate_phased,
    OpsGatePhasedResult,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.core.config.settings import AlphaSettings


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _ledger(tmp_path: Path) -> EvaluationLedger:
    return EvaluationLedger(tmp_path / "eval.db")


def _insert(ledger: EvaluationLedger, fill_id: str, mode: str = "testnet",
            oms_fill: bool = True) -> None:
    payload = json.dumps({
        "fill_id": fill_id, "oms_fill": oms_fill, "fee_usdt": 0.0,
        "mode": mode, "outcome_id": f"out-{fill_id}", "success": True,
    })
    ts = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(ledger.db_path) as conn:
        conn.execute(
            "INSERT INTO evaluation_entries"
            " (trace_id,symbol,kind,regime,payload,created_at) VALUES (?,?,?,?,?,?)",
            (fill_id, "BTC/USDT", "live_alpha", "", payload, ts),
        )


def _settings(min_samples: int = 1, soak_days: int = 0) -> AlphaSettings:
    s = AlphaSettings()
    s.min_live_samples = min_samples
    s.soak_days_target = soak_days
    return s


# ---------------------------------------------------------------------------
# Phase 1
# ---------------------------------------------------------------------------

def test_phase1_go_when_no_emergency(tmp_path):
    ledger = _ledger(tmp_path)
    result = evaluate_ops_gate_phased(
        ledger, _settings(), emergency_active=False, phase=1
    )
    assert isinstance(result, OpsGatePhasedResult)
    assert result.phase1.verdict == "go"
    assert result.verdict == "go"


def test_phase1_no_go_when_emergency_active(tmp_path):
    ledger = _ledger(tmp_path)
    result = evaluate_ops_gate_phased(
        ledger, _settings(), emergency_active=True, phase=1
    )
    assert result.phase1.verdict == "no_go"
    assert result.verdict == "no_go"
    assert "emergency" in result.reason.lower()


# ---------------------------------------------------------------------------
# Phase 2
# ---------------------------------------------------------------------------

def test_phase2_no_go_when_samples_below_50(tmp_path):
    ledger = _ledger(tmp_path)
    # Only 3 valid rows — below phase2 minimum of 50
    for i in range(3):
        _insert(ledger, f"v{i}")
    result = evaluate_ops_gate_phased(
        ledger, _settings(min_samples=3, soak_days=0),
        emergency_active=False,
        capital_configured=True,
        phase=2,
    )
    assert result.phase2.verdict == "no_go"
    assert "valid_samples" in result.reason or "50" in result.reason


def test_phase2_no_go_when_emergency(tmp_path):
    ledger = _ledger(tmp_path)
    for i in range(60):
        _insert(ledger, f"v{i}")
    result = evaluate_ops_gate_phased(
        ledger, _settings(min_samples=1, soak_days=0),
        emergency_active=True,
        capital_configured=True,
        phase=2,
    )
    assert result.verdict == "no_go"
    assert "emergency" in result.reason.lower()


def test_phase2_no_go_when_capital_not_configured(tmp_path):
    ledger = _ledger(tmp_path)
    for i in range(60):
        _insert(ledger, f"v{i}")
    result = evaluate_ops_gate_phased(
        ledger, _settings(min_samples=1, soak_days=0),
        emergency_active=False,
        capital_configured=False,
        phase=2,
    )
    assert result.verdict == "no_go"
    assert "capital" in result.reason.lower()


# ---------------------------------------------------------------------------
# All (phase1 + phase2 combined)
# ---------------------------------------------------------------------------

def test_all_no_go_when_emergency_active(tmp_path):
    ledger = _ledger(tmp_path)
    result = evaluate_ops_gate_phased(
        ledger, _settings(), emergency_active=True, phase="all"
    )
    assert result.verdict == "no_go"


def test_all_phase1_blocks_even_if_phase2_would_pass(tmp_path):
    """Emergency active => phase1 no_go => combined no_go regardless of phase2."""
    ledger = _ledger(tmp_path)
    for i in range(60):
        _insert(ledger, f"v{i}")
    result = evaluate_ops_gate_phased(
        ledger, _settings(min_samples=1, soak_days=0),
        emergency_active=True,
        capital_configured=True,
        phase="all",
    )
    assert result.verdict == "no_go"
    assert result.phase1.verdict == "no_go"


# ---------------------------------------------------------------------------
# valid_ratio warning — not a blocker
# ---------------------------------------------------------------------------

def test_ratio_warning_does_not_block_verdict(tmp_path):
    """valid_ratio < 0.95 produces warning but verdict can still be go."""
    ledger = _ledger(tmp_path)
    # 9 valid, 1 invalid => ratio=0.9
    for i in range(9):
        _insert(ledger, f"v{i}")
    _insert(ledger, "bad1", oms_fill=False)
    result = evaluate_ops_gate_phased(
        ledger, _settings(min_samples=1, soak_days=0),
        emergency_active=False,
        capital_configured=True,
        phase=1,
    )
    # Phase1 verdict should be go (ratio warning != blocker)
    assert result.verdict == "go"


# ---------------------------------------------------------------------------
# OpsGatePhasedResult dataclass
# ---------------------------------------------------------------------------

def test_phased_result_has_expected_fields(tmp_path):
    ledger = _ledger(tmp_path)
    result = evaluate_ops_gate_phased(ledger, _settings(), phase="all")
    assert hasattr(result, "phase1")
    assert hasattr(result, "phase2")
    assert hasattr(result, "verdict")
    assert hasattr(result, "reason")


# ---------------------------------------------------------------------------
# CLI --phase flag registered
# ---------------------------------------------------------------------------

def test_cli_ops_gate_phase_flag_registered():
    """--phase is accepted as a valid argument by the admin CLI parser."""
    import argparse
    from sigforge.cli.admin import register_admin_parsers

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    register_admin_parsers(sub)
    args = parser.parse_args(["ops-gate", "--phase", "2"])
    assert args.phase == "2"


# ---------------------------------------------------------------------------
# C4: soft-block rules
# ---------------------------------------------------------------------------

from sigforge.layer7_evolution.alpha.ops_gate import should_soft_block_open, OpsGateResult, OpsCheck
from sigforge.core.config.settings import OpsGateSettings


def _no_go_result() -> OpsGateResult:
    return OpsGateResult(verdict="no_go", checks=[], reason="test no_go")


def _go_result() -> OpsGateResult:
    return OpsGateResult(verdict="go", checks=[], reason="test go")


def _ops_gate_settings(enabled: bool = True, modes=None) -> OpsGateSettings:
    s = OpsGateSettings()
    s.enabled = enabled
    if modes is not None:
        s.soft_block_modes = modes
    return s


class _IntentOpen:
    value = "open"


class _IntentClose:
    value = "close"


def test_c4_live_phase2_no_go_blocks_open():
    """live + no_go => soft-block open."""
    blocked, reason = should_soft_block_open(
        mode="live",
        intent_type=_IntentOpen(),
        result=_no_go_result(),
        settings=_ops_gate_settings(modes=["live"]),
    )
    assert blocked is True
    assert reason != ""


def test_c4_testnet_phase2_no_go_does_not_block():
    """testnet + no_go => NOT blocked (soak must continue)."""
    blocked, _ = should_soft_block_open(
        mode="testnet",
        intent_type=_IntentOpen(),
        result=_no_go_result(),
        settings=_ops_gate_settings(modes=["live"]),  # testnet NOT in soft_block_modes
    )
    assert blocked is False


def test_c4_emergency_blocks_live_open():
    """emergency_active => block live open regardless of verdict."""
    blocked, reason = should_soft_block_open(
        mode="live",
        intent_type=_IntentOpen(),
        result=_go_result(),  # verdict=go, but emergency overrides
        settings=_ops_gate_settings(),
        emergency_active=True,
    )
    assert blocked is True
    assert "emergency" in reason.lower()


def test_c4_emergency_blocks_testnet_open():
    """emergency_active => block testnet open too."""
    blocked, reason = should_soft_block_open(
        mode="testnet",
        intent_type=_IntentOpen(),
        result=_go_result(),
        settings=_ops_gate_settings(),
        emergency_active=True,
    )
    assert blocked is True
    assert "emergency" in reason.lower()


def test_c4_emergency_does_not_block_close():
    """emergency_active => CLOSE is never blocked."""
    blocked, _ = should_soft_block_open(
        mode="live",
        intent_type=_IntentClose(),
        result=_go_result(),
        settings=_ops_gate_settings(),
        emergency_active=True,
    )
    assert blocked is False


def test_c4_no_block_when_go_verdict():
    """live + go verdict => no soft-block."""
    blocked, _ = should_soft_block_open(
        mode="live",
        intent_type=_IntentOpen(),
        result=_go_result(),
        settings=_ops_gate_settings(modes=["live"]),
    )
    assert blocked is False


def test_c4_soft_block_modes_default_live_only():
    """Default soft_block_modes should be ['live'] only after C4."""
    s = OpsGateSettings()
    assert s.soft_block_modes == ["live"], (
        f"Expected ['live'], got {s.soft_block_modes}"
    )
