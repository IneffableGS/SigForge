from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Literal

from sigforge.application.execution_handler import ExecutionIntentHandler
from sigforge.application.schema import AnalyzeResult
from sigforge.core.config.center import ConfigCenter
from sigforge.core.config.settings import (
    EnvSettings,
    SigForgeSettings,
    load_env_settings,
    load_provider_env_settings,
    load_sigforge_settings,
)
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.observability.metrics import Metrics
from sigforge.core.observability.trace import new_trace_id
from sigforge.intelligence.tools.builtins import build_builtin_registry
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.sources.funding import StaticFundingSource
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
from sigforge.layer1_data.sources.open_interest import StaticOpenInterestSource
from sigforge.layer1_data.sources.registry import (
    attach_cache,
    register_mainnet_analysis_sources,
    register_market_data_sources,
)
from sigforge.layer1_data.sources.fred_macro import EnhancedMacroSource
from sigforge.layer1_data.sources.macro_market import StaticMacroSource
from sigforge.layer1_data.sources.news import StaticNewsSource
from sigforge.layer1_data.sources.onchain import StaticOnChainSource
from sigforge.layer1_data.sources.social import StaticSocialSource
from sigforge.layer1_data.sources.static_alt_data import StaticDefiSource, StaticDerivativesSource
from sigforge.layer1_data.sources.static_microstructure import (
    StaticOrderBookSource,
    StaticOrderFlowSource,
)
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.evaluation import ForecastStore
from sigforge.layer2_forecast.registry import register_forecast_models
from sigforge.layer2_forecast.regime_router import RegimeRouter
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer3_research.plugin_registry import register_research_plugins
from sigforge.layer3_scenario.engine import ScenarioEngine
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer4_decision.json_agents.runner import JsonAgentRunner
from sigforge.layer4_decision.reports.builder import ReportBuilder
from sigforge.layer5_execution.exchange.binance import BinanceExchange
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
from sigforge.layer5_execution.fallback.controller import NativeFallbackController
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import load_risk_limits
from sigforge.layer6_memory.chroma_store import ChromaMemoryStore, InMemoryMemoryStore
from sigforge.layer6_memory.store import MemoryStore

logger = logging.getLogger(__name__)
from sigforge.layer7_evolution.alpha.gate import AlphaGate, compute_expected_edge_bps
from sigforge.layer7_evolution.alpha.decay import AlphaDecayMonitor
from sigforge.layer7_evolution.service import EvolutionService
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.event_store import SQLiteEventStore
from sigforge.persistence.repository import Repository
from sigforge.persistence.signal_store import SignalStore

ExecutionMode = Literal["paper", "testnet", "live"]


@dataclass
class SigForgeApp:
    bus: InProcessEventBus
    hub: MarketDataHub
    forecast_engine: ForecastEngine
    research_engine: ResearchEngine
    decision: DecisionOrchestrator
    pipeline: ExecutionPipeline | None
    intent_handler: ExecutionIntentHandler | None
    evolution: EvolutionService | None
    memory: MemoryStore
    metrics: Metrics
    event_store: SQLiteEventStore
    repository: Repository | None
    mode: ExecutionMode = "paper"
    settings: SigForgeSettings | None = None
    env: EnvSettings | None = None
    signal_store: SignalStore | None = None
    forecast_store: ForecastStore | None = None
    evaluation_ledger: EvaluationLedger | None = None
    alpha_gate: AlphaGate | None = None
    data_market_mode: str = "mainnet"
    data_dir: Path = Path("data")


def _resolve_signal_bridge_path(settings: SigForgeSettings, data_dir: Path) -> Path:
    bridge_path = Path(settings.execution.freqtrade.signal_bridge)
    if bridge_path.is_absolute():
        return bridge_path
    # Config/FT use repo-relative paths like "data/sigforge_signals.db"; do not
    # prepend data_dir again or we read/write "data/data/..." while FT uses "data/...".
    if bridge_path.parts and bridge_path.parts[0] == data_dir.name:
        return bridge_path
    return data_dir / bridge_path


def build_fill_ingest_service(app: SigForgeApp) -> FillIngestService | None:
    if app.evaluation_ledger is None or app.settings is None:
        return None
    bridge_path = _resolve_signal_bridge_path(app.settings, app.data_dir)
    bridge = SignalBridge(bridge_path)
    return FillIngestService(
        bridge,
        app.evaluation_ledger,
        bus=app.bus,
        repository=app.repository,
    )


