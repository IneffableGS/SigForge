from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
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


def resolve_venue_min_size_pct(
    app: Any,
    symbol: str,
    price: Decimal,
) -> float | None:
    """Live-only, step-aware venue minimum size (fraction of equity).

    The venue minimum is resolved from the execution adapter's runtime
    filters + the trusted live equity. Non-live modes and any resolution
    failure return ``None`` (no floor); the B1 venue gate remains the
    independent fail-closed backstop for under-minimum orders.
    """

    if str(getattr(app, "mode", "")).lower() != "live":
        return None
    pipeline = getattr(app, "pipeline", None)
    exchange = getattr(pipeline, "exchange", None)
    # The Repository lives on the SigForgeApp (ExecutionPipeline has no
    # repository attribute); reading equity from app.repository is the
    # canonical live seam for the venue-minimum floor (P1 regression).
    repository = getattr(app, "repository", None)
    if exchange is None or repository is None or not hasattr(exchange, "market_filters"):
        return None
    try:
        state = repository.load_risk_state()
        raw_equity = (state or {}).get("equity_usdt")
        if raw_equity is None:
            return None
        equity = Decimal(str(raw_equity))
        if equity <= 0:
            return None
        from sigforge.application.venue_filters import (
            compute_venue_min_size_pct,
            parse_market_filters,
        )

        filters = parse_market_filters(exchange.market_filters(symbol))
        return float(
            compute_venue_min_size_pct(filters, Decimal(str(price)), equity)
        )
    except Exception:  # noqa: BLE001 - B1 remains the fail-closed backstop
        return None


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
    data_gate_path: str | None = None,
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
    from sigforge.application.exchange_events import attach_exchange_events

    if getattr(app, "data_dir", None) is not None:
        # delisting -> RiskAgent veto (OI-36); unknown data blocks only in execution modes
        attach_exchange_events(snapshot, app.data_dir,
                               fail_closed=getattr(app, "mode", "paper") in ("testnet", "live"))

    want_deriv = (
        runtime_flags.derivative_history_enrich
        if runtime_flags is not None
        else _should_enrich_derivatives(app.settings)
    )
    if want_deriv:
        from sigforge.application.factory import _feature_store_for
        from sigforge.layer2_forecast.training.derivative_history import enrich_snapshot_derivative_history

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
    stash_phase0_contracts(
        snapshot,
        config_dir=str(getattr(app, "config_dir", "config")),
    )
    lh_cfg = resolve_layer_health(app.settings, profile) if app.settings else None
    if lh_cfg and lh_cfg.enabled:
        from sigforge.application.data_gate import DataGatePath
        from sigforge.application.layer_health import (
            check_l1_data,
            check_l6_memory_preflight,
            require_healthy,
        )

        _step("L1 层健康检查 …")
        gate_path = DataGatePath(data_gate_path) if data_gate_path else DataGatePath.ANALYZE
        dg_settings = getattr(app.settings, "data_gate", None) if app.settings else None
        layer_checks.append(
            check_l1_data(
                snapshot,
                lh_cfg,
                mode=getattr(app, "mode", "paper") or "paper",
                path=gate_path,
                data_gate_settings=dg_settings,
                min_ohlcv_bars=min_bars,
            )
        )
        require_healthy(layer_checks, lh_cfg)
        layer_checks.append(check_l6_memory_preflight(app.memory, lh_cfg))
        require_healthy(layer_checks, lh_cfg)
        dg = snapshot.metadata.get("data_gate") if isinstance(snapshot.metadata, dict) else None
        if isinstance(dg, dict) and dg.get("verdict") and dg.get("verdict") != "allow":
            reasons = dg.get("reasons") or []
            _step(
                f"L1 data_gate={dg.get('verdict')} reasons={reasons} "
                f"(开仓仍受 gate 约束；平仓可继续)"
            )
            _step("L1/L6 健康检查通过（硬门槛）")
        else:
            _step("L1/L6 健康检查通过")

    return snapshot, horizon, SnapshotRuntime(
        flags=runtime_flags,
        lh_cfg=lh_cfg,
        layer_checks=layer_checks,
    )


def maybe_stash_regime_v2(
    snapshot,
    *,
    enabled: bool,
    k1: float = 0.12,
    k2: float = 200.0,
    k3: float = 350.0,
) -> None:
    """Stash a state-only soft regime distribution (Node 2: news/FGI-free)."""
    if not enabled:
        return
    from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3

    assessment = RegimeEngineV3(k2=k2, k3=k3).assess(snapshot)
    snapshot.metadata["regime_v2"] = assessment.classes


