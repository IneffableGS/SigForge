from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from sigforge.application.execution_handler import ExecutionIntentHandler
from sigforge.application.mode_runtime import ModeRuntime, bind_mode_runtime
from sigforge.application.production_strategy_registry import ProductionStrategyRegistry
from sigforge.application.schema import AnalyzeResult
from sigforge.core.config.center import ConfigCenter
from sigforge.core.config.settings import EnvSettings, SigForgeSettings, load_env_settings, load_sigforge_settings
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.command_bus import InProcessCommandBus
from sigforge.core.observability.metrics import Metrics
from sigforge.core.observability.trace import new_trace_id
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.source_health import attach_fetch_observer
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
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer4_decision.reports.builder import build_report_async
from sigforge.layer5_execution.exchange.binance import BinanceExchange
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import load_risk_limits
from sigforge.layer6_memory.store import MemoryStore

logger = logging.getLogger(__name__)
from sigforge.layer7_evolution.alpha.gate import AlphaGate
from sigforge.layer7_evolution.alpha.decision_service import AlphaDecisionService
from sigforge.layer7_evolution.service import EvolutionService
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.event_store import SQLiteEventStore
from sigforge.persistence.repository import Repository
from sigforge.persistence.signal_store import SignalStore


# D020 split: assembly helpers moved to sibling modules and re-exported here so
# the public surface of ``sigforge.application.factory`` is unchanged.
from sigforge.application.factory_alpha import (  # noqa: F401
    _build_alpha_decision_service,
    _build_alpha_feedback_loop,
    _build_alpha_gate,
)
from sigforge.application.factory_cognitive import (  # noqa: F401
    _apply_forecast_weights,
    _build_cognitive_stack,
)
from sigforge.application.factory_events import (  # noqa: F401
    _build_event_bus,
    _maybe_command_bus,
    _wire_ledger_projector,
)
from sigforge.application.factory_memory import (  # noqa: F401
    _build_memory_store,
    _feature_store_for,
)
from sigforge.application.factory_paths import (  # noqa: F401
    _rebase_artifact_dir,
    _resolve_bridge_path,
    _resolve_signal_bridge_path,
    signal_store_path,
)
from sigforge.application.factory_pipeline import (  # noqa: F401
    _build_execution_pipeline,
)

ExecutionMode = Literal["paper", "dry_run", "testnet", "live"]


def _legacy_publish_allowed(mode: str, handler_present: bool) -> bool:
    """Allow legacy direct publication only outside execution modes."""

    return not handler_present and str(mode or "").strip().lower() not in {
        "live",
        "testnet",
    }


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
    decision_ledger: DecisionLedger | None = None
    alpha_gate: AlphaGate | None = None
    alpha_decision_service: AlphaDecisionService | None = None
    alpha_feedback_loop: Any | None = None
    data_market_mode: str = "mainnet"
    data_dir: Path = Path("data")
    config_dir: Path = Path("config")
    risk_state_service: Any | None = None
    command_bus: InProcessCommandBus | None = None
    mode_runtime: ModeRuntime | None = None
    binance_environment: Any | None = None
    production_canonical_gate: object | None = None
    strategy_decision_adapter: object | None = None
    production_strategy_registry: ProductionStrategyRegistry = field(
        default_factory=ProductionStrategyRegistry.default
    )
    service_role: str = "general"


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


def _force_native_backend(settings: SigForgeSettings) -> SigForgeSettings:
    """Native soak factories must not inherit yaml freqtrade backend."""
    if settings.execution.backend == "native":
        return settings
    return settings.model_copy(
        update={
            "execution": settings.execution.model_copy(update={"backend": "native"}),
        }
    )


def resolve_environment_credentials(
    environment: Any,
    env: EnvSettings | None,
    *,
    confirm_live: bool = False,
    credential_provider: Any = None,
) -> tuple[EnvSettings, Any]:
    """Resolve credentials + validated environment for a trading factory.

    Legacy internal API: ``environment=None`` keeps the old EnvSettings path
    (no environment guessing). Production CLI must always pass an explicit
    environment; demo/testnet never fall back to BINANCE_API_KEY.

    Returns ``(env, resolved_environment)`` where resolved_environment is
    None for legacy callers.
    """

    if environment is None:
        return env, None

    from sigforge.core.config.binance_env import (
        BinanceEnvironment,
        BinanceEnvironmentProfile,
        resolve_binance_environment,
        validate_environment_consistency,
    )

    resolved = resolve_binance_environment(environment)
    profile = BinanceEnvironmentProfile.for_environment(resolved)
    provider = credential_provider
    if provider is None:
        from sigforge.core.secrets.provider import BinanceCredentialProvider

        provider = BinanceCredentialProvider()
    creds = provider.get_credentials(resolved)
    validate_environment_consistency(
        resolved,
        endpoint=profile.endpoint,
        credential_source=creds.source,
        confirm_live=confirm_live,
    )
    resolved_env = EnvSettings(
        api_key=creds.api_key,
        api_secret=creds.api_secret,
        testnet=resolved is not BinanceEnvironment.MAINNET,
    )
    # F-2: keep the ACTUAL resolved source (explicit env var or legacy
    # fallback) so observability never mislabels it as the declared source.
    resolved_env.credential_source = creds.source
    return resolved_env, resolved


def build_app(
    mode: ExecutionMode = "paper",
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    with_execution: bool = True,
    with_memory: bool = True,
    **kwargs,
) -> SigForgeApp:
    if mode == "dry_run":
        return build_dry_run_app(
            config_dir=config_dir,
            data_dir=data_dir,
            with_execution=with_execution,
            with_memory=with_memory,
            **kwargs,
        )
    if mode == "testnet":
        return build_testnet_app(
            config_dir=config_dir,
            data_dir=data_dir,
            with_execution=with_execution,
            with_memory=with_memory,
            **kwargs,
        )
    if mode == "live":
        return build_live_app(
            config_dir=config_dir,
            data_dir=data_dir,
            with_execution=with_execution,
            with_memory=with_memory,
            **kwargs,
        )
    return build_paper_app(
        config_dir=config_dir,
        data_dir=data_dir,
        with_execution=with_execution,
        with_memory=with_memory,
        **kwargs,
    )


def build_demo_app(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    with_execution: bool = True,
    with_memory: bool = True,
    env: EnvSettings | None = None,
    settings: SigForgeSettings | None = None,
    confirm_live: bool = False,
    credential_provider: Any = None,
) -> SigForgeApp:
    """Demo Trading app (S2): canonical test-environment builder.

    Forces BinanceEnvironment.DEMO (demo-fapi.binance.com). The internal
    pipeline mode label stays "testnet" (TradingMode.TESTNET is retained as a
    legacy/internal semantic); the endpoint is governed by the environment.
    """
    from sigforge.core.config.binance_env import BinanceEnvironment

    return build_testnet_app(
        config_dir=config_dir,
        data_dir=data_dir,
        with_execution=with_execution,
        with_memory=with_memory,
        env=env,
        settings=settings,
        environment=BinanceEnvironment.DEMO,
        confirm_live=confirm_live,
        credential_provider=credential_provider,
    )


