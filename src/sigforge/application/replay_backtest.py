from __future__ import annotations

from dataclasses import dataclass, field

from sigforge.layer1_data.derivative_history import snapshot_with_derivatives
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator


@dataclass
class ReplayPoint:
    bar_index: int
    decision_action: str
    debate_bias: str
    actual_return: float
    aligned: bool


@dataclass
class ReplayBacktestResult:
    symbol: str
    horizon: int
    evaluated: int
    aligned: int
    alignment_rate: float | None
    points: list[ReplayPoint] = field(default_factory=list)


class ReplayBacktestService:
    """Walk historical bars through L2+L4 (no L5 execution)."""

    def __init__(
        self,
        forecast_engine: ForecastEngine,
        orchestrator: DecisionOrchestrator,
    ) -> None:
        self._forecast = forecast_engine
        self._decision = orchestrator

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
    ) -> ReplayBacktestResult:
        points: list[ReplayPoint] = []
        if len(bars) < min_bars + horizon:
            return ReplayBacktestResult(symbol, horizon, 0, 0, None)

        for i in range(min_bars, len(bars) - horizon, step):
            window = bars[: i + 1]
            entry = window[-1].close
            exit_price = bars[i + horizon].close
            if entry <= 0:
                continue
            actual_return = (exit_price - entry) / entry
            snapshot = snapshot_with_derivatives(
                symbol,
                window,
                funding_full=funding_aligned,
                oi_full=oi_aligned,
            )
            forecast = await self._forecast.forecast(symbol, snapshot, horizon=horizon, publish=False)
            state, _ = await self._decision.analyze(
                symbol,
                snapshot,
                forecast,
                publish=False,
            )
            debate = state.get("debate")
            decision = state.get("decision")
            action = decision.action if decision else "hold"
            bias = debate.bias if debate else "neutral"
            aligned = _replay_aligned(bias, action, actual_return)
            points.append(
                ReplayPoint(
                    bar_index=i,
                    decision_action=action,
                    debate_bias=bias,
                    actual_return=actual_return,
                    aligned=aligned,
                )
            )

        evaluated = len(points)
        hits = sum(1 for p in points if p.aligned)
        return ReplayBacktestResult(
            symbol=symbol,
            horizon=horizon,
            evaluated=evaluated,
            aligned=hits,
            alignment_rate=(hits / evaluated) if evaluated else None,
            points=points,
        )


def _replay_aligned(bias: str, action: str, actual_return: float) -> bool:
    if action in {"open_long", "add"} or bias == "long":
        return actual_return > 0.001
    if action in {"open_short", "close", "reduce"} or bias == "short":
        return actual_return < -0.001
    return abs(actual_return) <= 0.003
