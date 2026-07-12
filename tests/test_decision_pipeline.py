from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from sigforge.application.decision_pipeline import prepare_snapshot
from sigforge.application.profile_router import AnalysisRuntimeFlags
from sigforge.layer1_data.models import MarketSnapshot


def _snapshot(**meta) -> MarketSnapshot:
    return MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        timestamp=1,
        ohlcv=[],
        metadata=dict(meta),
    )


def _runtime(**kwargs) -> AnalysisRuntimeFlags:
    defaults = dict(
        multi_horizon=False,
        news_llm_enrich=False,
        event_market_enrich=False,
        derivative_history_enrich=False,
        debate_llm=False,
    )
    defaults.update(kwargs)
    return AnalysisRuntimeFlags(**defaults)


@pytest.mark.asyncio
async def test_prepare_snapshot_passes_require_min_bars_and_sets_meta():
    snapshot = _snapshot()
    hub = SimpleNamespace(get_snapshot=AsyncMock(return_value=snapshot))
    metrics = MagicMock()
    settings = SimpleNamespace(
        default_timeframe="1h",
        market_type="future",
        ohlcv_limit=100,
        forecast=SimpleNamespace(default_horizon=12),
        min_ohlcv_bars=42,
        layer_health=SimpleNamespace(enabled=False, profile_overrides={}),
    )
    app = SimpleNamespace(
        hub=hub,
        metrics=metrics,
        settings=settings,
        data_market_mode="mainnet",
        mode="paper",
        memory=object(),
    )

    with (
        patch(
            "sigforge.application.decision_pipeline.resolve_min_ohlcv_bars",
            return_value=42,
        ) as min_bars,
        patch(
            "sigforge.application.decision_pipeline.resolve_runtime_flags",
            return_value=_runtime(),
        ),
        patch(
            "sigforge.application.decision_pipeline.resolve_layer_health",
            return_value=settings.layer_health,
        ),
    ):
        out_snapshot, horizon, runtime_ctx = await prepare_snapshot(
            app,
            "BTC/USDT",
            trace_id="trace-1",
        )

    assert out_snapshot is snapshot
    assert horizon == 12
    assert runtime_ctx.flags is not None
    hub.get_snapshot.assert_awaited_once()
    call_kwargs = hub.get_snapshot.await_args.kwargs
    assert call_kwargs["trace_id"] == "trace-1"
    assert call_kwargs["require_min_bars"] == 42
    min_bars.assert_called_once_with(settings)
    assert snapshot.metadata["data_market_mode"] == "mainnet"
    assert snapshot.metadata["execution_mode"] == "paper"
    metrics.inc.assert_called_once()


@pytest.mark.asyncio
async def test_prepare_snapshot_respects_runtime_enrich_flags():
    snapshot = _snapshot()
    hub = SimpleNamespace(get_snapshot=AsyncMock(return_value=snapshot))
    settings = SimpleNamespace(
        default_timeframe="1h",
        market_type="future",
        ohlcv_limit=100,
        forecast=SimpleNamespace(
            default_horizon=12,
            news=SimpleNamespace(llm_enabled=False),
            event_market_enabled=False,
            prediction=SimpleNamespace(
                enabled=True,
                feature_set="extended",
                fetch_funding_history=True,
                feature_store_enabled=False,
                feature_store_dir="features",
            ),
        ),
        min_ohlcv_bars=10,
        layer_health=SimpleNamespace(enabled=False, profile_overrides={}),
    )
    app = SimpleNamespace(
        hub=hub,
        metrics=MagicMock(),
        settings=settings,
        data_market_mode="mainnet",
        mode="paper",
        memory=object(),
        data_dir="/tmp/data",
    )
    flags = _runtime(
        derivative_history_enrich=True,
        news_llm_enrich=True,
        event_market_enrich=True,
    )

    with (
        patch(
            "sigforge.application.decision_pipeline.resolve_runtime_flags",
            return_value=flags,
        ),
        patch(
            "sigforge.application.decision_pipeline.resolve_layer_health",
            return_value=settings.layer_health,
        ),
        patch(
            "sigforge.layer1_data.derivative_history.enrich_snapshot_derivative_history",
            new=AsyncMock(),
        ) as enrich_deriv,
        patch(
            "sigforge.intelligence.news_intelligence.NewsIntelligence",
        ) as news_cls,
        patch(
            "sigforge.intelligence.prediction_markets.PredictionMarketIntelligence",
        ) as event_cls,
        patch(
            "sigforge.application.factory._feature_store_for",
            return_value=object(),
        ),
    ):
        news_inst = news_cls.return_value
        news_inst.enrich = AsyncMock()
        event_inst = event_cls.return_value
        event_inst.enrich = AsyncMock()

        await prepare_snapshot(app, "BTC/USDT", profile="scan")

    enrich_deriv.assert_awaited_once()
    news_inst.enrich.assert_awaited_once_with(snapshot)
    event_inst.enrich.assert_awaited_once_with(snapshot)


@pytest.mark.asyncio
async def test_prepare_snapshot_runs_layer_health_l1_l6_when_enabled():
    snapshot = _snapshot()
    hub = SimpleNamespace(get_snapshot=AsyncMock(return_value=snapshot))
    lh_cfg = SimpleNamespace(enabled=True)
    settings = SimpleNamespace(
        default_timeframe="1h",
        market_type="future",
        ohlcv_limit=100,
        forecast=SimpleNamespace(default_horizon=12),
        min_ohlcv_bars=10,
        layer_health=lh_cfg,
    )
    app = SimpleNamespace(
        hub=hub,
        metrics=MagicMock(),
        settings=settings,
        data_market_mode="mainnet",
        mode="paper",
        memory=object(),
    )
    l1_check = object()
    l6_check = object()

    with (
        patch(
            "sigforge.application.decision_pipeline.resolve_runtime_flags",
            return_value=_runtime(),
        ),
        patch(
            "sigforge.application.decision_pipeline.resolve_layer_health",
            return_value=lh_cfg,
        ),
        patch(
            "sigforge.application.layer_health.check_l1_data",
            return_value=l1_check,
        ) as check_l1,
        patch(
            "sigforge.application.layer_health.check_l6_memory_preflight",
            return_value=l6_check,
        ) as check_l6,
        patch(
            "sigforge.application.layer_health.require_healthy",
        ) as require_healthy,
    ):
        _, _, runtime_ctx = await prepare_snapshot(app, "BTC/USDT")

    check_l1.assert_called_once_with(snapshot, lh_cfg)
    check_l6.assert_called_once_with(app.memory, lh_cfg)
    assert require_healthy.call_count == 2
    assert runtime_ctx.layer_checks == [l1_check, l6_check]
    assert runtime_ctx.lh_cfg is lh_cfg