def _attach_bridge_runtime(app: Any, settings: Any, signal_store: Any) -> None:
    """Expose read-only governance/monitor objects for the /api bridge."""
    try:
        from sigforge.layer7_evolution.alpha.ops_gate import build_alpha_decay_monitor

        app.alpha_decay_monitor = build_alpha_decay_monitor(
            settings.alpha,
            signal_store,
        )
    except Exception:  # noqa: BLE001 - bridge endpoint reports NOT_WIRED when absent
        app.alpha_decay_monitor = None


def build_dry_run_app(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    with_execution: bool = True,
    with_memory: bool = True,
    env: EnvSettings | None = None,
    settings: SigForgeSettings | None = None,
    environment: Any = None,
    confirm_live: bool = False,
    credential_provider: Any = None,
) -> SigForgeApp:
    """Native Shadow dry run — Binance Demo config with allow_real_order forced false.

    S2 patch: the default execution environment is BinanceEnvironment.DEMO
    (classic testnet is retired and fail-closed); dry-run never submits real
    orders (allow_real_order=False is unchanged).
    """
    if environment is None:
        from sigforge.core.config.binance_env import BinanceEnvironment

        environment = BinanceEnvironment.DEMO
    config_dir = Path(config_dir)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    env, resolved_env = resolve_environment_credentials(
        environment,
        env,
        confirm_live=confirm_live,
        credential_provider=credential_provider,
    )
    if env is None:
        env = load_env_settings()
    settings = _force_native_backend(settings or load_sigforge_settings(config_dir))
    from sigforge.core.config.proxy import apply_data_proxy

    apply_data_proxy(settings)
    settings = _rebase_artifact_dir(settings, data_dir)
    if not settings.execution.mode_runtime_v0:
        settings = settings.model_copy(
            update={
                "execution": settings.execution.model_copy(update={"mode_runtime_v0": True}),
            }
        )
    if with_execution and not env.is_configured:
        raise ValueError(
            "Dry Run 执行需要配置 BINANCE_DEMO_API_KEY 与 "
            "BINANCE_DEMO_API_SECRET（.env 或环境变量；demo 为测试环境）"
        )

    center = ConfigCenter(config_dir)
    limits = load_risk_limits(center)
    event_store = SQLiteEventStore(data_dir / "sigforge_events.db")
    bus = _build_event_bus(event_store, settings)

    hub = MarketDataHub(bus=bus)
    attach_cache(hub, settings, str(data_dir / "sigforge_market_cache.db"))
    register_market_data_sources(hub, env, settings, data_dir=str(data_dir))
    attach_fetch_observer(hub, data_dir)

    memory = _build_memory_store(settings, data_dir, with_memory=with_memory)
    forecast_engine, research_engine, decision, evolution, _, metrics = _build_cognitive_stack(
        bus, config_dir, memory=memory, settings=settings, data_dir=data_dir, hub=hub
    )

    signal_store = SignalStore(signal_store_path(data_dir))
    forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
    evaluation_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    decision_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")

    pipeline = None
    intent_handler = None
    repository = None
    if with_execution:
        repository = Repository(data_dir / "sigforge.db")
        exchange = BinanceExchange(
            api_key=env.api_key,
            api_secret=env.api_secret,
            testnet=True,
            market_type=settings.market_type,
            exchange_id=settings.exchange,
            adapter_idempotency_v0=settings.execution.adapter_idempotency_v0,
            environment=resolved_env,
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
            mode="dry_run",
            data_dir=data_dir,
            evaluation_ledger=evaluation_ledger,
        )
    projector = _wire_ledger_projector(bus, decision_ledger, settings)
    if pipeline is not None and projector is not None:
        pipeline.ledger_projector = projector
    mode_runtime = None
    if pipeline is not None:
        mode_runtime = bind_mode_runtime(
            pipeline,
            settings,
            mode="dry_run",
            env=env,
            repository=repository,
            event_store=event_store,
            decision_ledger=decision_ledger,
            evaluation_ledger=evaluation_ledger,
        )
        intent_handler = ExecutionIntentHandler(
            pipeline,
            event_envelope_v2=settings.event.event_envelope_v2,
            production_event_wiring_v1=settings.event.production_event_wiring_v1,
            decision_ledger=decision_ledger,
            event_store=event_store,
            evaluation_ledger=evaluation_ledger,
            data_dir=data_dir,
        )
        intent_handler.register(bus)
    _apply_forecast_weights(
        forecast_engine,
        forecast_store,
        settings=settings,
        data_dir=data_dir,
        config_dir=config_dir,
    )

    app = SigForgeApp(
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
        mode="dry_run",
        config_dir=config_dir,
        risk_state_service=pipeline.risk_state_service if pipeline is not None else None,
        binance_environment=resolved_env,
        settings=settings,
        env=env,
        signal_store=signal_store,
        forecast_store=forecast_store,
        evaluation_ledger=evaluation_ledger,
        decision_ledger=decision_ledger,
        alpha_gate=_build_alpha_gate(settings, signal_store),
        alpha_decision_service=_build_alpha_decision_service(
            settings, decision_ledger
        ),
        alpha_feedback_loop=_build_alpha_feedback_loop(evaluation_ledger, settings),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
        command_bus=_maybe_command_bus(settings, bus),
        mode_runtime=mode_runtime,
    )
    if mode_runtime is not None:
        mode_runtime.attach_app(app)
    _attach_bridge_runtime(app, settings, signal_store)
    return app



