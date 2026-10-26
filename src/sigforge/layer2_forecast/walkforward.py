from __future__ import annotations

from dataclasses import dataclass, field

from sigforge.layer1_data.walk_windows import iter_walk_windows
from sigforge.layer2_forecast.training.derivative_history import snapshot_with_derivatives
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.contracts.risk_metrics import (
    sharpe as _sharpe,
    max_drawdown as _max_dd,
    calmar as _calmar,
)


@dataclass
class WalkForwardPoint:
    bar_index: int
    predicted_trend: str
    forecast_return: float
    actual_return: float
    direction_correct: bool
    model_id: str


@dataclass
class WalkForwardResult:
    symbol: str
    horizon: int
    evaluated: int
    direction_correct: int
    direction_accuracy: float | None
    mae_return_pct: float
    per_model: dict[str, dict] = field(default_factory=dict)
    baselines: dict[str, dict] = field(default_factory=dict)
    points: list[WalkForwardPoint] = field(default_factory=list)
    sharpe: float | None = None
    max_dd: float | None = None
    calmar: float | None = None


class ForecastWalkForward:
    """Replay forecast layer forecasts on historical OHLCV windows and score direction accuracy."""

    def __init__(self, engine: ForecastEngine) -> None:
        self._engine = engine

    async def run(
        self,
        symbol: str,
        bars: list[OHLCVBar],
        *,
        horizon: int = 12,
        min_bars: int = 40,
        step: int = 6,
        models: list[str] | None = None,
        funding_aligned: list[float] | None = None,
        oi_aligned: list[float] | None = None,
    ) -> WalkForwardResult:
        if len(bars) < min_bars + horizon:
            return WalkForwardResult(
                symbol=symbol,
                horizon=horizon,
                evaluated=0,
                direction_correct=0,
                direction_accuracy=None,
                mae_return_pct=0.0,
            )

        points: list[WalkForwardPoint] = []
        per_model: dict[str, dict[str, float | int]] = {}
        baseline_momentum_correct = 0
        baseline_buyhold_correct = 0
        baseline_steps = 0

        for walk in iter_walk_windows(bars, min_bars=min_bars, horizon=horizon, step=step):
            actual_return = walk.actual_return

            mom_trend = _momentum_trend(walk.window, horizon)
            if _direction_match(mom_trend, actual_return):
                baseline_momentum_correct += 1
            if actual_return > 0.001:
                baseline_buyhold_correct += 1
            baseline_steps += 1

            snapshot = snapshot_with_derivatives(
                symbol,
                walk.window,
                funding_full=funding_aligned,
                oi_full=oi_aligned,
            )
            forecast = await self._engine.forecast(
                symbol,
                snapshot,
                horizon=horizon,
                models=models,
                publish=False,
            )

            for model_id, payload in forecast.model_ensemble.items():
                trend = payload.get("trend", "flat")
                f_ret = float(payload.get("forecast_return", 0.0))
                correct = _direction_match(trend, actual_return)
                stats = per_model.setdefault(
                    model_id,
                    {"evaluated": 0, "correct": 0, "mae_sum": 0.0},
                )
                stats["evaluated"] = int(stats["evaluated"]) + 1
                stats["correct"] = int(stats["correct"]) + (1 if correct else 0)
                stats["mae_sum"] = float(stats["mae_sum"]) + abs(actual_return - f_ret) * 100
                points.append(
                    WalkForwardPoint(
                        bar_index=walk.bar_index,
                        predicted_trend=trend,
                        forecast_return=f_ret,
                        actual_return=actual_return,
                        direction_correct=correct,
                        model_id=model_id,
                    )
                )

        evaluated = len(points)
        correct = sum(1 for p in points if p.direction_correct)
        mae_sum = sum(abs(p.actual_return - p.forecast_return) for p in points)
        for mid, stats in per_model.items():
            ev = int(stats["evaluated"])
            stats["direction_accuracy"] = (int(stats["correct"]) / ev) if ev else None
            stats["mae_return_pct"] = (float(stats["mae_sum"]) / ev) if ev else 0.0

        baselines: dict[str, dict] = {}
        if baseline_steps:
            baselines["momentum"] = {
                "evaluated": baseline_steps,
                "correct": baseline_momentum_correct,
                "direction_accuracy": baseline_momentum_correct / baseline_steps,
            }
            baselines["buy_hold"] = {
                "evaluated": baseline_steps,
                "correct": baseline_buyhold_correct,
                "direction_accuracy": baseline_buyhold_correct / baseline_steps,
            }

        ordered: dict[int, float] = {}
        for p in points:
            ordered.setdefault(p.bar_index, p.actual_return)
        window_returns = [ordered[k] for k in sorted(ordered)]
        wf_sharpe = _sharpe(window_returns, periods_per_year=1) if len(window_returns) >= 2 else None
        wf_maxdd = _max_dd(window_returns) if window_returns else None
        ann_return = (sum(window_returns) / len(window_returns)) if window_returns else 0.0
        wf_calmar = _calmar(annualized_return=ann_return, max_dd=wf_maxdd) if wf_maxdd else None

        return WalkForwardResult(
            symbol=symbol,
            horizon=horizon,
            evaluated=evaluated,
            direction_correct=correct,
            direction_accuracy=(correct / evaluated) if evaluated else None,
            mae_return_pct=(mae_sum / evaluated * 100) if evaluated else 0.0,
            per_model=per_model,
            baselines=baselines,
            points=points,
            sharpe=wf_sharpe,
            max_dd=wf_maxdd,
            calmar=wf_calmar,
        )


def _momentum_trend(window: list[OHLCVBar], horizon: int) -> str:
    closes = [b.close for b in window]
    if len(closes) < 5:
        return "flat"
    lookback = min(20, len(closes) - 1)
    ret = (closes[-1] - closes[-lookback]) / closes[-lookback] if closes[-lookback] else 0.0
    scaled = ret * (horizon / lookback)
    if scaled > 0.002:
        return "up"
    if scaled < -0.002:
        return "down"
    return "flat"


def _direction_match(predicted_trend: str, actual_return: float) -> bool:
    if predicted_trend == "flat":
        return abs(actual_return) <= 0.001
    if predicted_trend == "up":
        return actual_return > 0.001
    if predicted_trend == "down":
        return actual_return < -0.001
    return False
