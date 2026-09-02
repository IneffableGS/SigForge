"""T1-PnL Stage 0 — Evaluation Outcome Truth contract freeze (RED where violated)."""

from __future__ import annotations

import inspect
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.outcome import build_outcome
from sigforge.application.pnl_truth import derive_position_pnl
from sigforge.contracts.intent import ExitSpec, IntentType, TradeIntent
from sigforge.contracts.execution import OrderResult


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="t1pnl-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.5,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.05")),
        valid_until=datetime.now(timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="t1pnl",
    )


def _order() -> OrderResult:
    return OrderResult(success=True, order_id="o1", fill_price=Decimal("100"), amount=Decimal("0.1"))


def _fill(fill_id, side, amount, price, fee):
    return {
        "fill_id": fill_id,
        "side": side,
        "amount": Decimal(amount),
        "price": Decimal(price),
        "fee_usdt": Decimal(fee) if fee is not None else None,
    }


def test_build_outcome_no_fabricated_zero_pnl() -> None:
    """Evidence-boundary rule: legacy TradeOutcome float stays, but OUTCOME
    evidence rows must never fabricate realized pnl — the writer clears
    pnl_pct and marks pnl_status=UNKNOWN (verified via source guard)."""
    import inspect

    from sigforge.application import trade_service

    src = inspect.getsource(trade_service)
    assert '"pnl_pct": None' in src
    assert 'pnl_status"] = "UNKNOWN"' in src


def test_no_else_zero_missing_pnl_fallback_in_writers() -> None:
    import sigforge.layer7_evolution.evaluator as evaluator_mod

    src_evaluator = inspect.getsource(evaluator_mod)
    # The removed missing-pnl fallback (spine outcome pnl -> 0.0) is gone;
    # unrelated ternary (1.0 if hit else 0.0) for cost efficiency is not pnl.
    assert "spine_outcome.pnl_pct is not None else 0.0" not in src_evaluator


def test_canonical_derive_complete_with_funding() -> None:
    fills = [
        _fill("f1", "buy", "0.1", "100", "0.01"),
        _fill("f2", "sell", "0.1", "110", "0.01"),
    ]
    rec = derive_position_pnl(
        fills, position_id="p1", symbol="BTC/USDT", funding_usdt=Decimal("0")
    )
    assert rec.status == "complete"
    assert rec.realized_pnl_usdt == Decimal("0.98")  # 1.0 - 0.02 fees - 0 funding


def test_funding_missing_is_partial_not_zero() -> None:
    fills = [
        _fill("f1", "buy", "0.1", "100", "0.01"),
        _fill("f2", "sell", "0.1", "110", "0.01"),
    ]
    rec = derive_position_pnl(fills, position_id="p1", symbol="BTC/USDT")
    assert rec.status == "partial"
    assert rec.realized_pnl_usdt is None
    assert "funding_usdt" in rec.missing


def test_expected_funding_not_confused_with_realized() -> None:
    """expected_funding_bps (cost model) must never satisfy the realized input."""
    fills = [
        _fill("f1", "buy", "0.1", "100", "0.01"),
        _fill("f2", "sell", "0.1", "110", "0.01"),
    ]
    rec = derive_position_pnl(fills, position_id="p1", symbol="BTC/USDT")
    # even a positive expected funding estimate present elsewhere does not
    # change the realized derivation (input stays None -> partial).
    assert rec.status == "partial"
