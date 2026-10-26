"""Derivative series aligned to backtest bars (shared by the CLI and forecast_api)."""

from __future__ import annotations


async def backtest_derivative_series(app, symbol: str, bars) -> tuple[list[float] | None, list[float] | None]:
    from sigforge.application.factory import _feature_store_for
    from sigforge.layer2_forecast.training.derivative_history import prepare_backtest_derivatives

    pred = app.settings.forecast.prediction if app.settings else None
    if not pred or pred.feature_set != "extended" or not pred.fetch_funding_history:
        return None, None
    timeframe = app.settings.default_timeframe if app.settings else "1h"
    feature_store = _feature_store_for(app.settings, app.data_dir) if app.settings else None
    return await prepare_backtest_derivatives(
        symbol,
        bars,
        timeframe=timeframe,
        fetch=True,
        feature_store=feature_store,
    )