def stash_phase0_contracts(
    snapshot: MarketSnapshot,
    config_dir: str = "config",
) -> None:
    """Phase 0 dual-write: stash the three orthogonal contracts additively.

    Zero behavior change: no consumer reads these keys yet. Live flag for the
    EventShock fail-closed branch comes from the snapshot execution mode set
    during snapshot preparation; EventShock thresholds come from the profile
    config (Phase D).
    """

    from sigforge.layer2_forecast.event_shock import (
        evaluate_event_shock,
        load_event_shock_config,
    )
    from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3
    from sigforge.layer2_forecast.sentiment import assess_sentiment

    snapshot.metadata["regime_state_v3"] = RegimeEngineV3().assess(snapshot).to_dict()
    snapshot.metadata["sentiment_assessment"] = assess_sentiment(snapshot).to_dict()
    live = str(snapshot.metadata.get("execution_mode", "")).lower() == "live"
    snapshot.metadata["event_shock"] = evaluate_event_shock(
        snapshot,
        live=live,
        target_symbol=snapshot.symbol,
        config=load_event_shock_config(config_dir),
    ).to_dict()


def enrich_forecast_event_payload(forecast: Any, snapshot: Any) -> dict[str, Any]:
    """Attach Phase contracts to the FORECAST event payload (additive).

    Every PREDICTION projection path (trade / analyze / serve / API) then
    carries ``sentiment_assessment`` + ``event_shock`` in ``extensions`` so
    replay / claim see the same evidence regardless of entry point.
    """

    payload = (
        forecast.model_dump(mode="json")
        if forecast is not None and hasattr(forecast, "model_dump")
        else dict(forecast or {})
    )
    meta = (
        snapshot.metadata
        if snapshot is not None and isinstance(getattr(snapshot, "metadata", None), dict)
        else {}
    )
    payload["extensions"] = {
        "sentiment_assessment": meta.get("sentiment_assessment"),
        "event_shock": meta.get("event_shock"),
        "contract_source": "forecast_event",
    }
    return payload


def maybe_stash_bandit(
    app,
    snapshot,
    *,
    recorder=None,
):
    """Shadow-only bandit stash. Observe-only; never affects decision/execution.

    No-op unless a recorder is provided by the caller. Mirrors maybe_stash_regime_v2.
    DEPRECATED (S1-C): superseded by ``record_bandit_observation`` (the runtime
    observation path). Kept as the test-guarded legacy stash seam with zero
    runtime/CLI callers; do not extend.
    """
    if recorder is None:
        return None
    from sigforge.layer7_evolution.bandit.context import ContextV1Provider

    context = ContextV1Provider().build(snapshot)
    price = snapshot.ohlcv[-1].close if getattr(snapshot, "ohlcv", None) else 0.0
    return recorder.stash(
        trace_id=snapshot.trace_id,
        symbol=snapshot.symbol,
        context=context,
        price_at_signal=float(price),
    )


