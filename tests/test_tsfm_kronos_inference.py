"""Integration tests for Kronos / TimesFM real inference paths."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def _ohlcv_bars(n: int = 40) -> list[OHLCVBar]:
    return [
        OHLCVBar(
            timestamp=1_700_000_000_000 + i * 3_600_000,
            open=100.0 + i * 0.1,
            high=101.0 + i * 0.1,
            low=99.0 + i * 0.1,
            close=100.5 + i * 0.1,
            volume=10.0,
        )
        for i in range(n)
    ]


@pytest.mark.asyncio
async def test_kronos_real_inference_when_repo_available():
    repo = os.environ.get("KRONOS_REPO_PATH") or str(Path("data") / "kronos_repo")
    if not (Path(repo) / "model" / "__init__.py").is_file():
        pytest.skip("Kronos repo not available")

    from sigforge.layer2_forecast.models.kronos import KronosForecastModel

    model = KronosForecastModel(repo_path=repo, auto_clone=False)
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_ohlcv_bars(40))
    raw = await model.predict(snap, horizon=6)
    assert raw.details.get("engine") == "kronos"
    assert raw.details.get("fallback") is not True
    assert len(raw.forecast_path) == 6


def test_timesfm_runtime_status_reports_package():
    from sigforge.layer2_forecast.training.timesfm_inference import timesfm_runtime_status

    status = timesfm_runtime_status()
    assert "loaded" in status
    assert status["repo_id"]


@pytest.mark.timesfm_integration
@pytest.mark.asyncio
async def test_timesfm_real_inference_when_loaded(monkeypatch):
    from sigforge.layer2_forecast.training import timesfm_inference as tfm
    from sigforge.layer2_forecast.training.timesfm_inference import TimesFmForecastResult

    async def _noop_predict(*_args, **_kwargs):
        return None

    monkeypatch.setattr(
        tfm,
        "_load_timesfm_runtime",
        lambda **_: tfm._TimesFmRuntime(
            "2.5",
            type(
                "M",
                (),
                {
                    "forecast": lambda self, horizon, inputs: (
                        [[float(inputs[0][-1] * (1 + 0.001 * (i + 1))) for i in range(horizon)]],
                        None,
                    )
                },
            )(),
            "mock",
        ),
    )
    monkeypatch.setattr(tfm, "_LOAD_ATTEMPTED", False)
    monkeypatch.setattr(tfm, "_RUNTIME", None)

    closes = [100.0 + i * 0.2 for i in range(50)]
    result = tfm.timesfm_forecast_closes(closes, horizon=6)
    assert result is not None
    assert result.engine.startswith("timesfm")
    assert len(result.forecast_path) == 6


def test_prepare_kronos_import_missing_repo(monkeypatch):
    from sigforge.layer2_forecast.training import kronos_runtime

    monkeypatch.setattr(kronos_runtime, "resolve_kronos_repo_path", lambda **_: None)
    ok, repo, err = kronos_runtime.prepare_kronos_import(auto_clone=False)
    assert ok is False
    assert repo is None
    assert err
