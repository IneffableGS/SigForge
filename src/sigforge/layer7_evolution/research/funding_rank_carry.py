"""Cross-sectional funding-rank carry.

Pre-registered: rank 19 symbols by funding known at decision bar start; LONG the
K=3 most-negative-funding symbols, SHORT the K=3 most-positive; dollar-neutral
equal weight; entry next-bar open; exit fixed horizon; rebalance every horizon
bars. Funding is DATA_VERIFIED; spread/slippage remain HYPOTHETICAL, so no cell
can certify while venue spread is unknown.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, Sequence

import numpy as np

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.alpha.canonical_cost import funding_cost_bps
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade, _window_bounds
from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import time_block_bootstrap_mean_ci
from sigforge.layer7_evolution.research.validation import (
    _dataset_manifest,
    append_governance,
)


@dataclass(frozen=True)
class Rebalance:
    index: int
    timestamp: int
    long_symbols: tuple[str, ...]
    short_symbols: tuple[str, ...]
    long_gross_bps: float
    short_gross_bps: float
    portfolio_gross_bps: float
    long_net_bps: float
    short_net_bps: float
    portfolio_net_bps: float
    funding_contribution_bps: float


def rank_buckets(funding_cross: dict[str, float], k: int) -> tuple[list[str], list[str]]:
    """Long = K most negative funding; short = K most positive funding."""
    ranked = sorted(funding_cross.items(), key=lambda kv: kv[1])
    long_symbols = [s for s, _ in ranked[:k]]
    short_symbols = [s for s, _ in ranked[-k:]]
    return long_symbols, short_symbols


def _position_net_bps(
    *,
    entry: float,
    exit_price: float,
    leg: Literal["long", "short"],
    base_cost_bps: float,
    funding_rate: float,
    holding_frac: Decimal,
) -> tuple[float, float, float]:
    """Return (gross_bps, funding_bps, net_bps). Long pays, short receives."""
    if entry <= 0:
        raise ValueError("non-positive entry")
    gross_bps = ((exit_price - entry) / entry * 10000.0) if leg == "long" else ((entry - exit_price) / entry * 10000.0)
    long_funding = float(funding_cost_bps(Decimal(str(funding_rate)), holding_frac, "long"))
    funding_bps = long_funding if leg == "long" else -long_funding
    return gross_bps, funding_bps, gross_bps - base_cost_bps - funding_bps


def _run_rebalances(
    *,
    horizon: int,
    k: int,
    start_idx: int,
    end_idx: int,
    bars_by_symbol: dict[str, list[OHLCVBar]],
    funding_by_symbol: dict[str, list[float | None]],
    bar_hours: int,
    base_cost_bps: float,
) -> list[Rebalance]:
    n = len(next(iter(bars_by_symbol.values())))
    last_sample = min(n - horizon - 2, end_idx)
    symbols = sorted(bars_by_symbol.keys())
    holding_frac = Decimal(horizon * bar_hours) / Decimal(8)
    rebalances: list[Rebalance] = []
    for t in range(start_idx, last_sample + 1, horizon):
        cross: dict[str, float] = {}
        ok = True
        for symbol in symbols:
            rate = funding_by_symbol[symbol][t]
            if rate is None:
                ok = False
                break
            cross[symbol] = float(rate)
        if not ok:
            continue  # fail-closed: UNKNOWN funding skips the whole rebalance
        long_symbols, short_symbols = rank_buckets(cross, k)
        long_gross: list[float] = []
        long_net: list[float] = []
        short_gross: list[float] = []
        short_net: list[float] = []
        funding_contrib: list[float] = []
        for symbol, leg in [(s, "long") for s in long_symbols] + [(s, "short") for s in short_symbols]:
            bars = bars_by_symbol[symbol]
            entry = bars[t + 1].open
            exit_price = bars[t + 1 + horizon].close
            if entry <= 0 or exit_price <= 0:
                continue
            gross_bps, funding_bps, net_bps = _position_net_bps(
                entry=entry,
                exit_price=exit_price,
                leg=leg,
                base_cost_bps=base_cost_bps,
                funding_rate=cross[symbol],
                holding_frac=holding_frac,
            )
            if leg == "long":
                long_gross.append(gross_bps)
                long_net.append(net_bps)
            else:
                short_gross.append(gross_bps)
                short_net.append(net_bps)
            funding_contrib.append(-funding_bps)  # long: pays (negative), short: receives (positive)
        if not long_gross or not short_gross:
            continue
        lg = float(np.mean(long_gross))
        sg = float(np.mean(short_gross))
        ln = float(np.mean(long_net))
        sn = float(np.mean(short_net))
        rebalances.append(
            Rebalance(
                index=t,
                timestamp=bars_by_symbol[symbols[0]][t].timestamp,
                long_symbols=tuple(long_symbols),
                short_symbols=tuple(short_symbols),
                long_gross_bps=lg,
                short_gross_bps=sg,
                portfolio_gross_bps=(lg + sg) / 2.0,
                long_net_bps=ln,
                short_net_bps=sn,
                portfolio_net_bps=(ln + sn) / 2.0,
                funding_contribution_bps=float(np.mean(funding_contrib)),
            )
        )
    return rebalances


def _aggregate_leg(values: list[float], timestamps: list[int], block_size: int) -> dict[str, Any]:
    if not values:
        return {"sample_count": 0}
    arr = np.asarray(values, dtype=float)
    wins = arr[arr > 0]
    losses = arr[arr < 0]
    cum = np.cumsum(arr)
    drawdown = np.maximum.accumulate(cum) - cum
    trades = [
        PanelTrade(symbol="", timestamp=ts, direction=1, regime="", gross_bps=float(v), net_bps=float(v), mae_bps=None)
        for ts, v in zip(timestamps, values, strict=True)
    ]
    ci_low, _m, ci_high = time_block_bootstrap_mean_ci(trades, block_size=block_size)
    return {
        "sample_count": int(len(values)),
        "gross_alpha_bps": float(np.mean(arr)),
        "net_alpha_bps": float(np.mean(arr)),
        "ci_low_bps": ci_low,
        "ci_high_bps": ci_high,
        "win_rate": float(len(wins) / len(arr)),
        "profit_factor": float("inf") if len(losses) == 0 else float(np.sum(wins) / abs(np.sum(losses))),
        "max_drawdown_bps": float(np.max(drawdown)),
        "tail_loss_bps": float(np.percentile(arr, 5)),
    }


def run_funding_carry_cell(
    *,
    horizon: int,
    k: int,
    bars_by_symbol: dict[str, list[OHLCVBar]],
    funding_by_symbol: dict[str, list[float | None]],
    bar_hours: int,
    base_cost_bps: float,
    block_timestamps: int,
    oos_frac: float = 0.6,
    min_samples: int = 50,
    min_net_ci_low_bps: float = 22.0,
    tests_conducted: int = 1,
    primary_hypothesis_id: str | None = None,
    venue_verified: bool = False,
    snapshot_manifest_id: str | None = None,
) -> dict[str, Any]:
    n = len(next(iter(bars_by_symbol.values())))
    min_bars, is_end, oos_start = _window_bounds(n, horizon, oos_frac=oos_frac)
    is_reb = _run_rebalances(
        horizon=horizon, k=k, start_idx=min_bars, end_idx=is_end,
        bars_by_symbol=bars_by_symbol, funding_by_symbol=funding_by_symbol,
        bar_hours=bar_hours, base_cost_bps=base_cost_bps,
    )
    oos_reb = _run_rebalances(
        horizon=horizon, k=k, start_idx=oos_start, end_idx=n - 1,
        bars_by_symbol=bars_by_symbol, funding_by_symbol=funding_by_symbol,
        bar_hours=bar_hours, base_cost_bps=base_cost_bps,
    )

    def _legs(reb: list[Rebalance]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], list[int]]:
        ts = [r.timestamp for r in reb]
        long_vals = [r.long_net_bps for r in reb]
        short_vals = [r.short_net_bps for r in reb]
        port_vals = [r.portfolio_net_bps for r in reb]
        return (
            _aggregate_leg(long_vals, ts, block_timestamps),
            _aggregate_leg(short_vals, ts, block_timestamps),
            _aggregate_leg(port_vals, ts, block_timestamps),
            ts,
        )

    is_long, is_short, is_port, _ = _legs(is_reb)
    oos_long, oos_short, oos_port, oos_ts = _legs(oos_reb)
    oos_port["turnover_trades_per_bar"] = (
        (2 * k * oos_port["sample_count"]) / max(1, n - oos_start) if oos_port["sample_count"] else 0.0
    )
    oos_port["funding_contribution_bps"] = float(np.mean([r.funding_contribution_bps for r in oos_reb])) if oos_reb else None
    oos_port["round_trips_per_rebalance"] = 1.0

    reasons: list[str] = ["SPREAD_UNKNOWN_FAIL_CLOSED"]
    if oos_port.get("ci_low_bps") is None:
        reasons.append("CI_UNAVAILABLE")
    elif oos_port["ci_low_bps"] < min_net_ci_low_bps:
        reasons.append(f"CI_BELOW_THRESHOLD:{oos_port['ci_low_bps']:.2f}")
    if oos_port["sample_count"] < min_samples:
        reasons.append(f"INSUFFICIENT_SAMPLE:{oos_port['sample_count']}")
    if oos_port.get("net_alpha_bps") is None or oos_port["net_alpha_bps"] <= 0:
        reasons.append("NEGATIVE_NET_EDGE")

    cell = {
        "horizon": horizon,
        "k": k,
        "venue_cost_verified": False,
        "certified": False,
        "certification_reasons": reasons,
        "in_sample": {"long": is_long, "short": is_short, "portfolio": is_port},
        "oos": {"long": oos_long, "short": oos_short, "portfolio": oos_port, "n_rebalances": len(oos_reb)},
    }
    first_symbol = sorted(bars_by_symbol.keys())[0]
    manifest = _dataset_manifest(
        bars_by_symbol[first_symbol],
        funding_by_symbol.get(first_symbol),
        "panel-19x4h",
    )
    append_governance(
        cell,
        hypothesis_id=f"funding-rank-k{k}-h{horizon}",
        dataset="panel-19x4h",
        manifest=manifest,
        horizon=horizon,
        direction="long-short",
        model_version="rule-v1",
        feature_version="funding-v1",
        cost_model_version="canonical-v1",
        tests_conducted=tests_conducted,
        primary_hypothesis_id=primary_hypothesis_id,
        cost_bps=base_cost_bps,
        reasons=reasons,
        venue_verified=venue_verified,
        snapshot_manifest_id=snapshot_manifest_id,
    )
    cell["certification_reasons"] = reasons
    return cell


def run_funding_rank_carry(
    *,
    panel: dict[str, tuple[list[OHLCVBar], list[float | None]]],
    horizons: tuple[int, ...] = (6, 12, 24),
    k: int = 3,
    base_cost_bps: float = 18.1,
    snapshot_manifest_id: str | None = None,
) -> dict[str, Any]:
    results: dict[str, Any] = {}
    bars_by_symbol = {s: b for s, (b, _) in panel.items()}
    funding_by_symbol = {s: f for s, (_, f) in panel.items()}
    for horizon in horizons:
        results[str(horizon)] = run_funding_carry_cell(
            horizon=horizon,
            k=k,
            bars_by_symbol=bars_by_symbol,
            funding_by_symbol=funding_by_symbol,
            bar_hours=4,
            base_cost_bps=base_cost_bps,
            block_timestamps=6,
            snapshot_manifest_id=snapshot_manifest_id,
        )
    results["k"] = k
    results["base_cost_bps"] = base_cost_bps
    results["venue_cost_verified"] = False
    return results


def run_funding_rank_carry_evaluation(snapshot_dir=None, snapshot_manifest_id=None) -> dict[str, Any]:
    """Full Wave 2C run; writes data/phase10c/wave2c_results.json."""
    from sigforge.layer7_evolution.research.regime_mean_reversion import (
        PANEL_SYMBOLS,
        align_funding,
        ensure_funding_cache,
        load_panel_bars,
    )
    from sigforge.layer7_evolution.research.snapshot import resolve_research_paths

    _klines_path, _funding_path, panel_db = resolve_research_paths(snapshot_dir)
    panel: dict[str, tuple[list[OHLCVBar], list[float | None]]] = {}
    warnings: list[str] = []
    for symbol in PANEL_SYMBOLS:
        try:
            bars = load_panel_bars(symbol, db_path=panel_db)
            funding_df = ensure_funding_cache(symbol)
            panel[symbol] = (bars, align_funding(bars, funding_df))
        except Exception as exc:  # noqa: BLE001 - fail closed per symbol
            warnings.append(f"{symbol}: funding unavailable -> excluded ({exc})")
    results = run_funding_rank_carry(panel=panel, snapshot_manifest_id=snapshot_manifest_id)
    results["warnings"] = warnings
    target = Path("data/phase10c/wave2c_results.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    return results
