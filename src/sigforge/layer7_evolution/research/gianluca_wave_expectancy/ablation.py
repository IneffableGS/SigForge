"""Progressive ablation suite, IS/OOS + Walk-Forward + CSCV PBO evaluation, and honest verdict logic.

Never embellishes weak or under-sampled results:
- Honest ``number_of_trials`` equals the exact total number of configurations evaluated in the suite.
- Evaluates BOTH 1x and 2x costs on IS and OOS.
- Computes expectancy decay ``1 - (oos_expectancy / is_expectancy)`` with explicit warning flag when > 50%.
- Strictly returns ``INSUFFICIENT`` if OOS trade count < 50, OOS 1x or 2x net expectancy <= 0,
  DSR < 0.95, PBO >= 0.50, or severe drawdown circuit-breaker failure occurs.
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
    ENGINE,
    KIND,
    ExpectancyStrategyConfig,
    PerpetualVenueConstraint,
    VolumeFilterMode,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.data_loader import (
    LocalPerpetualDataset,
    iso_day_to_utc_ms,
    slice_dataset_window,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.simulator import (
    run_expectancy_backtest,
)
from sigforge.layer7_evolution.research.validation_diagnostics import (
    compute_dsr_diagnostic,
    evaluate_multi_config_pbo,
)

# Minimum OOS exploratory bars/trades honesty thresholds (exploratory only, never certification)
MIN_OOS_TRADES_EXPLORATORY = 50
MIN_DSR_EXPLORATORY = 0.95
MAX_PBO_EXPLORATORY = 0.50
EXPECTANCY_DECAY_WARNING_THRESHOLD = 0.50


def build_ablation_suite_configs(
    base_config: ExpectancyStrategyConfig,
) -> dict[str, ExpectancyStrategyConfig]:
    """Construct the progressive L0..L6b ablation configuration matrix from ``base_config``."""
    # L0: Value Area + pullback engulfing + 1:2 RR, fixed 2% risk, all filters OFF
    l0 = replace(
        base_config,
        enable_regime_filter=False,
        enable_bocpd=False,
        enable_wave_exhaustion=False,
        volume_filter_mode=VolumeFilterMode.NONE,
        enable_serial_filter=False,
        enable_scoring_kelly=False,
        include_wave_score_q6=False,
        base_risk_pct=0.02,
        max_risk_per_trade_pct=0.02,
    )

    # L1: Volume filter 3-way comparison on top of L0
    l1_none = l0
    l1_contracting = replace(l0, volume_filter_mode=VolumeFilterMode.CONTRACTING)
    l1_expanding = replace(l0, volume_filter_mode=VolumeFilterMode.EXPANDING)

    # L2: Add ATR percentile + causal BOCPD freshness filter
    l2_regime_bocpd = replace(
        l1_contracting,
        enable_regime_filter=True,
        enable_bocpd=True,
        bocpd_max_regime_age=base_config.bocpd_max_regime_age,
    )

    # L3: Add causal Wave Exhaustion State Machine (half-size on exhausted waves)
    l3_wave = replace(
        l2_regime_bocpd,
        enable_wave_exhaustion=True,
    )

    # L4: Serial loss virtual tracker comparison (False vs True)
    l4_serial_off = l3_wave
    l4_serial_on = replace(l3_wave, enable_serial_filter=True)

    # L5: Full 6-point causal Kelly vs 5-point no-wave original baseline
    l5_5score_no_wave = replace(
        l2_regime_bocpd,
        enable_wave_exhaustion=False,
        enable_serial_filter=True,
        enable_scoring_kelly=True,
        include_wave_score_q6=False,
        base_risk_pct=base_config.base_risk_pct,
        max_risk_per_trade_pct=base_config.max_risk_per_trade_pct,
    )
    l5_full_6score_kelly = replace(
        l4_serial_on,
        enable_scoring_kelly=True,
        include_wave_score_q6=True,
        base_risk_pct=base_config.base_risk_pct,
        max_risk_per_trade_pct=base_config.max_risk_per_trade_pct,
    )

    # L6a & L6b: 130 USDT small-capital stress tests (with BTC vs ex-BTC 4 majors)
    l6a_130u_5sym = replace(
        l5_full_6score_kelly,
        initial_equity=130.0,
        max_leverage=15,
        base_risk_pct=0.023,
        max_risk_per_trade_pct=0.023,
        max_account_drawdown_pct=0.20,
    )
    ex_btc_syms = tuple(s for s in base_config.symbols if s != "BTCUSDT") or DEFAULT_EX_BTC_SYMBOLS
    l6b_130u_ex_btc = replace(
        l6a_130u_5sym,
        symbols=ex_btc_syms,
    )

    return {
        "L0_Core": l0,
        "L1_Volume_None": l1_none,
        "L1_Volume_Contracting": l1_contracting,
        "L1_Volume_Expanding": l1_expanding,
        "L2_Regime_BOCPD": l2_regime_bocpd,
        "L3_Wave_Exhaustion": l3_wave,
        "L4_Serial_Filter_Off": l4_serial_off,
        "L4_Serial_Filter_On": l4_serial_on,
        "L5_Orig_5Score_NoWave_Kelly": l5_5score_no_wave,
        "L5_Full_6Score_Kelly": l5_full_6score_kelly,
        "L6a_130U_5Symbols": l6a_130u_5sym,
        "L6b_130U_ExBTC_4Symbols": l6b_130u_ex_btc,
    }


def _compute_expectancy_decay(is_exp: float, oos_exp: float) -> tuple[float | None, bool]:
    """Compute expectancy decay ``1 - oos_exp / is_exp`` and flag warning if > 50% or sign flip."""
    if not (math.isfinite(is_exp) and math.isfinite(oos_exp)):
        return None, True
    if is_exp <= 0.0:
        return None, oos_exp <= 0.0
    decay = 1.0 - (oos_exp / is_exp)
    warn = decay > EXPECTANCY_DECAY_WARNING_THRESHOLD
    return round(decay, 6), warn


def _honest_exploratory_verdict(
    *,
    oos_trades: int,
    oos_expectancy_1x: float,
    oos_expectancy_2x: float,
    oos_net_return_1x: float,
    oos_net_return_2x: float,
    dsr_value: float | None,
    pbo_value: float | None,
    circuit_breaker_oos: bool,
) -> tuple[str, list[str]]:
    """Fail-closed exploratory verdict: PASS_EXPLORATORY only if all statistical & cost hurdles hold."""
    reasons: list[str] = []
    if oos_trades < MIN_OOS_TRADES_EXPLORATORY:
        reasons.append(f"OOS_TRADES_BELOW_{MIN_OOS_TRADES_EXPLORATORY}({oos_trades})")
    if oos_expectancy_1x <= 0.0 or oos_net_return_1x <= 0.0:
        reasons.append("OOS_1X_NON_POSITIVE")
    if oos_expectancy_2x <= 0.0 or oos_net_return_2x <= 0.0:
        reasons.append("OOS_2X_NON_POSITIVE")
    if dsr_value is None or dsr_value < MIN_DSR_EXPLORATORY:
        reasons.append(f"DSR_BELOW_{MIN_DSR_EXPLORATORY}({dsr_value})")
    if pbo_value is not None and pbo_value >= MAX_PBO_EXPLORATORY:
        reasons.append(f"PBO_ABOVE_{MAX_PBO_EXPLORATORY}({pbo_value})")
    if circuit_breaker_oos:
        reasons.append("OOS_CIRCUIT_BREAKER_TRIGGERED")

    if reasons:
        return "INSUFFICIENT", reasons
    return "PASS_EXPLORATORY", []


def run_walk_forward_folds(
    dataset: LocalPerpetualDataset,
    config: ExpectancyStrategyConfig,
    *,
    folds: Sequence[tuple[str, str, str, str]],
    venue_constraints: Mapping[str, PerpetualVenueConstraint] | None = None,
    precomputed_cache: dict[tuple[Any, ...], Any] | None = None,
) -> list[dict[str, Any]]:
    """Run chronological Walk-Forward folds ``(is_start, is_end, oos_start, oos_end)`` at 1x & 2x cost."""
    out: list[dict[str, Any]] = []
    cfg_2x = replace(config, cost=config.cost.with_multiplier(2.0))
    for fold_idx, (is_s, is_e, oos_s, oos_e) in enumerate(folds, start=1):
        is_ds = slice_dataset_window(
            dataset,
            start_ts_ms=iso_day_to_utc_ms(is_s),
            end_ts_ms=iso_day_to_utc_ms(is_e, end_of_day=True),
            symbols=config.symbols,
        )
        oos_ds = slice_dataset_window(
            dataset,
            start_ts_ms=iso_day_to_utc_ms(oos_s),
            end_ts_ms=iso_day_to_utc_ms(oos_e, end_of_day=True),
            symbols=config.symbols,
        )
        res_is = run_expectancy_backtest(
            is_ds.bars_by_symbol,
            is_ds.funding_by_symbol,
            config,
            venue_constraints=venue_constraints,
            contract_types=is_ds.contract_types,
            precomputed_cache=precomputed_cache,
        )
        res_oos_1x = run_expectancy_backtest(
            oos_ds.bars_by_symbol,
            oos_ds.funding_by_symbol,
            config,
            venue_constraints=venue_constraints,
            contract_types=oos_ds.contract_types,
            precomputed_cache=precomputed_cache,
        )
        res_oos_2x = run_expectancy_backtest(
            oos_ds.bars_by_symbol,
            oos_ds.funding_by_symbol,
            cfg_2x,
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
                "oos_net_return_1x": s_o1["total_return"],
                "oos_net_return_2x": s_o2["total_return"],
                "oos_sharpe_1x": s_o1["sharpe_annualized"],
                "oos_mdd_1x": s_o1["max_drawdown"],
                "expectancy_decay": decay,
                "expectancy_decay_warning": warn,
            }
        )
    return out


def run_expectancy_ablation_suite(
    dataset: LocalPerpetualDataset,
    base_config: ExpectancyStrategyConfig,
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
    """Run full progressive ablation (L0..L6b) with honest trial count, DSR, CSCV PBO, and 1x/2x costs."""
    configs = build_ablation_suite_configs(base_config)
    # Count unique configurations evaluated honestly (never under-report trials)
    unique_specs = {cfg.spec_sha256() for cfg in configs.values()}
    total_trials = len(unique_specs)

    is_lo, is_hi = iso_day_to_utc_ms(is_start), iso_day_to_utc_ms(is_end, end_of_day=True)
    oos_lo, oos_hi = iso_day_to_utc_ms(oos_start), iso_day_to_utc_ms(oos_end, end_of_day=True)

    is_ds_full = slice_dataset_window(dataset, start_ts_ms=is_lo, end_ts_ms=is_hi)
    oos_ds_full = slice_dataset_window(dataset, start_ts_ms=oos_lo, end_ts_ms=oos_hi)
    full_ds_all = slice_dataset_window(dataset, start_ts_ms=is_lo, end_ts_ms=oos_hi)

    raw_runs: dict[str, dict[str, Any]] = {}
    full_daily_returns_by_cfg: dict[str, list[float]] = {}
    oos_daily_returns_by_cfg: dict[str, list[float]] = {}

    # Hash read-only SQLite store files ONCE (or reuse caller-provided hashes)
    if store_file_hashes is not None:
        store_hashes_once = dict(store_file_hashes)
    else:
        from sigforge.layer7_evolution.research.gianluca_wave_expectancy.simulator import _file_sha256

        store_hashes_once = {}
        for label_s, path_s in sorted(dataset.store_paths.items()):
            dig = _file_sha256(path_s)
            if dig is not None:
                store_hashes_once[str(label_s)] = dig

    # Cache identical spec_sha256 runs and immutable per-symbol causal features within THIS suite call only
    run_cache: dict[tuple[str, str, float], dict[str, Any]] = {}
    feature_cache: dict[tuple[Any, ...], Any] = {}

    def _exec_cached(
        window_tag: str,
        ds: LocalPerpetualDataset,
        cfg: ExpectancyStrategyConfig,
        cost_mult: float,
    ) -> dict[str, Any]:
        eff_cfg = cfg if cost_mult == 1.0 else replace(cfg, cost=cfg.cost.with_multiplier(cost_mult))
        key = (window_tag, eff_cfg.spec_sha256(), cost_mult)
        if key not in run_cache:
            sub_ds = slice_dataset_window(ds, symbols=eff_cfg.symbols)
            run_cache[key] = run_expectancy_backtest(
                sub_ds.bars_by_symbol,
                sub_ds.funding_by_symbol,
                eff_cfg,
                venue_constraints=venue_constraints,
                contract_types=sub_ds.contract_types,
                number_of_trials=total_trials,
                store_file_hashes=store_hashes_once or None,
                precomputed_cache=feature_cache,
            )
        return run_cache[key]

    for label, cfg in configs.items():
        res_is_1x = _exec_cached("IS", is_ds_full, cfg, 1.0)
        res_is_2x = _exec_cached("IS", is_ds_full, cfg, 2.0)
        res_oos_1x = _exec_cached("OOS", oos_ds_full, cfg, 1.0)
        res_oos_2x = _exec_cached("OOS", oos_ds_full, cfg, 2.0)
        res_full_1x = _exec_cached("FULL", full_ds_all, cfg, 1.0)
        res_full_2x = _exec_cached("FULL", full_ds_all, cfg, 2.0)

        full_daily_returns_by_cfg[label] = list(res_full_1x["daily_returns"])
        oos_daily_returns_by_cfg[label] = list(res_oos_1x["daily_returns"])
        raw_runs[label] = {
            "is_1x": res_is_1x,
            "is_2x": res_is_2x,
            "oos_1x": res_oos_1x,
            "oos_2x": res_oos_2x,
            "full_1x": res_full_1x,
            "full_2x": res_full_2x,
        }

    # Evaluate CSCV PBO across distinct configs (exclude duplicate aliases L1_Volume_None, L4_Serial_Filter_Off)
    distinct_full_returns: dict[str, list[float]] = {}
    distinct_oos_returns: dict[str, list[float]] = {}
    seen_hashes: set[str] = set()
    for label, cfg in configs.items():
        h = cfg.spec_sha256()
        if h in seen_hashes:
            continue
        seen_hashes.add(h)
        distinct_full_returns[label] = full_daily_returns_by_cfg[label]
        distinct_oos_returns[label] = oos_daily_returns_by_cfg[label]

    pbo_full = evaluate_multi_config_pbo(distinct_full_returns, n_blocks=pbo_n_blocks)
    pbo_oos = evaluate_multi_config_pbo(distinct_oos_returns, n_blocks=min(pbo_n_blocks, 12))
    pbo_val_for_verdict = pbo_full.get("pbo")

    # Assemble per-scenario comparison rows
    scenarios: list[dict[str, Any]] = []
    for label, bundle in raw_runs.items():
        s_is1 = bundle["is_1x"]["summary"]
        s_is2 = bundle["is_2x"]["summary"]
        s_o1 = bundle["oos_1x"]["summary"]
        s_o2 = bundle["oos_2x"]["summary"]
        s_f1 = bundle["full_1x"]["summary"]
        s_f2 = bundle["full_2x"]["summary"]

        dsr_oos = compute_dsr_diagnostic(
            bundle["oos_1x"]["daily_returns"],
            number_of_trials=total_trials,
        )
        dsr_full = compute_dsr_diagnostic(
            bundle["full_1x"]["daily_returns"],
            number_of_trials=total_trials,
        )

        decay_1x, decay_warn = _compute_expectancy_decay(
            float(s_is1["expectancy_r"]), float(s_o1["expectancy_r"])
        )
        verdict, fail_reasons = _honest_exploratory_verdict(
            oos_trades=int(s_o1["trades"]),
            oos_expectancy_1x=float(s_o1["expectancy_r"]),
            oos_expectancy_2x=float(s_o2["expectancy_r"]),
            oos_net_return_1x=float(s_o1["total_return"]),
            oos_net_return_2x=float(s_o2["total_return"]),
            dsr_value=dsr_oos.get("deflated_sharpe_ratio"),
            pbo_value=pbo_val_for_verdict,
            circuit_breaker_oos=bool(s_o1["circuit_breaker_triggered"]),
        )

        scenarios.append(
            {
                "label": label,
                "spec_sha256": configs[label].spec_sha256(),
                "symbols": list(configs[label].symbols),
                "initial_equity": configs[label].initial_equity,
                "is_1x": {
                    "trades": s_is1["trades"],
                    "win_rate": s_is1["win_rate"],
                    "payoff_ratio": s_is1["payoff_ratio"],
                    "expectancy_r": s_is1["expectancy_r"],
                    "gross_return": s_is1["gross_return"],
                    "net_return": s_is1["total_return"],
                    "net_return_2x": s_is2["total_return"],
                    "sharpe": s_is1["sharpe_annualized"],
                    "sortino": s_is1["sortino_annualized"],
                    "mdd": s_is1["max_drawdown"],
                    "liquidations": s_is1["liquidation_count"],
                    "circuit_breaker": s_is1["circuit_breaker_triggered"],
                },
                "oos_1x": {
                    "trades": s_o1["trades"],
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
                    "liquidations": s_o1["liquidation_count"],
                    "step_min_notional_rejections": s_o1["step_min_notional_rejections"],
                    "step_min_notional_rejection_rate": s_o1["step_min_notional_rejection_rate"],
                    "step_min_notional_rejections_by_symbol": s_o1["step_min_notional_rejections_by_symbol"],
                    "circuit_breaker": s_o1["circuit_breaker_triggered"],
                    "circuit_breaker_ts_ms": s_o1["circuit_breaker_ts_ms"],
                    "gap_events": s_o1["gap_events"],
                    "gap_forced_exits": s_o1["gap_forced_exits_live"],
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
                    "sortino_1x": s_f1["sortino_annualized"],
                    "mdd_1x": s_f1["max_drawdown"],
                    "liquidations": s_f1["liquidation_count"],
                    "step_min_notional_rejections": s_f1["step_min_notional_rejections"],
                    "step_min_notional_rejection_rate": s_f1["step_min_notional_rejection_rate"],
                    "step_min_notional_rejections_by_symbol": s_f1["step_min_notional_rejections_by_symbol"],
                    "circuit_breaker": s_f1["circuit_breaker_triggered"],
                    "circuit_breaker_ts_ms": s_f1["circuit_breaker_ts_ms"],
                    "funding_diagnostics": bundle["full_1x"]["funding_diagnostics"],
                },
                "expectancy_decay_is_to_oos": decay_1x,
                "expectancy_decay_warning": decay_warn,
                "dsr_oos": dsr_oos,
                "dsr_full": dsr_full,
                "pbo_suite_full": pbo_full.get("pbo"),
                "verdict": verdict,
                "verdict_reasons": fail_reasons,
            }
        )

    # Walk-Forward folds on the primary full candidate (L5_Full_6Score_Kelly) and L0_Core
    wf_l5 = run_walk_forward_folds(
        dataset,
        configs["L5_Full_6Score_Kelly"],
        folds=walk_forward_folds,
        venue_constraints=venue_constraints,
        precomputed_cache=feature_cache,
    )
    wf_l0 = run_walk_forward_folds(
        dataset,
        configs["L0_Core"],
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
        "pbo_full": pbo_full,
        "pbo_oos": pbo_oos,
        "scenarios": scenarios,
        "walk_forward": {
            "L0_Core": wf_l0,
            "L5_Full_6Score_Kelly": wf_l5,
        },
        "data_hygiene": raw_runs["L5_Full_6Score_Kelly"]["full_1x"]["data_hygiene"],
        "bucket_audit": dataset.bucket_audit,
    }
    suite_sha256 = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
    return {
        **body,
        "suite_sha256": suite_sha256,
        "primary_full_result": raw_runs["L5_Full_6Score_Kelly"]["full_1x"],
        "primary_oos_result": raw_runs["L5_Full_6Score_Kelly"]["oos_1x"],
    }


__all__ = [
    "EXPECTANCY_DECAY_WARNING_THRESHOLD",
    "MAX_PBO_EXPLORATORY",
    "MIN_DSR_EXPLORATORY",
    "MIN_OOS_TRADES_EXPLORATORY",
    "build_ablation_suite_configs",
    "run_expectancy_ablation_suite",
    "run_walk_forward_folds",
]