def _build_alpha_gate(
    settings: SigForgeSettings,
    signal_store: SignalStore | None = None,
) -> AlphaGate:
    decay_monitor = None
    if signal_store is not None and settings.alpha.enabled:
        decay_monitor = AlphaDecayMonitor(
            signal_store,
            window_days=settings.alpha.decay_window_days,
            metric=settings.alpha.decay_metric,
        )
    return AlphaGate(settings.alpha, decay_monitor=decay_monitor)


def _build_execution_pipeline(
    exchange,
    repository: Repository,
    limits,
    settings: SigForgeSettings,
    *,
    audit_dir: Path,
    live_capital_min: Decimal | None = None,
    live_capital_max: Decimal | None = None,
    live_trading: bool = False,
    data_dir: Path | None = None,
    evaluation_ledger: EvaluationLedger | None = None,
) -> ExecutionPipeline:
    execution_backend = settings.execution.backend
    signal_bridge: SignalBridge | None = None
    native_fallback: NativeFallbackController | None = None
    bridge_dir = data_dir or audit_dir.parent
    if execution_backend in {"paper", "freqtrade"}:
        signal_bridge = SignalBridge(_resolve_signal_bridge_path(settings, bridge_dir))
    if execution_backend == "freqtrade":
        if settings.execution.native_fallback.enabled:
            native_fallback = NativeFallbackController(settings.execution.native_fallback)
    ft = settings.execution.freqtrade
    wl_path = bridge_dir / ft.whitelist_path
    return ExecutionPipeline(
        exchange,
        repository,
        limits,
        audit_dir=audit_dir,
        live_capital_min=live_capital_min,
        live_capital_max=live_capital_max,
        live_trading=live_trading,
        execution_backend=execution_backend,
        signal_bridge=signal_bridge,
        native_fallback=native_fallback,
        data_dir=bridge_dir,
        whitelist_enabled=execution_backend == "freqtrade" and ft.whitelist_enabled,
        whitelist_path=wl_path,
        evaluation_ledger=evaluation_ledger,
    )


def build_app(
    mode: ExecutionMode = "paper",
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    with_execution: bool = True,
    **kwargs,
) -> SigForgeApp:
    if mode == "testnet":
        return build_testnet_app(
            config_dir=config_dir,
            data_dir=data_dir,
            with_execution=with_execution,
            **kwargs,
        )
    if mode == "live":
        return build_live_app(
            config_dir=config_dir,
            data_dir=data_dir,
            with_execution=with_execution,
            **kwargs,
        )
    return build_paper_app(
        config_dir=config_dir,
        data_dir=data_dir,
        with_execution=with_execution,
        **kwargs,
    )


def build_testnet_app(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    with_execution: bool = True,
    env: EnvSettings | None = None,
    settings: SigForgeSettings | None = None,
) -> SigForgeApp:
    config_dir = Path(config_dir)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    env = env or load_env_settings()
    settings = settings or load_sigforge_settings(config_dir)
    from sigforge.core.config.proxy import apply_data_proxy

    apply_data_proxy(settings)
    if with_execution and not env.is_configured:
        raise ValueError(
            "Testnet 执行需要配置 BINANCE_API_KEY 与 BINANCE_API_SECRET（.env 或环境变量）"
        )

    center = ConfigCenter(config_dir)
    limits = load_risk_limits(center)
    event_store = SQLiteEventStore(data_dir / "sigforge_events.db")
    bus = InProcessEventBus(store=event_store)

    hub = MarketDataHub(bus=bus)
    attach_cache(hub, settings, str(data_dir / "sigforge_market_cache.db"))
    register_market_data_sources(hub, env, settings)

    memory = _build_memory_store(settings, data_dir)
    forecast_engine, research_engine, decision, evolution, _, metrics = _build_cognitive_stack(
        bus, config_dir, memory=memory, settings=settings, data_dir=data_dir, hub=hub
    )

    pipeline = None
    intent_handler = None
    repository = None
    if with_execution:
        repository = Repository(data_dir / "sigforge.db")
        exchange = BinanceExchange(
            api_key=env.api_key,
            api_secret=env.api_secret,
            testnet=settings.testnet and env.testnet,
            market_type=settings.market_type,
            exchange_id=settings.exchange,
        )
        pipeline = _build_execution_pipeline(
            exchange,
            repository,
            limits,
            settings,
            audit_dir=data_dir / "audit",
            live_capital_min=Decimal(str(settings.live_capital_min_usdt)),
            live_capital_max=Decimal(str(settings.live_capital_max_usdt)),
            live_trading=False,
            data_dir=data_dir,
        )
        intent_handler = ExecutionIntentHandler(pipeline)
        intent_handler.register(bus)

    signal_store = SignalStore(data_dir / "sigforge_signals.db")
    forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
    evaluation_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    _apply_forecast_weights(forecast_engine, forecast_store)

    return SigForgeApp(
        bus=bus,
        hub=hub,
        forecast_engine=forecast_engine,
        research_engine=research_engine,
        decision=decision,
        pipeline=pipeline,
        intent_handler=intent_handler,
        evolution=evolution,
        memory=memory,
        metrics=metrics,
        event_store=event_store,
        repository=repository,
        mode="testnet",
        settings=settings,
        env=env,
        signal_store=signal_store,
        forecast_store=forecast_store,
        evaluation_ledger=evaluation_ledger,
        alpha_gate=_build_alpha_gate(settings, signal_store),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
    )


