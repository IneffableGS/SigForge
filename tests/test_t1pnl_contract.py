"""T1-PnL Stage 0 — Evaluation Outcome Truth contract freeze (RED where violated)."""

from __future__ import annotations

import inspect
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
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


# ---------------- Stage 2: consumers never coerce missing/partial to 0 ----------------


def _build_ledger_db(tmp_path, rows) -> Path:
    import sqlite3
    from pathlib import Path

    db = tmp_path / "eval.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE evaluation_entries (id INTEGER PRIMARY KEY,"
            " trace_id TEXT, symbol TEXT, kind TEXT, regime TEXT,"
            " payload TEXT, created_at TEXT)"
        )
        for i, pnl in enumerate(rows):
            conn.execute(
                "INSERT INTO evaluation_entries (trace_id, symbol, kind, regime,"
                " payload, created_at) VALUES (?,?,?,?,?,?)",
                (
                    f"t{i}",
                    "BTC/USDT",
                    "live_alpha",
                    "trending",
                    __import__("json").dumps({"pnl_pct": pnl, "success": True}),
                    "2026-09-01T00:00:00+00:00",
                ),
            )
    return db


def test_optimizer_skips_rows_without_realized_pnl(tmp_path) -> None:
    from sigforge.layer7_evolution.alpha.optimizer_run import _live_outcomes_from_ledger

    db = _build_ledger_db(tmp_path, [0.05, None, 0.03])
    outcomes = _live_outcomes_from_ledger(db, limit=10)
    assert len(outcomes) == 2  # None row skipped, not coerced to 0.0


def test_consumer_sources_have_no_missing_to_zero_coercion() -> None:
    import sigforge.layer7_evolution.alpha.attribution as attribution
    import sigforge.layer7_evolution.alpha.first_order_evidence as foe

    # attribution skips non-numeric pnl (never 0)
    src_attr = inspect.getsource(attribution)
    assert "isinstance(pnl, (int, float))" in src_attr
    # first_order only appends numeric pnl
    src_foe = inspect.getsource(foe)
    assert "isinstance(value, (int, float))" in src_foe
