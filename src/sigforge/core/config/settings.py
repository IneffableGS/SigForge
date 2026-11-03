from __future__ import annotations

import logging
from pathlib import Path

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from sigforge.core.config.center import ConfigCenter

if TYPE_CHECKING:
    from decimal import Decimal

logger = logging.getLogger(__name__)


class ForecastEnsembleSettings(BaseModel):
    drop_fallback_duplicates: bool = True
    min_models: int = 1
    # Models that still run and report (health, model_ensemble) but carry weight
    # 0 in the fused forecast: research signals without evidence of skill
    # (HG-AUDIT-1025-03). Empty by default; set per profile config.
    research_only_models: list[str] = Field(default_factory=list)
    # OI-11 step 2 (calibrate or abstain): only these models may contribute to the
    # fused direction probability. A model enters only with evidence that its
    # (calibrated) probability beats the climatology base rate out of sample.
    # Empty: the forecast abstains (direction_prob None) instead of reporting an
    # uncalibrated number as a probability.
    direction_qualified_models: list[str] = Field(default_factory=list)


class NewsForecastSettings(BaseModel):
    llm_enabled: bool = True


class KronosForecastSettings(BaseModel):
    enabled: bool = True
    model_name: str = "NeoQuasar/Kronos-small"
    tokenizer_name: str = "NeoQuasar/Kronos-Tokenizer-base"
    device: str = "cpu"
    max_context: int = 512
    auto_clone: bool = True
    repo_path: str = ""


class TimesFmSettings(BaseModel):
    """Google TimesFM 2.5 — off by default (heavy on CPU / 16GB)."""

    enabled: bool = False
    repo_id: str = "google/timesfm-2.5-200m-pytorch"
    max_context: int = 1024
    max_horizon: int = 256


class Chronos2Settings(BaseModel):
    """Amazon Chronos-2 (``pip install sigforge[chronos]``). Off by default."""

    enabled: bool = False
    repo_id: str = "amazon/chronos-2"
    device: str = "cpu"
    max_context: int = 512


class TimeGPTSettings(BaseModel):
    enabled: bool = False
    freq: str = "H"


class FinRLSettings(BaseModel):
    # DEFERRED (S1-C): no runtime consumer. The FinRL trainer is an optional
    # ``[finrl]`` extra and is research/CLI-only; this flag does NOT wire a
    # production runtime. Do not remove without a written disposition.
    enabled: bool = True
    device: str = "auto"
    timesteps: int = Field(default=10_000, ge=1000, le=200_000)
    model_dir: str = "data/rl_models"


class MultiHorizonSettings(BaseModel):
    enabled: bool = True
    horizons: list[int] = Field(default_factory=lambda: [6, 12, 24])


class RetrainScheduleSettings(BaseModel):
    enabled: bool = False
    interval_hours: float = Field(default=24.0, ge=0.1, le=168.0)
    min_evaluated: int = Field(default=50, ge=10, le=500)
    accuracy_threshold: float = Field(default=0.52, ge=0.4, le=0.7)
    brier_threshold: float = Field(default=0.26, ge=0.15, le=0.35)
    horizons: list[int] | None = None


class PredictionSettings(BaseModel):
    enabled: bool = True
    artifact_dir: str = "data/models"
    # Explicit runtime admission stage for ml-direction artifacts (wins over the
    # config-dir profile mapping; see docs/ops/model-admission-runbook.md).
    # None = derive from the profile dir; an unknown stage fails closed.
    admission_stage: str | None = None
    backend: Literal["sklearn", "lightgbm"] = "lightgbm"
    min_train_samples: int = Field(default=60, ge=20, le=500)
    feature_set: Literal["ohlcv", "extended"] = "extended"
    calibrate: bool = True
    tune: bool = False
    fetch_funding_history: bool = True
    auto_retrain_after_eval: bool = False
    feature_store_enabled: bool = True
    feature_store_dir: str = "data/feature_store"
    bootstrap_if_missing: bool = True
    retrain: RetrainScheduleSettings = Field(default_factory=RetrainScheduleSettings)
    purge_gap: int = Field(default=0, ge=0, le=500)
    embargo_pct: float = Field(default=0.0, ge=0.0, le=0.5)
    graph_features_enabled: bool = False


class DataGateFloorSettings(BaseModel):
    core: int = Field(ge=0, le=100)
    context: int = Field(ge=0, le=100)


class DataGateDegradeCoeffs(BaseModel):
    size_mult: float = Field(ge=0.05, le=1.0)
    confidence_cap: float = Field(ge=0.05, le=1.0)


class DataGateSettings(BaseModel):
    enabled: bool = True
    floors: dict[str, DataGateFloorSettings] = Field(
        default_factory=lambda: {
            "paper": DataGateFloorSettings(core=55, context=40),
            "testnet": DataGateFloorSettings(core=70, context=50),
            "live": DataGateFloorSettings(core=85, context=60),
        }
    )
    degrade: dict[str, DataGateDegradeCoeffs] = Field(
        default_factory=lambda: {
            "spot_fallback": DataGateDegradeCoeffs(size_mult=0.5, confidence_cap=0.55),
            "geo_or_funding": DataGateDegradeCoeffs(size_mult=0.5, confidence_cap=0.50),
            "oi_only": DataGateDegradeCoeffs(size_mult=0.75, confidence_cap=0.60),
            "context_thin": DataGateDegradeCoeffs(size_mult=0.75, confidence_cap=0.65),
        }
    )