def build_live_app(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    with_execution: bool = True,
    env: EnvSettings | None = None,
    settings: SigForgeSettings | None = None,
) -> SigForgeApp:
    """Mainnet execution — requires API keys and explicit live_trading capital guards."""
    config_dir = Path(config_dir)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    env = env or load_env_settings()
    settings = settings or load_sigforge_settings(config_dir)
    from sigforge.core.config.proxy import apply_data_proxy

    apply_data_proxy(settings)
    if with_execution and not env.is_configured:
        raise ValueError(
            "主网执行需要配置 BINANCE_API_KEY 与 BINANCE_API_SECRET（.env 或环境变量）"
        )

    center = ConfigCenter(config_dir)
    limits = load_risk_limits(center)
    event_store = SQLiteEventStore(data_dir / "sigforge_events.db")
    bus = InProcessEventBus(store=event_store)

    hub = MarketDataHub(bus=bus)
    attach_cache(hub, settings, str(data_dir / "sigforge_market_cache.db"))
    register_market_data_sources(hub, env, settings)

    memory = _build_memory_store(settings, data_dir)
    forecast_engine, research_engine, decision, evolution, _, metrics = _build_cognitive_stack(
        bus, config_dir, memory=memory, settings=settings, data_dir=data_dir, hub=hub
    )

    pipeline = None
    intent_handler = None
    repository = None
    if with_execution:
        repository = Repository(data_dir / "sigforge.db")
        exchange = BinanceExchange(
            api_key=env.api_key,
            api_secret=env.api_secret,
            testnet=False,
            market_type=settings.market_type,
            exchange_id=settings.exchange,
        )
        pipeline = _build_execution_pipeline(
            exchange,
            repository,
            limits,
            settings,
            audit_dir=data_dir / "audit",
            live_capital_min=Decimal(str(settings.live_capital_min_usdt)),
            live_capital_max=Decimal(str(settings.live_capital_max_usdt)),
            live_trading=True,
            data_dir=data_dir,
        )
        intent_handler = ExecutionIntentHandler(pipeline)
        intent_handler.register(bus)

    signal_store = SignalStore(data_dir / "sigforge_signals.db")
    forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
    evaluation_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    _apply_forecast_weights(forecast_engine, forecast_store)

    return SigForgeApp(
        bus=bus,
        hub=hub,
        forecast_engine=forecast_engine,
        research_engine=research_engine,
        decision=decision,
        pipeline=pipeline,
        intent_handler=intent_handler,
        evolution=evolution,
        memory=memory,
        metrics=metrics,
        event_store=event_store,
        repository=repository,
        mode="live",
        settings=settings,
        env=env,
        signal_store=signal_store,
        forecast_store=forecast_store,
        evaluation_ledger=evaluation_ledger,
        alpha_gate=_build_alpha_gate(settings, signal_store),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
    )


def _build_memory_store(settings: SigForgeSettings, data_dir: Path) -> MemoryStore:
    import os

    from sigforge.layer6_memory.embedding import resolve_embedding_client
    from sigforge.layer6_memory.platform import prefer_fake_embedding_on_arm

    mem_cfg = settings.memory
    if prefer_fake_embedding_on_arm() and mem_cfg.embedding_backend == "auto":
        mem_cfg = mem_cfg.model_copy(update={"embedding_backend": "fake"})
    # Embeddings require OPENAI_API_KEY; LLM_API_KEY (proxy/chat) often lacks embedding models.
    api_key = os.getenv("OPENAI_API_KEY", "")
    resolved = resolve_embedding_client(mem_cfg, openai_api_key=api_key)
    if resolved.warning:
        logger.warning("L6 memory: %s", resolved.warning)

    if mem_cfg.backend == "chroma":
        try:
            chroma_path = Path(mem_cfg.chroma_path)
            if not chroma_path.is_absolute():
                chroma_path = data_dir / chroma_path
            chroma_path.mkdir(parents=True, exist_ok=True)
            store = ChromaMemoryStore(persist_dir=str(chroma_path), embedding=resolved.client)
            store._embedding_mode = resolved.mode  # noqa: SLF001 — doctor introspection
            store._embedding_model = resolved.model  # noqa: SLF001
            return store
        except ImportError:
            logger.warning("chromadb 未安装，回退 InMemoryMemoryStore (pip install sigforge[memory])")
            return InMemoryMemoryStore()
    return InMemoryMemoryStore()


