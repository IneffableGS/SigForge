"""Application venue gate: intent-level reject before proposal/confirm."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from types import SimpleNamespace

from sigforge.application.venue_gate import evaluate_intent_venue_gate


class _FakeExchange:
    def __init__(self, filters_by_symbol=None):
        self._filters = filters_by_symbol or {}

    def market_filters(self, symbol):
        if symbol not in self._filters:
            raise RuntimeError(f"no filters for {symbol}")
        return self._filters[symbol]

    def amount_to_precision(self, symbol, amount):
        step = Decimal("0.01")
        return (amount / step).to_integral_value(rounding="ROUND_FLOOR") * step


class _FakePipeline:
    def __init__(self, filters_by_symbol):
        self.exchange = _FakeExchange(filters_by_symbol)

    def _context(self, intent):
        return SimpleNamespace(
            equity_usdt=Decimal("120.0"), current_price=Decimal("76.12")
        )


class _FakeApp:
    def __init__(self, filters_by_symbol):
        self.mode = "live"
        self.pipeline = _FakePipeline(filters_by_symbol)


_SOL_FILTERS = {
    "SOL/USDT": {
        "min_qty": "0.01",
        "step_size": "0.01",
        "min_notional": "5",
    }
}


def _intent(size_pct):
    return SimpleNamespace(
        symbol="SOL/USDT",
        entry=SimpleNamespace(size_pct_equity=Decimal(size_pct)),
        leverage=1,
    )


def test_gate_blocks_sol_below_min_exec() -> None:
    app = _FakeApp(_SOL_FILTERS)
    gate = asyncio.run(
        evaluate_intent_venue_gate(app, _intent("0.0403"), dry_run=True)
    )
    assert gate is not None
    assert gate.blocked is True
    assert "SOL/USDT" in gate.message
    assert "below" in gate.message


def test_gate_allows_sol_above_min_exec() -> None:
    app = _FakeApp(_SOL_FILTERS)
    gate = asyncio.run(
        evaluate_intent_venue_gate(app, _intent("0.0600"), dry_run=False)
    )
    assert gate is None


def test_gate_skips_intent_without_entry() -> None:
    app = _FakeApp(_SOL_FILTERS)
    intent = SimpleNamespace(symbol="SOL/USDT", entry=None, leverage=1)
    gate = asyncio.run(evaluate_intent_venue_gate(app, intent))
    assert gate is None


def test_gate_is_live_only() -> None:
    app = _FakeApp(_SOL_FILTERS)
    app.mode = "paper"
    gate = asyncio.run(
        evaluate_intent_venue_gate(app, _intent("0.0403"), dry_run=False)
    )
    assert gate is None


def test_gate_skips_exchange_without_filters() -> None:
    class _NoFiltersPipeline:
        exchange = SimpleNamespace()

        def _context(self, intent):
            return SimpleNamespace(
                equity_usdt=Decimal("120.0"), current_price=Decimal("76.12")
            )

    app = _FakeApp(_SOL_FILTERS)
    app.mode = "live"
    app.pipeline = _NoFiltersPipeline()
    gate = asyncio.run(
        evaluate_intent_venue_gate(app, _intent("0.0403"), dry_run=False)
    )
    assert gate is None
