from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from sigforge.application.replay_backtest import ReplayBacktestService, _replay_aligned
from sigforge.layer1_data.walk_windows import iter_walk_windows
from sigforge.layer2_forecast.training.derivative_history import snapshot_with_derivatives
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer5_execution.pipeline import ExecutionPipeline


@dataclass
class ExecutionBacktestPoint:
    bar_index: int
    decision_action: str
    debate_bias: str
    intent_type: str | None
    risk_passed: bool
    executed: bool
    risk_reason: str
    actual_return: float
    aligned: bool


@dataclass
class ExecutionBacktestResult:
    symbol: str
    horizon: int
    evaluated: int
    aligned: int
    alignment_rate: float | None
    intents: int
    risk_approved: int
    risk_rejected: int
    executed: int
    final_balance: float
    initial_balance: float
    points: list[ExecutionBacktestPoint] = field(default_factory=list)


class ExecutionBacktestService(ReplayBacktestService):
    """Historical replay through forecast-to-decision layers → execution layer proposal (FakeExchange + risk engine)."""

    def __init__(
        self,
        forecast_engine: ForecastEngine,
        orchestrator: DecisionOrchestrator,
        pipeline: ExecutionPipeline,
    ) -> None:
        super().__init__(forecast_engine, orchestrator)
        self._pipeline = pipeline

    async def run(
        self,
        symbol: str,
        bars: list[OHLCVBar],
        *,
        horizon: int = 6,
        min_bars: int = 40,
        step: int = 10,
        funding_aligned: list[float] | None = None,
        oi_aligned: list[float] | None = None,
    ) -> ExecutionBacktestResult:
        points: list[ExecutionBacktestPoint] = []
        if len(bars) < min_bars + horizon:
            return ExecutionBacktestResult(
                symbol=symbol,
                horizon=horizon,
                evaluated=0,
                aligned=0,
                alignment_rate=None,
                intents=0,
                risk_approved=0,
                risk_rejected=0,
                executed=0,
                final_balance=float(self._pipeline.exchange.fetch_balance_usdt()),
                initial_balance=float(self._pipeline.exchange.fetch_balance_usdt()),
            )

        initial_balance = float(self._pipeline.exchange.fetch_balance_usdt())
        intents = risk_approved = risk_rejected = executed = 0

        for walk in iter_walk_windows(bars, min_bars=min_bars, horizon=horizon, step=step):
            self._pipeline.exchange.set_price(symbol, Decimal(str(walk.entry)))
            snapshot = snapshot_with_derivatives(
                symbol,
                walk.window,
                funding_full=funding_aligned,
                oi_full=oi_aligned,
            )
            forecast = await self._forecast.forecast(
                symbol, snapshot, horizon=horizon, publish=False
            )
            state, intent = await self._decision.analyze(
                symbol, snapshot, forecast, publish=False
            )
            debate = state.get("debate")
            decision = state.get("decision")
            action = decision.action if decision else "hold"
            bias = debate.bias if debate else "neutral"
            aligned = _replay_aligned(bias, action, walk.actual_return)

            risk_passed = False
            did_execute = False
            risk_reason = ""
            intent_type = None
            if intent is not None:
                intents += 1
                intent_type = intent.intent_type.value
                proposal = self._pipeline.propose(intent)
                risk_passed = proposal.risk_passed
                if proposal.risk_passed:
                    risk_approved += 1
                else:
                    risk_rejected += 1
                    risk_reason = proposal.message or "; ".join(proposal.risk_reasons)
                if proposal.auto_result and proposal.auto_result.success:
                    executed += 1
                    did_execute = True

            points.append(
                ExecutionBacktestPoint(
                    bar_index=walk.bar_index,
                    decision_action=action,
                    debate_bias=bias,
                    intent_type=intent_type,
                    risk_passed=risk_passed,
                    executed=did_execute,
                    risk_reason=risk_reason,
                    actual_return=walk.actual_return,
                    aligned=aligned,
                )
            )

        evaluated = len(points)
        hits = sum(1 for p in points if p.aligned)
        return ExecutionBacktestResult(
            symbol=symbol,
            horizon=horizon,
            evaluated=evaluated,
            aligned=hits,
            alignment_rate=(hits / evaluated) if evaluated else None,
            intents=intents,
            risk_approved=risk_approved,
            risk_rejected=risk_rejected,
            executed=executed,
            final_balance=float(self._pipeline.exchange.fetch_balance_usdt()),
            initial_balance=initial_balance,
            points=points,
        )