def _feature_store_for(settings: SigForgeSettings, data_dir: Path):
    from sigforge.layer1_data.derivative_history import resolve_feature_store

    pred = settings.forecast.prediction
    store_dir = Path(pred.feature_store_dir)
    if not store_dir.is_absolute():
        store_dir = data_dir / store_dir
    return resolve_feature_store(enabled=pred.feature_store_enabled, store_dir=store_dir)


def _build_cognitive_stack(
    bus,
    config_dir,
    memory: MemoryStore,
    settings: SigForgeSettings | None = None,
    *,
    hub: MarketDataHub | None = None,
    data_dir: Path | None = None,
):
    settings = settings or load_sigforge_settings(config_dir)
    from sigforge.core.config.proxy import apply_data_proxy

    apply_data_proxy(settings)
    from sigforge.layer2_forecast.training.bootstrap import ensure_ml_artifacts

    ensure_ml_artifacts(settings)
    metrics = Metrics()
    forecast_engine = ForecastEngine(bus=bus, metrics=metrics)
    register_forecast_models(
        forecast_engine,
        settings.forecast,
        env=load_provider_env_settings(),
        data_dir=data_dir or Path("data"),
    )
    research_engine = ResearchEngine(bus=bus, memory=memory)
    register_research_plugins(research_engine, list(settings.research.plugins))
    agents_dir = Path(settings.council.json_agents_dir)
    if not agents_dir.is_absolute():
        agents_dir = Path(config_dir) / agents_dir
    json_runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=agents_dir,
        hub=hub,
    )
    decision = DecisionOrchestrator(
        bus=bus,
        memory=memory,
        debate_llm_enabled=settings.evolution.debate_llm_enabled,
        schools_enabled=settings.evolution.schools_enabled,
        config_dir=str(config_dir),
        offline_sizing_enabled=settings.evolution.offline_sizing_enabled,
        offline_sizing_path=settings.evolution.offline_sizing_path,
        json_runner=json_runner,
        json_seats=settings.council.json_seats,
    )
    evolution = EvolutionService(
        bus=bus,
        memory=memory,
        config_dir=config_dir,
        optimizer_dry_run=settings.evolution.optimizer_dry_run,
        optimizer_min_trades=settings.evolution.optimizer_min_trades,
    )
    evolution.register(bus)
    return forecast_engine, research_engine, decision, evolution, memory, metrics


def _apply_forecast_weights(forecast_engine: ForecastEngine, forecast_store: ForecastStore) -> None:
    weights = forecast_store.model_weights()
    if weights:
        forecast_engine.set_model_weights(weights)