def build_testnet_app(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    with_execution: bool = True,
    with_memory: bool = True,
    env: EnvSettings | None = None,
    settings: SigForgeSettings | None = None,
    environment: Any = None,
    confirm_live: bool = False,
    credential_provider: Any = None,
    production_canonical_gate: object | None = None,
) -> SigForgeApp:
    from sigforge.core.config.binance_env import (
        BinanceEnvironment,
        DeprecatedTestnetError,
    )

    if environment is BinanceEnvironment.TESTNET or (
        environment is None and with_execution
    ):
        # S1: classic Futures Testnet is retired and fail-closed. The legacy
        # environment=None path would otherwise construct the classic testnet
        # exchange (or implicitly load BINANCE_API_KEY). Explicit DEMO
        # environments remain supported (build_demo_app wiring lands in S2).
        raise DeprecatedTestnetError(
            "build_testnet_app is retired: classic Binance Futures Testnet "
            "(testnet.binancefuture.com) is fail-closed with no credential "
            "fallback; use --env demo as the test environment"
        )

    config_dir = Path(config_dir)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    strategy_decision_adapter = None
    authorization_store = None
    attempt_ledger = None
    if production_canonical_gate is None:
        from sigforge.application.production_provenance_assembly import (
            build_production_provenance_assembly,
        )

        assembly = build_production_provenance_assembly(
            config_dir=config_dir,
            data_dir=data_dir,
        )
        production_canonical_gate = assembly.gate
        strategy_decision_adapter = assembly.strategy_decision_adapter
        authorization_store = assembly.authorization_store
        attempt_ledger = assembly.attempt_ledger

    env, resolved_env = resolve_environment_credentials(
        environment,
        env,
        confirm_live=confirm_live,
        credential_provider=credential_provider,
    )
    if env is None:
        env = load_env_settings()
    settings = _force_native_backend(settings or load_sigforge_settings(config_dir))
    from sigforge.core.config.proxy import apply_data_proxy

    apply_data_proxy(settings)
    settings = _rebase_artifact_dir(settings, data_dir)
    if with_execution and not env.is_configured:
        raise ValueError(
            "Testnet 执行需要配置 BINANCE_API_KEY 与 BINANCE_API_SECRET（.env 或环境变量）"
        )

    center = ConfigCenter(config_dir)
    limits = load_risk_limits(center)
    event_store = SQLiteEventStore(data_dir / "sigforge_events.db")
    bus = _build_event_bus(event_store, settings)

    hub = MarketDataHub(bus=bus)
    attach_cache(hub, settings, str(data_dir / "sigforge_market_cache.db"))
    register_market_data_sources(hub, env, settings, data_dir=str(data_dir))
    attach_fetch_observer(hub, data_dir)

    memory = _build_memory_store(settings, data_dir, with_memory=with_memory)
    forecast_engine, research_engine, decision, evolution, _, metrics = _build_cognitive_stack(
        bus, config_dir, memory=memory, settings=settings, data_dir=data_dir, hub=hub
    )

    signal_store = SignalStore(signal_store_path(data_dir))
    forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
    evaluation_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    decision_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")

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
            adapter_idempotency_v0=settings.execution.adapter_idempotency_v0,
            environment=resolved_env,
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
            mode="testnet",
            data_dir=data_dir,
            evaluation_ledger=evaluation_ledger,
        )
    projector = _wire_ledger_projector(bus, decision_ledger, settings)
    if pipeline is not None and projector is not None:
        pipeline.ledger_projector = projector
    mode_runtime = None
    if pipeline is not None:
        mode_runtime = bind_mode_runtime(
            pipeline,
            settings,
            mode="testnet",
            env=env,
            repository=repository,
            event_store=event_store,
            decision_ledger=decision_ledger,
            evaluation_ledger=evaluation_ledger,
        )
        intent_handler = ExecutionIntentHandler(
            pipeline,
            event_envelope_v2=settings.event.event_envelope_v2,
            production_event_wiring_v1=settings.event.production_event_wiring_v1,
            decision_ledger=decision_ledger,
            event_store=event_store,
            production_canonical_gate=production_canonical_gate,
            evaluation_ledger=evaluation_ledger,
            data_dir=data_dir,
            authorization_store=authorization_store,
            attempt_ledger=attempt_ledger,
        )
        intent_handler.register(bus)
    _apply_forecast_weights(
        forecast_engine,
        forecast_store,
        settings=settings,
        data_dir=data_dir,
        config_dir=config_dir,
    )

    app = SigForgeApp(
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
        config_dir=config_dir,
        risk_state_service=pipeline.risk_state_service if pipeline is not None else None,
        binance_environment=resolved_env,
        settings=settings,
        env=env,
        signal_store=signal_store,
        forecast_store=forecast_store,
        evaluation_ledger=evaluation_ledger,
        decision_ledger=decision_ledger,
        alpha_gate=_build_alpha_gate(settings, signal_store),
        alpha_decision_service=_build_alpha_decision_service(
            settings, decision_ledger
        ),
        alpha_feedback_loop=_build_alpha_feedback_loop(evaluation_ledger, settings),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
        command_bus=_maybe_command_bus(settings, bus),
        mode_runtime=mode_runtime,
        production_canonical_gate=production_canonical_gate,
        strategy_decision_adapter=strategy_decision_adapter,
    )
    if mode_runtime is not None:
        mode_runtime.attach_app(app)
    _attach_bridge_runtime(app, settings, signal_store)
    return app



def build_live_app(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    with_execution: bool = True,
    with_memory: bool = True,
    env: EnvSettings | None = None,
    settings: SigForgeSettings | None = None,
    environment: Any = None,
    confirm_live: bool = False,
    credential_provider: Any = None,
    production_canonical_gate: object | None = None,
) -> SigForgeApp:
    """Mainnet execution — requires API keys and explicit live_trading capital guards."""
    config_dir = Path(config_dir)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    strategy_decision_adapter = None
    authorization_store = None
    attempt_ledger = None
    if production_canonical_gate is None:
        from sigforge.application.production_provenance_assembly import (
            build_production_provenance_assembly,
        )

        assembly = build_production_provenance_assembly(
            config_dir=config_dir,
            data_dir=data_dir,
        )
        production_canonical_gate = assembly.gate
        strategy_decision_adapter = assembly.strategy_decision_adapter
        authorization_store = assembly.authorization_store
        attempt_ledger = assembly.attempt_ledger

    env, resolved_env = resolve_environment_credentials(
        environment,
        env,
        confirm_live=confirm_live,
        credential_provider=credential_provider,
    )
    if env is None:
        env = load_env_settings()
    settings = _force_native_backend(settings or load_sigforge_settings(config_dir))
    from sigforge.core.config.proxy import apply_data_proxy

    apply_data_proxy(settings)
    settings = _rebase_artifact_dir(settings, data_dir)
    if settings.profile_role != "trading":
        raise ValueError(
            "LIVE BLOCKED: profile_role=%r is not 'trading' (analysis/observation "
            "profiles must not run live execution). Use a dedicated live profile "
            "with all safety flags enabled." % settings.profile_role
        )
    if with_execution and not env.is_configured:
        raise ValueError(
            "主网执行需要配置 BINANCE_API_KEY 与 BINANCE_API_SECRET（.env 或环境变量）"
        )

    center = ConfigCenter(config_dir)
    limits = load_risk_limits(center)
    event_store = SQLiteEventStore(data_dir / "sigforge_events.db")
    bus = _build_event_bus(event_store, settings)

    hub = MarketDataHub(bus=bus)
    attach_cache(hub, settings, str(data_dir / "sigforge_market_cache.db"))
    register_market_data_sources(hub, env, settings, data_dir=str(data_dir))
    attach_fetch_observer(hub, data_dir)

    memory = _build_memory_store(settings, data_dir, with_memory=with_memory)
    forecast_engine, research_engine, decision, evolution, _, metrics = _build_cognitive_stack(
        bus, config_dir, memory=memory, settings=settings, data_dir=data_dir, hub=hub
    )

    signal_store = SignalStore(signal_store_path(data_dir))
    forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
    evaluation_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    decision_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")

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
            adapter_idempotency_v0=settings.execution.adapter_idempotency_v0,
            environment=resolved_env,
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
            mode="live",
            data_dir=data_dir,
            evaluation_ledger=evaluation_ledger,
        )
    projector = _wire_ledger_projector(bus, decision_ledger, settings)
    if pipeline is not None and projector is not None:
        pipeline.ledger_projector = projector
    mode_runtime = None
    if pipeline is not None:
        mode_runtime = bind_mode_runtime(
            pipeline,
            settings,
            mode="live",
            env=env,
            repository=repository,
            event_store=event_store,
            decision_ledger=decision_ledger,
            evaluation_ledger=evaluation_ledger,
        )
        intent_handler = ExecutionIntentHandler(
            pipeline,
            event_envelope_v2=settings.event.event_envelope_v2,
            production_event_wiring_v1=settings.event.production_event_wiring_v1,
            decision_ledger=decision_ledger,
            event_store=event_store,
            production_canonical_gate=production_canonical_gate,
            evaluation_ledger=evaluation_ledger,
            data_dir=data_dir,
            authorization_store=authorization_store,
            attempt_ledger=attempt_ledger,
        )
        intent_handler.register(bus)
    _apply_forecast_weights(
        forecast_engine,
        forecast_store,
        settings=settings,
        data_dir=data_dir,
        config_dir=config_dir,
    )

    app = SigForgeApp(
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
        config_dir=config_dir,
        risk_state_service=pipeline.risk_state_service if pipeline is not None else None,
        binance_environment=resolved_env,
        settings=settings,
        env=env,
        signal_store=signal_store,
        forecast_store=forecast_store,
        evaluation_ledger=evaluation_ledger,
        decision_ledger=decision_ledger,
        alpha_gate=_build_alpha_gate(settings, signal_store),
        alpha_decision_service=_build_alpha_decision_service(
            settings, decision_ledger
        ),
        alpha_feedback_loop=_build_alpha_feedback_loop(evaluation_ledger, settings),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
        command_bus=_maybe_command_bus(settings, bus),
        mode_runtime=mode_runtime,
        production_canonical_gate=production_canonical_gate,
        strategy_decision_adapter=strategy_decision_adapter,
    )
    if mode_runtime is not None:
        mode_runtime.attach_app(app)
    _attach_bridge_runtime(app, settings, signal_store)
    return app