class CapitalThinLimitsSettings(BaseModel):
    """Small-capital live trading limits (capital_thin_limits_v0).

    live_capital_max_usdt: total capital ceiling for live trading.
    max_position_notional_usdt: max notional per open position.
    max_open_orders: max concurrent open orders.
    max_total_exposure_usdt: max total open notional across all positions.
    max_daily_loss_percent: daily loss % of live_capital_max_usdt (used when max_daily_loss_usdt is None).
    max_daily_loss_usdt: explicit daily loss cap (takes priority over percent).
    """

    live_capital_max_usdt: float = Field(default=200.0, gt=0)
    max_position_notional_usdt: float = Field(default=100.0, gt=0)
    max_open_orders: int = Field(default=3, ge=1)
    max_total_exposure_usdt: float = Field(default=200.0, gt=0)
    max_daily_loss_percent: float = Field(default=0.10, gt=0, le=1.0)
    max_daily_loss_usdt: float | None = None

    def effective_max_daily_loss_usdt(self) -> "Decimal":
        from decimal import Decimal
        if self.max_daily_loss_usdt is not None:
            return Decimal(str(self.max_daily_loss_usdt))
        return Decimal(str(self.live_capital_max_usdt)) * Decimal(str(self.max_daily_loss_percent))

class OpsGateSettings(BaseModel):
    enabled: bool = True
    gap_p50_max_bps: float = 15.0
    excess_min_bps: float = 0.0
    excess_window_days: int = Field(default=30, ge=1, le=365)
    soft_block_modes: list[Literal["paper", "testnet", "live"]] = Field(
        default_factory=lambda: ["live"]
    )
    force_open: bool = False
    require_ft_health: bool = True
    result_cache_sec: float = Field(default=60.0, ge=0.0, le=600.0)


class AlphaDecisionSettings(BaseModel):
    """Alpha Decision Intelligence Layer (P0-1b).

    Decision intelligence only - never an execution authority. The integration
    layer must not change direction / size / symbol and must not create a
    second execution path.
    """

    integration_mode: Literal["off", "audit_only", "enhance"] = "audit_only"
    min_samples: int = Field(default=10, ge=1)
    min_alpha_score: float | None = None
    # Evaluation source kinds for AlphaScoreSet. Default keeps legacy
    # shadow_alpha-only; production may explicitly add paper_alpha /
    # ft_shadow_alpha so real ledger outcomes feed the alpha decision layer.
    source_kinds: list[str] = Field(
        default_factory=lambda: ["shadow_alpha"]
    )


class AlphaSettings(BaseModel):
    enabled: bool = True
    min_edge_bps: float = Field(default=22.0, ge=0)
    rr_gate_enabled: bool = False
    min_rr_ratio: float = Field(default=1.5, ge=0)
    decay_window_days: int = Field(default=30, ge=7, le=365)
    decay_halt_threshold: float = Field(default=-0.05)
    decay_metric: Literal["hit_rate", "ic"] = "ic"
    benchmark: Literal["btc_buy_hold", "eth_buy_hold", "zero"] = "btc_buy_hold"
    min_live_samples: int = Field(default=50, ge=1, le=1000)
    soak_days_target: int = Field(default=14, ge=1, le=365)
    ops_gate: OpsGateSettings = Field(default_factory=OpsGateSettings)
    decision: AlphaDecisionSettings = Field(default_factory=AlphaDecisionSettings)
    # P0-B: explicit, auditable symbol -> hypothesis_id binding consumed by the
    # production evidence provider. Empty mapping = fail-closed (no evidence).
    # Keys are venue symbols ("SOL/USDT"), values are hypothesis ids.
    production_evidence_symbols: dict[str, str] = Field(default_factory=dict)


class BanditRuntimeSettings(BaseModel):
    """Bandit runtime observation-only recording (P0-1c). Default OFF.

    When enabled, analyze records ``bandit_pending`` observations only. It
    never settles rewards, never updates policy / arm weights / scorecard, and
    never influences TradeIntent / sizing / execution.
    """

    enabled: bool = False


class ExecutionFreqtradeSettings(BaseModel):
    enabled: bool = True
    config_path: str = "freqtrade/user_data/config/sigforge_live.json"
    strategy: str = "SigForgeSignalStrategy"
    signal_bridge: str = "data/sigforge_signals.db"
    heartbeat_sec: int = 30
    process: Literal["managed", "external"] = "managed"
    whitelist_path: str = "freqtrade_whitelist.json"
    whitelist_enabled: bool = True
    max_open_trades: int | None = Field(default=None, ge=1, le=50)


class NativeFallbackSettings(BaseModel):
    enabled: bool = True
    allow_open: bool = False
    heartbeat_timeout_sec: int = 60
    max_pending_age_sec: int = 120
    max_failures_15min: int = 3


