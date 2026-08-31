"""Sprint 1 S1-B: prediction v2 R/R fields must reach AlphaGate in production.

Production behavior proved:
- ``decision_pipeline.run_alpha_gate`` forwards ``expected_return`` and
  ``expected_drawdown`` (derived from the forecast) into ``AlphaGate.allow``.
- With ``rr_gate_enabled=False`` (the shipped default) the gate behavior is
  byte-identical to before: R/R fields are ignored.
- The public drawdown helper matches the adapter's quantile derivation.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.core.config.settings import AlphaSettings
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer7_evolution.alpha.gate import AlphaGate, AlphaGateResult


def _forecast(
    *,
    forecast_return: float = 0.01,
    drawdown: float = 0.10,
    direction_prob: float = 0.70,
    trend: str = "up",
) -> Forecast:
    return Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("100"),
        forecast_return=forecast_return,
        confidence=0.6,
        volatility=0.02,
        risk_score=0.3,
        trend=trend,  # type: ignore[arg-type]
        horizon=12,
        model_ensemble={},
        direction_prob=direction_prob,
        quantiles={
            "p10": 100 * (1 - drawdown),
            "p50": 100.0,
            "p90": 100 * (1 + drawdown),
        },
    )


def test_run_alpha_gate_forwards_rr_fields_when_enabled() -> None:
    gate = AlphaGate(AlphaSettings(rr_gate_enabled=True, min_rr_ratio=1.5))
    app = SimpleNamespace(alpha_gate=gate, settings=None)
    forecast = _forecast(forecast_return=0.01, drawdown=0.10)  # rr = 0.1 < 1.5

    result = run_alpha_gate(app, "BTC/USDT", forecast, {"regime": "ranging"})

    assert result.allowed is False
    assert "rr_ratio" in result.reason


def test_run_alpha_gate_disabled_ignores_rr_fields() -> None:
    gate = AlphaGate(AlphaSettings())  # rr_gate_enabled defaults False
    app = SimpleNamespace(alpha_gate=gate, settings=None)
    forecast = _forecast(forecast_return=0.01, drawdown=0.10)

    result = run_alpha_gate(app, "BTC/USDT", forecast, {"regime": "ranging"})

    assert result.allowed is True
    assert result.reason == ""


def test_run_alpha_gate_passes_expected_return_and_drawdown() -> None:
    class _SpyGate:
        def __init__(self) -> None:
            self.kwargs: dict | None = None

        def allow(self, **kwargs):
            self.kwargs = kwargs
            return AlphaGateResult(
                allowed=True,
                reason="",
                expected_edge_bps=kwargs["expected_edge_bps"],
            )

    spy = _SpyGate()
    app = SimpleNamespace(alpha_gate=spy, settings=None)
    forecast = _forecast(forecast_return=0.023, drawdown=0.04)

    run_alpha_gate(app, "BTC/USDT", forecast, None)

    assert spy.kwargs is not None
    assert spy.kwargs["expected_return"] == 0.023
    assert spy.kwargs["expected_drawdown"] == pytest.approx(0.04)


def test_run_alpha_gate_no_gate_still_allows() -> None:
    app = SimpleNamespace(alpha_gate=None, settings=None)
    result = run_alpha_gate(app, "BTC/USDT", None, None)

    assert result.allowed is True
    assert result.reason == "no_alpha_gate"


def test_expected_drawdown_from_forecast_helper() -> None:
    from sigforge.application.adapters.forecast_to_prediction import (
        expected_drawdown_from_forecast,
    )

    up = _forecast(trend="up", drawdown=0.05)
    assert expected_drawdown_from_forecast(up) == pytest.approx(0.05)

    down = _forecast(trend="down", drawdown=0.03)
    assert expected_drawdown_from_forecast(down) == pytest.approx(0.03)

    flat = _forecast(trend="flat")
    assert expected_drawdown_from_forecast(flat) is None

    no_q = _forecast()
    no_q.quantiles = {}
    assert expected_drawdown_from_forecast(no_q) is None
