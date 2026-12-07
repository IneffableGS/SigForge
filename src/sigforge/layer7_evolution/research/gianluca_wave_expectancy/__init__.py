"""Gianluca Wave Expectancy exploratory strategy & ablation package.

Strictly exploratory (``stat_kind="EXPLORATORY"``, ``authorizes_orders=False``),
100% causal (zero lookahead), and completely isolated from live books S1/S2/S4,
Frozen Zone, and Evidence Freeze modules.
"""

from __future__ import annotations

from sigforge.layer7_evolution.research.gianluca_wave_expectancy.ablation import (
    build_ablation_suite_configs,
    run_expectancy_ablation_suite,
    run_walk_forward_folds,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    DEFAULT_BINANCE_PERP_CONSTRAINTS,
    DEFAULT_CORE_SYMBOLS,
    DEFAULT_EX_BTC_SYMBOLS,
    ENGINE,
    KIND,
    BocpdObservationMode,
    ExecutionCostConfig,
    ExpectancyStrategyConfig,
    PerpetualVenueConstraint,
    PortfolioRiskPolicy,
    SerialFilterScope,
    ValueAreaMode,
    VolumeFilterMode,
    load_config_yaml,
    resolve_venue_constraint,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.data_loader import (
    LocalPerpetualDataset,
    iso_day_to_utc_ms,
    load_local_perpetual_dataset,
    slice_dataset_window,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.margin import (
    compute_isolated_leverage,
    compute_isolated_liquidation_price,
    quantize_order_quantity,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.regime import (
    BayesianChangePointDetector,
    RegimeAgeBucket,
    RegimeSnapshot,
    VolatilityBucket,
    compute_causal_atr_percentile,
    compute_causal_regime_series,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.simulator import (
    ActivePosition,
    CausalKellySizer,
    ClosedTradeRecord,
    MultiSymbolExpectancySimulator,
    PendingEntrySignal,
    SerialLossTracker,
    run_expectancy_backtest,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.structure import (
    CausalValueAreaTracker,
    CausalWaveStateMachine,
    StructureWaveSnapshot,
    TrendDirection,
    WavePhase,
    build_causal_feature_trace,
    compute_causal_structure_wave_series,
)

__all__ = [
    "ActivePosition",
    "BayesianChangePointDetector",
    "BocpdObservationMode",
    "CausalKellySizer",
    "CausalValueAreaTracker",
    "CausalWaveStateMachine",
    "ClosedTradeRecord",
    "DEFAULT_BINANCE_PERP_CONSTRAINTS",
    "DEFAULT_CORE_SYMBOLS",
    "DEFAULT_EX_BTC_SYMBOLS",
    "ENGINE",
    "ExecutionCostConfig",
    "ExpectancyStrategyConfig",
    "KIND",
    "LocalPerpetualDataset",
    "MultiSymbolExpectancySimulator",
    "PendingEntrySignal",
    "PerpetualVenueConstraint",
    "PortfolioRiskPolicy",
    "RegimeAgeBucket",
    "RegimeSnapshot",
    "SerialFilterScope",
    "SerialLossTracker",
    "StructureWaveSnapshot",
    "TrendDirection",
    "ValueAreaMode",
    "VolatilityBucket",
    "VolumeFilterMode",
    "WavePhase",
    "build_ablation_suite_configs",
    "build_causal_feature_trace",
    "compute_causal_atr_percentile",
    "compute_causal_regime_series",
    "compute_causal_structure_wave_series",
    "compute_isolated_leverage",
    "compute_isolated_liquidation_price",
    "iso_day_to_utc_ms",
    "load_config_yaml",
    "load_local_perpetual_dataset",
    "quantize_order_quantity",
    "resolve_venue_constraint",
    "run_expectancy_ablation_suite",
    "run_expectancy_backtest",
    "run_walk_forward_folds",
    "slice_dataset_window",
]
