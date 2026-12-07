"""Preset 7-scenario controlled study, Walk-Forward, CSCV PBO, and honest verdict for Swing Trend Breakout.

Strictly enforces subtraction-refactor discipline (zero grid search):
- Exactly 7 preset configurations (``S0``..``S6``), all counted in ``number_of_trials = 7``.
- ``S5`` / ``S6`` (130 USDT + 20% hard halt) select their exit mode & volume filter STRICTLY
  from the best IN-SAMPLE (IS) performer among ``S1``..``S3`` — NEVER peeking at OOS.
- Evaluates BOTH 1x and 2x costs across IS, OOS, Full, and 4 chronological Walk-Forward folds.
- Hard exploratory verdict gates:
  ``IS Exp(R) > 0``, ``OOS Exp(R) > 0``, ``OOS Net 2x > 0``, ``OOS Sharpe 2x > 0``,
  ``liquidations == 0``, ``OOS trades >= 40``, ``expectancy decay <= 50%``.
  Any failure yields ``INSUFFICIENT`` with explicit reason codes.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from sigforge.core.canonical_json import canonical_json
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    DEFAULT_EX_BTC_SYMBOLS,
    PerpetualVenueConstraint,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.data_loader import (
    LocalPerpetualDataset,
    iso_day_to_utc_ms,
    slice_dataset_window,
)
from sigforge.layer7_evolution.research.swing_trend_breakout.config import (
    ENGINE,
    KIND,
    BreakoutVolumeFilter,
    DirectionMode,
    ExitMode,
    SwingBreakoutConfig,
)
from sigforge.layer7_evolution.research.swing_trend_breakout.simulator import (
    _file_sha256,
    run_swing_breakout_backtest,
)
from sigforge.layer7_evolution.research.validation_diagnostics import (
    compute_dsr_diagnostic,
    evaluate_multi_config_pbo,
)

MIN_OOS_TRADES_SWING = 40
MAX_EXPECTANCY_DECAY = 0.50
WARMUP_DAYS = 20
DAY_MS = 86_400_000

IS_SELECTION_CANDIDATES: tuple[str, ...] = (
    "S1_Trailing_Pure_VolNone",
    "S2_Trailing_Pure_VolExpand",
    "S3_Partial_BE_Trailing",
)


def build_base_scenario_configs(
    base_config: SwingBreakoutConfig,
) -> dict[str, SwingBreakoutConfig]:
    """Build presets S0..S4 (full-horizon, no hard halt truncation; still tracks would_halt_at_20pct_date)."""
    common = replace(
        base_config,
        enforce_drawdown_halt=False,
        max_account_drawdown_pct=0.20,
    )
    return {
        "S0_Fixed_RR2_Control": replace(
            common,
            exit_mode=ExitMode.FIXED_RR2_CONTROL,
            volume_filter=BreakoutVolumeFilter.NONE,
            direction_mode=DirectionMode.BOTH,
        ),
        "S1_Trailing_Pure_VolNone": replace(
            common,
            exit_mode=ExitMode.TRAILING_PURE,
            volume_filter=BreakoutVolumeFilter.NONE,
            direction_mode=DirectionMode.BOTH,
        ),
        "S2_Trailing_Pure_VolExpand": replace(
            common,
            exit_mode=ExitMode.TRAILING_PURE,
            volume_filter=BreakoutVolumeFilter.EXPANDING,
            direction_mode=DirectionMode.BOTH,
        ),
        "S3_Partial_BE_Trailing": replace(
            common,
            exit_mode=ExitMode.PARTIAL_BE_TRAILING,
            volume_filter=BreakoutVolumeFilter.NONE,
            direction_mode=DirectionMode.BOTH,
        ),
        "S4_Trailing_LongOnly": replace(
            common,
            exit_mode=ExitMode.TRAILING_PURE,
            volume_filter=BreakoutVolumeFilter.NONE,
            direction_mode=DirectionMode.LONG_ONLY,
        ),
    }


def select_best_is_scenario(
    is_runs_by_label: Mapping[str, Mapping[str, Mapping[str, Any]]],
    candidates: Sequence[str] = IS_SELECTION_CANDIDATES,
) -> tuple[str, list[dict[str, Any]]]:
    """Select best preset among ``S1``..``S3`` STRICTLY from In-Sample (IS) metrics only (zero OOS peeking).

    Deterministic ranking key (IS-only):
        ``(is_2x.expectancy_r, is_1x.expectancy_r, is_1x.total_return, -candidate_order)``
    """
    board: list[dict[str, Any]] = []
    ranked: list[tuple[tuple[float, float, float, int], str]] = []
    for pos, lbl in enumerate(candidates):
        s_is1 = is_runs_by_label[lbl]["is_1x"]["summary"]
        s_is2 = is_runs_by_label[lbl]["is_2x"]["summary"]
        exp_2x = float(s_is2["expectancy_r"])
        exp_1x = float(s_is1["expectancy_r"])
        ret_1x = float(s_is1["total_return"])
        board.append(
            {
                "label": lbl,
                "is_trades": int(s_is1["trades"]),
                "is_expectancy_r_1x": exp_1x,
                "is_expectancy_r_2x": exp_2x,
                "is_net_return_1x": ret_1x,
                "is_net_return_2x": float(s_is2["total_return"]),
            }
        )
        ranked.append(((exp_2x, exp_1x, ret_1x, -pos), lbl))

    ranked.sort(reverse=True)
    winner = ranked[0][1]
    return winner, board


def build_small_cap_configs(
    winner_cfg: SwingBreakoutConfig,
    base_symbols: Sequence[str],
) -> dict[str, SwingBreakoutConfig]:
    """Build 130 USDT + 20% hard circuit-breaker stress presets S5 (ex-BTC) and S6 (with BTC)."""
    all_syms = tuple(str(s).strip().upper() for s in base_symbols)
    ex_btc_syms = tuple(s for s in all_syms if s != "BTCUSDT") or DEFAULT_EX_BTC_SYMBOLS
    s5 = replace(
        winner_cfg,
        symbols=ex_btc_syms,
        initial_equity=130.0,
        risk_per_trade_pct=0.023,
        max_leverage=15,
        max_account_drawdown_pct=0.20,
        enforce_drawdown_halt=True,
    )
    s6 = replace(
        s5,
        symbols=all_syms,
    )
    return {
        "S5_SmallCap_130U_ExBTC_4Sym": s5,
        "S6_SmallCap_130U_5Sym_WithBTC": s6,
    }


def _compute_expectancy_decay(is_exp: float, oos_exp: float) -> tuple[float | None, bool]:
    if not (math.isfinite(is_exp) and math.isfinite(oos_exp)):
        return None, True
    if is_exp <= 0.0:
        return None, oos_exp <= 0.0
    decay = 1.0 - (oos_exp / is_exp)
    return round(decay, 6), decay > MAX_EXPECTANCY_DECAY


def _honest_swing_verdict(
    *,
    is_expectancy_1x: float,
    oos_trades: int,
    oos_expectancy_1x: float,
    oos_net_return_2x: float,
    oos_sharpe_2x: float | None,
    total_liquidations: int,
    expectancy_decay: float | None,
) -> tuple[str, list[str]]:
    """Fail-closed exploratory verdict against all 7 hard hurdles."""
    reasons: list[str] = []
    if is_expectancy_1x <= 0.0:
        reasons.append(f"IS_EXP_R_NON_POSITIVE({is_expectancy_1x:.4f})")
    if oos_expectancy_1x <= 0.0:
        reasons.append(f"OOS_EXP_R_NON_POSITIVE({oos_expectancy_1x:.4f})")
    if oos_net_return_2x <= 0.0:
        reasons.append(f"OOS_2X_NET_NON_POSITIVE({oos_net_return_2x:.4f})")
    if oos_sharpe_2x is None or oos_sharpe_2x <= 0.0:
        reasons.append(f"OOS_2X_SHARPE_NON_POSITIVE({oos_sharpe_2x})")
    if total_liquidations > 0:
        reasons.append(f"LIQUIDATIONS_NON_ZERO({total_liquidations})")
    if oos_trades < MIN_OOS_TRADES_SWING:
        reasons.append(f"OOS_TRADES_BELOW_{MIN_OOS_TRADES_SWING}({oos_trades})")
    if expectancy_decay is None or expectancy_decay > MAX_EXPECTANCY_DECAY:
        reasons.append(f"EXPECTANCY_DECAY_ABOVE_{MAX_EXPECTANCY_DECAY}({expectancy_decay})")

    if reasons:
        return "INSUFFICIENT", reasons
    return "PASS_EXPLORATORY", []


def run_swing_walk_forward_folds(
    dataset_1h: LocalPerpetualDataset,
    config: SwingBreakoutConfig,
    *,
    folds: Sequence[tuple[str, str, str, str]],
    venue_constraints: Mapping[str, PerpetualVenueConstraint] | None = None,
    precomputed_cache: dict[tuple[Any, ...], Any] | None = None,
) -> list[dict[str, Any]]:
    """Run chronological Walk-Forward folds with 20-day causal indicator warmup prior to each window."""
    out: list[dict[str, Any]] = []
    cfg_2x = replace(config, cost=config.cost.with_multiplier(2.0))
    warmup_ms = WARMUP_DAYS * DAY_MS

    for fold_idx, (is_s, is_e, oos_s, oos_e) in enumerate(folds, start=1):
        is_lo = iso_day_to_utc_ms(is_s)
        is_hi = iso_day_to_utc_ms(is_e, end_of_day=True)
        oos_lo = iso_day_to_utc_ms(oos_s)
        oos_hi = iso_day_to_utc_ms(oos_e, end_of_day=True)

        is_ds = slice_dataset_window(dataset_1h, start_ts_ms=is_lo - warmup_ms, end_ts_ms=is_hi, symbols=config.symbols)
        oos_ds = slice_dataset_window(dataset_1h, start_ts_ms=oos_lo - warmup_ms, end_ts_ms=oos_hi, symbols=config.symbols)

        res_is = run_swing_breakout_backtest(
            is_ds.bars_by_symbol,
            is_ds.funding_by_symbol,
            config,
            eval_start_ts_ms=is_lo,
            eval_end_ts_ms=is_hi,
            venue_constraints=venue_constraints,
            contract_types=is_ds.contract_types,
            precomputed_cache=precomputed_cache,
        )
        res_oos_1x = run_swing_breakout_backtest(
            oos_ds.bars_by_symbol,
            oos_ds.funding_by_symbol,
            config,
            eval_start_ts_ms=oos_lo,
            eval_end_ts_ms=oos_hi,
            venue_constraints=venue_constraints,
            contract_types=oos_ds.contract_types,
            precomputed_cache=precomputed_cache,
        )
        res_oos_2x = run_swing_breakout_backtest(
            oos_ds.bars_by_symbol,
            oos_ds.funding_by_symbol,
            cfg_2x,
            eval_start_ts_ms=oos_lo,
            eval_end_ts_ms=oos_hi,
            venue_constraints=venue_constraints,
            contract_types=oos_ds.contract_types,
            precomputed_cache=precomputed_cache,
        )
        s_is = res_is["summary"]
        s_o1 = res_oos_1x["summary"]
        s_o2 = res_oos_2x["summary"]
        decay, warn = _compute_expectancy_decay(float(s_is["expectancy_r"]), float(s_o1["expectancy_r"]))
        out.append(
            {
                "fold": fold_idx,
                "is_window": [is_s, is_e],
                "oos_window": [oos_s, oos_e],
                "is_trades": s_is["trades"],
                "is_expectancy_r": s_is["expectancy_r"],
                "is_net_return_1x": s_is["total_return"],
                "oos_trades": s_o1["trades"],
                "oos_expectancy_r_1x": s_o1["expectancy_r"],
                "oos_expectancy_r_2x": s_o2["expectancy_r"],
                "oos_net_return_1x": s_o1["total_return"],
                "oos_net_return_2x": s_o2["total_return"],
                "oos_sharpe_1x": s_o1["sharpe_annualized"],
                "oos_sharpe_2x": s_o2["sharpe_annualized"],
                "oos_mdd_1x": s_o1["max_drawdown"],
                "oos_liquidations": s_o1["liquidation_count"],
                "expectancy_decay": decay,
                "expectancy_decay_warning": warn,
            }
        )
    return out


def run_swing_breakout_study(
    dataset_1h: LocalPerpetualDataset,
    base_config: SwingBreakoutConfig,
    *,
    is_start: str = "2021-01-01",
    is_end: str = "2024-12-31",
    oos_start: str = "2025-01-01",
    oos_end: str = "2026-12-06",
    walk_forward_folds: Sequence[tuple[str, str, str, str]] = (
        ("2021-01-01", "2022-12-31", "2023-01-02", "2023-12-31"),
        ("2021-01-01", "2023-12-31", "2024-01-02", "2024-12-31"),
        ("2021-01-01", "2024-12-31", "2025-01-02", "2025-12-31"),
        ("2021-01-01", "2025-12-31", "2026-01-02", "2026-12-06"),
    ),
    venue_constraints: Mapping[str, PerpetualVenueConstraint] | None = None,
    pbo_n_blocks: int = 12,
    store_file_hashes: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Run the complete 7-preset study (S0..S6) + 4-fold Walk-Forward + CSCV PBO (n_blocks=12)."""
    total_trials = 7  # Honest fixed trial count across S0..S6 (zero hidden grid search)

    is_lo, is_hi = iso_day_to_utc_ms(is_start), iso_day_to_utc_ms(is_end, end_of_day=True)
    oos_lo, oos_hi = iso_day_to_utc_ms(oos_start), iso_day_to_utc_ms(oos_end, end_of_day=True)
    warmup_ms = WARMUP_DAYS * DAY_MS

    is_ds_full = slice_dataset_window(dataset_1h, start_ts_ms=is_lo - warmup_ms, end_ts_ms=is_hi)
    oos_ds_full = slice_dataset_window(dataset_1h, start_ts_ms=oos_lo - warmup_ms, end_ts_ms=oos_hi)
    full_ds_all = slice_dataset_window(dataset_1h, start_ts_ms=is_lo - warmup_ms, end_ts_ms=oos_hi)

    if store_file_hashes is not None:
        store_hashes_once = dict(store_file_hashes)
    else:
        store_hashes_once = {}
        for label_s, path_s in sorted(dataset_1h.store_paths.items()):
            dig = _file_sha256(path_s)
            if dig is not None:
                store_hashes_once[str(label_s)] = dig

    feature_cache: dict[tuple[Any, ...], Any] = {}

    def _run_window(
        ds: LocalPerpetualDataset,
        cfg: SwingBreakoutConfig,
        *,
        eval_lo: int,
        eval_hi: int,
        cost_mult: float,
    ) -> dict[str, Any]:
        eff_cfg = cfg if cost_mult == 1.0 else replace(cfg, cost=cfg.cost.with_multiplier(cost_mult))
        sub_ds = slice_dataset_window(ds, symbols=eff_cfg.symbols)
        return run_swing_breakout_backtest(
            sub_ds.bars_by_symbol,
            sub_ds.funding_by_symbol,
            eff_cfg,
            eval_start_ts_ms=eval_lo,
            eval_end_ts_ms=eval_hi,
            venue_constraints=venue_constraints,
            contract_types=sub_ds.contract_types,
            number_of_trials=total_trials,
            store_file_hashes=store_hashes_once or None,
            precomputed_cache=feature_cache,
        )

    # Step 1: Run S0..S4 on IS FIRST so S5/S6 selection is provably IS-only (never sees OOS)
    base_configs = build_base_scenario_configs(base_config)
    raw_runs: dict[str, dict[str, Any]] = {}
    for label, cfg in base_configs.items():
        raw_runs[label] = {
            "is_1x": _run_window(is_ds_full, cfg, eval_lo=is_lo, eval_hi=is_hi, cost_mult=1.0),
            "is_2x": _run_window(is_ds_full, cfg, eval_lo=is_lo, eval_hi=is_hi, cost_mult=2.0),
        }

    # Step 2: Select winner among S1..S3 strictly on IS-only metrics
    is_winner_label, is_selection_board = select_best_is_scenario(raw_runs, IS_SELECTION_CANDIDATES)
    small_cap_configs = build_small_cap_configs(base_configs[is_winner_label], base_config.symbols)

    all_configs: dict[str, SwingBreakoutConfig] = {**base_configs, **small_cap_configs}
    for label, cfg in small_cap_configs.items():
        raw_runs[label] = {
            "is_1x": _run_window(is_ds_full, cfg, eval_lo=is_lo, eval_hi=is_hi, cost_mult=1.0),
            "is_2x": _run_window(is_ds_full, cfg, eval_lo=is_lo, eval_hi=is_hi, cost_mult=2.0),
        }

    # Step 3: Now evaluate OOS and Full windows across all 7 presets
    full_daily_returns_by_cfg: dict[str, list[float]] = {}
    oos_daily_returns_by_cfg: dict[str, list[float]] = {}
    for label, cfg in all_configs.items():
        raw_runs[label]["oos_1x"] = _run_window(oos_ds_full, cfg, eval_lo=oos_lo, eval_hi=oos_hi, cost_mult=1.0)
        raw_runs[label]["oos_2x"] = _run_window(oos_ds_full, cfg, eval_lo=oos_lo, eval_hi=oos_hi, cost_mult=2.0)
        raw_runs[label]["full_1x"] = _run_window(full_ds_all, cfg, eval_lo=is_lo, eval_hi=oos_hi, cost_mult=1.0)
        raw_runs[label]["full_2x"] = _run_window(full_ds_all, cfg, eval_lo=is_lo, eval_hi=oos_hi, cost_mult=2.0)
        full_daily_returns_by_cfg[label] = list(raw_runs[label]["full_1x"]["daily_returns"])
        oos_daily_returns_by_cfg[label] = list(raw_runs[label]["oos_1x"]["daily_returns"])

    # Step 4: CSCV PBO across all 7 presets
    pbo_full = evaluate_multi_config_pbo(full_daily_returns_by_cfg, n_blocks=pbo_n_blocks)
    pbo_oos = evaluate_multi_config_pbo(oos_daily_returns_by_cfg, n_blocks=min(pbo_n_blocks, 12))

    # Step 5: Assemble comparison rows & honest verdicts
    scenarios: list[dict[str, Any]] = []
    for label, cfg in all_configs.items():
        bundle = raw_runs[label]
        s_is1 = bundle["is_1x"]["summary"]
        s_is2 = bundle["is_2x"]["summary"]
        s_o1 = bundle["oos_1x"]["summary"]
        s_o2 = bundle["oos_2x"]["summary"]
        s_f1 = bundle["full_1x"]["summary"]
        s_f2 = bundle["full_2x"]["summary"]

        dsr_oos_1x = compute_dsr_diagnostic(bundle["oos_1x"]["daily_returns"], number_of_trials=total_trials)
        dsr_oos_2x = compute_dsr_diagnostic(bundle["oos_2x"]["daily_returns"], number_of_trials=total_trials)
        dsr_full_1x = compute_dsr_diagnostic(bundle["full_1x"]["daily_returns"], number_of_trials=total_trials)

        decay_1x, decay_warn = _compute_expectancy_decay(float(s_is1["expectancy_r"]), float(s_o1["expectancy_r"]))
        total_liqs = int(s_is1["liquidation_count"]) + int(s_o1["liquidation_count"])
        verdict, fail_reasons = _honest_swing_verdict(
            is_expectancy_1x=float(s_is1["expectancy_r"]),
            oos_trades=int(s_o1["trades"]),
            oos_expectancy_1x=float(s_o1["expectancy_r"]),
            oos_net_return_2x=float(s_o2["total_return"]),
            oos_sharpe_2x=s_o2["sharpe_annualized"],
            total_liquidations=total_liqs,
            expectancy_decay=decay_1x,
        )

        stat_warnings: list[str] = []
        dsr_val = dsr_oos_1x.get("deflated_sharpe_ratio")
        if dsr_val is None or dsr_val < 0.95:
            stat_warnings.append(f"DSR_OOS_1X_BELOW_0.95({dsr_val})")
        pbo_val = pbo_full.get("pbo")
        if pbo_val is not None and pbo_val >= 0.50:
            stat_warnings.append(f"CSCV_PBO_FULL_AT_OR_ABOVE_0.50({pbo_val})")
        if bool(s_o1["circuit_breaker_triggered"]):
            stat_warnings.append("OOS_HARD_CIRCUIT_BREAKER_TRIGGERED")

        scenarios.append(
            {
                "label": label,
                "spec_sha256": cfg.spec_sha256(),
                "symbols": list(cfg.symbols),
                "exit_mode": str(cfg.exit_mode),
                "volume_filter": str(cfg.volume_filter),
                "direction_mode": str(cfg.direction_mode),
                "initial_equity": cfg.initial_equity,
                "enforce_drawdown_halt": cfg.enforce_drawdown_halt,
                "is_1x": {
                    "trades": s_is1["trades"],
                    "long_trades": s_is1["long_trades"],
                    "short_trades": s_is1["short_trades"],
                    "win_rate": s_is1["win_rate"],
                    "payoff_ratio": s_is1["payoff_ratio"],
                    "expectancy_r": s_is1["expectancy_r"],
                    "expectancy_r_2x": s_is2["expectancy_r"],
                    "gross_return": s_is1["gross_return"],
                    "net_return_1x": s_is1["total_return"],
                    "net_return_2x": s_is2["total_return"],
                    "sharpe_1x": s_is1["sharpe_annualized"],
                    "sharpe_2x": s_is2["sharpe_annualized"],
                    "sortino_1x": s_is1["sortino_annualized"],
                    "mdd_1x": s_is1["max_drawdown"],
                    "would_halt_at_20pct_date": s_is1["would_halt_at_20pct_date"],
                    "circuit_breaker": s_is1["circuit_breaker_triggered"],
                    "liquidations": s_is1["liquidation_count"],
                },
                "oos_1x": {
                    "trades": s_o1["trades"],
                    "long_trades": s_o1["long_trades"],
                    "short_trades": s_o1["short_trades"],
                    "long_expectancy_r": s_o1["long_expectancy_r"],
                    "short_expectancy_r": s_o1["short_expectancy_r"],
                    "win_rate": s_o1["win_rate"],
                    "payoff_ratio": s_o1["payoff_ratio"],
                    "expectancy_r": s_o1["expectancy_r"],
                    "expectancy_r_2x": s_o2["expectancy_r"],
                    "gross_return": s_o1["gross_return"],
                    "net_return_1x": s_o1["total_return"],
                    "net_return_2x": s_o2["total_return"],
                    "total_fees_1x": s_o1["total_fees"],
                    "total_slippage_1x": s_o1["total_slippage"],
                    "total_funding_1x": s_o1["total_funding"],
                    "sharpe_1x": s_o1["sharpe_annualized"],
                    "sharpe_2x": s_o2["sharpe_annualized"],
                    "sortino_1x": s_o1["sortino_annualized"],
                    "mdd_1x": s_o1["max_drawdown"],
                    "mdd_2x": s_o2["max_drawdown"],
                    "would_halt_at_20pct_date": s_o1["would_halt_at_20pct_date"],
                    "circuit_breaker": s_o1["circuit_breaker_triggered"],
                    "circuit_breaker_ts_ms": s_o1["circuit_breaker_ts_ms"],
                    "liquidations": s_o1["liquidation_count"],
                    "step_min_notional_rejections": s_o1["step_min_notional_rejections"],
                    "step_min_notional_rejection_rate": s_o1["step_min_notional_rejection_rate"],
                    "step_min_notional_rejections_by_symbol": s_o1["step_min_notional_rejections_by_symbol"],
                    "gap_events": s_o1["gap_events"],
                    "gap_forced_exits": s_o1["gap_forced_exits"],
                    "funding_diagnostics": bundle["oos_1x"]["funding_diagnostics"],
                },
                "full_1x": {
                    "trades": s_f1["trades"],
                    "win_rate": s_f1["win_rate"],
                    "payoff_ratio": s_f1["payoff_ratio"],
                    "expectancy_r": s_f1["expectancy_r"],
                    "gross_return": s_f1["gross_return"],
                    "net_return_1x": s_f1["total_return"],
                    "net_return_2x": s_f2["total_return"],
                    "total_fees_1x": s_f1["total_fees"],
                    "total_slippage_1x": s_f1["total_slippage"],
                    "total_funding_1x": s_f1["total_funding"],
                    "sharpe_1x": s_f1["sharpe_annualized"],
                    "sharpe_2x": s_f2["sharpe_annualized"],
                    "sortino_1x": s_f1["sortino_annualized"],
                    "mdd_1x": s_f1["max_drawdown"],
                    "would_halt_at_20pct_date": s_f1["would_halt_at_20pct_date"],
                    "circuit_breaker": s_f1["circuit_breaker_triggered"],
                    "liquidations": s_f1["liquidation_count"],
                    "step_min_notional_rejections": s_f1["step_min_notional_rejections"],
                    "step_min_notional_rejection_rate": s_f1["step_min_notional_rejection_rate"],
                    "step_min_notional_rejections_by_symbol": s_f1["step_min_notional_rejections_by_symbol"],
                    "funding_diagnostics": bundle["full_1x"]["funding_diagnostics"],
                },
                "expectancy_decay_is_to_oos": decay_1x,
                "expectancy_decay_warning": decay_warn,
                "dsr_oos_1x": dsr_oos_1x,
                "dsr_oos_2x": dsr_oos_2x,
                "dsr_full_1x": dsr_full_1x,
                "pbo_suite_full": pbo_full.get("pbo"),
                "verdict": verdict,
                "verdict_reasons": fail_reasons,
                "statistical_warnings": stat_warnings,
            }
        )

    # Step 6: 4-Fold Walk-Forward on the IS-selected winner AND S0 control
    wf_winner = run_swing_walk_forward_folds(
        dataset_1h,
        all_configs[is_winner_label],
        folds=walk_forward_folds,
        venue_constraints=venue_constraints,
        precomputed_cache=feature_cache,
    )
    wf_control = run_swing_walk_forward_folds(
        dataset_1h,
        all_configs["S0_Fixed_RR2_Control"],
        folds=walk_forward_folds,
        venue_constraints=venue_constraints,
        precomputed_cache=feature_cache,
    )

    body = {
        "engine": ENGINE,
        "kind": KIND,
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "windows": {
            "is": [is_start, is_end],
            "oos": [oos_start, oos_end],
            "walk_forward_folds": [list(f) for f in walk_forward_folds],
        },
        "number_of_trials": total_trials,
        "small_cap_is_selection": {
            "selected_from_is_only": is_winner_label,
            "selection_rule": "max((is_2x.expectancy_r, is_1x.expectancy_r, is_1x.total_return)) over S1..S3 (OOS strictly unseen)",
            "candidates_is_board": is_selection_board,
        },
        "pbo_full": pbo_full,
        "pbo_oos": pbo_oos,
        "scenarios": scenarios,
        "walk_forward": {
            "S0_Fixed_RR2_Control": wf_control,
            is_winner_label: wf_winner,
        },
        "data_hygiene": raw_runs[is_winner_label]["full_1x"]["data_hygiene"],
        "bucket_audit": dataset_1h.bucket_audit,
    }
    suite_sha256 = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
    return {
        **body,
        "suite_sha256": suite_sha256,
        "primary_label": is_winner_label,
        "primary_full_result": raw_runs[is_winner_label]["full_1x"],
        "primary_oos_result": raw_runs[is_winner_label]["oos_1x"],
    }


__all__ = [
    "IS_SELECTION_CANDIDATES",
    "MAX_EXPECTANCY_DECAY",
    "MIN_OOS_TRADES_SWING",
    "build_base_scenario_configs",
    "build_small_cap_configs",
    "run_swing_breakout_study",
    "run_swing_walk_forward_folds",
    "select_best_is_scenario",
]
