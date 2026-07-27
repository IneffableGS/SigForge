"""BacktestPort — full trade spine with Fake adapter (WP-09).

Same orchestration as Live:
  StrategyPort → RiskGuard.pre → Approval(sim) → PositionSizer → RiskGuard.post
  → OMS → FakeExchange → record_fill → Outcome

Legacy pnl-backtest / propose-only replay remain secondary and are not claimed
equivalent. Gated by ``execution.strategy_port_v0`` (default OFF).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sigforge.application.outcome import ensure_outcome_published
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.execution_quote import ExecutionQuote
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.strategy_port import StrategyPort
from sigforge.contracts.trading_context import TradingContext
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer5_execution.exchange.execution_quotes import (
    fetch_execution_quote,
    make_quote_id,
)
from sigforge.layer5_execution.pipeline import ExecutionPipeline


@dataclass(frozen=True, slots=True)
class BacktestSpineResult:
    intent: TradeIntent | None
    order: OrderResult | None
    filled: bool
    outcome_published: bool
    message: str = ""
    skipped: bool = False
    disclosure: object | None = None


class BacktestSpineRunner:
    """Thin full-spine runner — Adapter=Fake, Approval may be auto-confirmed."""

    def __init__(
        self,
        *,
        strategy: StrategyPort,
        pipeline: ExecutionPipeline,
        bus: Any | None = None,
        event_store: Any | None = None,
        decision_ledger: Any | None = None,
        settings: Any | None = None,
    ) -> None:
        self._strategy = strategy
        self._pipeline = pipeline
        self._bus = bus
        self._event_store = event_store
        self._decision_ledger = decision_ledger
        self._settings = settings

    def _flag_on(self) -> bool:
        execution = getattr(self._settings, "execution", None) if self._settings else None
        return bool(execution and getattr(execution, "strategy_port_v0", False))

    def _bind_context_and_quote(
        self,
        snapshot: MarketSnapshot,
        context: TradingContext,
    ) -> None:
        self._pipeline.trading_context = context
        price = None
        if snapshot.mark_price is not None:
            price = Decimal(str(snapshot.mark_price))
        elif snapshot.ohlcv:
            price = Decimal(str(snapshot.ohlcv[-1].close))
        if price is not None and hasattr(self._pipeline.exchange, "set_price"):
            self._pipeline.exchange.set_price(snapshot.symbol, price)

        # Historical bar → paper/sim ExecutionQuote (venue from TradingContext).
        ts = snapshot.captured_at
        if ts is not None:
            quote = ExecutionQuote(
                quote_id=make_quote_id(context.venue, snapshot.symbol, ts),
                symbol=snapshot.symbol,
                venue=context.venue,
                price=price if price is not None else Decimal("0"),
                mark_price=price,
                ts=ts,
                source=f"{context.venue}:bar",
                stale=False,
            )
        else:
            quote = fetch_execution_quote(
                self._pipeline.exchange,
                symbol=snapshot.symbol,
                venue=context.venue,
            )
        self._pipeline.execution_quote = quote

    async def run_once(
        self,
        snapshot: MarketSnapshot,
        context: TradingContext,
        *,
        regime: str = "backtest",
    ) -> BacktestSpineResult:
        if not self._flag_on():
            return BacktestSpineResult(
                intent=None,
                order=None,
                filled=False,
                outcome_published=False,
                message="strategy_port_v0 off — backtest spine skipped",
                skipped=True,
            )

        self._bind_context_and_quote(snapshot, context)
        intent = self._strategy.propose(snapshot, context)
        if intent is None:
            return BacktestSpineResult(
                intent=None,
                order=None,
                filled=False,
                outcome_published=False,
                message="strategy produced no intent",
            )

        corr = intent.correlation_id or intent.intent_id
        if intent.correlation_id is None:
            intent = intent.model_copy(update={"correlation_id": corr})

        proposal = self._pipeline.propose(intent, trace_id=corr)
        if not proposal.risk_passed:
            return BacktestSpineResult(
                intent=intent,
                order=None,
                filled=False,
                outcome_published=False,
                message=proposal.message or "risk rejected",
            )

        order: OrderResult | None = proposal.auto_result
        if order is None and proposal.approval is not None:
            # Approval(sim): auto-confirm pending for paper/backtest spine.
            order = self._pipeline.confirm_and_execute(
                proposal.approval.approval_id,
                trace_id=corr,
            )
        if order is None:
            return BacktestSpineResult(
                intent=intent,
                order=None,
                filled=False,
                outcome_published=False,
                message="no order result after propose/confirm",
            )

        filled = bool(order.success)
        outcome_published = False
        if filled and self._bus is not None:
            settings = self._settings
            pew_on = bool(
                settings
                and getattr(settings, "event", None)
                and settings.event.production_event_wiring_v1
            )
            if pew_on:
                lifecycle_on = bool(
                    settings
                    and getattr(settings, "execution", None)
                    and settings.execution.outcome_lifecycle_v0
                )
                await ensure_outcome_published(
                    self._bus,
                    corr,
                    intent,
                    order,
                    regime=regime,
                    event_envelope_v2=bool(
                        settings and settings.event.event_envelope_v2
                    ),
                    decision_ledger=self._decision_ledger,
                    event_store=self._event_store,
                    outcome_lifecycle_v0=lifecycle_on,
                )
                outcome_published = True

        return BacktestSpineResult(
            intent=intent,
            order=order,
            filled=filled,
            outcome_published=outcome_published,
            message=order.message if order else "",
        )


# BacktestPort alias — runner is the MVP BacktestPort surface.
BacktestPort = BacktestSpineRunner
