"""StrategyPort — strategy emits TradeIntent only.

Implementations must not depend on OMS, Exchange adapters, or Repository writers.
Freqtrade is excluded from the MVP StrategyPort surface.

Status (2026-08-07): EXPERIMENTAL / BACKTEST TRACK. The only consumer is
BacktestSpineRunner (backtest-only), gated by ``execution.strategy_port_v0``
(default OFF in all shipped configs). Production execution does NOT route
through StrategyPort: the production path is
decision layer DecisionOrchestrator -> TradeIntent -> pipeline.propose.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.trading_context import TradingContext


@runtime_checkable
class StrategyPort(Protocol):
    """Single tradeable outlet from strategy / supervisor into the spine."""

    def propose(
        self,
        snapshot: Any,  # market snapshot (layer1) passed through; contracts stays layer-free
        context: TradingContext,
    ) -> TradeIntent | None:
        """Return a TradeIntent candidate, or None to skip."""
        ...
