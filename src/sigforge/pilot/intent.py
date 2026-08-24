"""P1: deterministic pilot TradeIntent construction (HUMAN source only)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.pilot.context import PilotConfig


class PilotIntentError(ValueError):
    """Pilot intent contract violation (fail-closed)."""


_MIN_SIZE_PCT = Decimal("0.01")
_MAX_SIZE_PCT = Decimal("0.10")


def build_pilot_intent(
    config: PilotConfig,
    *,
    symbol: str,
    side: Literal["long", "short"],
    equity_usdt: Decimal,
    notional_target_usdt: Decimal | None = None,
    leverage: int = 1,
    valid_until: datetime | None = None,
) -> TradeIntent:
    """Construct a manually-triggered execution-test intent.

    Notional is derived from ``equity * size_pct * leverage`` and is strictly
    capped by ``config.notional_cap_usdt``. The pilot never references alpha
    or certification evidence.
    """
    if symbol not in config.allowed_symbols:
        raise PilotIntentError(f"symbol {symbol!r} not in pilot allowlist")
    if side not in {"long", "short"}:
        raise PilotIntentError(f"side {side!r} must be long|short")
    if leverage != 1:
        raise PilotIntentError(f"pilot leverage must be 1, got {leverage}")
    equity = Decimal(equity_usdt)
    if equity <= 0:
        raise PilotIntentError(f"equity must be > 0, got {equity}")
    cap = Decimal(config.notional_cap_usdt)
    target = Decimal(notional_target_usdt or config.default_notional_usdt)
    target = min(target, cap)
    size_pct_raw = target / equity
    size_pct = max(_MIN_SIZE_PCT, min(_MAX_SIZE_PCT, size_pct_raw))
    notional = equity * size_pct * Decimal(leverage)
    if notional > cap:
        raise PilotIntentError(
            f"notional {notional} exceeds pilot cap {cap} "
            "(cannot be expressed within 1%-10% equity bounds)"
        )
    stop = Decimal(config.stop_loss_pct)
    take = Decimal(config.take_profit_pct)
    # risk-budget sizing consistency: risk budget = stop * size fraction.
    risk_budget_pct = stop * size_pct
    intent_type = IntentType.OPEN_LONG if side == "long" else IntentType.OPEN_SHORT
    return TradeIntent(
        intent_id=f"pilot-{config.run_id}-{datetime.now(timezone.utc).strftime('%H%M%S%f')}",
        symbol=symbol,
        intent_type=intent_type,
        intent_source=IntentSource.HUMAN,
        confidence=0.5,
        entry=EntrySpec(
            type="market",
            size_pct_equity=size_pct,
            risk_budget_pct=risk_budget_pct,
            notional_usdt=notional,
        ),
        exit=ExitSpec(stop_loss_pct=stop, take_profit_pct=take),
        valid_until=valid_until or (datetime.now(timezone.utc) + timedelta(minutes=10)),
        agent_votes={},
        dissent=[],
        thesis_summary="LIVE_EXECUTION_PILOT manual execution test",
        leverage=leverage,
        margin_mode="isolated",
        strategy_source={"pilot": True, "phase": config.phase.value},
    )


def validate_pilot_intent(intent: TradeIntent, config: PilotConfig) -> list[str]:
    """Pilot-level structural validation; never replaces risk/safety gates."""
    reasons: list[str] = []
    if intent.intent_source != IntentSource.HUMAN:
        reasons.append(f"intent_source must be HUMAN, got {intent.intent_source!r}")
    if intent.leverage != 1:
        reasons.append(f"leverage must be 1, got {intent.leverage}")
    if intent.symbol not in config.allowed_symbols:
        reasons.append(f"symbol {intent.symbol!r} not in pilot allowlist")
    if intent.alpha_ref is not None:
        reasons.append("pilot intent must not carry alpha_ref")
    if intent.prediction_ref is not None:
        reasons.append("pilot intent must not carry prediction_ref")
    if intent.signal_ref is not None:
        reasons.append("pilot intent must not carry signal_ref")
    src = intent.strategy_source or {}
    if not bool(src.get("pilot")):
        reasons.append("strategy_source.pilot must be True")
    if intent.entry is None or intent.exit is None:
        reasons.append("pilot intent requires entry and exit")
    else:
        if intent.entry.risk_budget_pct is None:
            reasons.append("pilot intent entry requires risk_budget_pct")
    if intent.intent_type not in {IntentType.OPEN_LONG, IntentType.OPEN_SHORT}:
        reasons.append(
            f"pilot intent type must be OPEN_LONG|OPEN_SHORT, got {intent.intent_type!r}"
        )
    return reasons