async def run_forecast(
    app: Any,
    symbol: str,
    snapshot: MarketSnapshot,
    *,
    horizon: int,
    trace_id: str,
    profile: str | None = None,
    runtime: AnalysisRuntimeFlags | None = None,
    lh_cfg: Any = None,
    layer_checks: list | None = None,
    progress: Callable[[str], None] | None = None,
) -> tuple[Any, str]:
    def _step(msg: str) -> None:
        if progress is not None:
            progress(msg)

    checks = layer_checks if layer_checks is not None else []
    forecast_models = None
    regime_hint = ""
    if app.settings and app.settings.forecast.regime_router_enabled:
        from sigforge.layer2_forecast.regime_router import RegimeRouter

        router = RegimeRouter()
        available = list(app.forecast_engine._models.keys())
        # AR-01 Stage 1: canonical regime authority is V3 for every production
        # forecast, independent of the legacy regime_v2_enabled flag (the flag
        # no longer selects between V2 route() and V3 route_with_probabilities).
        regime_hint, forecast_models = router.route_with_probabilities(
            snapshot, available=available
        )
        # AR-01 Stage 1: canonical V3 stash is unconditional (flag-independent).
        # regime_state_v3 is the authority; regime_v2 remains only a
        # V3-derived compatibility alias (never a second truth).
        from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3

        _fc = app.settings.forecast
        _v3 = RegimeEngineV3(
            k2=getattr(_fc, "regime_k2", 200.0),
            k3=getattr(_fc, "regime_k3", 350.0),
        ).assess(snapshot)
        snapshot.metadata["regime_state_v3"] = _v3.to_dict()
        snapshot.metadata["regime_v2"] = _v3.classes

    _step(f"L2 预测 horizon={horizon} …")
    use_multi = (
        runtime.multi_horizon
        if runtime
        else (
            app.settings
            and app.settings.forecast.multi_horizon.enabled
            and len(app.settings.forecast.multi_horizon.horizons) > 1
        )
    )
    if (
        use_multi
        and app.settings
        and len(app.settings.forecast.multi_horizon.horizons) > 1
    ):
        from sigforge.layer2_forecast.term_structure import build_term_structure

        forecast = await build_term_structure(
            app.forecast_engine,
            symbol,
            snapshot,
            horizons=app.settings.forecast.multi_horizon.horizons,
            primary_horizon=horizon,
            models=forecast_models,
        )
        if app.bus is not None:
            from sigforge.core.events.base import Event
            from sigforge.core.events.catalog import EventType

            await app.bus.publish(
                Event(
                    event_type=EventType.FORECAST,
                    trace_id=trace_id,
                    source="layer2_forecast.term_structure",
                    payload=enrich_forecast_event_payload(forecast, snapshot),
                )
            )
    else:
        forecast = await app.forecast_engine.forecast(
            symbol,
            snapshot,
            horizon=horizon,
            models=forecast_models,
            trace_id=trace_id,
        )
    if forecast:
        models = ", ".join(f"{k}={v}" for k, v in forecast.model_health.items())
        _step(
            f"L2 完成 · trend={forecast.trend} · conf={forecast.confidence:.0%} · [{models}]"
        )
    if lh_cfg and lh_cfg.enabled:
        from sigforge.application.layer_health import check_l2_forecast, require_healthy

        checks.append(
            check_l2_forecast(
                forecast,
                app.settings,
                app.forecast_engine,
                symbol=symbol,
                horizon=horizon,
                cfg=lh_cfg,
            )
        )
        require_healthy(checks, lh_cfg)
    return forecast, regime_hint


async def run_scenario(
    app: Any,
    symbol: str,
    snapshot: MarketSnapshot,
    *,
    profile: str | None = None,
    lh_cfg: Any = None,
    layer_checks: list | None = None,
    progress: Callable[[str], None] | None = None,
    scenario_overrides: dict[str, Any] | None = None,
) -> Any | None:
    from sigforge.application.profile_router import scenario_enabled_for_profile
    from sigforge.layer3_scenario.engine import ScenarioEngine

    def _step(msg: str) -> None:
        if progress is not None:
            progress(msg)

    checks = layer_checks if layer_checks is not None else []
    scenario = None
    if app.settings and scenario_enabled_for_profile(app.settings, profile):
        _step("L3.5 情景仿真 …")
        sc = app.settings.scenario
        overrides = scenario_overrides or {}
        engine = ScenarioEngine(
            max_agents=int(overrides.get("max_agents") or sc.max_agents),
            simulation_rounds=int(
                overrides.get("simulation_rounds") or sc.simulation_rounds
            ),
            run_only_when_news=bool(
                overrides.get("run_only_when_news", sc.run_only_when_news)
            ),
            llm_model=str(overrides.get("llm_model") or sc.llm_model),
            extract_entities=bool(
                overrides.get("extract_entities", sc.extract_entities)
            ),
        )
        scenario = await engine.simulate(symbol, snapshot)
    if lh_cfg and lh_cfg.enabled:
        from sigforge.application.layer_health import check_l3_scenario, require_healthy

        checks.append(check_l3_scenario(scenario, app.settings, lh_cfg))
        require_healthy(checks, lh_cfg)
    return scenario


async def run_research(
    app: Any,
    symbol: str,
    snapshot: MarketSnapshot,
    *,
    trace_id: str,
    lh_cfg: Any = None,
    layer_checks: list | None = None,
    progress: Callable[[str], None] | None = None,
) -> Any:
    def _step(msg: str) -> None:
        if progress is not None:
            progress(msg)

    checks = layer_checks if layer_checks is not None else []
    _step("L3 研究 …")
    research = await app.research_engine.research(symbol, snapshot, trace_id=trace_id)
    _step(
        f"L3 完成 · sentiment={research.sentiment_score:+.2f} · conf={research.confidence:.0%}"
    )
    if lh_cfg and lh_cfg.enabled:
        from sigforge.application.layer_health import check_l3_research, require_healthy

        checks.append(check_l3_research(research, lh_cfg))
        require_healthy(checks, lh_cfg)
    return research