def build_paper_app(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    with_memory: bool = True,
    ohlcv_bars: list[dict] | None = None,
    balance_usdt: Decimal = Decimal("10000"),
    prices: dict[str, Decimal] | None = None,
    with_execution: bool = True,
    static_data: bool = False,
    settings: SigForgeSettings | None = None,
    with_cognitive: bool = True,
) -> SigForgeApp:
    config_dir = Path(config_dir)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    settings = settings or load_sigforge_settings(config_dir)
    from sigforge.core.config.proxy import apply_data_proxy

    apply_data_proxy(settings)
    settings = _rebase_artifact_dir(settings, data_dir)
    # Paper harness always uses FakeExchange OMS — do not inherit soak yaml (freqtrade + close-only fallback).
    if settings.execution.backend != "paper":
        settings = settings.model_copy(
            update={
                "execution": settings.execution.model_copy(update={"backend": "paper"}),
            }
        )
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
    bus = _build_event_bus(event_store, settings)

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
        attach_fetch_observer(hub, data_dir)
        bars = _default_uptrend_bars()

    memory = _build_memory_store(settings, data_dir, with_memory=with_memory)
    signal_store = SignalStore(signal_store_path(data_dir))
    forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
    evaluation_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    decision_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    projector = _wire_ledger_projector(bus, decision_ledger, settings)
    if with_cognitive:
        forecast_engine, research_engine, decision, evolution, memory, metrics = _build_cognitive_stack(
            bus, config_dir, memory=memory, settings=settings, data_dir=data_dir, hub=hub
        )
        _apply_forecast_weights(
            forecast_engine,
            forecast_store,
            settings=settings,
            data_dir=data_dir,
            config_dir=config_dir,
        )
    else:
        forecast_engine = None
        research_engine = None
        decision = None
        evolution = None
        metrics = None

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
            mode="paper",
            data_dir=data_dir,
            evaluation_ledger=evaluation_ledger,
        )
        if projector is not None:
            pipeline.ledger_projector = projector
        intent_handler = ExecutionIntentHandler(
            pipeline,
            event_envelope_v2=settings.event.event_envelope_v2,
            production_event_wiring_v1=settings.event.production_event_wiring_v1,
            decision_ledger=decision_ledger,
            event_store=event_store,
            evaluation_ledger=evaluation_ledger,
            data_dir=data_dir,
        )
        intent_handler.register(bus)

    mode_runtime = None
    if pipeline is not None:
        # When mode_runtime_v0 ON, bind process/.env keys so promote readiness
        # can see BINANCE_* — flag OFF still skips ModeRuntime (env unused).
        runtime_env = (
            load_env_settings() if settings.execution.mode_runtime_v0 else None
        )
        mode_runtime = bind_mode_runtime(
            pipeline,
            settings,
            mode="paper",
            env=runtime_env,
            repository=repository,
            event_store=event_store,
            decision_ledger=decision_ledger,
            evaluation_ledger=evaluation_ledger,
        )

    app = SigForgeApp(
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
        config_dir=config_dir,
        risk_state_service=pipeline.risk_state_service if pipeline is not None else None,
        settings=settings,
        signal_store=signal_store,
        forecast_store=forecast_store,
        evaluation_ledger=evaluation_ledger,
        decision_ledger=decision_ledger,
        alpha_gate=_build_alpha_gate(settings, signal_store),
        alpha_decision_service=_build_alpha_decision_service(
            settings, decision_ledger
        ),
        alpha_feedback_loop=_build_alpha_feedback_loop(evaluation_ledger, settings),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
        command_bus=_maybe_command_bus(settings, bus),
        mode_runtime=mode_runtime,
    )
    if mode_runtime is not None:
        mode_runtime.attach_app(app)
    _attach_bridge_runtime(app, settings, signal_store)
    return app