class ExecutionSettings(BaseModel):
    backend: Literal["paper", "native", "freqtrade"] = "paper"
    auto_confirm_modes: list[Literal["paper", "testnet", "live"]] = Field(
        default_factory=lambda: ["paper"]
    )
    # When approval_expired_v0 ON, CLOSE/FORCE_REDUCE may skip HITL.
    auto_close_reduce: bool = True
    freqtrade: ExecutionFreqtradeSettings = Field(default_factory=ExecutionFreqtradeSettings)
    native_fallback: NativeFallbackSettings = Field(default_factory=NativeFallbackSettings)
    # M3 S1: PortfolioEngine v0 — default OFF; callers keep using compute_order_amount directly.
    # M3 S2 (retired in C1-FZ-003): policy spine is now the sole execution path,
    # unconditional. M3 S3/S4 flags retired; RiskEngine seams remain dormant.
    # M3 S5: assert adapter accept ≠ Filled — default OFF; rollback = false.
    oms_truth_strict: bool = False
    # Personal Live Trading MVP — all default OFF; enable per WP (rollback = false).
    mode_runtime_v0: bool = False
    oms_lifecycle_v0: bool = False
    execution_quote_v0: bool = False
    # Stale / age gate for ExecutionQuote (≠ Hub cache TTL).
    execution_quote_max_age_ms: int = Field(default=5000, ge=0)
    risk_guard_v0: bool = False
    fill_immutable_v0: bool = False
    outcome_lifecycle_v0: bool = False
    approval_expired_v0: bool = False
    kill_switch_v0: bool = False
    adapter_idempotency_v0: bool = False
    recovery_v0: bool = False
    submission_ledger_v0: bool = False
    # HG12-C-LIVE-EXECUTION-TRUTH (Human Gate, 2026-09-19): execution truth
    # provenance (venue trade id / venue execution timestamp / fee source) and
    # the arrival-BBO B3 binding. MEASUREMENT PLANE ONLY: enabling these never
    # changes order authorization, sizing, side, price, leverage, policy, risk,
    # HITL or OMS routing - a provenance failure only leaves provenance NULL.
    # Default OFF; rollback = false / empty path.
    execution_provenance_v0: bool = False
    arrival_bbo_store_path: str = ""
    # Production Hardening P1-1: periodic UNKNOWN/SUBMITTING ledger
    # reconciliation interval for the trading runtime (seconds).
    ledger_reconcile_interval_sec: int = Field(default=300, ge=10)
    strategy_port_v0: bool = False
    native_alpha_projection_v0: bool = False
    # Native Shadow / Testnet / Small-Capital Live — all default OFF.
    emergency_gate_v0: bool = False
    ops_gate_phases_v0: bool = False
    capital_thin_limits_v0: bool = False
    # Small-Capital Live Safety Closure (Rev.2): wire the EXISTING Risk Rule
    # Engine into the runtime (no second risk/kill path).
    # risk_rules_v0  : RiskGuard enforces RiskStateService.latest_decision.
    # risk_halting_v0: periodic refresh + evaluate_and_enact (auto HALT).
    # protector_stops_v0: Phase 3F protective-stop escalation (pipeline param).
    risk_rules_v0: bool = False
    risk_halting_v0: bool = False
    protector_stops_v0: bool = False
    # Periodic risk-halt check interval (seconds, >=10).
    risk_check_interval_sec: int = Field(default=300, ge=10)


class DataProxySettings(BaseModel):
    http_proxy: str = ""
    https_proxy: str = ""


class MemorySettings(BaseModel):
    backend: Literal["memory", "chroma"] = "chroma"
    chroma_path: str = "data/sigforge_chroma"
    embedding_model: str = "text-embedding-3-small"
    local_embedding_model: str = "BAAI/bge-m3"
    embedding_backend: Literal["auto", "openai", "local", "fake", "disabled"] = "auto"


class AlertSettings(BaseModel):
    enabled: bool = True
    min_confidence: float = Field(default=0.60, ge=0.0, le=1.0)
    poll_interval_sec: int = Field(default=1800, ge=30)
    cooldown_minutes: int = Field(default=30, ge=1)
    push_channel: Literal["feishu_app", "none"] = "feishu_app"
    run_on_serve: bool = True
    scan_mode: Literal["full", "lite"] = "lite"
    watch_profile: str = "watch_fast"
    volume_ping_filter: bool = False
    volume_ping_min_pings: int = Field(default=1, ge=1, le=60)


class UiSettings(BaseModel):
    timeframes: list[str] = Field(default_factory=lambda: ["1m", "5m", "15m", "1h", "4h", "1d"])
    debounce_ms: int = Field(default=2000, ge=0)
    web_enabled: bool = True


class ForecastSettings(BaseModel):
    default_horizon: int = Field(default=12, ge=1, le=48)
    models: list[str] = Field(
        default_factory=lambda: [
            "heuristic",
            "structural",
            "ml-direction",
            "kronos-small",
        ]
    )
    regime_router_enabled: bool = True
    event_market_enabled: bool = True
    regime_v2_enabled: bool = False
    # DEPRECATED: sentiment slope of the removed RegimeEngineV2 (the state-only
    # RegimeEngineV3 has no sentiment term). No runtime consumer; kept for config back-compat.
    regime_k1: float = 0.12
    regime_k2: float = 200.0
    regime_k3: float = 350.0
    # DEPRECATED (S1-C): no runtime consumer — runtime observation is
    # controlled by ``bandit_runtime.enabled``. Kept for config back-compat;
    # setting it true emits a deprecation warning and changes nothing.
    bandit_enabled: bool = False
    # Wired into BanditRecorder via factory._build_bandit_recorder (S1-C).
    bandit_alpha: float = 1.0
    bandit_gamma: float = 0.98
    # Wired into RewardConfig via factory._build_bandit_recorder (S1-C).
    bandit_lambda_return: float = 1.0
    bandit_lambda_drawdown: float = 0.5
    bandit_lambda_volatility: float = 0.3
    bandit_lambda_cost: float = 0.2
    # DEPRECATED (S1-C): no consumer found; retained for the future bandit
    # context-schema / outcome-window design. Do not wire blindly.
    bandit_horizon_bars: int = 6
    bandit_scorecard_decay: float = 0.9
    bandit_runtime: BanditRuntimeSettings = Field(
        default_factory=BanditRuntimeSettings
    )
    kronos: KronosForecastSettings = Field(default_factory=KronosForecastSettings)
    timesfm: TimesFmSettings = Field(default_factory=TimesFmSettings)
    chronos2: Chronos2Settings = Field(default_factory=Chronos2Settings)
    timegpt: TimeGPTSettings = Field(default_factory=TimeGPTSettings)
    news: NewsForecastSettings = Field(default_factory=NewsForecastSettings)
    ensemble: ForecastEnsembleSettings = Field(default_factory=ForecastEnsembleSettings)
    prediction: PredictionSettings = Field(default_factory=PredictionSettings)
    multi_horizon: MultiHorizonSettings = Field(default_factory=MultiHorizonSettings)

    @field_validator("bandit_enabled")
    @classmethod
    def _deprecate_bandit_enabled(cls, value: bool) -> bool:
        if value:
            logger.warning(
                "forecast.bandit_enabled is deprecated: it has no runtime "
                "consumer. Use forecast.bandit_runtime.enabled to control "
                "observe-only bandit recording."
            )
        return value