def build_paper_app(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    ohlcv_bars: list[dict] | None = None,
    balance_usdt: Decimal = Decimal("10000"),
    prices: dict[str, Decimal] | None = None,
    with_execution: bool = True,
    static_data: bool = False,
    settings: SigForgeSettings | None = None,
) -> SigForgeApp:
    config_dir = Path(config_dir)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    settings = settings or load_sigforge_settings(config_dir)
    from sigforge.core.config.proxy import apply_data_proxy

    apply_data_proxy(settings)
    use_static = static_data or ohlcv_bars is not None
    if use_static and settings.layer_health.enabled:
        settings = settings.model_copy(
            update={
                "layer_health": settings.layer_health.model_copy(update={"enabled": False}),
            }
        )
    center = ConfigCenter(config_dir)
    limits = load_risk_limits(center)
    event_store = SQLiteEventStore(data_dir / "sigforge_events.db")
    bus = InProcessEventBus(store=event_store)

    hub = MarketDataHub(bus=bus)
    if use_static:
        bars = ohlcv_bars or _default_uptrend_bars()
        hub.register(StaticOHLCVSource(bars))
        hub.register(StaticSocialSource(fear_greed_index=28))
        hub.register(StaticFundingSource(0.0001, mark_price=float(bars[-1]["close"]), index_price=float(bars[-1]["close"])))
        hub.register(StaticOpenInterestSource(2_000_000.0))
        hub.register(StaticOrderBookSource(best_bid=float(bars[-1]["close"]) - 5, best_ask=float(bars[-1]["close"]) + 5))
        hub.register(StaticOrderFlowSource())
        hub.register(StaticOnChainSource())
        hub.register(StaticDerivativesSource())
        hub.register(StaticDefiSource())
        hub.register(StaticMacroSource())
        hub.register(StaticNewsSource([]))
    else:
        attach_cache(hub, settings, str(data_dir / "sigforge_market_cache.db"))
        register_mainnet_analysis_sources(hub, settings, data_dir=str(data_dir))
        bars = _default_uptrend_bars()

    memory = _build_memory_store(settings, data_dir)
    signal_store = SignalStore(data_dir / "sigforge_signals.db")
    forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
    evaluation_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    forecast_engine, research_engine, decision, evolution, memory, metrics = _build_cognitive_stack(
        bus, config_dir, memory=memory, settings=settings, data_dir=data_dir, hub=hub
    )
    _apply_forecast_weights(forecast_engine, forecast_store)

    pipeline = None
    intent_handler = None
    repository = None
    if with_execution:
        symbol = "BTC/USDT"
        ex = FakeExchange(
            balance=balance_usdt,
            prices=prices or {symbol: Decimal(str(bars[-1]["close"]))},
        )
        repository = Repository(data_dir / "sigforge.db")
        pipeline = _build_execution_pipeline(
            ex,
            repository,
            limits,
            settings,
            audit_dir=data_dir / "audit",
            data_dir=data_dir,
            evaluation_ledger=evaluation_ledger,
        )
        intent_handler = ExecutionIntentHandler(pipeline)
        intent_handler.register(bus)

    return SigForgeApp(
        bus=bus,
        hub=hub,
        forecast_engine=forecast_engine,
        research_engine=research_engine,
        decision=decision,
        pipeline=pipeline,
        intent_handler=intent_handler,
        evolution=evolution,
        memory=memory,
        metrics=metrics,
        event_store=event_store,
        repository=repository,
        mode="paper",
        settings=settings,
        signal_store=signal_store,
        forecast_store=forecast_store,
        evaluation_ledger=evaluation_ledger,
        alpha_gate=_build_alpha_gate(settings, signal_store),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
    )


def _default_uptrend_bars() -> list[dict]:
    bars = []
    price = 100.0
    for i in range(60):
        price += 1.0
        bars.append(
            {
                "timestamp": 1_700_000_000_000 + i * 3_600_000,
                "open": price - 0.5,
                "high": price + 1.0,
                "low": price - 1.0,
                "close": price,
                "volume": 50.0,
            }
        )
    return bars