def build_observer_app(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    settings: SigForgeSettings | None = None,
) -> SigForgeApp:
    """Build a strict read-only observer app with zero model training, DB writes, or frozen cognitive stack.

    Enforces clear startup boundaries between observation, research, training, and execution (D02).
    Never imports or executes ``factory_cognitive`` or ``training.bootstrap``.
    """
    config_dir = Path(config_dir)
    data_dir = Path(data_dir)
    base_settings = settings or SigForgeSettings(profile_role="analysis")
    safe_settings = base_settings.model_copy(
        update={
            "profile_role": "analysis",
            "execution": base_settings.execution.model_copy(update={"backend": "paper"}),
            "layer_health": base_settings.layer_health.model_copy(update={"enabled": False}),
            "alerts": base_settings.alerts.model_copy(update={"enabled": False, "run_on_serve": False}),
        }
    )
    bus = InProcessEventBus()
    hub = MarketDataHub(bus=bus)
    return SigForgeApp(
        bus=bus,
        hub=hub,
        forecast_engine=None,  # type: ignore[arg-type]
        research_engine=None,  # type: ignore[arg-type]
        decision=None,  # type: ignore[arg-type]
        pipeline=None,
        intent_handler=None,
        evolution=None,
        memory=None,  # type: ignore[arg-type]
        metrics=None,  # type: ignore[arg-type]
        event_store=None,  # type: ignore[arg-type]
        repository=None,
        mode="paper",
        config_dir=config_dir,
        risk_state_service=None,
        settings=safe_settings,
        signal_store=None,
        forecast_store=None,
        evaluation_ledger=None,
        decision_ledger=None,
        alpha_gate=None,
        alpha_decision_service=None,
        alpha_feedback_loop=None,
        data_market_mode=safe_settings.data_market_mode,
        data_dir=data_dir,
        command_bus=None,
        mode_runtime=None,
        service_role="observer",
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


def _record_authority_evidence(
    app: Any,
    trace_id: str,
    authority: Any,
) -> None:
    """Append-only authority decision evidence into the DecisionLedger.

    P0-B audit projection: one ``ALPHA_AUTHORITY`` record per analyze trace
    (idempotent via ``has_stage``). Never raises and never changes the
    authority verdict; the trade path must not depend on this write.
    """
    ledger = getattr(app, "decision_ledger", None)
    if ledger is None:
        return
    try:
        if ledger.has_stage(trace_id, "ALPHA_AUTHORITY"):
            return
        ledger.append(
            correlation_id=trace_id,
            stage="ALPHA_AUTHORITY",
            ref_id=authority.alpha_ref,
            payload=authority.to_dict(),
        )
    except Exception:  # noqa: BLE001 - audit must never block the trade path
        logger.warning("authority evidence write failed trace=%s", trace_id)


def _record_shadow_runtime_evidence(
    app: Any,
    trace_id: str,
    resolved: dict[str, Any],
) -> None:
    """Append-only shadow runtime evidence (eligible/rejected) projection.

    P0-B correlation: shares ``correlation_id=trace_id`` with the
    ``ALPHA_AUTHORITY`` record so resolver output and authority verdict are
    traceable as one chain. Persists a lean summary (refs + counts + rejected
    reasons), never the full signal payloads. Never raises and never changes
    the decision path.
    """
    ledger = getattr(app, "decision_ledger", None)
    if ledger is None:
        return
    try:
        if ledger.has_stage(trace_id, "ALPHA_SHADOW_RUNTIME"):
            return
        eligible = list(resolved.get("eligible") or [])
        rejected = list(resolved.get("rejected") or [])
        ledger.append(
            correlation_id=trace_id,
            stage="ALPHA_SHADOW_RUNTIME",
            ref_id=(eligible[0].get("alpha_ref") if eligible else None),
            payload={
                "symbol": resolved.get("symbol"),
                "regime": resolved.get("regime"),
                "mode": resolved.get("mode"),
                "eligible_count": len(eligible),
                "eligible_refs": [
                    e.get("alpha_ref")
                    for e in eligible
                    if isinstance(e, dict)
                ],
                "rejected_count": len(rejected),
                "rejected_refs": [
                    r.get("alpha_ref")
                    for r in rejected
                    if isinstance(r, dict)
                ],
                "rejected_reasons": {
                    r.get("alpha_ref"): r.get("reasons")
                    for r in rejected
                    if isinstance(r, dict) and r.get("alpha_ref")
                },
            },
        )
    except Exception:  # noqa: BLE001 - audit must never block the trade path
        logger.warning("shadow runtime evidence write failed trace=%s", trace_id)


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

        from sigforge.application.emergency_gate import is_emergency_active
        from sigforge.layer7_evolution.alpha import ops_gate

        emergency_active = False
        if self._app.pipeline is not None and self._app.pipeline.trading_context is not None:
            emergency_active = is_emergency_active(self._app.pipeline.trading_context)

        capital_ok = ops_gate.capital_thin_limits_configured(
            capital_thin_limits_v0=self._app.settings.execution.capital_thin_limits_v0,
            live_capital_max_usdt=self._app.settings.capital_thin_limits.live_capital_max_usdt,
        )

        ft_ok = (
            self._ops_gate_ft_health_ok()
            if gate_settings.require_ft_health
            else None
        )
        decay_mon = ops_gate.build_alpha_decay_monitor(
            self._app.settings.alpha,
            getattr(self._app, "signal_store", None),
        )

        if self._app.settings.execution.ops_gate_phases_v0:
            result = ops_gate.evaluate_ops_gate_phased(
                self._app.evaluation_ledger,
                self._app.settings.alpha,
                emergency_active=emergency_active,
                capital_configured=capital_ok,
                ft_health_ok=ft_ok,
                decay_monitor=decay_mon,
                phase="all",
            )
        else:
            result = ops_gate.evaluate_ops_gate(
                self._app.evaluation_ledger,
                self._app.settings.alpha,
                ft_health_ok=ft_ok,
                decay_monitor=decay_mon,
            )
        self._ops_gate_cache = (now, result)
        return result

    def _ops_gate_soft_block(self, intent) -> tuple[object | None, str]:
        if self._app.settings is None or self._app.evaluation_ledger is None:
            return None, ""

        from sigforge.application.emergency_gate import is_emergency_active
        from sigforge.layer7_evolution.alpha import ops_gate

        gate_settings = self._app.settings.alpha.ops_gate
        result = self._cached_ops_gate_result()
        if result is None:
            return None, ""

        emergency_active = False
        if self._app.pipeline is not None and self._app.pipeline.trading_context is not None:
            emergency_active = is_emergency_active(self._app.pipeline.trading_context)

        gate_result = result
        if self._app.settings.execution.ops_gate_phases_v0:
            gate_result = result.phase2

        blocked, reason = ops_gate.should_soft_block_open(
            mode=self._app.mode,
            intent_type=intent.intent_type,
            result=gate_result,
            settings=gate_settings,
            emergency_active=emergency_active,
        )
        return result, reason if blocked else ""

    async def _publish_trade_intent(
        self,
        trace_id: str,
        intent,
        *,
        data_gate=None,
    ) -> tuple[str | None, str | None]:
        mode = str(getattr(self._app, "mode", "") or "")
        if mode.strip().lower() == "live":
            # T2 Wave D (ADR-0515): I6 — invariant violation rejects the intent
            # fail-closed before it can reach the Frozen execution path.
            from sigforge.application.cross_state_invariant import (
                evaluate_cross_state_invariants,
                invariant_rejection_for,
                snapshot_from_app,
            )

            verdict = evaluate_cross_state_invariants(snapshot_from_app(self._app))
            if not verdict.ok:
                rejection = invariant_rejection_for(verdict, intent_id=intent.intent_id)
                logger.warning(
                    "cross-state invariant blocked intent trace=%s reasons=%s",
                    trace_id,
                    verdict.reasons,
                )
                from sigforge.application.trade_gate_ledger import record_gate_ledger

                record_gate_ledger(
                    getattr(self._app, "decision_ledger", None),
                    correlation_id=trace_id,
                    gate="CROSS_STATE_INVARIANT",
                    verdict={
                        "allowed": False,
                        "reason": rejection.reason,
                        "violated": rejection.violated,
                        "opens_blocked": rejection.opens_blocked,
                    },
                )
                return "cross_state_invariant", "; ".join(verdict.reasons)
        from sigforge.application.data_gate import should_block_open_for_data_gate
        from sigforge.application.trade_intent_publish import ensure_trade_intent_published

        gate_result, block_reason = self._ops_gate_soft_block(intent)
        if block_reason:
            logger.warning("soft-blocked trade intent trace=%s reason=%s", trace_id, block_reason)
            from sigforge.application.trade_gate_ledger import record_gate_ledger

            record_gate_ledger(
                getattr(self._app, "decision_ledger", None),
                correlation_id=trace_id,
                gate="OPS_GATE",
                verdict={
                    "allowed": False,
                    "reason": block_reason,
                    "verdict": getattr(gate_result, "verdict", None),
                },
            )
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
            return "ops_gate_block", block_reason

        blocked, dg_reason = should_block_open_for_data_gate(intent, data_gate)
        if blocked:
            logger.warning("data-gate blocked trade intent trace=%s reason=%s", trace_id, dg_reason)
            if self._app.evaluation_ledger is not None:
                verdict_val = (
                    getattr(data_gate, "verdict", None)
                    if not isinstance(data_gate, dict)
                    else data_gate.get("verdict")
                )
                self._app.evaluation_ledger.append(
                    trace_id=trace_id,
                    symbol=intent.symbol,
                    kind="data_gate_block",
                    payload={
                        "intent_type": getattr(intent.intent_type, "value", str(intent.intent_type)),
                        "mode": self._app.mode,
                        "verdict": verdict_val,
                        "reason": dg_reason,
                    },
                )
            return "data_gate_block", dg_reason

        # Structural provenance validation fails closed before publish.
        from sigforge.layer4_decision.provenance import validate_provenance

        verdict = validate_provenance(intent)
        if not verdict.passed:
            logger.warning(
                "provenance-blocked trade intent trace=%s reasons=%s",
                trace_id,
                verdict.reasons,
            )
            if self._app.evaluation_ledger is not None:
                self._app.evaluation_ledger.append(
                    trace_id=trace_id,
                    symbol=intent.symbol,
                    kind="provenance_block",
                    payload={
                        "intent_type": getattr(
                            intent.intent_type, "value", str(intent.intent_type)
                        ),
                        "mode": self._app.mode,
                        "reasons": list(verdict.reasons),
                    },
                )
            return "provenance_block", "; ".join(verdict.reasons)

        if mode.strip().lower() in {"live", "testnet"}:
            from sigforge.application.production_canonical_gate import (
                ProductionCanonicalGateError,
                ProductionCanonicalTradeIntentGate,
            )

            canonical_gate = getattr(self._app, "production_canonical_gate", None)
            if canonical_gate is None:
                canonical_gate = ProductionCanonicalTradeIntentGate(None)
            try:
                canonical_gate.validate(intent)
            except ProductionCanonicalGateError as exc:
                logger.warning(
                    "canonical provenance blocked trade intent trace=%s reason=%s",
                    trace_id,
                    exc,
                )
                if self._app.evaluation_ledger is not None:
                    self._app.evaluation_ledger.append(
                        trace_id=trace_id,
                        symbol=intent.symbol,
                        kind="canonical_provenance_block",
                        payload={
                            "intent_type": getattr(
                                intent.intent_type, "value", str(intent.intent_type)
                            ),
                            "mode": self._app.mode,
                            "reason": str(exc),
                        },
                    )
                return "canonical_provenance_block", str(exc)

        pew_v1 = bool(
            self._app.settings and self._app.settings.event.production_event_wiring_v1
        )
        await ensure_trade_intent_published(
            self._app.bus,
            intent,
            trace_id=trace_id,
            event_envelope_v2=bool(
                self._app.settings and self._app.settings.event.event_envelope_v2
            ),
            decision_ledger=self._app.decision_ledger if pew_v1 else None,
            event_store=self._app.event_store if pew_v1 else None,
        )
        return None, None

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
        data_gate_path: str | None = None,
        publish_trade_intent: bool = True,
        alpha_provider: Callable[[str, int, str], list] | None = None,
        alpha_authority_approved: bool = False,
        candidate_selection: Any | None = None,
    ) -> AnalyzeResult:
        def _step(msg: str) -> None:
            if progress is not None:
                progress(msg)

        trace = trace_id or new_trace_id()
        from sigforge.application.live_credible import LIVE_CREDIBLE_PROFILE, require_live_preflight
        from sigforge.core.observability.analysis_trace.context import bind_recorder, reset_recorder
        from sigforge.core.observability.analysis_trace.recorder import NullRecorder, TraceRecorder
        from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore, trace_root

        # live-preflight is a live/testnet readiness gate (API keys, layer_health).
        # Paper / static harness disables layer_health and often has no LLM key — skip there.
        if profile == LIVE_CREDIBLE_PROFILE and self._app.mode != "paper":
            require_live_preflight(self._app, symbol, profile=profile)

        cfg = getattr(self._app.settings, "observability", None) if self._app.settings else None
        at = cfg.analysis_trace if cfg else None
        token = None
        rec: TraceRecorder | NullRecorder = NullRecorder()
        if at and at.enabled:
            try:
                store = AnalysisTraceStore(trace_root(at.data_root))
                # Traces of processes killed mid-analysis never finalize; close
                # them as abandoned (no analysis runs anywhere near an hour).
                store.abandon_stale_running(older_than=timedelta(hours=1))
                store.start_trace(trace, symbol=symbol, profile=profile or "")
                rec = TraceRecorder(
                    store,
                    trace,
                    capture_llm=at.capture.llm_full_text,
                    capture_tool=at.capture.tool_io,
                    capture_calc=at.capture.calc_steps,
                    max_artifact_bytes=at.limits.max_artifact_bytes,
                    max_calc_steps=at.limits.max_calc_steps_per_span,
                )
                token = bind_recorder(rec)
            except Exception:
                logger.exception("analysis trace bind failed trace=%s", trace)
                rec = NullRecorder()
                token = None

        decision_summary: dict = {}
        finalize_status = "ok"
        try:
            from sigforge.application.decision_pipeline import (
                prepare_snapshot,
                run_alpha_decision,
                run_alpha_gate,
                run_council,
                run_forecast,
                run_research,
                run_scenario,
            )

            snapshot, horizon, runtime_ctx = await prepare_snapshot(
                self._app,
                symbol,
                timeframe=timeframe,
                profile=profile,
                trace_id=trace,
                progress=progress,
                horizon=horizon,
                data_gate_path=data_gate_path,
            )
            runtime = runtime_ctx.flags
            lh_cfg = runtime_ctx.lh_cfg
            layer_checks = runtime_ctx.layer_checks

            alpha_resolver = None
            if alpha_provider is not None:
                # Phase B: production alpha signals -> Wave I resolver gate ->
                # DecisionOrchestrator shadow. Advisory only; mode is hard-bound
                # to shadow so a live signal can never enter the decision path
                # through this seam. Default (alpha_provider=None) is untouched.
                from sigforge.layer7_evolution.alpha.runtime_factory import (
                    build_alpha_runtime_resolver,
                )

                alpha_resolver = build_alpha_runtime_resolver(
                    self._app,
                    alpha_provider,
                    symbol=symbol,
                    horizon=horizon,
                    mode="shadow",
                )
            elif profile and self._app.settings is not None:
                # Production shadow runtime - when the resolved
                # profile enables it, build the real production provider and
                # run it through the same advisory resolver. Default (flag
                # off) is untouched.
                from sigforge.layer2_factor.profiles import resolve_profile

                resolved_profile = resolve_profile(self._app.settings, profile)
                if resolved_profile.alpha_runtime_enabled:
                    from sigforge.layer7_evolution.alpha.production_provider import (
                        build_production_alpha_provider,
                    )
                    from sigforge.layer7_evolution.alpha.runtime_factory import (
                        build_alpha_runtime_resolver,
                    )

                    production_provider = build_production_alpha_provider(
                        self._app,
                        profile=profile,
                    )
                    if production_provider is not None:
                        alpha_resolver = build_alpha_runtime_resolver(
                            self._app,
                            production_provider,
                            symbol=symbol,
                            horizon=horizon,
                            mode="shadow",
                        )

            forecast, regime_hint = await run_forecast(
                self._app,
                symbol,
                snapshot,
                horizon=horizon,
                trace_id=trace,
                profile=profile,
                runtime=runtime,
                lh_cfg=lh_cfg,
                layer_checks=layer_checks,
                progress=progress,
            )

            scenario = await run_scenario(
                self._app,
                symbol,
                snapshot,
                profile=profile,
                lh_cfg=lh_cfg,
                layer_checks=layer_checks,
                progress=progress,
            )

            research = await run_research(
                self._app,
                symbol,
                snapshot,
                trace_id=trace,
                lh_cfg=lh_cfg,
                layer_checks=layer_checks,
                progress=progress,
            )

            state, intent = await run_council(
                self._app,
                symbol,
                snapshot,
                forecast,
                research,
                scenario,
                trace_id=trace,
                has_position=has_position,
                position_side=position_side,
                publish=True,
                # publish_trade_intent=False is a hard "no TradeIntent leaves
                # this call" contract: it also suppresses the legacy direct
                # supervisor publication (handler-less paper/dry_run apps).
                publish_intent=publish_trade_intent
                and _legacy_publish_allowed(
                    self._app.mode,
                    self._app.intent_handler is not None,
                ),
                runtime=runtime,
                progress=progress,
                alpha_resolver=alpha_resolver,
            )
            decision = state.get("decision")

            data_gate_meta = snapshot.metadata.get("data_gate")
            if intent is not None and data_gate_meta:
                from sigforge.application.data_gate import OpenDataVerdict, apply_verdict_to_intent

                intent = apply_verdict_to_intent(
                    intent,
                    OpenDataVerdict.model_validate(data_gate_meta),
                )

            alpha_authority = None
            if (
                alpha_provider is not None
                and intent is not None
                and state.get("alpha_resolved")
            ):
                # Evaluate Decision Authority from the resolver
                # output (same registry/health/decay/evidence sources). Only an
                # approved ENHANCE_ACTIVE verdict is additively bound to the
                # intent (strategy_source) and may feed the gate; every other
                # state / default mode keeps zero decision impact.
                from sigforge.layer7_evolution.alpha.authority import (
                    AlphaAuthorityState,
                    bind_authority_to_intent,
                )
                from sigforge.layer7_evolution.alpha.runtime_factory import (
                    evaluate_authority_from_resolved,
                )

                decision_settings = getattr(
                    getattr(self._app.settings, "alpha", None),
                    "decision",
                    None,
                )
                integration_mode = (
                    decision_settings.integration_mode
                    if decision_settings is not None
                    else "audit_only"
                )
                alpha_authority = evaluate_authority_from_resolved(
                    self._app,
                    state.get("alpha_resolved"),
                    symbol=symbol,
                    regime=str(state.get("regime") or ""),
                    integration_mode=integration_mode,
                    human_approved=(
                        None if not alpha_authority_approved else True
                    ),
                )
                _record_authority_evidence(self._app, trace, alpha_authority)
                _record_shadow_runtime_evidence(
                    self._app,
                    trace,
                    state.get("alpha_resolved"),
                )
                from sigforge.application.trade_gate_ledger import record_gate_ledger

                record_gate_ledger(
                    getattr(self._app, "decision_ledger", None),
                    correlation_id=trace,
                    gate="ALPHA_AUTHORITY",
                    verdict=alpha_authority.to_dict(),
                )
                if (
                    alpha_authority.state is AlphaAuthorityState.ENHANCE_ACTIVE
                ):
                    intent = bind_authority_to_intent(intent, alpha_authority)

            # Deterministic decision fusion + risk-based sizing
            # (decision_fusion_v0 flag, default OFF -> PM heuristic unchanged).
            fusion_verdict = None
            fusion_sizing = None
            fusion_candidate = None
            fusion_universe = None
            if intent is not None:
                from sigforge.core.config.center import ConfigCenter
                from sigforge.layer2_factor.profiles import resolve_profile
                from sigforge.layer4_decision.fusion import (
                    apply_fusion_to_intent,
                    fuse_decision,
                )
                from sigforge.layer4_decision.sizing import (
                    estimate_volatility_pct,
                    risk_based_size,
                )

                resolved_profile = resolve_profile(self._app.settings, profile)
                if resolved_profile.decision_fusion_v0:
                    raw_limits = ConfigCenter(
                        str(getattr(self._app, "config_dir", "config"))
                    ).load("sigforge_risk")

                    class _Limits:
                        pass

                    limits = _Limits()
                    limits.max_position_pct = float(
                        raw_limits.get("max_position_pct", 0.08)
                    )
                    limits.max_risk_per_trade_pct = float(
                        raw_limits.get("max_risk_per_trade_pct", 0.015)
                    )

                    risk_obj = state.get("risk")
                    risk_approved = bool(getattr(risk_obj, "approved", True))

                    # Certified measured edge ONLY: from the Alpha Authority
                    # ENHANCE_ACTIVE verdict; absent authority edge stays None.
                    alpha_edge = None
                    alpha_bias = None
                    if (
                        alpha_authority is not None
                        and alpha_authority.state is AlphaAuthorityState.ENHANCE_ACTIVE
                    ):
                        alpha_edge = alpha_authority.edge_bps
                        resolved = state.get("alpha_resolved") or {}
                        eligible = resolved.get("eligible") or []
                        if eligible:
                            entry = eligible[0]
                            signal = (
                                entry.get("signal")
                                if isinstance(entry, dict)
                                else getattr(entry, "signal", None)
                            )
                            if signal is not None:
                                alpha_bias = (
                                    signal.get("bias")
                                    if isinstance(signal, dict)
                                    else getattr(signal, "bias", None)
                                )

                    candidate = None
                    if candidate_selection is not None:
                        for cand in candidate_selection.candidates:
                            if getattr(cand, "symbol", "") == symbol:
                                candidate = cand
                                break
                    if candidate is not None:
                        fusion_candidate = candidate
                        fusion_universe = getattr(
                            candidate_selection, "universe_provenance", None
                        )

                    regime_v2 = None
                    if (
                        snapshot is not None
                        and isinstance(snapshot.metadata, dict)
                        and snapshot.metadata.get("regime_v2")
                    ):
                        regime_v2 = snapshot.metadata.get("regime_v2")

                    fusion_verdict = fuse_decision(
                        forecast=state.get("forecast"),
                        alpha_edge_bps=alpha_edge,
                        alpha_bias=alpha_bias,
                        regime=str(state.get("regime") or ""),
                        regime_probability=regime_v2,
                        risk_approved=risk_approved,
                        candidate_rank=(
                            getattr(candidate, "candidate_rank", None)
                            if candidate is not None
                            else None
                        ),
                    )
                    stop_pct = (
                        float(intent.exit.stop_loss_pct)
                        if intent.exit is not None
                        else 0.02
                    )
                    # HG-VOL-SIZING-1026: the HAR 24h forecast once the model is
                    # qualified (paper + PASS), else the 20-bar estimate.
                    from sigforge.application.volatility_sizing import (
                        closed_1h_bars,
                        sizing_volatility,
                    )

                    volatility_pct, volatility_provenance = sizing_volatility(
                        getattr(self._app, "data_dir", None), symbol,
                        estimate_volatility_pct(snapshot.ohlcv),
                        recent_bars=closed_1h_bars(snapshot.ohlcv, getattr(snapshot, "timeframe", None)),
                    )
                    fusion_sizing = risk_based_size(
                        risk_limits=limits,
                        volatility_pct=volatility_pct,
                        rationale_extra=volatility_provenance,
                        edge_bps=alpha_edge,
                        stop_loss_pct=stop_pct,
                        confidence=float(fusion_verdict.confidence),
                        leverage_cap=int(intent.leverage or 1),
                    )
                    intent = apply_fusion_to_intent(intent, fusion_verdict, fusion_sizing)

            if intent is not None and self._app.intent_handler is not None:
                gate_result = run_alpha_gate(
                    self._app,
                    symbol,
                    forecast,
                    state,
                    profile=profile,
                    alpha_authority=alpha_authority,
                )
                from sigforge.application.trade_gate_ledger import record_gate_ledger

                record_gate_ledger(
                    getattr(self._app, "decision_ledger", None),
                    correlation_id=trace,
                    gate="ALPHA_GATE",
                    verdict={
                        "allowed": gate_result.allowed,
                        "reason": gate_result.reason,
                        "expected_edge_bps": gate_result.expected_edge_bps,
                    },
                )
                if gate_result.allowed:
                    if self._app.pipeline is not None:
                        self._app.pipeline.expected_edge_bps = gate_result.expected_edge_bps
                    alpha_result = run_alpha_decision(
                        self._app,
                        symbol,
                        forecast,
                        state,
                        intent,
                        trace,
                    )
                    intent = alpha_result.get("intent", intent)
                    # Canonical provenance assembly (council + alpha +
                    # opportunity seam) before publish. strategy_source stays a
                    # legacy carrier; build never writes to it.
                    from sigforge.layer4_decision.provenance import build_provenance

                    intent = build_provenance(
                        intent,
                        decision=state.get("decision"),
                        alpha=alpha_authority,
                        decision_id=(
                            str(alpha_result.get("decision_id"))
                            if alpha_result.get("decision_id")
                            else None
                        ),
                        strategy_id=(
                            str(alpha_result.get("strategy_id"))
                            if alpha_result.get("strategy_id")
                            else None
                        ),
                        regime=str(state.get("regime") or ""),
                        opportunity=fusion_candidate,
                        universe_provenance=fusion_universe,
                        model_version="",
                        direction_reason=(
                            fusion_verdict.direction_reason
                            if fusion_verdict is not None
                            else None
                        ),
                        sizing_rationale=(
                            fusion_sizing.sizing_rationale
                            if fusion_sizing is not None
                            else None
                        ),
                    )
                    # T6 (ADR-0515): enrich the canonical block to v2 with
                    # deterministic decision-environment identity. Enrichment is
                    # observational and must never break the decision path.
                    from sigforge.application.provenance_env import (
                        decision_environment_stamp,
                    )
                    from sigforge.application.regime_version import (
                        regime_version_from_settings,
                    )
                    from sigforge.application.snapshot_identity import (
                        snapshot_input_hash,
                    )
                    from sigforge.persistence.manifest import (
                        model_artifact_identity,
                    )
                    from sigforge.layer4_decision.provenance import (
                        build_provenance_v2,
                    )

                    _stamp = decision_environment_stamp()
                    _snap_hash = snapshot_input_hash(snapshot)
                    _art_dir = getattr(
                        getattr(self._app.settings, "forecast", None),
                        "prediction",
                        None,
                    )
                    _art_dir = (
                        getattr(_art_dir, "artifact_dir", None)
                        if _art_dir is not None
                        else None
                    )
                    _model_hash = (
                        model_artifact_identity(_art_dir)
                        if _art_dir is not None
                        else None
                    )
                    intent = build_provenance_v2(
                        intent,
                        code_version=_stamp.get("code_version"),
                        config_hash=_stamp.get("config_hash"),
                        dependency_fingerprint=_stamp.get("dependency_fingerprint"),
                        # AR-01 Stage 2: canonical V3 regime version from the
                        # same effective k2/k3 that produced the V3 stash.
                        regime_version=regime_version_from_settings(self._app.settings),
                        # T6-R: real decision-input identity (snapshot) and
                        # artifact-directory identity (manifest same-source).
                        input_snapshot_hash=_snap_hash,
                        model_artifact_hash=_model_hash,
                    )
                    if publish_trade_intent:
                        block_key, block_reason = await self._publish_trade_intent(
                            trace,
                            intent,
                            data_gate=data_gate_meta,
                        )
                        if block_reason and block_key:
                            state[block_key] = block_reason
                elif self._app.evaluation_ledger is not None:
                    regime = state.get("regime", regime_hint)
                    self._app.evaluation_ledger.append(
                        trace_id=trace,
                        symbol=symbol,
                        kind="signal_alpha",
                        regime=regime,
                        payload={
                            "status": "rejected",
                            "reason": gate_result.reason,
                            "expected_edge_bps": gate_result.expected_edge_bps,
                        },
                    )

            layer_health_report = None
            if lh_cfg and lh_cfg.enabled:
                from sigforge.application.layer_health import (
                    check_l6_memory_recall,
                    require_healthy,
                )

                reasoning = state.get("reasoning_chain") or []
                layer_checks.append(check_l6_memory_recall(reasoning, lh_cfg))
                layer_health_report = require_healthy(layer_checks, lh_cfg)
                snapshot.metadata["layer_health"] = layer_health_report.model_dump(mode="json")

            _step("生成报告 …")
            report = await build_report_async(trace_id=trace, state=state, intent=intent)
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
                    timeframe=snapshot.timeframe,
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

            intent_type = None
            if intent is not None:
                raw_type = getattr(intent, "intent_type", None)
                intent_type = getattr(raw_type, "value", raw_type)
            decision_summary = {
                "action": getattr(decision, "action", None) if decision else None,
                "regime": state.get("regime"),
                "intent_type": intent_type,
            }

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
        except asyncio.CancelledError:
            # e.g. analyze-all time budget: not an Exception, and not "ok".
            finalize_status = "cancelled"
            raise
        except Exception:
            finalize_status = "error"
            raise
        finally:
            try:
                rec.finalize(status=finalize_status, decision_summary=decision_summary)
            except Exception:
                pass
            if token is not None:
                reset_recorder(token)