class OnChainProviderSettings(BaseModel):
    providers: list[str] = Field(
        default_factory=lambda: ["derived", "mempool", "etherscan", "cryptoquant"],
    )
    cryptoquant_exchange: str = "all_exchange"


class WebScrapeSettings(BaseModel):
    enabled: bool = False
    obscura_cmd: str = "obscura"
    global_urls: list[str] = Field(default_factory=list)
    symbol_urls: dict[str, list[str]] = Field(default_factory=dict)
    allowed_domains: list[str] = Field(default_factory=list)
    max_chars: int = Field(default=1200, ge=200, le=8000)


class EtfFlowSettings(BaseModel):
    """ETF flow provider: local Farside cache and/or HTTP. Empty → degraded None (not Static)."""

    enabled: bool = True
    provider: Literal["auto", "http", "disabled", "farside_file"] = "auto"
    url: str = ""
    api_key: str = ""
    api_key_header: str = "x-soso-api-key"
    dir: str = "etf_flow"  # relative to data_dir
    max_age_days: int = Field(default=3, ge=1, le=30)


class LiquidationFeedSettings(BaseModel):
    """Free liquidation providers replacing Coinglass gaps."""

    enabled: bool = True
    coinalyze_enabled: bool = True
    binance_ws_enabled: bool = True
    xoomar_enabled: bool = True
    ws_autostart: bool = True
    rollup_db: str = "liquidation_rollup.db"


class OrderbookFeedSettings(BaseModel):
    """Realtime Binance Futures orderbook WebSocket feed."""

    enabled: bool = True
    ws_autostart: bool = True
    max_queue_size: int = Field(default=500, ge=10, le=5000)
    window_sec: int = Field(default=60, ge=10, le=600)
    symbols: list[str] = Field(default_factory=lambda: ["BTC/USDT"])


class TradesFeedSettings(BaseModel):
    """Realtime Binance Futures aggTrade WebSocket feed.

    CVD direction comes only from the reliable aggTrade ``m`` flag; never
    derived from orderbook diffs.
    """

    enabled: bool = True
    ws_autostart: bool = True
    max_queue_size: int = Field(default=500, ge=10, le=5000)
    window_sec: int = Field(default=60, ge=10, le=600)
    symbols: list[str] = Field(default_factory=lambda: ["BTC/USDT"])


class SantimentSettings(BaseModel):
    """Santiment SanAPI disk cache (CLI sync; analyze reads only)."""

    enabled: bool = True
    cache_dir: str = "santiment"
    slugs: list[str] = Field(default_factory=lambda: ["bitcoin", "ethereum", "solana"])
    metrics: list[str] = Field(
        default_factory=lambda: [
            "exchange_inflow",
            "exchange_outflow",
            "whale_transaction_volume_100k_usd_to_inf",
            "social_volume_total",
        ]
    )
    # Per-slug override of ``metrics`` for assets Santiment does not cover fully
    # (2026-10-26: solana's exchange flow / whale series are empty).
    slug_metrics: dict[str, list[str]] = Field(default_factory=dict)
    max_lag_days_for_primary: int = 0


class DataProvidersSettings(BaseModel):
    fred_enabled: bool = True
    defi_enabled: bool = True
    derivatives_extra_enabled: bool = True
    coinglass_enabled: bool = True
    defi_symbol_aware: bool = True
    liquidation_feed: LiquidationFeedSettings = Field(default_factory=LiquidationFeedSettings)
    orderbook_feed: OrderbookFeedSettings = Field(default_factory=OrderbookFeedSettings)
    trades_feed: TradesFeedSettings = Field(default_factory=TradesFeedSettings)
    etf_flow: EtfFlowSettings = Field(default_factory=EtfFlowSettings)
    santiment: SantimentSettings = Field(default_factory=SantimentSettings)
    web_scrape: WebScrapeSettings = Field(default_factory=WebScrapeSettings)
    onchain: OnChainProviderSettings = Field(default_factory=OnChainProviderSettings)


class ScenarioSettings(BaseModel):
    enabled: bool = True
    max_agents: int = 24
    simulation_rounds: int = 3
    run_only_when_news: bool = False
    llm_model: str = "gpt-4o-mini"
    extract_entities: bool = True


