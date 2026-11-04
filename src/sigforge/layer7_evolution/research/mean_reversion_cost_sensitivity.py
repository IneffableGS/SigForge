"""Venue-aware cost sensitivity for ranging mean reversion.

Real historical per-symbol spread is NOT available (orderbook/trade tables are
empty), so this wave is an explicitly HYPOTHETICAL cost-sensitivity study.
UNKNOWN spread is never coerced to zero, no proxy data is manufactured, and no
cell can certify while `venue_cost_verified=False`.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.strategy_hypothesis import StrategyHypothesis
from sigforge.layer7_evolution.research.regime_mean_reversion import (
    PanelTrade,
    _pool_metrics,
    _window_bounds,
    run_cell_collect,
)
from sigforge.layer7_evolution.research.validation import (
    _dataset_manifest,
    append_governance,
)


SPREAD_SCENARIOS = (0.5, 1.0, 2.0, 4.0, 8.0)
ONE_LEG_FEE_BPS = 5.0
ONE_LEG_SLIPPAGE_BPS = 2.0
ONE_LEG_IMPACT_BPS = 0.0
PRECISION_BPS = 0.1


def scenario_base_cost_bps(
    one_leg_spread_bps: float,
    *,
    fee_bps: float = ONE_LEG_FEE_BPS,
    slippage_bps: float = ONE_LEG_SLIPPAGE_BPS,
    impact_bps: float = ONE_LEG_IMPACT_BPS,
    precision_bps: float = PRECISION_BPS,
) -> float:
    """Round-trip cost WITHOUT funding for a spread scenario (hypothetical)."""
    return 2.0 * (fee_bps + one_leg_spread_bps + slippage_bps + impact_bps) + precision_bps


def time_block_bootstrap_mean_ci(
    trades: Sequence[PanelTrade],
    *,
    block_size: int,
    seed: int = 0,
    n_boot: int = 2000,
) -> tuple[float | None, float | None, float | None]:
    """Block bootstrap over decision timestamps.

    Unique timestamps are resampled in contiguous blocks; all trades at a sampled
    timestamp move together (preserves cross-sectional and short-run serial
    dependence). When the number of timestamps is small relative to the declared
    block size, the block is shrunk adaptively (>= 2 timestamps) so the bootstrap
    keeps variance; only a single timestamp is degenerate.
    """
    mean, means = time_block_bootstrap_means(trades, block_size=block_size, seed=seed, n_boot=n_boot)
    if mean is None:
        return (None, None, None)
    if means is None:
        return (mean, mean, mean)
    return (
        float(np.percentile(means, 2.5)),
        mean,
        float(np.percentile(means, 97.5)),
    )


def time_block_bootstrap_means(
    trades: Sequence[PanelTrade],
    *,
    block_size: int,
    seed: int = 0,
    n_boot: int = 2000,
) -> tuple[float | None, np.ndarray | None]:
    """(sample mean, resampled means) of ``time_block_bootstrap_mean_ci``'s bootstrap.

    The resampled means are None for a single timestamp (degenerate); both are None
    without trades.
    """
    if not trades:
        return (None, None)
    by_ts: dict[int, list[float]] = {}
    for t in trades:
        by_ts.setdefault(t.timestamp, []).append(t.net_bps)
    ts_keys = sorted(by_ts)
    mean = float(np.mean([v for values in by_ts.values() for v in values]))
    if len(ts_keys) < 2:
        return (mean, None)
    block = min(block_size, max(2, len(ts_keys) // 3))
    rng = np.random.default_rng(seed)
    n_blocks = math.ceil(len(ts_keys) / block)
    means = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        starts = rng.integers(0, len(ts_keys), size=n_blocks)
        chosen: list[int] = []
        for s in starts:
            chosen.extend(ts_keys[int(s) : int(s) + block])
        chosen = chosen[: len(ts_keys)]
        vals = [v for k in chosen for v in by_ts[k]]
        means[i] = float(np.mean(vals))
    return (mean, means)


def run_cost_sensitivity_cell(
    *,
    hypothesis: StrategyHypothesis,
    bars_by_symbol: dict[str, list[OHLCVBar]],
    funding_by_symbol: dict[str, list[float | None]],
    bar_hours: int,
    one_leg_spread_bps: float,
    block_size: int,
    min_samples: int = 50,
    min_net_ci_low_bps: float = 22.0,
    tests_conducted: int = 1,
    primary_hypothesis_id: str | None = None,
    venue_verified: bool = False,
    snapshot_manifest_id: str | None = None,
) -> dict[str, Any]:
    base_cost = scenario_base_cost_bps(one_leg_spread_bps)
    is_trades: list[PanelTrade] = []
    oos_trades: list[PanelTrade] = []
    per_symbol: dict[str, float] = {}
    oos_bars_total = 0
    for symbol in hypothesis.symbol_scope:
        bars = bars_by_symbol.get(symbol)
        funding = funding_by_symbol.get(symbol)
        if bars is None or funding is None:
            continue
        from dataclasses import replace

        h = replace(hypothesis, symbol_scope=(symbol,))
        is_t, oos_t = run_cell_collect(
            hypothesis=h,
            bars=bars,
            funding_aligned=funding,
            bar_hours=bar_hours,
            base_cost_bps=base_cost,
        )
        is_trades.extend(is_t)
        oos_trades.extend(oos_t)
        n = len(bars)
        _min_bars, _is_end, oos_start = _window_bounds(n, hypothesis.prediction_horizon)
        oos_bars_total += max(0, n - oos_start)
        if oos_t:
            per_symbol[symbol] = float(np.mean([t.net_bps for t in oos_t]))

    oos = _pool_metrics(oos_trades)
    in_sample = _pool_metrics(is_trades)
    ci_low, _mean, ci_high = time_block_bootstrap_mean_ci(oos_trades, block_size=block_size)
    oos["ci_low_bps"] = ci_low
    oos["ci_high_bps"] = ci_high
    oos["per_symbol_net_bps"] = per_symbol
    oos["turnover"] = oos["sample_count"] / oos_bars_total if oos_bars_total else 0.0
    oos["spread_per_leg_bps"] = one_leg_spread_bps
    oos["base_cost_bps"] = base_cost

    reasons: list[str] = ["SPREAD_UNKNOWN_FAIL_CLOSED"]
    if ci_low is None:
        reasons.append("CI_UNAVAILABLE")
    elif ci_low < min_net_ci_low_bps:
        reasons.append(f"CI_BELOW_THRESHOLD:{ci_low:.2f}")
    if oos["sample_count"] < min_samples:
        reasons.append(f"INSUFFICIENT_SAMPLE:{oos['sample_count']}")
    if oos.get("net_edge_bps") is None or oos["net_edge_bps"] <= 0:
        reasons.append("NEGATIVE_NET_EDGE")

    first_symbol = sorted(bars_by_symbol.keys())[0]
    manifest = _dataset_manifest(
        bars_by_symbol[first_symbol],
        funding_by_symbol.get(first_symbol),
        "sol-1h" if bar_hours == 1 else "panel-19x4h",
    )
    cell = {
        "hypothesis_id": hypothesis.hypothesis_id,
        "symbol_set": hypothesis.symbol_scope[0] if len(hypothesis.symbol_scope) == 1 else f"panel-{len(hypothesis.symbol_scope)}x4h",
        "horizon": hypothesis.prediction_horizon,
        "regime": hypothesis.regime_scope[0],
        "direction": hypothesis.direction_scope,
        "spread_per_leg_bps": one_leg_spread_bps,
        "venue_cost_verified": False,
        "certified": False,
        "certification_reasons": reasons,
        "oos": oos,
        "in_sample": in_sample,
    }
    append_governance(
        cell,
        hypothesis_id=hypothesis.hypothesis_id,
        dataset="sol-1h" if bar_hours == 1 else "panel-19x4h",
        manifest=manifest,
        horizon=hypothesis.prediction_horizon,
        direction=hypothesis.direction_scope,
        model_version="rule-v1",
        feature_version="ohlcv-v1",
        cost_model_version="canonical-v1",
        tests_conducted=tests_conducted,
        primary_hypothesis_id=primary_hypothesis_id,
        cost_bps=base_cost,
        reasons=reasons,
        venue_verified=venue_verified,
        snapshot_manifest_id=snapshot_manifest_id,
    )
    cell["certification_reasons"] = reasons
    return cell


def run_cost_sensitivity(
    *,
    sol_bars: Sequence[OHLCVBar],
    sol_funding: Sequence[float | None],
    panel: dict[str, tuple[list[OHLCVBar], list[float | None]]],
    horizons: tuple[int, ...] = (6, 12, 24),
    snapshot_manifest_id: str | None = None,
) -> dict[str, Any]:
    from sigforge.layer7_evolution.research.regime_mean_reversion import build_regime_mr_hypotheses

    out: dict[str, Any] = {}
    for dataset_key, bars_by_symbol, funding_by_symbol, bar_hours, timeframe, window in (
        (
            "sol_1h",
            {"SOL/USDT": list(sol_bars)},
            {"SOL/USDT": list(sol_funding)},
            1,
            "1h",
            "2020-09-14/2026-08-16",
        ),
        (
            "panel_19x4h",
            {s: b for s, (b, _) in panel.items()},
            {s: f for s, (_, f) in panel.items()},
            4,
            "4h",
            "2026-04-10/2026-08-20",
        ),
    ):
        cells: list[dict[str, Any]] = []
        for horizon in horizons:
            hypotheses = [
                h
                for h in build_regime_mr_hypotheses(
                    horizon=horizon,
                    symbols=tuple(sorted(bars_by_symbol.keys())),
                    timeframe=timeframe,
                    research_window=window,
                )
                if h.regime_scope[0] == "ranging"
            ]
            block_size = max(1, 24 // bar_hours)
            for hypothesis in hypotheses:
                for spread in SPREAD_SCENARIOS:
                    cells.append(
                        run_cost_sensitivity_cell(
                            hypothesis=hypothesis,
                            bars_by_symbol=bars_by_symbol,
                            funding_by_symbol=funding_by_symbol,
                            bar_hours=bar_hours,
                            one_leg_spread_bps=spread,
                            block_size=block_size,
                            snapshot_manifest_id=snapshot_manifest_id,
                        )
                    )
        out[dataset_key] = cells
    return out


def run_cost_sensitivity_evaluation(snapshot_dir=None, snapshot_manifest_id=None) -> dict[str, Any]:
    """Full Wave 2B run; writes data/phase10c/wave2b_results.json."""
    from sigforge.layer7_evolution.research.validation import (
        load_funding_aligned,
        load_sol_bars,
    )
    from sigforge.layer7_evolution.research.snapshot import resolve_research_paths
    from sigforge.layer7_evolution.research.regime_mean_reversion import (
        align_funding,
        ensure_funding_cache,
        load_panel_bars,
        PANEL_SYMBOLS,
    )

    klines_path, funding_path, panel_db = resolve_research_paths(snapshot_dir)
    sol_bars = load_sol_bars(path=klines_path)
    sol_funding = load_funding_aligned(sol_bars, path=funding_path)
    panel: dict[str, tuple[list[OHLCVBar], list[float | None]]] = {}
    warnings: list[str] = []
    for symbol in PANEL_SYMBOLS:
        try:
            bars = load_panel_bars(symbol, db_path=panel_db)
            funding_df = ensure_funding_cache(symbol)
            panel[symbol] = (bars, align_funding(bars, funding_df))
        except Exception as exc:  # noqa: BLE001 - fail closed per symbol
            warnings.append(f"{symbol}: funding unavailable -> excluded ({exc})")
    results = run_cost_sensitivity(
        sol_bars=sol_bars,
        sol_funding=sol_funding,
        panel=panel,
        snapshot_manifest_id=snapshot_manifest_id,
    )
    results["warnings"] = warnings
    target = Path("data/phase10c/wave2b_results.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    return results
