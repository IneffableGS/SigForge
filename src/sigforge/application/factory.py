from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Literal

from sigforge.application.execution_handler import ExecutionIntentHandler
from sigforge.application.mode_runtime import ModeRuntime, bind_mode_runtime
from sigforge.application.schema import AnalyzeResult
from sigforge.core.config.center import ConfigCenter
from sigforge.core.config.errors import validate_recovery_risk_guard_interlock
from sigforge.core.config.settings import (
    EnvSettings,
    SigForgeSettings,
    load_env_settings,
    load_provider_env_settings,
    load_sigforge_settings,
)
from sigforge.core.event_bus.compat import to_envelope
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.core.events.command_bus import InProcessCommandBus
from sigforge.core.events.schema_registry import SchemaRegistry
from sigforge.core.observability.metrics import Metrics
from sigforge.core.observability.trace import new_trace_id
from sigforge.intelligence.tools.builtins import build_builtin_registry
from sigforge.layer1_data.hub import MarketDataHub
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
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer3_research.plugin_registry import register_research_plugins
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
from sigforge.layer7_evolution.alpha.gate import AlphaGate
from sigforge.layer7_evolution.alpha.decision_service import AlphaDecisionService
from sigforge.layer7_evolution.alpha.ops_gate import build_alpha_decay_monitor
from sigforge.layer7_evolution.service import EvolutionService
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from sigforge.persistence.event_store import SQLiteEventStore
from sigforge.persistence.repository import Repository
from sigforge.persistence.signal_store import SignalStore

ExecutionMode = Literal["paper", "dry_run", "testnet", "live"]

_SPINE_REGISTRY_TYPES = (
    EventType.TRADE_INTENT,
    EventType.TRADE_INTENT_SUBMITTED,
    EventType.OUTCOME,
    EventType.OUTCOME_RECORDED,
    EventType.PREDICTION_PUBLISHED,
    EventType.FORECAST,
)


def _build_event_bus(
    event_store: SQLiteEventStore,
    settings: SigForgeSettings,
) -> InProcessEventBus:
    registry: SchemaRegistry | None = None
    strict = settings.event.schema_registry_strict
    if strict:
        registry = SchemaRegistry()
        for event_type in _SPINE_REGISTRY_TYPES:
            for version in ("v1", "legacy"):
                registry.register(
                    str(event_type),
                    kind="event",
                    version=version,
                    compatibility="backward",
                )
    return InProcessEventBus(
        store=event_store,
        registry=registry,
        strict_registry=strict,
    )


def _wire_ledger_projector(
    bus: InProcessEventBus,
    ledger: DecisionLedger,
    settings: SigForgeSettings,
) -> DecisionLedgerProjector | None:
    if not settings.event.ledger_projector_v1:
        return None
    projector = DecisionLedgerProjector(ledger)

    async def _on_event(event) -> None:
        await projector.project(to_envelope(event))

    for event_type in projector.interested_types:
        bus.subscribe(event_type, _on_event)
    return projector


def _maybe_command_bus(
    settings: SigForgeSettings,
    bus: InProcessEventBus,
) -> InProcessCommandBus | None:
    if not settings.event.command_bus_v1:
        return None
    registry = SchemaRegistry() if settings.event.schema_registry_strict else None
    return InProcessCommandBus(registry=registry, event_bus=bus)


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
    bandit_recorder: Any | None = None
    alpha_feedback_loop: Any | None = None
    data_market_mode: str = "mainnet"
    data_dir: Path = Path("data")
    config_dir: Path = Path("config")
    risk_state_service: Any | None = None
    command_bus: InProcessCommandBus | None = None
    mode_runtime: ModeRuntime | None = None
    binance_environment: Any | None = None


def _resolve_signal_bridge_path(settings: SigForgeSettings, data_dir: Path) -> Path:
    return _resolve_bridge_path(
        Path(settings.execution.freqtrade.signal_bridge), data_dir
    )


