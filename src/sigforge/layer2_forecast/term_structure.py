from __future__ import annotations

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.schema import Forecast, HorizonSlice


async def build_term_structure(
    engine: ForecastEngine,
    symbol: str,
    snapshot: MarketSnapshot,
    *,
    horizons: list[int],
    primary_horizon: int | None = None,
    models: list[str] | None = None,
    trace_id: str | None = None,
    publish: bool = False,
) -> Forecast:
    if not horizons:
        raise ValueError("horizons must not be empty")

    slices: list[HorizonSlice] = []
    forecasts: list[Forecast] = []
    for horizon in sorted(set(horizons)):
        fc = await engine.forecast(
            symbol,
            snapshot,
            horizon=horizon,
            models=models,
            publish=False,
        )
        forecasts.append(fc)
        slices.append(
            HorizonSlice(
                horizon=horizon,
                trend=fc.trend,
                direction_prob=fc.direction_prob,
                forecast_return=fc.forecast_return,
                confidence=fc.confidence,
            )
        )

    primary = primary_horizon or horizons[len(horizons) // 2]
    base = next((f for f in forecasts if f.horizon == primary), forecasts[0])
    consistency = compute_term_consistency(slices)

    return base.model_copy(
        update={
            "term_structure": slices,
            "term_consistency": consistency,
        }
    )


def compute_term_consistency(slices: list[HorizonSlice]) -> float:
    if len(slices) < 2:
        return 1.0

    trend_votes = {"up": 0, "down": 0, "flat": 0}
    probs: list[float] = []
    for sl in slices:
        trend_votes[sl.trend] += 1
        if sl.direction_prob is not None:
            probs.append(sl.direction_prob)

    dominant = max(trend_votes.values())
    trend_agreement = dominant / len(slices)

    prob_agreement = 1.0
    if len(probs) >= 2:
        mean = sum(probs) / len(probs)
        variance = sum((p - mean) ** 2 for p in probs) / len(probs)
        prob_agreement = max(0.0, 1.0 - variance * 4)

    return max(min(0.6 * trend_agreement + 0.4 * prob_agreement, 1.0), 0.0)
