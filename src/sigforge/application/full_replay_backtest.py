from __future__ import annotations

from dataclasses import dataclass, field

from sigforge.layer1_data.derivative_history import snapshot_with_derivatives
from sigforge.application.replay_backtest import ReplayBacktestService, ReplayPoint, _replay_aligned
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer3_scenario.engine import ScenarioEngine
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator


@dataclass
class FullReplayPoint(ReplayPoint):
    research_sentiment: float | None = None
    scenario_bull_prob: float | None = None
    dual_brain_divergent: bool | None = None


@dataclass
class FullReplayBacktestResult:
    symbol: str
    horizon: int
    evaluated: int
    aligned: int
    alignment_rate: float | None
    l3_enabled: bool = True
    points: list[FullReplayPoint] = field(default_factory=list)


class FullReplayBacktestService(ReplayBacktestService):
    """Walk historical bars through L2 → L3 → L3.5 → L4."""

    def __init__(
        self,
        forecast_engine: ForecastEngine,
        orchestrator: DecisionOrchestrator,
        research_engine: ResearchEngine,
        *,
        scenario_engine: ScenarioEngine | None = None,
    ) -> None:
        super().__init__(forecast_engine, orchestrator)
        self._research = research_engine
        self._scenario = scenario_engine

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
    ) -> FullReplayBacktestResult:
        points: list[FullReplayPoint] = []
        if len(bars) < min_bars + horizon:
            return FullReplayBacktestResult(symbol, horizon, 0, 0, None)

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
            research = await self._research.research(symbol, snapshot, publish=False)
            scenario = None
            if self._scenario is not None:
                scenario = await self._scenario.simulate(symbol, snapshot)

            state, _ = await self._decision.analyze(
                symbol,
                snapshot,
                forecast,
                research,
                scenario,
                publish=False,
            )
            debate = state.get("debate")
            decision = state.get("decision")
            action = decision.action if decision else "hold"
            bias = debate.bias if debate else "neutral"
            aligned = _replay_aligned(bias, action, actual_return)
            dual = state.get("dual_brain") or {}

            points.append(
                FullReplayPoint(
                    bar_index=i,
                    decision_action=action,
                    debate_bias=bias,
                    actual_return=actual_return,
                    aligned=aligned,
                    research_sentiment=research.sentiment_score,
                    scenario_bull_prob=scenario.scenario_bull_prob if scenario else None,
                    dual_brain_divergent=dual.get("divergent"),
                )
            )

        evaluated = len(points)
        hits = sum(1 for p in points if p.aligned)
        return FullReplayBacktestResult(
            symbol=symbol,
            horizon=horizon,
            evaluated=evaluated,
            aligned=hits,
            alignment_rate=(hits / evaluated) if evaluated else None,
            l3_enabled=True,
            points=points,
        )