def _resolve_bridge_path(bridge_path: Path, data_dir: Path) -> Path:
    """Single SignalBridge path convention (S1-A).

    Canonical profile-data design: config paths are repo-relative
    (``data/sigforge_signals.db``). The default repo data dir keeps that path
    as-is (``data/sigforge_signals.db``); an isolated profile data dir rebases
    the repo-relative path under the active data root
    (``data/<profile>/data/sigforge_signals.db``) so a profile run never
    reads/writes canonical state. Absolute paths are kept unchanged.
    """
    if bridge_path.is_absolute():
        return bridge_path
    if bridge_path.parts and bridge_path.parts[0] == data_dir.name:
        return bridge_path
    return data_dir / bridge_path


def signal_store_path(data_dir: Path) -> Path:
    """Canonical SignalStore DB location for a data dir.

    Contract (Sprint 2A): SignalStore lives at ``<data_dir>/sigforge_signals.db``
    while SignalBridge lives at the resolver path (``<data_dir>/data/...`` for
    isolated profiles). The default repo data dir intentionally shares one
    file (both stores' tables coexist there); isolated profiles keep them in
    distinct files.
    """
    return data_dir / "sigforge_signals.db"


def _rebase_artifact_dir(
    settings: SigForgeSettings | None,
    data_dir: Path,
) -> SigForgeSettings | None:
    """Rebase ``forecast.prediction.artifact_dir`` under the active data dir.

    Mirror of the SignalBridge resolver convention: absolute paths stay;
    repo-relative ``data/...`` paths keep their identity for the default data
    dir (name ``data``) and are rebased under isolated profile dirs.
    """
    if settings is None:
        return None
    forecast = getattr(settings, "forecast", None)
    if forecast is None:
        return settings
    prediction = getattr(forecast, "prediction", None)
    if prediction is None:
        return settings
    raw = Path(prediction.artifact_dir)
    if raw.is_absolute() or (raw.parts and raw.parts[0] == data_dir.name):
        return settings
    resolved = data_dir / raw
    return settings.model_copy(
        update={
            "forecast": forecast.model_copy(
                update={
                    "prediction": prediction.model_copy(
                        update={"artifact_dir": str(resolved)}
                    )
                }
            )
        }
    )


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
    decay_monitor = build_alpha_decay_monitor(settings.alpha, signal_store)
    return AlphaGate(settings.alpha, decay_monitor=decay_monitor)


def _build_alpha_decision_service(
    settings: SigForgeSettings,
    decision_ledger: DecisionLedger | None,
) -> AlphaDecisionService | None:
    """Build AlphaDecisionService with gateway thresholds from settings."""

    if decision_ledger is None:
        return None
    from sigforge.layer7_evolution.alpha.decision_gateway import (
        AlphaDecisionGateway,
        AlphaDecisionGatewayConfig,
    )

    decision_settings = getattr(settings.alpha, "decision", None)
    gateway_config = AlphaDecisionGatewayConfig(
        min_samples=(
            int(decision_settings.min_samples)
            if decision_settings is not None
            else 10
        ),
        min_alpha_score=(
            decision_settings.min_alpha_score
            if decision_settings is not None
            else None
        ),
    )
    return AlphaDecisionService(
        ledger=decision_ledger,
        gateway=AlphaDecisionGateway(config=gateway_config),
    )


def _build_bandit_recorder(
    settings: SigForgeSettings,
    evaluation_ledger: EvaluationLedger | None,
):
    """Build an observe-only bandit recorder (never settles in runtime)."""

    if evaluation_ledger is None:
        return None
    from sigforge.layer7_evolution.bandit.arms import ARM_IDS
    from sigforge.layer7_evolution.bandit.context import CONTEXT_DIM
    from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
    from sigforge.layer7_evolution.bandit.recorder import BanditRecorder
    from sigforge.layer7_evolution.bandit.reward import RewardConfig
    from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard

    policy = DiscountedLinUCB(
        arms=ARM_IDS,
        dim=CONTEXT_DIM,
        alpha=settings.forecast.bandit_alpha,
        gamma=settings.forecast.bandit_gamma,
    )
    scorecard = StrategyScorecard(
        decay=settings.forecast.bandit_scorecard_decay
    )
    reward_config = RewardConfig(
        lambda_return=settings.forecast.bandit_lambda_return,
        lambda_drawdown=settings.forecast.bandit_lambda_drawdown,
        lambda_volatility=settings.forecast.bandit_lambda_volatility,
        lambda_cost=settings.forecast.bandit_lambda_cost,
    )
    return BanditRecorder(
        ledger=evaluation_ledger,
        policy=policy,
        scorecard=scorecard,
        reward_config=reward_config,
    )