async def run_council(
    app: Any,
    symbol: str,
    snapshot: MarketSnapshot,
    forecast: Any,
    research: Any,
    scenario: Any,
    *,
    trace_id: str,
    has_position: bool = False,
    position_side: str | None = None,
    publish: bool = False,
    publish_intent: bool = False,
    runtime: AnalysisRuntimeFlags | None = None,
    progress: Callable[[str], None] | None = None,
    alpha_signals: list | None = None,
    alpha_resolver: Any | None = None,
) -> tuple[dict[str, Any], Any]:
    def _step(msg: str) -> None:
        if progress is not None:
            progress(msg)

    _step("L4 合议决策 …")
    price = None
    if snapshot is not None and getattr(snapshot, "ohlcv", None):
        price = Decimal(str(snapshot.ohlcv[-1].close))
    venue_min_size_pct = (
        resolve_venue_min_size_pct(app, symbol, price)
        if price is not None
        else None
    )
    event_shock = (
        snapshot.metadata.get("event_shock")
        if snapshot is not None and isinstance(getattr(snapshot, "metadata", None), dict)
        else None
    )
    debate_llm = runtime.debate_llm if runtime is not None else None
    state, intent = await app.decision.analyze(
        symbol,
        snapshot,
        forecast,
        research,
        scenario,
        trace_id=trace_id,
        has_position=has_position,
        position_side=position_side,
        publish=publish,
        publish_intent=publish_intent,
        debate_llm_enabled=debate_llm,
        alpha_signals=alpha_signals,
        alpha_resolver=alpha_resolver,
        venue_min_size_pct=venue_min_size_pct,
        event_shock=event_shock,
    )
    decision = state.get("decision")
    if decision and getattr(decision, "confidence", None) is not None:
        _step(
            f"L4 完成 · action={decision.action} · regime={state.get('regime', '')} "
            f"· conf={decision.confidence:.0%}"
        )
    return state, intent


def run_alpha_gate(
    app: Any,
    symbol: str,
    forecast: Any,
    decision_state: dict[str, Any] | None,
    *,
    profile: str | None = None,
    alpha_authority: Any | None = None,
) -> Any:
    from sigforge.layer7_evolution.alpha.gate import AlphaGateResult, compute_expected_edge_bps

    # Wave K Phase 2: an ENHANCE_ACTIVE AlphaAuthorityDecision may replace the
    # forecast-derived edge. None / any other authority state keeps the
    # existing forecast edge path byte-for-byte unchanged. The authority edge
    # is only consumed when it is a real, validated positive value - never
    # derived from IC/confidence/factor score.
    from sigforge.layer7_evolution.alpha.authority import authority_edge_bps

    from sigforge.layer7_evolution.alpha.edge_contract import (
        ProductionEdge,
        resolve_production_edge,
    )

    mode = str(getattr(app, "mode", "") or "")
    if mode.strip().lower() == "live" and getattr(app, "alpha_gate", None) is None:
        return AlphaGateResult(
            allowed=False,
            reason="live alpha gate missing (fail-closed)",
            expected_edge_bps=0.0,
        )

    authority_edge = authority_edge_bps(alpha_authority)
    production_edge: ProductionEdge | None = None
    if authority_edge is not None:
        # Alpha Authority edge is a measured edge. Preserve direction from the
        # authority decision when available; otherwise default to long for
        # backwards-compatible non-live callers.
        production_edge = ProductionEdge(
            direction=getattr(alpha_authority, "direction", None) or "long",
            edge_bps=authority_edge,
            provenance={"source": "alpha_authority"},
        )

    if production_edge is not None:
        expected_edge_bps = production_edge.edge_bps
    elif mode.strip().lower() == "live":
        return AlphaGateResult(
            allowed=False,
            reason="production live requires ENHANCE_ACTIVE measured edge",
            expected_edge_bps=0.0,
        )
    else:
        expected_edge_bps = compute_expected_edge_bps(
            forecast.direction_prob if forecast else None,
            confidence=forecast.confidence if forecast else None,
        )

    if mode.strip().lower() == "live":
        from sigforge.layer7_evolution.alpha.direction_consistency import (
            evaluate_direction_consistency,
        )

        decision = decision_state.get("decision") if isinstance(decision_state, dict) else None
        action = getattr(decision, "action", None) if decision is not None else None
        action_value = getattr(action, "value", action) if action is not None else None
        alpha_direction = getattr(production_edge, "direction", None)
        direction = evaluate_direction_consistency(action_value, alpha_direction)
        if not direction.allowed:
            return AlphaGateResult(
                allowed=False,
                reason=direction.reason,
                expected_edge_bps=expected_edge_bps,
            )

    expected_return = None
    expected_drawdown = None
    if forecast is not None:
        # S1-B: forward prediction v2 fields into AlphaGate.allow so the R/R
        # gate can evaluate them. rr_gate_enabled stays False in all shipped
        # configs; this is pure wiring, no live gating behavior change.
        from sigforge.application.adapters.forecast_to_prediction import (
            expected_drawdown_from_forecast,
        )

        expected_return = getattr(forecast, "forecast_return", None)
        expected_drawdown = expected_drawdown_from_forecast(forecast)
    regime = ""
    if isinstance(decision_state, dict):
        regime = str(decision_state.get("regime") or "")

    gate = getattr(app, "alpha_gate", None)
    if gate is None:
        return AlphaGateResult(
            allowed=True,
            reason="no_alpha_gate",
            expected_edge_bps=expected_edge_bps,
        )

    composite_score = None
    min_factor_score = None
    prof = None
    settings = getattr(app, "settings", None)
    if settings and profile:
        from sigforge.layer2_factor.profiles import resolve_profile
        from sigforge.layer5_execution.bridge.whitelist import load_app_whitelist

        prof = resolve_profile(settings, profile)
        if prof is not None and prof.alpha_gate:
            min_factor_score = prof.min_factor_score
            wl = load_app_whitelist(app)
            if wl is not None:
                for entry in wl.entries:
                    if entry.symbol == symbol:
                        composite_score = entry.composite_score
                        break

    return gate.allow(
        expected_edge_bps=expected_edge_bps,
        regime=regime,
        symbol=symbol,
        composite_factor_score=composite_score,
        min_factor_score=min_factor_score if prof and prof.alpha_gate else None,
        expected_return=expected_return,
        expected_drawdown=expected_drawdown,
    )


