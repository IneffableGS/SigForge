"""Task C3: Capital Thin Limits settings tests."""

from __future__ import annotations

from decimal import Decimal
import pytest

from sigforge.core.config.settings import (
    CapitalThinLimitsSettings,
    ExecutionSettings,
    SigForgeSettings,
)


def test_default_live_capital_max():
    s = CapitalThinLimitsSettings()
    assert s.live_capital_max_usdt == 200.0


def test_default_max_position_notional():
    s = CapitalThinLimitsSettings()
    assert s.max_position_notional_usdt == 100.0


def test_default_max_open_orders():
    s = CapitalThinLimitsSettings()
    assert s.max_open_orders == 3


def test_default_max_total_exposure():
    s = CapitalThinLimitsSettings()
    assert s.max_total_exposure_usdt == 200.0


def test_default_daily_loss_percent():
    s = CapitalThinLimitsSettings()
    assert abs(s.max_daily_loss_percent - 0.10) < 1e-9


def test_default_daily_loss_usdt_none():
    s = CapitalThinLimitsSettings()
    assert s.max_daily_loss_usdt is None


def test_effective_daily_loss_from_percent():
    s = CapitalThinLimitsSettings()
    # 200 * 0.10 = 20.0
    result = s.effective_max_daily_loss_usdt()
    assert result == Decimal("20.0")


def test_effective_daily_loss_explicit_overrides():
    s = CapitalThinLimitsSettings(max_daily_loss_usdt=15.0)
    assert s.effective_max_daily_loss_usdt() == Decimal("15.0")


def test_sigforge_settings_has_capital_thin_limits():
    s = SigForgeSettings()
    assert hasattr(s, "capital_thin_limits")
    assert isinstance(s.capital_thin_limits, CapitalThinLimitsSettings)


def test_capital_thin_limits_flag_default_off():
    s = ExecutionSettings()
    assert s.capital_thin_limits_v0 is False


def test_ops_gate_phase2_checks_capital_configured(tmp_path):
    """Phase2 no_go when capital_thin_limits_v0 not configured."""
    import sqlite3, json
    from datetime import datetime, timezone
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.layer7_evolution.alpha.ops_gate import evaluate_ops_gate_phased
    from sigforge.core.config.settings import AlphaSettings

    ledger = EvaluationLedger(tmp_path / "eval.db")
    # Insert 60 valid rows so sample count is not the blocker
    for i in range(60):
        p = json.dumps({"fill_id": f"v{i}", "oms_fill": True, "fee_usdt": 0.0,
                        "mode": "testnet", "outcome_id": f"out-v{i}", "success": True})
        ts = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(ledger.db_path) as conn:
            conn.execute(
                "INSERT INTO evaluation_entries"
                " (trace_id,symbol,kind,regime,payload,created_at) VALUES (?,?,?,?,?,?)",
                (f"v{i}", "BTC/USDT", "live_alpha", "", p, ts),
            )

    settings = AlphaSettings()
    settings.min_live_samples = 1
    settings.soak_days_target = 0

    result = evaluate_ops_gate_phased(
        ledger, settings,
        emergency_active=False,
        capital_configured=False,  # NOT configured
        phase=2,
    )
    assert result.verdict == "no_go"
    assert "capital" in result.reason.lower()


def test_ops_gate_phase2_passes_when_capital_configured(tmp_path):
    import sqlite3, json
    from datetime import datetime, timezone
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.layer7_evolution.alpha.ops_gate import evaluate_ops_gate_phased
    from sigforge.core.config.settings import AlphaSettings

    ledger = EvaluationLedger(tmp_path / "eval.db")
    for i in range(60):
        p = json.dumps({"fill_id": f"v{i}", "oms_fill": True, "fee_usdt": 0.0,
                        "mode": "testnet", "outcome_id": f"out-v{i}", "success": True})
        ts = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(ledger.db_path) as conn:
            conn.execute(
                "INSERT INTO evaluation_entries"
                " (trace_id,symbol,kind,regime,payload,created_at) VALUES (?,?,?,?,?,?)",
                (f"v{i}", "BTC/USDT", "live_alpha", "", p, ts),
            )

    settings = AlphaSettings()
    settings.min_live_samples = 1
    settings.soak_days_target = 0

    result = evaluate_ops_gate_phased(
        ledger, settings,
        emergency_active=False,
        capital_configured=True,  # configured
        phase=2,
    )
    # Should pass all hard checks (valid >= 50, soak = 0 target, capital OK)
    assert result.verdict == "go"