def _build_alpha_feedback_loop(
    evaluation_ledger: EvaluationLedger | None,
    bandit_recorder: Any | None,
):
    """Build the explicitly-invoked observation feedback loop (never auto-runs)."""

    if evaluation_ledger is None:
        return None
    from sigforge.layer7_evolution.alpha_feedback_loop import (
        AlphaFeedbackLoop,
    )

    scorecard = (
        bandit_recorder.scorecard if bandit_recorder is not None else None
    )
    return AlphaFeedbackLoop(evaluation_ledger, scorecard=scorecard)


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
    mode: str = "paper",
    data_dir: Path | None = None,
    evaluation_ledger: EvaluationLedger | None = None,
) -> ExecutionPipeline:
    validate_recovery_risk_guard_interlock(
        recovery_v0=settings.execution.recovery_v0,
        risk_guard_v0=settings.execution.risk_guard_v0,
        mode=mode,
    )
    # Task 2: single RiskStateService per app; the SAME instance is wired as
    # RiskGuard's decision provider and exposed on the pipeline/app.
    from sigforge.layer5_execution.risk_state import RiskStateService

    risk_state_service = RiskStateService(
        repository, exchange, symbols=settings.symbols
    )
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
    pipeline = ExecutionPipeline(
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
        use_order_command=settings.execution.use_order_command,
        policy_spine_v1=settings.execution.policy_spine_v1,
        risk_split_v0=settings.execution.risk_split_v0,
        trading_state_v0=settings.execution.trading_state_v0,
        oms_truth_strict=settings.execution.oms_truth_strict,
        oms_lifecycle_v0=settings.execution.oms_lifecycle_v0,
        fill_immutable_v0=settings.execution.fill_immutable_v0,
        approval_expired_v0=settings.execution.approval_expired_v0,
        risk_guard_v0=settings.execution.risk_guard_v0,
        risk_rules_v0=settings.execution.risk_rules_v0,
        risk_decision_provider=risk_state_service.latest_decision,
        kill_switch_v0=settings.execution.kill_switch_v0,
        execution_quote_v0=settings.execution.execution_quote_v0,
        execution_quote_max_age_ms=settings.execution.execution_quote_max_age_ms,
        mode=mode,
        auto_close_reduce=settings.execution.auto_close_reduce,
        auto_confirm_modes=list(settings.execution.auto_confirm_modes),
        native_alpha_projection_v0=settings.execution.native_alpha_projection_v0,
        capital_thin_limits_v0=settings.execution.capital_thin_limits_v0,
        capital_thin_limits=settings.capital_thin_limits,
        recovery_v0=settings.execution.recovery_v0,
        submission_ledger_v0=settings.execution.submission_ledger_v0,
    )
    pipeline.risk_state_service = risk_state_service
    if data_dir is not None:
        from sigforge.application.outcome_compensation import (
            SQLiteOutcomeCompensationQueue,
        )

        pipeline.compensation_queue = SQLiteOutcomeCompensationQueue(
            data_dir / "outcome_compensation.db"
        )
    return pipeline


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
    register_market_data_sources(hub, env, settings)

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
        )
        intent_handler.register(bus)
    _apply_forecast_weights(
        forecast_engine,
        forecast_store,
        settings=settings,
        data_dir=data_dir,
        config_dir=config_dir,
    )

    bandit_recorder = _build_bandit_recorder(settings, evaluation_ledger)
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
        bandit_recorder=bandit_recorder,
        alpha_feedback_loop=_build_alpha_feedback_loop(
            evaluation_ledger, bandit_recorder
        ),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
        command_bus=_maybe_command_bus(settings, bus),
        mode_runtime=mode_runtime,
    )
    if mode_runtime is not None:
        mode_runtime.attach_app(app)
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
    register_market_data_sources(hub, env, settings)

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
        )
        intent_handler.register(bus)
    _apply_forecast_weights(
        forecast_engine,
        forecast_store,
        settings=settings,
        data_dir=data_dir,
        config_dir=config_dir,
    )

    bandit_recorder = _build_bandit_recorder(settings, evaluation_ledger)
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
        bandit_recorder=bandit_recorder,
        alpha_feedback_loop=_build_alpha_feedback_loop(
            evaluation_ledger, bandit_recorder
        ),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
        command_bus=_maybe_command_bus(settings, bus),
        mode_runtime=mode_runtime,
    )
    if mode_runtime is not None:
        mode_runtime.attach_app(app)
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
) -> SigForgeApp:
    """Mainnet execution — requires API keys and explicit live_trading capital guards."""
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
    register_market_data_sources(hub, env, settings)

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
        )
        intent_handler.register(bus)
    _apply_forecast_weights(
        forecast_engine,
        forecast_store,
        settings=settings,
        data_dir=data_dir,
        config_dir=config_dir,
    )

    bandit_recorder = _build_bandit_recorder(settings, evaluation_ledger)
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
        bandit_recorder=bandit_recorder,
        alpha_feedback_loop=_build_alpha_feedback_loop(
            evaluation_ledger, bandit_recorder
        ),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
        command_bus=_maybe_command_bus(settings, bus),
        mode_runtime=mode_runtime,
    )
    if mode_runtime is not None:
        mode_runtime.attach_app(app)
    return app


