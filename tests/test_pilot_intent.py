"""P1: pilot TradeIntent construction + validation (unit)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import IntentType
from sigforge.contracts.intent_source import IntentSource
from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.intent import (
    PilotIntentError,
    build_pilot_intent,
    validate_pilot_intent,
)


def _config(**overrides) -> PilotConfig:
    return PilotConfig.for_phase(PilotPhase.P3_MAINNET_50, **overrides)


def test_build_long_intent_human_source():
    cfg = _config()
    intent = build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
        notional_target_usdt=Decimal("10"),
    )
    assert intent.intent_type == IntentType.OPEN_LONG
    assert intent.intent_source == IntentSource.HUMAN
    assert intent.alpha_ref is None
    assert intent.prediction_ref is None
    assert intent.signal_ref is None
    assert intent.leverage == 1
    assert intent.entry is not None
    assert intent.entry.risk_budget_pct is not None
    assert intent.strategy_source == {"pilot": True, "phase": "p3_mainnet_50"}


def test_fixed_notional_preserved_in_intent():
    """The absolute requested notional must survive intent construction."""
    cfg = _config()
    intent = build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
        notional_target_usdt=Decimal("5.6"),
    )
    assert intent.entry is not None
    assert intent.entry.notional_usdt == Decimal("5.6")
    # consistent with the equity-pct expression
    assert intent.entry.size_pct_equity == Decimal("0.028")


def test_build_short_intent():
    cfg = _config(side="short")
    intent = build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="short",
        equity_usdt=Decimal("200"),
    )
    assert intent.intent_type == IntentType.OPEN_SHORT


def test_notional_never_exceeds_cap():
    cfg = _config()
    intent = build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("300"),
        notional_target_usdt=Decimal("500"),
    )
    notional = Decimal("300") * intent.entry.size_pct_equity
    assert notional <= cfg.notional_cap_usdt
    assert intent.entry.size_pct_equity == Decimal("0.10")


def test_notional_cap_rejected_when_unavoidable():
    cfg = _config(notional_cap_usdt=Decimal("1"))
    with pytest.raises(PilotIntentError):
        build_pilot_intent(
            cfg,
            symbol="SOL/USDT",
            side="long",
            equity_usdt=Decimal("200"),
        )


def test_symbol_enforcement():
    cfg = _config()
    with pytest.raises(PilotIntentError):
        build_pilot_intent(
            cfg,
            symbol="DOGE/USDT",
            side="long",
            equity_usdt=Decimal("200"),
        )


def test_leverage_enforcement():
    cfg = _config()
    with pytest.raises(PilotIntentError):
        build_pilot_intent(
            cfg,
            symbol="SOL/USDT",
            side="long",
            equity_usdt=Decimal("200"),
            leverage=5,
        )


def test_side_enforcement():
    cfg = _config()
    with pytest.raises(PilotIntentError):
        build_pilot_intent(
            cfg,
            symbol="SOL/USDT",
            side="flat",
            equity_usdt=Decimal("200"),
        )


def test_validate_rejects_non_human_source():
    cfg = _config()
    intent = build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    tampered = intent.model_copy(
        update={"intent_source": IntentSource.SIGNAL}
    )
    reasons = validate_pilot_intent(tampered, cfg)
    assert any("HUMAN" in r for r in reasons)


def test_validate_rejects_alpha_ref():
    cfg = _config()
    intent = build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    tampered = intent.model_copy(update={"alpha_ref": "alpha-1"})
    reasons = validate_pilot_intent(tampered, cfg)
    assert any("alpha" in r.lower() for r in reasons)


def test_validate_rejects_non_pilot_strategy_source():
    cfg = _config()
    intent = build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    tampered = intent.model_copy(
        update={"strategy_source": {"pilot": False, "phase": "p3_mainnet_50"}}
    )
    reasons = validate_pilot_intent(tampered, cfg)
    assert any("pilot" in r.lower() for r in reasons)


def test_validate_rejects_missing_risk_budget():
    cfg = _config()
    intent = build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    entry = intent.entry.model_copy(update={"risk_budget_pct": None})
    tampered = intent.model_copy(update={"entry": entry})
    reasons = validate_pilot_intent(tampered, cfg)
    assert any("risk" in r.lower() for r in reasons)


def test_validate_clean_intent_has_no_reasons():
    cfg = _config()
    intent = build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    assert validate_pilot_intent(intent, cfg) == []


def test_valid_until_default_in_future():
    cfg = _config()
    intent = build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    assert intent.valid_until > datetime.now(timezone.utc)
