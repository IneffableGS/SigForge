from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.application.layer_health import (
    LayerHealthError,
    check_l1_data,
    check_l2_forecast,
    check_l3_scenario,
    check_l6_memory_recall,
    require_healthy,
)
from sigforge.core.config.settings import LayerHealthSettings, SigForgeSettings
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer1_data.quality import FieldStatus
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer2_forecast.training.artifact import (
    artifact_path_for,
    metadata_path_for,
)
from sigforge.layer3_scenario.schema import ScenarioForecast


def _bars(n: int = 30) -> list[OHLCVBar]:
    out: list[OHLCVBar] = []
    p = 100.0
    for i in range(n):
        p += 1.0
        out.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=p - 0.5,
                high=p + 1,
                low=p - 1,
                close=p,
                volume=10.0,
            )
        )
    return out


def _strict_cfg(**overrides) -> LayerHealthSettings:
    base = LayerHealthSettings(enabled=True)
    return base.model_copy(update=overrides)


def test_l1_blocks_451_in_source_errors():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=_bars(),
        funding_rate=0.0001,
        open_interest=1_000_000.0,
        onchain={"status": "available", "btc_dominance_pct": 52.0},
        metadata={
            "sources": {
                "ohlcv": {
                    "source": "coingecko",
                    "fallback_errors": ["binance HTTP 451"],
                },
                "funding": {"source": "binance"},
                "open_interest": {"source": "binance"},
                "onchain": {"source": "derived"},
            }
        },
    )
    check = check_l1_data(snap, _strict_cfg())
    assert not check.ok
    assert "451" in check.message


def test_l1_blocks_onchain_placeholder():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=_bars(),
        funding_rate=0.0001,
        open_interest=1_000_000.0,
        onchain={"status": "placeholder", "source": "stub"},
        metadata={"sources": {"ohlcv": {"source": "binance"}}},
    )
    check = check_l1_data(snap, _strict_cfg())
    assert not check.ok
    assert "onchain" in check.message


def test_l1_optional_open_interest_fetch_failed_passes_with_warning():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=_bars(),
        funding_rate=0.0001,
        open_interest=None,
        onchain={"status": "available", "btc_dominance_pct": 52.0},
        metadata={
            "sources": {
                "ohlcv": {"source": "binance"},
                "funding": {"source": "binance"},
                "open_interest": {"error": "All sources failed for open_interest"},
                "onchain": {"source": "derived"},
            }
        },
    )
    check = check_l1_data(
        snap,
        _strict_cfg(optional_data_fields=["open_interest"], min_data_quality_score=60),
    )
    assert check.ok
    assert "optional_field_warnings" in check.details


def test_l1_passes_clean_snapshot():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=_bars(),
        funding_rate=0.0001,
        open_interest=1_000_000.0,
        onchain={"status": "available", "btc_dominance_pct": 52.0},
        orderbook={"bids": [[100.0, 1.0]], "asks": [[101.0, 1.0]]},
        fear_greed_index=50,
        news=[],
        derivatives={"status": "available"},
        defi={"status": "available"},
        macro={"treasury_10y_yield_pct": 4.2},
        metadata={
            "sources": {
                "ohlcv": {"source": "binance"},
                "funding": {"source": "binance"},
                "open_interest": {"source": "binance"},
                "onchain": {"source": "derived"},
                "orderbook": {"source": "binance"},
                "orderflow": {"source": "binance"},
                "social": {"source": "alternative.me"},
                "news": {"source": "rss"},
                "derivatives": {"source": "binance"},
                "defi": {"source": "defillama"},
                "macro": {"source": "fred"},
            }
        },
    )
    check = check_l1_data(snap, _strict_cfg())
    assert check.ok


def test_l2_blocks_bootstrap_ml_artifact(tmp_path: Path):
    from sigforge.layer2_forecast.training.artifact import artifact_path_for, metadata_path_for

    settings = SigForgeSettings()
    settings = settings.model_copy(
        update={
            "forecast": settings.forecast.model_copy(
                update={
                    "prediction": settings.forecast.prediction.model_copy(
                        update={"artifact_dir": str(tmp_path)}
                    )
                }
            )
        }
    )
    artifact_path = artifact_path_for(tmp_path, "BTC/USDT", horizon=12)
    metadata_path_for(artifact_path).write_text(
        '{"bootstrap": true, "bootstrap_source": "synthetic_ohlcv"}',
        encoding="utf-8",
    )

    forecast = Forecast(
        symbol="BTC/USDT",
        forecast_price=100,
        forecast_return=0.01,
        confidence=0.6,
        volatility=0.02,
        risk_score=0.2,
        trend="up",
        horizon=12,
        model_health={"ml-direction": "ok", "heuristic": "ok"},
    )

    class _Engine:
        _models = {"ml-direction": object(), "heuristic": object()}

    check = check_l2_forecast(
        forecast,
        settings,
        _Engine(),
        symbol="BTC/USDT",
        horizon=12,
        cfg=_strict_cfg(),
    )
    assert not check.ok
    assert "bootstrap" in check.message


def test_l3_scenario_required():
    settings = SigForgeSettings()
    check = check_l3_scenario(None, settings, _strict_cfg())
    assert not check.ok


def test_l3_scenario_ok():
    settings = SigForgeSettings()
    scenario = ScenarioForecast(symbol="BTC/USDT", scenario_bull_prob=0.55, scenario_bear_prob=0.45)
    check = check_l3_scenario(scenario, settings, _strict_cfg())
    assert check.ok


def test_l6_memory_recall_required():
    cfg = _strict_cfg()
    with pytest.raises(LayerHealthError):
        require_healthy([check_l6_memory_recall([], cfg)], cfg)


def test_l6_memory_recall_ok():
    from sigforge.layer4_decision.schema import ReasoningStep

    cfg = _strict_cfg()
    steps = [
        ReasoningStep(
            agent_id="memory",
            step="memory_recall",
            summary="memory.query: no prior reflections (empty recall)",
            confidence=0.35,
        )
    ]
    check = check_l6_memory_recall(steps, cfg)
    assert check.ok


def test_layer_health_disabled_skips_raise():
    cfg = LayerHealthSettings(enabled=False)
    failed = check_l1_data(
        MarketSnapshot(symbol="BTC/USDT", ohlcv=[]),
        cfg.model_copy(update={"min_data_quality_score": 99}),
    )
    report = require_healthy([failed], cfg)
    assert not report.ok