def _build_memory_store(
    settings: SigForgeSettings,
    data_dir: Path,
    *,
    with_memory: bool = True,
) -> MemoryStore:
    import os

    from sigforge.layer6_memory.embedding import resolve_embedding_client
    from sigforge.layer6_memory.platform import prefer_fake_embedding_on_arm

    if not with_memory:
        # Ops commands (e.g. fill-ingest) must not construct Chroma state they
        # never use (S1-A): in-memory store, zero disk writes.
        logger.info("L6 memory: skipped (with_memory=False) — in-memory store only")
        return InMemoryMemoryStore()

    mem_cfg = settings.memory
    if prefer_fake_embedding_on_arm() and mem_cfg.embedding_backend == "auto":
        logger.warning(
            "ARM/模拟环境检测到 sentence-transformers 可能不稳定；"
            "语义检索将关闭（可设置 embedding_backend=openai 或 local 强制启用）"
        )
        mem_cfg = mem_cfg.model_copy(update={"embedding_backend": "disabled"})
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
    resolved_data_dir = data_dir or Path("data")
    # Sprint 2A: rebase prediction artifacts under the active data dir so app
    # builds never write CWD-relative canonical data/models from an isolated
    # profile. Default dir (named "data") keeps the repo-relative path.
    settings = _rebase_artifact_dir(settings, resolved_data_dir)
    from sigforge.layer2_forecast.training.bootstrap import ensure_ml_artifacts

    ensure_ml_artifacts(settings)
    from sigforge.layer2_forecast.training.manifest import (
        config_fingerprint as forecast_config_fingerprint,
    )

    forecast_config_fp = forecast_config_fingerprint(settings)
    metrics = Metrics()
    forecast_engine = ForecastEngine(bus=bus, metrics=metrics)
    research_engine = ResearchEngine(bus=bus, memory=memory)
    provider_env = load_provider_env_settings()
    from sigforge.plugins.flag import resolve_plugin_host_enabled

    host_enabled = resolve_plugin_host_enabled(settings.plugins.host_enabled)
    if host_enabled:
        import sigforge
        from sigforge.plugins.builtins.forecast import register_builtin_forecast_manifests
        from sigforge.plugins.builtins.research import register_builtin_research_manifests
        from sigforge.plugins.host import PluginHost

        host = PluginHost(engine_version=sigforge.__version__)
        register_builtin_forecast_manifests(
            host,
            settings.forecast,
            env=provider_env,
            data_dir=resolved_data_dir,
            config_dir=config_dir,
            config_fingerprint_value=forecast_config_fp,
        )
        register_builtin_research_manifests(host)
        register_forecast_models(
            forecast_engine,
            settings.forecast,
            env=provider_env,
            data_dir=resolved_data_dir,
            config_dir=config_dir,
            config_fingerprint_value=forecast_config_fp,
            host=host,
            host_enabled=True,
        )
        register_research_plugins(
            research_engine,
            list(settings.research.plugins),
            host=host,
            host_enabled=True,
            settings=settings,
        )
    else:
        register_forecast_models(
            forecast_engine,
            settings.forecast,
            env=provider_env,
            data_dir=resolved_data_dir,
            config_dir=config_dir,
            config_fingerprint_value=forecast_config_fp,
        )
        register_research_plugins(research_engine, list(settings.research.plugins))
    agents_dir = Path(settings.council.json_agents_dir)
    if not agents_dir.is_absolute():
        agents_dir = Path(config_dir) / agents_dir
    json_runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=agents_dir,
        hub=hub,
    )
    from sigforge.layer4_decision.runtime.flags import resolve_m5_flags

    m5_flags = resolve_m5_flags(settings.ai)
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
        agent_runtime_enabled=m5_flags.agent_runtime,
        memory_layers_enabled=m5_flags.memory_layers,
        ai_output_governance_enabled=m5_flags.ai_output_governance,
    )
    decision._regime_v2_enabled = bool(
        settings.forecast.regime_v2_enabled
    )
    from sigforge.layer4_decision.portfolio_advisor import PortfolioAdvisor
    decision._portfolio_advisor = PortfolioAdvisor()
    evolution = EvolutionService(
        bus=bus,
        memory=memory,
        config_dir=config_dir,
        optimizer_dry_run=settings.evolution.optimizer_dry_run,
        optimizer_auto_apply=settings.evolution.optimizer_auto_apply,
        optimizer_min_trades=settings.evolution.optimizer_min_trades,
        optimizer_use_probabilities=settings.evolution.optimizer_use_probabilities,
        agent_evaluation_enabled=m5_flags.agent_evaluation,
        evolution_propose_enabled=m5_flags.evolution_propose,
    )
    evolution.register(bus)
    return forecast_engine, research_engine, decision, evolution, memory, metrics