class CouncilSettings(BaseModel):
    json_seats: list[str] = Field(default_factory=list)
    json_agents_dir: str = "agents"


class LLMSettings(BaseModel):
    provider: Literal["openai", "anthropic", "ollama"] = "openai"
    model: str = "gpt-4o-mini"
    base_url: str = ""


class SocialSettings(BaseModel):
    cryptopanic_enabled: bool = True


class EvolutionSettings(BaseModel):
    finrl_min_forecasts: int = 100
    debate_llm_enabled: bool = False
    schools_enabled: bool = False
    optimizer_dry_run: bool = False
    optimizer_auto_apply: bool = True
    optimizer_min_trades: int = Field(default=10, ge=1, le=100)
    optimizer_use_probabilities: bool = False
    offline_sizing_enabled: bool = False
    offline_sizing_path: str = "data/rl_models/offline_sizing.json"
    offline_sizing_min_samples: int = Field(default=10, ge=3, le=500)
    finrl: FinRLSettings = Field(default_factory=FinRLSettings)


class LayerHealthProfileOverride(BaseModel):
    enabled: bool | None = None
    min_data_quality_score: int | None = None
    require_scenario_when_enabled: bool | None = None
    require_memory_operational: bool | None = None
    require_memory_query: bool | None = None
    require_ml_direction_ok: bool | None = None


def _default_layer_health_profile_overrides() -> dict[str, LayerHealthProfileOverride]:
    relaxed = LayerHealthProfileOverride(
        min_data_quality_score=60,
        require_scenario_when_enabled=False,
        require_memory_operational=False,
        require_memory_query=False,
    )
    research = LayerHealthProfileOverride(
        min_data_quality_score=50,
        require_scenario_when_enabled=False,
        require_memory_operational=False,
        require_memory_query=False,
        require_ml_direction_ok=False,
    )
    relaxed_watch = LayerHealthProfileOverride(
        min_data_quality_score=60,
        require_scenario_when_enabled=False,
        require_memory_operational=False,
        require_memory_query=False,
        require_ml_direction_ok=False,
    )
    return {
        "universe_momentum": relaxed,
        "universe_carry": relaxed,
        "watch_fast": relaxed_watch,
        "factor_research": research,
        "live_alpha": relaxed,
    }


class LayerHealthSettings(BaseModel):
    """Hard gates — analyze/trade abort when any enabled check fails."""

    enabled: bool = False
    min_data_quality_score: int = Field(default=80, ge=0, le=100)
    required_data_fields: list[str] = Field(
        default_factory=lambda: ["ohlcv", "funding", "open_interest", "onchain"],
    )
    optional_data_fields: list[str] = Field(
        default_factory=lambda: ["open_interest"],
    )
    forbidden_field_statuses: list[str] = Field(
        default_factory=lambda: ["placeholder", "missing", "fetch_failed"],
    )
    block_source_errors: bool = True
    block_ohlcv_fallback: bool = True
    require_ml_direction_ok: bool = True
    reject_bootstrap_artifacts: bool = True
    forbid_l2_fallback: bool = True
    required_l2_models: list[str] = Field(default_factory=list)
    require_scenario_when_enabled: bool = True
    min_research_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    require_memory_operational: bool = True
    require_memory_query: bool = True
    profile_overrides: dict[str, LayerHealthProfileOverride] = Field(
        default_factory=_default_layer_health_profile_overrides,
    )


class UniverseStorageSettings(BaseModel):
    markets_cache: str = "universe/markets_cache.json"
    ticker_cache: str = "universe/ticker_cache.json"


class UniverseFilterSettings(BaseModel):
    min_volume_24h_usdt: float = Field(default=5_000_000.0, ge=0)
    min_listing_days: int = Field(default=7, ge=0)
    exclude_symbols: list[str] = Field(default_factory=lambda: ["USDC/USDT", "BUSD/USDT"])
    exclude_leverage_tokens: bool = True
    max_symbols: int = Field(default=250, ge=1, le=2000)


class UniverseSettings(BaseModel):
    enabled: bool = True
    exchange: str = "binance"
    market_type: Literal["swap", "spot"] = "swap"
    quote: str = "USDT"
    mode: Literal["single", "universe", "watchlist"] = "watchlist"
    symbol: str | None = None
    refresh_hours: int = Field(default=6, ge=1, le=168)
    filters: UniverseFilterSettings = Field(default_factory=UniverseFilterSettings)
    storage: UniverseStorageSettings = Field(default_factory=UniverseStorageSettings)
    compute_workers: int = Field(default=4, ge=1, le=32)


class AnalysisProfileRuntime(BaseModel):
    """Per-profile runtime toggles (None = inherit from global forecast settings)."""

    multi_horizon: bool | None = None
    news_llm_enrich: bool | None = None
    event_market_enrich: bool | None = None
    derivative_history_enrich: bool | None = None
    debate_llm: bool | None = None


class AnalysisProfileSettings(BaseModel):
    mode: Literal["single", "universe", "watchlist"] = "universe"
    deep_analysis: Literal["full", "lite", "top_k", "none", "factor_only"] = "top_k"
    top_k: int = Field(default=15, ge=1, le=100)
    factor_sets: list[str] = Field(default_factory=lambda: ["technical", "derivatives"])
    factor_weights: dict[str, float] = Field(default_factory=dict)
    scenario_enabled: bool = False
    council_enabled: bool = False
    ic_enabled: bool = False
    alpha_gate: bool = False
    alpha_runtime_enabled: bool = False
    # P0-D: deterministic decision fusion + risk-based sizing. Default OFF keeps
    # the existing PM heuristic path byte-for-byte unchanged.
    decision_fusion_v0: bool = False
    # P0-C production wiring: run universe->ranking->candidate selection and
    # pass CandidateSelection into the decision path. Default OFF keeps the
    # existing analyze/trade path byte-for-byte unchanged.
    universe_to_candidate_v0: bool = False
    min_factor_score: float = Field(default=0.0)
    runtime: AnalysisProfileRuntime = Field(default_factory=AnalysisProfileRuntime)


