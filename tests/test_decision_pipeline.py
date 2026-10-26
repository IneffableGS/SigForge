from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from sigforge.application.decision_pipeline import (
    prepare_snapshot,
    run_alpha_gate,
    run_council,
    run_forecast,
)
from sigforge.application.profile_router import AnalysisRuntimeFlags
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer7_evolution.alpha.gate import AlphaGateResult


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
            "sigforge.layer2_forecast.training.derivative_history.enrich_snapshot_derivative_history",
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

    from sigforge.application.data_gate import DataGatePath

    check_l1.assert_called_once_with(
        snapshot,
        lh_cfg,
        mode="paper",
        path=DataGatePath.ANALYZE,
        data_gate_settings=None,
        min_ohlcv_bars=10,
    )
    check_l6.assert_called_once_with(app.memory, lh_cfg)
    assert require_healthy.call_count == 2
    assert runtime_ctx.layer_checks == [l1_check, l6_check]
    assert runtime_ctx.lh_cfg is lh_cfg


@pytest.mark.asyncio
async def test_run_forecast_returns_trend_from_engine():
    forecast = SimpleNamespace(
        trend="up",
        confidence=0.72,
        horizon=12,
        model_health={"trend": "ok"},
    )
    engine = SimpleNamespace(
        forecast=AsyncMock(return_value=forecast),
        _models={"trend": object()},
    )
    app = SimpleNamespace(
        forecast_engine=engine,
        settings=SimpleNamespace(
            forecast=SimpleNamespace(
                regime_router_enabled=False,
                regime_v2_enabled=False,
                multi_horizon=SimpleNamespace(enabled=False, horizons=[12]),
            )
        ),
        bus=None,
    )
    snapshot = _snapshot()

    out_forecast, regime_hint = await run_forecast(
        app,
        "BTC/USDT",
        snapshot,
        horizon=12,
        trace_id="trace-f",
    )

    assert out_forecast is forecast
    assert out_forecast.trend == "up"
    assert regime_hint == ""
    engine.forecast.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_council_disables_publish_by_default():
    state = {"decision": SimpleNamespace(action="hold"), "regime": "range"}
    decision = SimpleNamespace(analyze=AsyncMock(return_value=(state, None)))
    app = SimpleNamespace(decision=decision)

    out_state, intent = await run_council(
        app,
        "ETH/USDT",
        _snapshot(),
        forecast=object(),
        research=object(),
        scenario=None,
        trace_id="trace-c",
    )

    assert out_state is state
    assert intent is None
    kwargs = decision.analyze.await_args.kwargs
    assert kwargs["publish"] is False
    assert kwargs["publish_intent"] is False


def test_run_alpha_gate_passes_profile_factor_scores():
    gate = MagicMock()
    gate.allow.return_value = AlphaGateResult(
        allowed=True,
        reason="",
        expected_edge_bps=12.5,
    )
    wl_entry = SimpleNamespace(symbol="BTC/USDT", composite_score=0.81)
    wl = SimpleNamespace(entries=[wl_entry])
    profile = SimpleNamespace(alpha_gate=True, min_factor_score=0.7)
    settings = SimpleNamespace(analysis=SimpleNamespace(profiles={}))
    app = SimpleNamespace(
        alpha_gate=gate,
        settings=settings,
    )
    forecast = SimpleNamespace(direction_prob=0.62, confidence=0.58)
    decision_state = {"regime": "bull"}

    with (
        patch(
            "sigforge.layer2_factor.profiles.resolve_profile",
            return_value=profile,
        ),
        patch(
            "sigforge.layer5_execution.bridge.whitelist.load_app_whitelist",
            return_value=wl,
        ),
    ):
        result = run_alpha_gate(
            app,
            "BTC/USDT",
            forecast,
            decision_state,
            profile="scan",
        )

    assert result.allowed is True
    assert result.expected_edge_bps == 12.5
    gate.allow.assert_called_once()
    kwargs = gate.allow.call_args.kwargs
    assert kwargs["composite_factor_score"] == 0.81
    assert kwargs["min_factor_score"] == 0.7
    assert kwargs["regime"] == "bull"


def test_run_alpha_gate_no_gate_configured():
    app = SimpleNamespace(alpha_gate=None)
    forecast = SimpleNamespace(direction_prob=0.55, confidence=0.5)

    result = run_alpha_gate(app, "BTC/USDT", forecast, {"regime": "range"})

    assert result.allowed is True
    assert result.reason == "no_alpha_gate"
    assert isinstance(result.expected_edge_bps, float)