def _apply_forecast_weights(
    forecast_engine: ForecastEngine,
    forecast_store: ForecastStore,
    *,
    settings=None,
    data_dir=None,
    config_dir=None,
) -> None:
    weights = forecast_store.model_weights()
    if weights:
        forecast_engine.set_model_weights(weights)
        if settings is not None and data_dir is not None:
            from sigforge.layer2_forecast.ensemble_governance import (
                record_runtime_snapshot,
            )

            record_runtime_snapshot(
                settings=settings,
                data_dir=data_dir,
                weights=weights,
                config_dir=config_dir,
            )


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
        bars = _default_uptrend_bars()

    memory = _build_memory_store(settings, data_dir, with_memory=with_memory)
    signal_store = SignalStore(signal_store_path(data_dir))
    forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
    evaluation_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    decision_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    projector = _wire_ledger_projector(bus, decision_ledger, settings)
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

    bandit_recorder = _build_bandit_recorder(settings, evaluation_ledger)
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
        bandit_recorder=bandit_recorder,
        alpha_feedback_loop=_build_alpha_feedback_loop(
            evaluation_ledger, bandit_recorder
        ),
        data_market_mode=settings.data_market_mode,
        data_dir=data_dir,
        command_bus=_maybe_command_bus(settings, bus),
        mode_runtime=mode_runtime,
    )
    if mode_runtime is not None:
        mode_runtime.attach_app(app)
    return app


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
        from sigforge.application.data_gate import should_block_open_for_data_gate
        from sigforge.application.trade_intent_publish import ensure_trade_intent_published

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

        # P0-E: structural provenance validation fails closed before publish.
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
        from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore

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
                store = AnalysisTraceStore(Path(at.data_root))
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
                record_bandit_observation,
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
                # Wave N P2: production shadow runtime - when the resolved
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
                publish_intent=self._app.intent_handler is None,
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
                # Wave K Phase 3: evaluate Decision Authority from the resolver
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
                    human_approved=alpha_authority_approved,
                )
                if (
                    alpha_authority.state is AlphaAuthorityState.ENHANCE_ACTIVE
                ):
                    intent = bind_authority_to_intent(intent, alpha_authority)

            # P0-D: deterministic decision fusion + risk-based sizing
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
                    fusion_sizing = risk_based_size(
                        risk_limits=limits,
                        volatility_pct=estimate_volatility_pct(snapshot.ohlcv),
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
                    record_bandit_observation(
                        self._app,
                        alpha_result,
                        snapshot,
                        trace,
                    )
                    # P0-E: canonical provenance assembly (council + alpha +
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
