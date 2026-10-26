from __future__ import annotations

from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_scenario.schema import ScenarioForecast


def compute_dual_brain(
    forecast: Forecast | None,
    scenario: ScenarioForecast | None,
    *,
    threshold: float = 0.2,
) -> dict:
    """Detect forecast layer temporal vs scenario layer narrative divergence."""
    if forecast is None or scenario is None:
        return {
            "divergent": False,
            "model_divergence": 0.0,
            "note": "",
            "vs_baseline": None,
        }

    l2_up = forecast.direction_prob if forecast.direction_prob is not None else (
        0.6 if forecast.trend == "up" else 0.4 if forecast.trend == "down" else 0.5
    )
    l35_up = scenario.scenario_bull_prob
    divergence = abs(l2_up - l35_up)

    l2_bullish = l2_up >= 0.55
    l2_bearish = l2_up <= 0.45
    s_bullish = l35_up >= 0.55
    s_bearish = l35_up <= 0.45
    divergent = divergence >= threshold and (
        (l2_bullish and s_bearish) or (l2_bearish and s_bullish)
    )

    note = ""
    if divergent:
        note = (
            f"⚠️ 双脑分歧：时序 P(up)={l2_up:.0%} vs 情景 P(bull)={l35_up:.0%} "
            f"(Δ={divergence:.0%})"
        )

    vs_baseline = None
    if forecast.forecast_return is not None:
        vs_baseline = abs(forecast.forecast_return) > 0.001

    return {
        "divergent": divergent,
        "model_divergence": divergence,
        "note": note,
        "vs_baseline": vs_baseline,
        "l2_up": l2_up,
        "scenario_bull_prob": l35_up,
    }