def _alpha_failure_audit(app: Any, trace_id: str, symbol: str, reason: str) -> None:
    """Record an alpha-layer failure without ever raising (observe only)."""

    ledger = getattr(app, "evaluation_ledger", None)
    if ledger is None:
        return
    try:
        ledger.append(
            trace_id=trace_id,
            symbol=symbol,
            kind="alpha_decision_error",
            payload={"reason": reason},
        )
    except Exception:  # noqa: BLE001 - audit must never block the trade path
        pass


def _intent_direction(intent: Any) -> str:
    try:
        value = getattr(intent, "intent_type", None)
        raw = str(getattr(value, "value", value) or "")
    except Exception:  # noqa: BLE001
        raw = ""
    if "short" in raw:
        return "short"
    return "long"


def run_alpha_decision(
    app: Any,
    symbol: str,
    forecast: Any,
    state: dict[str, Any] | None,
    intent: Any,
    trace_id: str,
) -> dict[str, Any]:
    """Alpha Decision Intelligence Layer (P0-1b).

    Decision intelligence only - never an execution authority. Consumes the
    AL-1/AL-2 outputs (AlphaScoreSet / StrategySelection) and projects an
    AlphaDecision audit via AlphaDecisionService.

    Modes (AlphaDecisionSettings.integration_mode):
      off       -> complete no-op; council path byte-for-byte unchanged.
      audit_only-> create AlphaDecision + CREATED/VALIDATED audit; intent
                   untouched.
      enhance   -> audit + enrich intent metadata (decision_id/strategy_id)
                   WITHOUT changing direction / size / symbol.

    Any alpha-layer failure is audited and must never block the council path.
    """

    settings = getattr(app, "settings", None)
    alpha_settings = getattr(settings, "alpha", None)
    decision_settings = getattr(alpha_settings, "decision", None)
    mode = (
        decision_settings.integration_mode
        if decision_settings is not None
        else "audit_only"
    )
    source_kinds = tuple(
        getattr(decision_settings, "source_kinds", None)
        or ("shadow_alpha",)
    )
    if mode == "off":
        return {"mode": mode, "skipped": True, "intent": intent}

    try:
        service = getattr(app, "alpha_decision_service", None)
        if service is None:
            _alpha_failure_audit(
                app, trace_id, symbol, "alpha_decision_service_missing"
            )
            return {
                "mode": mode,
                "skipped": True,
                "error": "alpha_decision_service_missing",
                "intent": intent,
            }

        from sigforge.layer7_evolution.alpha.strategy_selection import (
            StrategySelectionEngine,
        )
        from sigforge.layer7_evolution.bandit.prior import BanditPriorAdapter
        from sigforge.layer7_evolution.shadow_evaluation import (
            ShadowEvaluationPipeline,
        )

        regime = ""
        if isinstance(state, dict):
            regime = str(state.get("regime") or "")

        pipeline = ShadowEvaluationPipeline(
            getattr(app, "evaluation_ledger", None),
            source_kinds=source_kinds,
        )
        alpha_scores = pipeline.score_set(symbol=symbol)
        regime_routing = None
        if regime:
            try:
                # Sprint 2B: regime conditions the strategy-selection prior
                # (advisory only; never touches execution).
                from sigforge.layer7_evolution.alpha.regime_routing import (
                    route_alpha_by_regime,
                )

                regime_routing = route_alpha_by_regime(
                    regime=regime,
                    alpha_scores=getattr(alpha_scores, "scores", {}),
                )
            except Exception:  # noqa: BLE001 - routing must never block
                regime_routing = None
        prior = BanditPriorAdapter().from_alpha_scores(
            getattr(alpha_scores, "scores", {}),
            regime_routing=regime_routing,
        )
        selection = StrategySelectionEngine().select(
            alpha_scores,
            bandit_prior=prior,
            regime=regime,
        )
        strategy_id = (
            selection.selected[0] if selection.selected else "council"
        )
        decision = service.build_decision(
            alpha_scores=alpha_scores,
            strategy_selection=selection,
            allocation=dict(selection.weights or {}),
            strategy_id=strategy_id,
            symbol=symbol,
            direction=_intent_direction(intent),
            regime_context=regime,
            decision_id=f"analyze-{trace_id}-{strategy_id}",
        )

        result: dict[str, Any] = {
            "mode": mode,
            "decision_id": decision.decision_id,
            "strategy_id": strategy_id,
            "status": decision.status.value,
            "regime": regime,
            "prior_weights": dict(
                getattr(prior, "family_weights", {}) or {}
            ),
            "intent": intent,
        }
        if mode == "enhance" and decision.status.value == "validated":
            strategy_source = dict(intent.strategy_source or {})
            strategy_source.update(
                {
                    "strategy_id": strategy_id,
                    "decision_id": decision.decision_id,
                }
            )
            enriched = intent.model_copy(
                update={"strategy_source": strategy_source}
            )
            result["intent"] = enriched
            result["enhanced"] = True
        return result
    except Exception as exc:  # noqa: BLE001 - alpha layer must never block
        _alpha_failure_audit(
            app, trace_id, symbol, f"alpha_decision_error: {exc}"
        )
        return {
            "mode": mode,
            "skipped": True,
            "error": str(exc),
            "regime": regime if "regime" in locals() else "",
            "intent": intent,
        }


