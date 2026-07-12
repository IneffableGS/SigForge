from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sigforge.application.profile_router import (
    AnalysisRuntimeFlags,
    resolve_layer_health,
    resolve_runtime_flags,
)
from sigforge.application.timeframe import resolve_horizon, validate_timeframe
from sigforge.core.observability.trace import new_trace_id
from sigforge.layer1_data.models import MarketSnapshot, SnapshotQuery
from sigforge.layer1_data.snapshot_guard import resolve_min_ohlcv_bars


@dataclass
class SnapshotRuntime:
    flags: AnalysisRuntimeFlags | None
    lh_cfg: Any = None
    layer_checks: list = field(default_factory=list)


def _should_enrich_derivatives(settings: Any) -> bool:
    pred = settings.forecast.prediction if settings else None
    return bool(
        pred
        and pred.enabled
        and pred.feature_set == "extended"
        and pred.fetch_funding_history
    )


async def prepare_snapshot(
    app: Any,
    symbol: str,
    *,
    timeframe: str | None = None,
    profile: str | None = None,
    trace_id: str | None = None,
    progress: Callable[[str], None] | None = None,
    horizon: int | None = None,
) -> tuple[MarketSnapshot, int, SnapshotRuntime]:
    def _step(msg: str) -> None:
        if progress is not None:
            progress(msg)

    trace = trace_id or new_trace_id()
    tf = validate_timeframe(
        timeframe or (app.settings.default_timeframe if app.settings else "1h")
    )
    if horizon is None:
        base = app.settings.forecast.default_horizon if app.settings else 12
        horizon = resolve_horizon(base, tf)
    app.metrics.inc("analyze_requests", {"symbol": symbol.replace("/", "_")})

    min_bars = resolve_min_ohlcv_bars(app.settings)
    runtime_flags = (
        resolve_runtime_flags(app.settings, profile) if app.settings else None
    )
    _step(f"L1 拉取行情 {symbol} ({tf}) …")
    snapshot = await app.hub.get_snapshot(
        SnapshotQuery(
            symbol=symbol,
            timeframe=tf,
            market_type=app.settings.market_type if app.settings else "future",
            ohlcv_limit=app.settings.ohlcv_limit if app.settings else 100,
        ),
        trace_id=trace,
        require_min_bars=min_bars,
    )
    ohlcv_src = (snapshot.metadata.get("sources") or {}).get("ohlcv", {})
    if isinstance(ohlcv_src, dict) and ohlcv_src.get("source"):
        _step(f"L1 行情 OK · bars={len(snapshot.ohlcv)} · source={ohlcv_src.get('source')}")
    snapshot.metadata["data_market_mode"] = app.data_market_mode
    snapshot.metadata["execution_mode"] = app.mode

    want_deriv = (
        runtime_flags.derivative_history_enrich
        if runtime_flags is not None
        else _should_enrich_derivatives(app.settings)
    )
    if want_deriv:
        from sigforge.application.factory import _feature_store_for
        from sigforge.layer1_data.derivative_history import enrich_snapshot_derivative_history

        feature_store = _feature_store_for(app.settings, app.data_dir)
        await enrich_snapshot_derivative_history(snapshot, feature_store=feature_store)

    want_news_llm = (
        runtime_flags.news_llm_enrich
        if runtime_flags is not None
        else bool(app.settings and app.settings.forecast.news.llm_enabled)
    )
    if want_news_llm:
        from sigforge.intelligence.news_intelligence import NewsIntelligence

        await NewsIntelligence(llm_enabled=True).enrich(snapshot)

    want_event_market = (
        runtime_flags.event_market_enrich
        if runtime_flags is not None
        else bool(app.settings and app.settings.forecast.event_market_enabled)
    )
    if want_event_market:
        from sigforge.intelligence.prediction_markets import PredictionMarketIntelligence

        await PredictionMarketIntelligence().enrich(snapshot)

    layer_checks: list = []
    lh_cfg = resolve_layer_health(app.settings, profile) if app.settings else None
    if lh_cfg and lh_cfg.enabled:
        from sigforge.application.layer_health import (
            check_l1_data,
            check_l6_memory_preflight,
            require_healthy,
        )

        _step("L1 层健康检查 …")
        layer_checks.append(check_l1_data(snapshot, lh_cfg))
        require_healthy(layer_checks, lh_cfg)
        layer_checks.append(check_l6_memory_preflight(app.memory, lh_cfg))
        require_healthy(layer_checks, lh_cfg)
        _step("L1/L6 健康检查通过")

    return snapshot, horizon, SnapshotRuntime(
        flags=runtime_flags,
        lh_cfg=lh_cfg,
        layer_checks=layer_checks,
    )