def _default_analysis_profiles() -> dict[str, AnalysisProfileSettings]:
    return {
        "single_deep": AnalysisProfileSettings(
            mode="single",
            deep_analysis="full",
            scenario_enabled=True,
            council_enabled=True,
            factor_sets=[],
        ),
        "universe_momentum": AnalysisProfileSettings(
            mode="universe",
            deep_analysis="top_k",
            top_k=15,
            factor_sets=["technical", "derivatives"],
            factor_weights={
                "return_7d": 0.30,
                "volatility_20d": -0.12,
                "volume_ratio": 0.20,
                "funding_zscore": 0.20,
                "volume_ping_1h": 0.10,
                "net_vol_1h_pct": 0.08,
            },
        ),
        "universe_carry": AnalysisProfileSettings(
            mode="universe",
            deep_analysis="top_k",
            top_k=10,
            factor_sets=["technical", "derivatives"],
            factor_weights={
                "funding_rate": 0.45,
                "oi_change_24h": 0.30,
                "return_1d": 0.25,
            },
        ),
        "factor_research": AnalysisProfileSettings(
            mode="universe",
            deep_analysis="none",
            factor_sets=[
                "technical",
                "derivatives",
                "orderbook",
                "onchain",
                "news",
                "graph",
            ],
            ic_enabled=True,
        ),
        "live_alpha": AnalysisProfileSettings(
            mode="watchlist",
            deep_analysis="top_k",
            top_k=5,
            factor_sets=["technical", "derivatives"],
            factor_weights={
                "return_7d": 0.4,
                "funding_rate": 0.3,
                "volume_rank_cs": 0.3,
            },
            alpha_gate=True,
        ),
        "watch_fast": AnalysisProfileSettings(
            mode="universe",
            deep_analysis="top_k",
            top_k=15,
            scenario_enabled=False,
            factor_sets=["technical", "derivatives"],
            runtime=AnalysisProfileRuntime(
                multi_horizon=False,
                news_llm_enrich=False,
                event_market_enrich=False,
                derivative_history_enrich=False,
                debate_llm=False,
            ),
        ),
        # HG-AUDIT-1025-04: default for `sf analyze` without --profile in the
        # default config. Same data, gates and layer health as the deep path; only
        # the LLM components without evidence of decision value are off (decision layer LLM
        # debate, news LLM enrichment, scenario layer scenario simulation).
        "analyze_fast": AnalysisProfileSettings(
            mode="single",
            deep_analysis="full",
            scenario_enabled=False,
            council_enabled=True,
            runtime=AnalysisProfileRuntime(
                news_llm_enrich=False,
                debate_llm=False,
            ),
        ),
        "live_credible": AnalysisProfileSettings(
            mode="single",
            deep_analysis="full",
            scenario_enabled=True,
            council_enabled=True,
            alpha_gate=True,
            runtime=AnalysisProfileRuntime(
                multi_horizon=True,
                news_llm_enrich=True,
                event_market_enrich=True,
                derivative_history_enrich=True,
                debate_llm=True,
            ),
        ),
    }


class AnalysisSettings(BaseModel):
    default_profile: str = "universe_momentum"
    # Profile used by `sf analyze` when --profile is not given; None keeps the
    # historical behaviour (global flags, no profile).
    analyze_default_profile: str | None = None
    profiles: dict[str, AnalysisProfileSettings] = Field(default_factory=_default_analysis_profiles)
    user_context: dict[str, float | int | str | bool] = Field(default_factory=dict)


class GraphFeatureSettings(BaseModel):
    enabled: bool = True
    anchor_symbol: str = "BTC/USDT"
    lookback_bars: int = Field(default=24, ge=5, le=120)
    lead_lag_max: int = Field(default=3, ge=1, le=12)
    min_symbols: int = Field(default=3, ge=2, le=50)


class NewsSearchSettings(BaseModel):
    """Independent per-symbol live web search (Gemini grounding). Not used inside analyze."""

    enabled: bool = True
    provider: Literal["gemini_grounding"] = "gemini_grounding"
    model_id: str = "gemini-2.5-flash"


class ResearchSettings(BaseModel):
    """Research layer CognitionPlugin ids registered at app build (hybrid + news_digest by default)."""

    plugins: list[str] = Field(default_factory=lambda: ["hybrid", "news_digest"])


class AskSettings(BaseModel):
    """Lightweight CLI ask — read-only, no forecast-to-decision layers full pipeline."""

    enable_llm: bool = False
    max_context_chars: int = Field(default=4000, ge=500, le=20000)


class WorkflowSettings(BaseModel):
    """YAML DAG workflows — dual-track with analyze/trade (relative to config/)."""

    dir: str = "workflows"


class VolumePingSettings(BaseModel):
    """Heroku-style 1m net-volume ping scanner (positive buy pressure bursts)."""

    enabled: bool = True
    bars_1m: int = Field(default=60, ge=10, le=120)
    ping_vol_pct_threshold: float = Field(default=0.3, ge=0.01, le=5.0)
    ping_net_btc_threshold: float = Field(default=10.0, ge=0.1, le=1000.0)
    min_pings_yellow: int = Field(default=3, ge=1, le=60)
    min_pings_red: int = Field(default=5, ge=1, le=60)


