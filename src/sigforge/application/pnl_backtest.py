from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median

from sigforge.application.replay_backtest import ReplayBacktestService, _replay_aligned
from sigforge.layer1_data.walk_windows import iter_walk_windows
from sigforge.layer2_forecast.training.derivative_history import snapshot_with_derivatives
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.contracts.risk_metrics import sharpe
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer3_scenario.engine import ScenarioEngine
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator


@dataclass
class PnlTrade:
    bar_index: int
    action: str
    gross_return_pct: float
    net_return_pct: float
    capital_after: float


@dataclass
class PnlBacktestResult:
    symbol: str
    horizon: int
    trades: int
    wins: int
    win_rate: float
    initial_capital: float
    final_capital: float
    total_return_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float | None
    fee_bps: float
    slippage_bps: float
    alignment_rate: float | None
    l3_enabled: bool = False
    equity_curve: list[float] = field(default_factory=list)
    trade_log: list[PnlTrade] = field(default_factory=list)


class PnlBacktestService(ReplayBacktestService):
    """Forecast-to-decision layers historical replay with fees, slippage, and equity curve."""

    async def run(
        self,
        symbol: str,
        bars: list[OHLCVBar],
        *,
        horizon: int = 6,
        min_bars: int = 40,
        step: int = 10,
        fee_bps: float = 4.0,
        slippage_bps: float = 2.0,
        initial_capital: float = 10_000.0,
        forecast_engine: ForecastEngine | None = None,
        orchestrator: DecisionOrchestrator | None = None,
        full_pipeline: bool = False,
        research_engine: ResearchEngine | None = None,
        scenario_engine: ScenarioEngine | None = None,
        funding_aligned: list[float] | None = None,
        oi_aligned: list[float] | None = None,
    ) -> PnlBacktestResult:
        if step < horizon:
            # Each step compounds a `horizon`-bar return; a shorter step would
            # count the overlapping bars more than once.
            raise ValueError(
                f"PNL_BACKTEST_OVERLAPPING_WINDOWS: step={step} < horizon={horizon}"
            )
        engine = forecast_engine or self._forecast
        decision = orchestrator or self._decision

        equity = initial_capital
        equity_curve = [equity]
        trade_log: list[PnlTrade] = []
        wins = 0
        aligned_hits = 0
        evaluated = 0
        round_trip_cost = (fee_bps + slippage_bps) * 2 / 10_000

        if len(bars) < min_bars + horizon:
            return PnlBacktestResult(
                symbol=symbol,
                horizon=horizon,
                trades=0,
                wins=0,
                win_rate=0.0,
                initial_capital=initial_capital,
                final_capital=initial_capital,
                total_return_pct=0.0,
                max_drawdown_pct=0.0,
                sharpe_ratio=None,
                fee_bps=fee_bps,
                slippage_bps=slippage_bps,
                alignment_rate=None,
                equity_curve=equity_curve,
            )

        # One return per decision step (0.0 when flat), the series the Sharpe is computed on.
        step_returns: list[float] = []

        for walk in iter_walk_windows(bars, min_bars=min_bars, horizon=horizon, step=step):
            snapshot = snapshot_with_derivatives(
                symbol,
                walk.window,
                funding_full=funding_aligned,
                oi_full=oi_aligned,
            )
            forecast = await engine.forecast(symbol, snapshot, horizon=horizon, publish=False)
            if full_pipeline and research_engine is not None:
                # No RAG: memory has no as-of filter, so later documents would leak into the replay.
                research = await research_engine.research(
                    symbol, snapshot, publish=False, use_rag=False
                )
                scenario = None
                if scenario_engine is not None:
                    scenario = await scenario_engine.simulate(symbol, snapshot)
                state, _ = await decision.analyze(
                    symbol,
                    snapshot,
                    forecast,
                    research,
                    scenario,
                    publish=False,
                )
            else:
                state, _ = await decision.analyze(symbol, snapshot, forecast, publish=False)
            debate = state.get("debate")
            decision_obj = state.get("decision")
            action = decision_obj.action if decision_obj else "hold"
            bias = debate.bias if debate else "neutral"

            aligned = _replay_aligned(bias, action, walk.actual_return)
            evaluated += 1
            aligned_hits += int(aligned)

            gross = _position_return(action, bias, walk.actual_return)
            if gross == 0.0:
                step_returns.append(0.0)
            else:
                net = gross - round_trip_cost
                equity *= 1.0 + net
                step_returns.append(net)
                if net > 0:
                    wins += 1
                trade_log.append(
                    PnlTrade(
                        bar_index=walk.bar_index,
                        action=action,
                        gross_return_pct=gross * 100,
                        net_return_pct=net * 100,
                        capital_after=equity,
                    )
                )
            equity_curve.append(equity)

        trades = len(trade_log)
        total_return = ((equity / initial_capital) - 1.0) * 100 if initial_capital else 0.0
        return PnlBacktestResult(
            symbol=symbol,
            horizon=horizon,
            trades=trades,
            wins=wins,
            win_rate=(wins / trades) if trades else 0.0,
            initial_capital=initial_capital,
            final_capital=equity,
            total_return_pct=total_return,
            max_drawdown_pct=_max_drawdown_pct(equity_curve),
            sharpe_ratio=_sharpe(step_returns, bars=bars, step=step),
            fee_bps=fee_bps,
            slippage_bps=slippage_bps,
            alignment_rate=(aligned_hits / evaluated) if evaluated else None,
            l3_enabled=full_pipeline and research_engine is not None,
            equity_curve=equity_curve,
            trade_log=trade_log,
        )


_MS_PER_YEAR = 365 * 24 * 3_600_000


def _position_return(action: str, bias: str, actual_return: float) -> float:
    if action in {"open_long", "add"} or bias == "long":
        return actual_return
    if action in {"open_short"} or bias == "short":
        return -actual_return
    return 0.0


def _max_drawdown_pct(curve: list[float]) -> float:
    if len(curve) < 2:
        return 0.0
    peak = curve[0]
    max_dd = 0.0
    for value in curve:
        peak = max(peak, value)
        if peak > 0:
            dd = (peak - value) / peak
            max_dd = max(max_dd, dd)
    return max_dd * 100


def _sharpe(step_returns: list[float], *, bars: list[OHLCVBar], step: int) -> float | None:
    """Annualized Sharpe of the per-step return series (365-day crypto calendar).

    None when the bar spacing cannot be measured: an unannualized number would
    not be comparable across timeframes.
    """
    spacing = [b.timestamp - a.timestamp for a, b in zip(bars, bars[1:])]
    bar_ms = median(spacing) if spacing else 0
    if bar_ms <= 0:
        return None
    periods_per_year = _MS_PER_YEAR / (bar_ms * step)
    return sharpe(step_returns, periods_per_year=periods_per_year)