class AnalyzeService:
    def __init__(self, app: SigForgeApp) -> None:
        self._app = app
        self._ops_gate_cache = None

    def _ops_gate_ft_health_ok(self) -> bool | None:
        if self._app.settings is None:
            return None
        try:
            from sigforge.application.freqtrade_worker import bridge_health

            return bool(bridge_health(settings=self._app.settings).get("ok"))
        except Exception:
            return None

    def _cached_ops_gate_result(self):
        if self._app.settings is None or self._app.evaluation_ledger is None:
            return None

        gate_settings = self._app.settings.alpha.ops_gate
        now = time.monotonic()
        if self._ops_gate_cache is not None and gate_settings.result_cache_sec > 0:
            cached_at, cached_result = self._ops_gate_cache
            if now - cached_at <= gate_settings.result_cache_sec:
                return cached_result

        from sigforge.layer7_evolution.alpha import ops_gate

        result = ops_gate.evaluate_ops_gate(
            self._app.evaluation_ledger,
            self._app.settings.alpha,
            ft_health_ok=(
                self._ops_gate_ft_health_ok()
                if gate_settings.require_ft_health
                else None
            ),
        )
        self._ops_gate_cache = (now, result)
        return result

    def _ops_gate_soft_block(self, intent) -> tuple[object | None, str]:
        if self._app.settings is None or self._app.evaluation_ledger is None:
            return None, ""

        from sigforge.layer7_evolution.alpha import ops_gate

        gate_settings = self._app.settings.alpha.ops_gate
        result = self._cached_ops_gate_result()
        if result is None:
            return None, ""
        blocked, reason = ops_gate.should_soft_block_open(
            mode=self._app.mode,
            intent_type=intent.intent_type,
            result=result,
            settings=gate_settings,
        )
        return result, reason if blocked else ""

    async def _publish_trade_intent(self, trace_id: str, intent) -> str | None:
        from sigforge.core.events.base import Event
        from sigforge.core.events.catalog import EventType

        gate_result, block_reason = self._ops_gate_soft_block(intent)
        if block_reason:
            logger.warning("soft-blocked trade intent trace=%s reason=%s", trace_id, block_reason)
            if self._app.evaluation_ledger is not None:
                self._app.evaluation_ledger.append(
                    trace_id=trace_id,
                    symbol=intent.symbol,
                    kind="ops_gate_block",
                    payload={
                        "intent_type": getattr(intent.intent_type, "value", str(intent.intent_type)),
                        "mode": self._app.mode,
                        "verdict": getattr(gate_result, "verdict", None),
                        "reason": block_reason,
                    },
                )
            return block_reason

        await self._app.bus.publish(
            Event(
                event_type=EventType.TRADE_INTENT,
                trace_id=trace_id,
                source="layer4_decision.supervisor",
                payload=intent.model_dump(mode="json"),
            )
        )
        return None

    def _should_enrich_derivatives(self) -> bool:
        pred = self._app.settings.forecast.prediction if self._app.settings else None
        return bool(
            pred
            and pred.enabled
            and pred.feature_set == "extended"
            and pred.fetch_funding_history
        )

    async def analyze(
        self,
        symbol: str,
        *,
        trace_id: str | None = None,
        has_position: bool = False,
        position_side: str | None = None,
        horizon: int | None = None,
        timeframe: str | None = None,
        profile: str | None = None,
        progress: Callable[[str], None] | None = None,
    ) -> AnalyzeResult:
        from sigforge.application.profile_router import (
            resolve_layer_health,
            resolve_runtime_flags,
            scenario_enabled_for_profile,
        )

        def _step(msg: str) -> None:
            if progress is not None:
                progress(msg)

        trace = trace_id or new_trace_id()
        from sigforge.application.live_credible import LIVE_CREDIBLE_PROFILE, require_live_preflight

        if profile == LIVE_CREDIBLE_PROFILE:
            require_live_preflight(self._app, symbol, profile=profile)
        from sigforge.application.timeframe import resolve_horizon, validate_timeframe

        tf = validate_timeframe(
            timeframe
            or (self._app.settings.default_timeframe if self._app.settings else "1h")
        )
        if horizon is None:
            base = (
                self._app.settings.forecast.default_horizon
                if self._app.settings
                else 12
            )
            horizon = resolve_horizon(base, tf)
        self._app.metrics.inc("analyze_requests", {"symbol": symbol.replace("/", "_")})
        from sigforge.layer1_data.snapshot_guard import resolve_min_ohlcv_bars

        min_bars = resolve_min_ohlcv_bars(self._app.settings)
        runtime = (
            resolve_runtime_flags(self._app.settings, profile)
            if self._app.settings
            else None
        )
        _step(f"L1 拉取行情 {symbol} ({tf}) …")
        snapshot = await self._app.hub.get_snapshot(
            SnapshotQuery(
                symbol=symbol,
                timeframe=tf,
                market_type=(
                    self._app.settings.market_type
                    if self._app.settings
                    else "future"
                ),
                ohlcv_limit=(
                    self._app.settings.ohlcv_limit if self._app.settings else 100
                ),
            ),
            trace_id=trace,
            require_min_bars=min_bars,
        )
        ohlcv_src = (snapshot.metadata.get("sources") or {}).get("ohlcv", {})
        if isinstance(ohlcv_src, dict) and ohlcv_src.get("source"):
            _step(f"L1 行情 OK · bars={len(snapshot.ohlcv)} · source={ohlcv_src.get('source')}")
        snapshot.metadata["data_market_mode"] = self._app.data_market_mode
        snapshot.metadata["execution_mode"] = self._app.mode
        want_deriv = (
            runtime.derivative_history_enrich
            if runtime is not None
            else self._should_enrich_derivatives()
        )
        if want_deriv:
            from sigforge.layer1_data.derivative_history import enrich_snapshot_derivative_history

            feature_store = _feature_store_for(self._app.settings, self._app.data_dir)
            await enrich_snapshot_derivative_history(snapshot, feature_store=feature_store)
        want_news_llm = (
            runtime.news_llm_enrich
            if runtime is not None
            else bool(self._app.settings and self._app.settings.forecast.news.llm_enabled)
        )
        if want_news_llm:
            from sigforge.intelligence.news_intelligence import NewsIntelligence

            await NewsIntelligence(llm_enabled=True).enrich(snapshot)
        want_event_market = (
            runtime.event_market_enrich
            if runtime is not None
            else bool(self._app.settings and self._app.settings.forecast.event_market_enabled)
        )
        if want_event_market:
            from sigforge.intelligence.prediction_markets import PredictionMarketIntelligence

            await PredictionMarketIntelligence().enrich(snapshot)

        layer_checks: list = []
        lh_cfg = resolve_layer_health(self._app.settings, profile) if self._app.settings else None
        if lh_cfg and lh_cfg.enabled:
            from sigforge.application.layer_health import (
                check_l1_data,
                check_l6_memory_preflight,
                require_healthy,
            )

            _step("L1 层健康检查 …")
            layer_checks.append(check_l1_data(snapshot, lh_cfg))
            require_healthy(layer_checks, lh_cfg)
            layer_checks.append(check_l6_memory_preflight(self._app.memory, lh_cfg))
            require_healthy(layer_checks, lh_cfg)
            _step("L1/L6 健康检查通过")

        forecast_models = None
        regime_hint = ""
        if self._app.settings and self._app.settings.forecast.regime_router_enabled:
            router = RegimeRouter()
            available = list(self._app.forecast_engine._models.keys())
            regime_hint, forecast_models = router.route(snapshot, available=available)

        _step(f"L2 预测 horizon={horizon} …")
        use_multi = (
            runtime.multi_horizon
            if runtime
            else (
                self._app.settings
                and self._app.settings.forecast.multi_horizon.enabled
                and len(self._app.settings.forecast.multi_horizon.horizons) > 1
            )
        )
        if (
            use_multi
            and self._app.settings
            and len(self._app.settings.forecast.multi_horizon.horizons) > 1
        ):
            from sigforge.layer2_forecast.term_structure import build_term_structure

            forecast = await build_term_structure(
                self._app.forecast_engine,
                symbol,
                snapshot,
                horizons=self._app.settings.forecast.multi_horizon.horizons,
                primary_horizon=horizon,
                models=forecast_models,
            )
            if self._app.bus is not None:
                from sigforge.core.events.base import Event
                from sigforge.core.events.catalog import EventType

                await self._app.bus.publish(
                    Event(
                        event_type=EventType.FORECAST,
                        trace_id=trace,
                        source="layer2_forecast.term_structure",
                        payload=forecast.model_dump(mode="json"),
                    )
                )
        else:
            forecast = await self._app.forecast_engine.forecast(
                symbol,
                snapshot,
                horizon=horizon,
                models=forecast_models,
                trace_id=trace,
            )
        if forecast:
            models = ", ".join(f"{k}={v}" for k, v in forecast.model_health.items())
            _step(f"L2 完成 · trend={forecast.trend} · conf={forecast.confidence:.0%} · [{models}]")
        if lh_cfg and lh_cfg.enabled:
            from sigforge.application.layer_health import check_l2_forecast, require_healthy

            layer_checks.append(
                check_l2_forecast(
                    forecast,
                    self._app.settings,
                    self._app.forecast_engine,
                    symbol=symbol,
                    horizon=horizon,
                    cfg=lh_cfg,
                )
            )
            require_healthy(layer_checks, lh_cfg)

        scenario = None
        if self._app.settings and scenario_enabled_for_profile(self._app.settings, profile):
            _step("L3.5 情景仿真 …")
            engine = ScenarioEngine(
                max_agents=self._app.settings.scenario.max_agents,
                simulation_rounds=self._app.settings.scenario.simulation_rounds,
                run_only_when_news=self._app.settings.scenario.run_only_when_news,
                llm_model=self._app.settings.scenario.llm_model,
                extract_entities=self._app.settings.scenario.extract_entities,
            )
            scenario = await engine.simulate(symbol, snapshot)
        if lh_cfg and lh_cfg.enabled:
            from sigforge.application.layer_health import check_l3_scenario, require_healthy

            layer_checks.append(check_l3_scenario(scenario, self._app.settings, lh_cfg))
            require_healthy(layer_checks, lh_cfg)

        _step("L3 研究 …")
        research = await self._app.research_engine.research(symbol, snapshot, trace_id=trace)
        _step(f"L3 完成 · sentiment={research.sentiment_score:+.2f} · conf={research.confidence:.0%}")
        if lh_cfg and lh_cfg.enabled:
            from sigforge.application.layer_health import check_l3_research, require_healthy

            layer_checks.append(check_l3_research(research, lh_cfg))
            require_healthy(layer_checks, lh_cfg)

        _step("L4 合议决策 …")
        debate_llm = runtime.debate_llm if runtime is not None else None
        state, intent = await self._app.decision.analyze(
            symbol,
            snapshot,
            forecast,
            research,
            scenario,
            trace_id=trace,
            has_position=has_position,
            position_side=position_side,
            publish=True,
            publish_intent=self._app.intent_handler is None,
            debate_llm_enabled=debate_llm,
        )
        decision = state.get("decision")
        if decision:
            _step(
                f"L4 完成 · action={decision.action} · regime={state.get('regime', '')} "
                f"· conf={decision.confidence:.0%}"
            )

        if intent is not None and self._app.intent_handler is not None:
            expected_edge_bps = compute_expected_edge_bps(
                forecast.direction_prob if forecast else None,
                confidence=forecast.confidence if forecast else None,
            )
            regime = state.get("regime", regime_hint) or ""
            gate = self._app.alpha_gate
            if gate is not None:
                from sigforge.layer2_factor.profiles import resolve_profile
                from sigforge.layer5_execution.bridge.whitelist import load_app_whitelist

                prof = resolve_profile(self._app.settings, profile) if profile else None
                composite_score = None
                min_factor_score = None
                if prof is not None and prof.alpha_gate:
                    min_factor_score = prof.min_factor_score
                    wl = load_app_whitelist(self._app)
                    if wl is not None:
                        for entry in wl.entries:
                            if entry.symbol == symbol:
                                composite_score = entry.composite_score
                                break
                gate_result = gate.allow(
                    expected_edge_bps=expected_edge_bps,
                    regime=regime,
                    symbol=symbol,
                    composite_factor_score=composite_score,
                    min_factor_score=min_factor_score if prof and prof.alpha_gate else None,
                )
                if gate_result.allowed:
                    if self._app.pipeline is not None:
                        self._app.pipeline.expected_edge_bps = expected_edge_bps
                    block_reason = await self._publish_trade_intent(trace, intent)
                    if block_reason:
                        state["ops_gate_block"] = block_reason
                elif self._app.evaluation_ledger is not None:
                    self._app.evaluation_ledger.append(
                        trace_id=trace,
                        symbol=symbol,
                        kind="signal_alpha",
                        regime=regime,
                        payload={
                            "status": "rejected",
                            "reason": gate_result.reason,
                            "expected_edge_bps": expected_edge_bps,
                        },
                    )
            else:
                if self._app.pipeline is not None:
                    self._app.pipeline.expected_edge_bps = expected_edge_bps
                block_reason = await self._publish_trade_intent(trace, intent)
                if block_reason:
                    state["ops_gate_block"] = block_reason

        layer_health_report = None
        if lh_cfg and lh_cfg.enabled:
            from sigforge.application.layer_health import (
                build_report,
                check_l6_memory_recall,
                require_healthy,
            )

            reasoning = state.get("reasoning_chain") or []
            layer_checks.append(check_l6_memory_recall(reasoning, lh_cfg))
            layer_health_report = require_healthy(layer_checks, lh_cfg)
            snapshot.metadata["layer_health"] = layer_health_report.model_dump(mode="json")

        _step("生成报告 …")
        report = ReportBuilder.build(trace_id=trace, state=state, intent=intent)
        _step("分析完成")
        if self._app.signal_store and snapshot.ohlcv:
            votes = {
                r.agent_id: {"bias": r.bias, "confidence": r.confidence}
                for r in state.get("analyst_reports") or []
            }
            self._app.signal_store.record(
                trace_id=trace,
                symbol=symbol,
                regime=state.get("regime", ""),
                bias=report.core_conclusion.bias,
                confidence=report.core_conclusion.confidence,
                price_at_signal=snapshot.ohlcv[-1].close,
                agent_votes=votes,
                horizon_bars=horizon,
            )
        if self._app.forecast_store and snapshot.ohlcv:
            self._app.forecast_store.record(
                trace_id=trace,
                symbol=symbol,
                horizon=forecast.horizon,
                trend=forecast.trend,
                forecast_return=forecast.forecast_return,
                confidence=forecast.confidence,
                price_at_forecast=snapshot.ohlcv[-1].close,
                direction_prob=forecast.direction_prob,
                models_used=forecast.model_health,
            )
        if self._app.evaluation_ledger:
            regime = state.get("regime", regime_hint)
            self._app.evaluation_ledger.append(
                trace_id=trace,
                symbol=symbol,
                kind="forecast",
                regime=regime,
                payload={
                    "trend": forecast.trend,
                    "forecast_return": forecast.forecast_return,
                    "direction_prob": forecast.direction_prob,
                    "models": forecast.model_health,
                },
            )
            self._app.evaluation_ledger.append(
                trace_id=trace,
                symbol=symbol,
                kind="signal",
                regime=regime,
                payload={
                    "bias": report.core_conclusion.bias,
                    "confidence": report.core_conclusion.confidence,
                },
            )

        events = await self._app.bus.replay(trace)
        decision = state.get("decision")
        reasoning = state.get("reasoning_chain") or []

        return AnalyzeResult(
            trace_id=trace,
            symbol=symbol,
            snapshot=snapshot,
            forecast=forecast,
            research=research,
            decision=decision,
            intent=intent,
            regime=state.get("regime", ""),
            reasoning_steps=len(reasoning),
            event_count=len(events),
            report=report,
            state=state,
            layer_health=layer_health_report,
        )