class AnalysisTraceCaptureSettings(BaseModel):
    llm_full_text: bool = True
    tool_io: bool = True
    calc_steps: bool = True


class AnalysisTraceLimitsSettings(BaseModel):
    max_artifact_bytes: int = Field(default=2_000_000, ge=1024)
    max_calc_steps_per_span: int = Field(default=200, ge=1)


class AnalysisTraceSettings(BaseModel):
    enabled: bool = True
    hot_retention_days: int = Field(default=14, ge=1)
    data_root: str = "data"
    capture: AnalysisTraceCaptureSettings = Field(default_factory=AnalysisTraceCaptureSettings)
    limits: AnalysisTraceLimitsSettings = Field(default_factory=AnalysisTraceLimitsSettings)


class ResearchTrustSettings(BaseModel):
    """Phase 5 Research Trust flags -- all default OFF."""
    research_trust_v0: bool = False
    walk_forward_spine_v0: bool = False
    live_comparison_v0: bool = False


class OpsSettings(BaseModel):
    """Phase 4 Operational Reliability flags/thresholds — all default OFF/safe."""

    ops_alerts_v0: bool = False
    ops_stops_v0: bool = False
    ops_block_open_v0: bool = False
    heartbeat_warn_sec: float = 45.0
    heartbeat_critical_sec: float = 120.0
    api_failure_critical: int = 5


class WatchdogSettings(BaseModel):
    """WP-05 runtime watchdog (default OFF / fail-closed).

    The watchdog only observes the heartbeat file and alerts; it never
    executes trades or modifies Truth/Safety/OMS state.
    """

    enabled: bool = False
    interval_sec: int = Field(default=60, ge=10)
    heartbeat_path: str = "data/health/sigforge_heartbeat.json"
    state_path: str = "data/health/watchdog_state.json"
    degraded_threshold_sec: float = Field(default=45.0, ge=10)
    stale_threshold_sec: float = Field(default=120.0, ge=30)
    cooldown_sec: float = Field(default=3600.0, ge=0)
    push_channel: Literal["feishu_app", "none"] = "feishu_app"


class ObservabilitySettings(BaseModel):
    analysis_trace: AnalysisTraceSettings = Field(default_factory=AnalysisTraceSettings)
    ops: OpsSettings = Field(default_factory=OpsSettings)
    watchdog: WatchdogSettings = Field(default_factory=WatchdogSettings)


class EventSettings(BaseModel):
    """M2 event backbone feature flags — all default OFF (rollback = leave false)."""

    event_envelope_v2: bool = False
    command_bus_v1: bool = False
    ledger_projector_v1: bool = False
    schema_registry_strict: bool = False
    # PEW-0: Intent production wiring (ensure + idempotency). Default OFF.
    production_event_wiring_v1: bool = False


class FactorLabSettings(BaseModel):
    db_path: str = "factor_panel.db"
    default_timeframe: str = "1h"
    ohlcv_bars: int = Field(default=120, ge=30, le=500)
    forward_horizons: list[str] = Field(default_factory=lambda: ["4h", "1d"])
    onchain_daily_cache: str = "universe/onchain_daily.json"
    news_macro_symbol: str = "BTC/USDT"
    leaderboard_path: str = "factor_leaderboard.json"
    ic_decay_halt_delta: float = Field(default=-0.03, description="Leaderboard decay warning threshold")
    gp_min_ic: float = Field(default=0.02, ge=0.0, le=1.0)
    mined_catalog_path: str = "data/factor_mined_catalog.json"
    graph: GraphFeatureSettings = Field(default_factory=GraphFeatureSettings)
    volume_ping: VolumePingSettings = Field(default_factory=VolumePingSettings)


class PluginHostSettings(BaseModel):
    """M4 Plugin Host — default OFF (rollback = leave false / SIGFORGE_PLUGIN_HOST=0)."""

    host_enabled: bool = False


class AiRuntimeSettings(BaseModel):
    """M5 AI Runtime / Evolution flags — default all OFF (C-M5-24 dependency graph)."""

    runtime_enabled: bool = False
    ai_output_governance: bool = False
    memory_layers_enabled: bool = False
    agent_evaluation: bool = False
    evolution_propose: bool = False
    evolution_production_activate: bool = False
    replay_engine: bool = False


