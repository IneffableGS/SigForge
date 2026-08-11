"""Regression coverage for the _backtest_derivative_series naming fix.

The helper is defined as ``backtest_derivative_series`` in
``sigforge.cli.forecast``; earlier call sites referenced a non-existent
underscore-prefixed name, which would raise NameError (CLI) / ImportError
(``POST /forecast/walkforward``). These tests pin the resolved import/call
paths.
"""

from __future__ import annotations

from types import SimpleNamespace


def test_backtest_derivative_series_importable():
    from sigforge.cli.forecast import backtest_derivative_series

    assert callable(backtest_derivative_series)


async def test_walkforward_forecast_resolves_helper_import(monkeypatch):
    from sigforge.application import forecast_api
    from sigforge.application.forecast_api import walkforward_forecast

    class FakeHub:
        def __init__(self) -> None:
            self.calls = 0

        async def get_snapshot(self, *_args, **_kwargs):
            self.calls += 1
            return SimpleNamespace(ohlcv=[])

    class FakeResult:
        symbol = "BTC/USDT"
        horizon = 12
        evaluated = 0
        direction_accuracy = 0.0
        mae_return_pct = 0.0
        per_model = {}

    class FakeWalkForward:
        def __init__(self, _engine) -> None:
            pass

        async def run(self, *_args, **_kwargs):
            return FakeResult()

    monkeypatch.setattr(forecast_api, "ForecastWalkForward", FakeWalkForward)
    hub = FakeHub()
    app = SimpleNamespace(
        hub=hub,
        settings=SimpleNamespace(
            min_ohlcv_bars=10,
            forecast=SimpleNamespace(
                prediction=SimpleNamespace(
                    feature_set="technical",
                    fetch_funding_history=False,
                )
            ),
        ),
        data_dir=None,
        forecast_engine=None,
    )
    out = await walkforward_forecast(app, "BTC/USDT", horizon=12, bars_limit=10)
    assert hub.calls == 1
    assert out["symbol"] == "BTC/USDT"
    assert out["per_model"] == {}
