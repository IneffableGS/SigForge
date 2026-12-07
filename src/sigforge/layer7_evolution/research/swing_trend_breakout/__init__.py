"""Swing Trend Breakout — minimal dual-clock (4H/1H) exploratory research package.

Pure exploratory research engine (``ENGINE = "swing_trend_breakout/1"``,
``stat_kind = "EXPLORATORY"``, ``authorizes_orders = False``). Never imports
``application`` or ``layer5_execution`` and never generates live orders or candidates.
"""

from sigforge.layer7_evolution.research.gianluca_wave_expectancy.data_loader import (
    LocalPerpetualDataset,
    iso_day_to_utc_ms,
    load_local_perpetual_dataset,
    slice_dataset_window,
)
from sigforge.layer7_evolution.research.swing_trend_breakout.config import (
    DEFAULT_BINANCE_PERP_CONSTRAINTS,
    DEFAULT_CORE_SYMBOLS,
    DEFAULT_EX_BTC_SYMBOLS,
    ENGINE,
    KIND,
    BreakoutVolumeFilter,
    DirectionMode,
    ExecutionCostConfig,
    ExitMode,
    PerpetualVenueConstraint,
    PortfolioRiskPolicy,
    SwingBreakoutConfig,
    load_config_yaml,
    resolve_venue_constraint,
)
from sigforge.layer7_evolution.research.swing_trend_breakout.signals import (
    Causal4HSignalBundle,
    build_causal_4h_feature_trace,
    compute_causal_4h_signals,
)
from sigforge.layer7_evolution.research.swing_trend_breakout.simulator import (
    ActiveBreakoutPosition,
    ClosedBreakoutTrade,
    MultiSymbolSwingBreakoutSimulator,
    PendingBreakoutSignal,
    run_swing_breakout_backtest,
)
from sigforge.layer7_evolution.research.swing_trend_breakout.study import (
    IS_SELECTION_CANDIDATES,
    MAX_EXPECTANCY_DECAY,
    MIN_OOS_TRADES_SWING,
    build_base_scenario_configs,
    build_small_cap_configs,
    run_swing_breakout_study,
    run_swing_walk_forward_folds,
    select_best_is_scenario,
)

__all__ = [
    "ActiveBreakoutPosition",
    "BreakoutVolumeFilter",
    "Causal4HSignalBundle",
    "ClosedBreakoutTrade",
    "DEFAULT_BINANCE_PERP_CONSTRAINTS",
    "DEFAULT_CORE_SYMBOLS",
    "DEFAULT_EX_BTC_SYMBOLS",
    "DirectionMode",
    "ENGINE",
    "ExecutionCostConfig",
    "ExitMode",
    "IS_SELECTION_CANDIDATES",
    "KIND",
    "LocalPerpetualDataset",
    "MAX_EXPECTANCY_DECAY",
    "MIN_OOS_TRADES_SWING",
    "MultiSymbolSwingBreakoutSimulator",
    "PendingBreakoutSignal",
    "PerpetualVenueConstraint",
    "PortfolioRiskPolicy",
    "SwingBreakoutConfig",
    "build_base_scenario_configs",
    "build_causal_4h_feature_trace",
    "build_small_cap_configs",
    "compute_causal_4h_signals",
    "iso_day_to_utc_ms",
    "load_config_yaml",
    "load_local_perpetual_dataset",
    "resolve_venue_constraint",
    "run_swing_breakout_backtest",
    "run_swing_breakout_study",
    "run_swing_walk_forward_folds",
    "slice_dataset_window",
]
