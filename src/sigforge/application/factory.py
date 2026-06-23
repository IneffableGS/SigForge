from __future__ import annotations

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
from sigforge.layer3_research.plugins.crypto_sentiment import HybridCognitionStack
from sigforge.layer3_scenario.engine import ScenarioEngine
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer4_decision.reports.builder import ReportBuilder
from sigforge.layer5_execution.exchange.binance import BinanceExchange
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import load_risk_limits
from sigforge.layer6_memory.chroma_store import InMemoryMemoryStore
from sigforge.layer7_evolution.service import EvolutionService
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.event_store import SQLiteEventStore
from sigforge.persistence.repository import Repository
from sigforge.persistence.signal_store import SignalStore

ExecutionMode = Literal["paper", "testnet"]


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
    memory: InMemoryMemoryStore
    metrics: Metrics
    event_store: SQLiteEventStore
    repository: Repository | None
    mode: ExecutionMode = "paper"
    settings: SigForgeSettings | None = None
    env: EnvSettings | None = None
    signal_store: SignalStore | None = None
    forecast_store: ForecastStore | None = None
    evaluation_ledger: EvaluationLedger | None = None
    data_market_mode: str = "mainnet"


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

    forecast_engine, research_engine, decision, evolution, memory, metrics = _build_cognitive_stack(
        bus, config_dir, memory=InMemoryMemoryStore(), settings=settings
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
        )
        pipeline = ExecutionPipeline(
            exchange,
            repository,
            limits,
            audit_dir=data_dir / "audit",
            live_capital_min=Decimal(str(settings.live_capital_min_usdt)),
            live_capital_max=Decimal(str(settings.live_capital_max_usdt)),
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
        data_market_mode=settings.data_market_mode,
    )


def _build_cognitive_stack(bus, config_dir, memory: InMemoryMemoryStore, settings: SigForgeSettings | None = None):
    settings = settings or load_sigforge_settings(config_dir)
    metrics = Metrics()
    forecast_engine = ForecastEngine(bus=bus, metrics=metrics)
    register_forecast_models(
        forecast_engine,
        settings.forecast,
        env=load_provider_env_settings(),
    )
    research_engine = ResearchEngine(bus=bus, memory=memory)
    research_engine.register(HybridCognitionStack())
    decision = DecisionOrchestrator(
        bus=bus,
        memory=memory,
        debate_llm_enabled=settings.evolution.debate_llm_enabled,
    )
    evolution = EvolutionService(bus=bus, memory=memory, config_dir=config_dir)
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
    center = ConfigCenter(config_dir)
    limits = load_risk_limits(center)
    event_store = SQLiteEventStore(data_dir / "sigforge_events.db")
    bus = InProcessEventBus(store=event_store)

    hub = MarketDataHub(bus=bus)
    use_static = static_data or ohlcv_bars is not None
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
        register_mainnet_analysis_sources(hub, settings)
        bars = _default_uptrend_bars()

    memory = InMemoryMemoryStore()
    signal_store = SignalStore(data_dir / "sigforge_signals.db")
    forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
    evaluation_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    forecast_engine, research_engine, decision, evolution, memory, metrics = _build_cognitive_stack(
        bus, config_dir, memory=memory, settings=settings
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
        pipeline = ExecutionPipeline(
            ex,
            repository,
            limits,
            audit_dir=data_dir / "audit",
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
        data_market_mode=settings.data_market_mode,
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

    async def analyze(
        self,
        symbol: str,
        *,
        trace_id: str | None = None,
        has_position: bool = False,
        horizon: int | None = None,
    ) -> AnalyzeResult:
        trace = trace_id or new_trace_id()
        if horizon is None:
            horizon = (
                self._app.settings.forecast.default_horizon
                if self._app.settings
                else 12
            )
        self._app.metrics.inc("analyze_requests", {"symbol": symbol.replace("/", "_")})
        snapshot = await self._app.hub.get_snapshot(
            SnapshotQuery(
                symbol=symbol,
                timeframe=(
                    self._app.settings.default_timeframe
                    if self._app.settings
                    else "1h"
                ),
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
        )
        snapshot.metadata["data_market_mode"] = self._app.data_market_mode
        snapshot.metadata["execution_mode"] = self._app.mode
        if self._app.settings and self._app.settings.forecast.news.llm_enabled:
            from sigforge.intelligence.news_intelligence import NewsIntelligence

            await NewsIntelligence(llm_enabled=True).enrich(snapshot)

        forecast_models = None
        regime_hint = ""
        if self._app.settings and self._app.settings.forecast.regime_router_enabled:
            router = RegimeRouter()
            available = list(self._app.forecast_engine._models.keys())
            regime_hint, forecast_models = router.route(snapshot, available=available)

        forecast = await self._app.forecast_engine.forecast(
            symbol,
            snapshot,
            horizon=horizon,
            models=forecast_models,
            trace_id=trace,
        )
        scenario = None
        if self._app.settings and self._app.settings.scenario.enabled:
            engine = ScenarioEngine(
                max_agents=self._app.settings.scenario.max_agents,
                simulation_rounds=self._app.settings.scenario.simulation_rounds,
                run_only_when_news=self._app.settings.scenario.run_only_when_news,
                llm_model=self._app.settings.scenario.llm_model,
                extract_entities=self._app.settings.scenario.extract_entities,
            )
            scenario = await engine.simulate(symbol, snapshot)
        research = await self._app.research_engine.research(symbol, snapshot, trace_id=trace)
        state, intent = await self._app.decision.analyze(
            symbol,
            snapshot,
            forecast,
            research,
            scenario,
            trace_id=trace,
            has_position=has_position,
            publish=True,
        )

        report = ReportBuilder.build(trace_id=trace, state=state, intent=intent)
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
        )