class SigForgeSettings(BaseModel):
    # Profile role gates live trading. "analysis" profiles are
    # observation-only and must reject live execution at build time.
    profile_role: Literal["analysis", "trading"] = "trading"

    exchange: str = "binance"
    testnet: bool = True
    market_type: str = "future"
    data_market_mode: Literal["mainnet", "testnet"] = "mainnet"
    default_timeframe: str = "1h"
    ohlcv_limit: int = Field(default=100, ge=10, le=1000)
    min_ohlcv_bars: int = Field(default=10, ge=1, le=500)
    data_cache_ttl_sec: float = 60.0
    data_cache_ttl_by_kind: dict[str, float] = Field(default_factory=dict)
    fallback_source_timeout_sec: float = Field(default=12.0, ge=3.0, le=120.0)
    live_capital_min_usdt: float = 100.0
    live_capital_max_usdt: float = 50000.0
    symbols: list[str] = Field(default_factory=lambda: ["BTC/USDT"])
    # Hyper-Alpha-Arena research layer feed list: free crypto RSS sources.
    news_feeds: list[str] = Field(
        default_factory=lambda: [
            "https://www.coindesk.com/arc/outboundfeeds/rss/",
            "https://cointelegraph.com/rss",
            "https://crypto.news/feed/",
            "https://news.bitcoin.com/feed/",
            "https://decrypt.co/feed",
            "https://coinjournal.net/feed/",
        ]
    )
    # Execution layer whale threshold: single aggTrade notional (USDT) counted as whale flow.
    whale_trade_threshold_usdt: float = Field(default=100_000.0, gt=0)
    data_providers: DataProvidersSettings = Field(default_factory=DataProvidersSettings)
    defi_chains: list[str] = Field(
        default_factory=lambda: ["ethereum", "solana", "arbitrum"],
    )
    forecast: ForecastSettings = Field(default_factory=ForecastSettings)
    scenario: ScenarioSettings = Field(default_factory=ScenarioSettings)
    council: CouncilSettings = Field(default_factory=CouncilSettings)
    evolution: EvolutionSettings = Field(default_factory=EvolutionSettings)
    layer_health: LayerHealthSettings = Field(default_factory=LayerHealthSettings)
    data_gate: DataGateSettings = Field(default_factory=DataGateSettings)
    memory: MemorySettings = Field(default_factory=MemorySettings)
    capital_thin_limits: CapitalThinLimitsSettings = Field(default_factory=CapitalThinLimitsSettings)
    alpha: AlphaSettings = Field(default_factory=AlphaSettings)
    execution: ExecutionSettings = Field(default_factory=ExecutionSettings)
    data_proxy: DataProxySettings = Field(default_factory=DataProxySettings)
    alerts: AlertSettings = Field(default_factory=AlertSettings)
    ui: UiSettings = Field(default_factory=UiSettings)
    universe: UniverseSettings = Field(default_factory=UniverseSettings)
    factor_lab: FactorLabSettings = Field(default_factory=FactorLabSettings)
    analysis: AnalysisSettings = Field(default_factory=AnalysisSettings)
    research: ResearchSettings = Field(default_factory=ResearchSettings)
    ask: AskSettings = Field(default_factory=AskSettings)
    workflow: WorkflowSettings = Field(default_factory=WorkflowSettings)
    news_search: NewsSearchSettings = Field(default_factory=NewsSearchSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    social: SocialSettings = Field(default_factory=SocialSettings)
    observability: ObservabilitySettings = Field(default_factory=ObservabilitySettings)
    research_trust: ResearchTrustSettings = Field(default_factory=ResearchTrustSettings)
    event: EventSettings = Field(default_factory=EventSettings)
    plugins: PluginHostSettings = Field(default_factory=PluginHostSettings)
    ai: AiRuntimeSettings = Field(default_factory=AiRuntimeSettings)


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="BINANCE_",
        extra="ignore",
    )

    api_key: str = ""
    api_secret: str = ""
    testnet: bool = True
    spot_api_base: str = ""
    # Actual credential source env var resolved by BinanceCredentialProvider
    # (e.g. "BINANCE_MAINNET_API_KEY" or legacy "BINANCE_API_KEY"). Empty when
    # credentials were loaded through the legacy EnvSettings path.
    credential_source: str = ""

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_secret)


def load_sigforge_settings(
    config_dir: str | Path = "config",
    profile: str = "sigforge",
) -> SigForgeSettings:
    center = ConfigCenter(config_dir)
    raw = center.load(profile)
    return SigForgeSettings(**raw)


class ProviderEnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    fred_api_key: str = Field(default="", validation_alias="FRED_API_KEY")
    etherscan_api_key: str = Field(default="", validation_alias="ETHERSCAN_API_KEY")
    cryptoquant_api_key: str = Field(default="", validation_alias="CRYPTOQUANT_API_KEY")
    coinglass_api_key: str = Field(default="", validation_alias="COINGLASS_API_KEY")
    coinalyze_api_key: str = Field(default="", validation_alias="COINALYZE_API_KEY")
    cryptopanic_api_key: str = Field(default="", validation_alias="CRYPTOPANIC_API_KEY")
    santiment_api_key: str = Field(default="", validation_alias="SANTIMENT_API_KEY")
    lunarcrush_api_key: str = Field(default="", validation_alias="LUNARCRUSH_API_KEY")
    arkham_api_key: str = Field(default="", validation_alias="ARKHAM_API_KEY")
    kronos_repo_path: str = Field(default="", validation_alias="KRONOS_REPO_PATH")
    feishu_app_id: str = Field(default="", validation_alias="FEISHU_APP_ID")
    feishu_app_secret: str = Field(default="", validation_alias="FEISHU_APP_SECRET")
    feishu_chat_id: str = Field(default="", validation_alias="FEISHU_CHAT_ID")
    feishu_receive_id: str = Field(default="", validation_alias="FEISHU_RECEIVE_ID")
    feishu_receive_id_type: str = Field(default="chat_id", validation_alias="FEISHU_RECEIVE_ID_TYPE")
    feishu_verification_token: str = Field(default="", validation_alias="FEISHU_VERIFICATION_TOKEN")
    feishu_encrypt_key: str = Field(default="", validation_alias="FEISHU_ENCRYPT_KEY")


def load_provider_env_settings() -> ProviderEnvSettings:
    return ProviderEnvSettings()


def load_env_settings() -> EnvSettings:
    return EnvSettings()