def record_bandit_observation(
    app: Any,
    alpha_result: dict[str, Any],
    snapshot: Any,
    trace_id: str,
) -> dict[str, Any] | None:
    """Observation-only bandit recording after a validated AlphaDecision.

    No-op unless BanditRuntimeSettings.enabled and a recorder is mounted.
    Never settles / updates policy / scorecard / arm weights.
    """

    settings = getattr(app, "settings", None)
    forecast = getattr(settings, "forecast", None)
    runtime = getattr(forecast, "bandit_runtime", None)
    if not (runtime and runtime.enabled):
        return None
    recorder = getattr(app, "bandit_recorder", None)
    if recorder is None:
        return None
    if alpha_result.get("status") != "validated":
        return None
    try:
        from sigforge.layer7_evolution.bandit.context import (
            ContextV1Provider,
        )

        context = ContextV1Provider().build(snapshot)
        return recorder.record_observation(
            trace_id=trace_id,
            decision_id=str(alpha_result.get("decision_id") or ""),
            strategy_id=str(alpha_result.get("strategy_id") or ""),
            symbol=str(getattr(snapshot, "symbol", "")),
            regime=str(alpha_result.get("regime") or ""),
            context=context,
        )
    except Exception as exc:  # noqa: BLE001 - observation never blocks trading
        _alpha_failure_audit(
            app,
            trace_id,
            str(getattr(snapshot, "symbol", "")),
            f"bandit_observation_error: {exc}",
        )
        return None
