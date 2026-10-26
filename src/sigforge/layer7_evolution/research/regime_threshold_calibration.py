"""IS-only regime threshold calibration vs fixed baseline.

Calibrates two scalar regime thresholds (vol 75th pct, |momentum_20| 80th pct)
from the IS window only; the OOS window never touches the thresholds. Compares
the calibrated model against the fixed 0.035/0.02 baseline on identical OOS
cells (W2A regime-MR). Spread/slippage remain HYPOTHETICAL, so no certification.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.evaluator import (
    TradeRecord,
    evaluate_signal_array,
)
from sigforge.layer7_evolution.research.features import (
    build_causal_frame,
    regime_columns,
    signal_columns,
)
from sigforge.layer7_evolution.research.strategy_hypothesis import StrategyHypothesis
from sigforge.layer7_evolution.research.validation import funding_bps_per_bar
from sigforge.layer7_evolution.research.governance import (
    venue_cost_verified_from_provider,
)
from sigforge.layer7_evolution.research.regime_mean_reversion import (
    PanelTrade,
    _pool_metrics,
    _window_bounds,
)
from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import time_block_bootstrap_mean_ci
from sigforge.layer7_evolution.research.validation import (
    _dataset_manifest,
    append_governance,
)


FIXED_THRESHOLDS = (0.035, 0.02)


def calibrate_regime_thresholds(
    bars_is: Sequence[OHLCVBar],
    *,
    vol_quantile: float = 0.75,
    trend_quantile: float = 0.80,
) -> tuple[float, float]:
    """IS-only calibration: vol 75th pct, |momentum_20| 80th pct."""
    frame = build_causal_frame(bars_is, None)
    vol = frame["volatility_20"].dropna()
    mom = frame["momentum_20"].abs().dropna()
    vol_thr = float(vol.quantile(vol_quantile)) if len(vol) else FIXED_THRESHOLDS[0]
    trend_thr = float(mom.quantile(trend_quantile)) if len(mom) else FIXED_THRESHOLDS[1]
    return (vol_thr, trend_thr)


def _collect_records(
    *,
    hypothesis: StrategyHypothesis,
    bars: Sequence[OHLCVBar],
    funding_aligned: Sequence[float | None],
    bar_hours: int,
    thresholds: tuple[float, float],
    base_cost_bps: float,
    start_idx: int,
    end_idx: int,
) -> list[TradeRecord]:
    horizon = hypothesis.prediction_horizon
    frame = build_causal_frame(
        bars,
        funding_aligned,
        vol_threshold=thresholds[0],
        trend_threshold=thresholds[1],
    )
    mr_signals = signal_columns(frame)["MR-1"]
    regimes = regime_columns(frame)
    regime_target = hypothesis.regime_scope[0]
    mask = [1 if r == regime_target else 0 for r in regimes]
    funding_bps = funding_bps_per_bar(funding_aligned, horizon, bar_hours=bar_hours)
    records: list[TradeRecord] = []
    evaluate_signal_array(
        bars=bars,
        signals=mr_signals,
        regimes=regimes,
        mask=mask,
        direction_scope=hypothesis.direction_scope,
        funding_bps=funding_bps,
        horizon=horizon,
        cost_bps=base_cost_bps,
        start_idx=start_idx,
        sampling_interval=horizon,
        end_idx=end_idx,
        records=records,
    )
    return records


def _to_panel_trades(records: list[TradeRecord], bars: Sequence[OHLCVBar]) -> list[PanelTrade]:
    return [
        PanelTrade(
            symbol="",
            timestamp=bars[r.index].timestamp,
            direction=r.direction,
            regime=r.regime,
            gross_bps=r.gross_bps,
            net_bps=r.net_bps,
            mae_bps=r.mae_bps,
        )
        for r in records
    ]


def _regime_distribution(
    bars: Sequence[OHLCVBar],
    thresholds: tuple[float, float],
    start_idx: int,
    end_idx: int,
) -> dict[str, float]:
    frame = build_causal_frame(
        bars,
        None,
        vol_threshold=thresholds[0],
        trend_threshold=thresholds[1],
    )
    labels = list(frame["regime"].astype(str).iloc[start_idx : end_idx + 1])
    total = len(labels)
    if total == 0:
        return {}
    out: dict[str, float] = {}
    for label in sorted(set(labels)):
        out[label] = labels.count(label) / total
    return out


def run_threshold_calibration_cell(
    *,
    hypothesis: StrategyHypothesis,
    bars_by_symbol: dict[str, list[OHLCVBar]],
    funding_by_symbol: dict[str, list[float | None]],
    bar_hours: int,
    thresholds: tuple[float, float],
    base_cost_bps: float,
    block_timestamps: int,
    oos_frac: float = 0.6,
    min_samples: int = 50,
    min_net_ci_low_bps: float = 22.0,
    tests_conducted: int = 1,
    primary_hypothesis_id: str | None = None,
    venue_verified: bool = False,
    snapshot_manifest_id: str | None = None,
    spread_provider: Any = None,
    probe_manifest: dict[str, Any] | None = None,
    probe_manifest_id: str | None = None,
    l1_snapshot_id: str | None = None,
) -> dict[str, Any]:
    horizon = hypothesis.prediction_horizon
    symbols = sorted(bars_by_symbol.keys())
    n = len(bars_by_symbol[symbols[0]])
    min_bars, is_end, oos_start = _window_bounds(n, horizon, oos_frac=oos_frac)
    degraded_start = oos_start + max(1, (n - 1 - oos_start) // 2)

    def _window(start: int, end: int, cost: float) -> dict[str, Any]:
        all_trades: list[PanelTrade] = []
        bars_total = 0
        for symbol in symbols:
            bars = bars_by_symbol[symbol]
            funding = funding_by_symbol.get(symbol)
            if funding is None:
                continue
            records = _collect_records(
                hypothesis=hypothesis,
                bars=bars,
                funding_aligned=funding,
                bar_hours=bar_hours,
                thresholds=thresholds,
                base_cost_bps=cost,
                start_idx=start,
                end_idx=end,
            )
            all_trades.extend(_to_panel_trades(records, bars))
            bars_total += max(0, end - start + 1)
        metrics = _pool_metrics(all_trades)
        ci_low, _mean, ci_high = time_block_bootstrap_mean_ci(all_trades, block_size=block_timestamps)
        metrics["ci_low_bps"] = ci_low
        metrics["ci_high_bps"] = ci_high
        metrics["turnover"] = (
            metrics["sample_count"] / bars_total if bars_total and metrics["sample_count"] else 0.0
        )
        return metrics

    is_metrics = _window(min_bars, is_end, base_cost_bps)
    oos_metrics = _window(oos_start, n - 1, base_cost_bps)
    degraded = _window(degraded_start, n - 1, base_cost_bps)
    cost_stressed = _window(oos_start, n - 1, base_cost_bps * 1.5)
    dist: dict[str, float] = {}
    for symbol in symbols:
        d = _regime_distribution(bars_by_symbol[symbol], thresholds, oos_start, n - 1)
        for k, v in d.items():
            dist[k] = dist.get(k, 0.0) + v / len(symbols)
    oos_metrics["regime_distribution"] = dist

    # Venue evidence wiring: when a real provider and probe manifest are
    # supplied, venue_verified is derived from the unchanged
    # venue_cost_verified_from_provider gate for EVERY dataset symbol. Any
    # dataset symbol missing from the probe manifest fails closed.
    if spread_provider is not None and probe_manifest is not None:
        probes_by_symbol = probe_manifest.get("probes", {})
        if any(symbol not in probes_by_symbol for symbol in symbols):
            venue_verified = False
        else:
            venue_verified = all(
                venue_cost_verified_from_provider(
                    spread_provider,
                    symbol=symbol,
                    probe_ts_ms=probes_by_symbol[symbol],
                )
                for symbol in symbols
            )
    reasons: list[str] = (
        ["VENUE_COST_VERIFIED"]
        if venue_verified
        else ["SPREAD_UNKNOWN_FAIL_CLOSED"]
    )
    if oos_metrics.get("ci_low_bps") is None:
        reasons.append("CI_UNAVAILABLE")
    elif oos_metrics["ci_low_bps"] < min_net_ci_low_bps:
        reasons.append(f"CI_BELOW_THRESHOLD:{oos_metrics['ci_low_bps']:.2f}")
    if oos_metrics["sample_count"] < min_samples:
        reasons.append(f"INSUFFICIENT_SAMPLE:{oos_metrics['sample_count']}")
    if oos_metrics.get("net_edge_bps") is None or oos_metrics["net_edge_bps"] <= 0:
        reasons.append("NEGATIVE_NET_EDGE")

    cell = {
        "hypothesis_id": hypothesis.hypothesis_id,
        "horizon": horizon,
        "regime": hypothesis.regime_scope[0],
        "direction": hypothesis.direction_scope,
        "thresholds": {"vol": thresholds[0], "trend": thresholds[1]},
        "venue_cost_verified": bool(venue_verified),
        "probe_manifest_id": probe_manifest_id
        or (probe_manifest or {}).get("manifest_id"),
        "l1_snapshot_id": l1_snapshot_id,
        "certified": False,
        "certification_reasons": reasons,
        "in_sample": is_metrics,
        "oos": oos_metrics,
        "degraded_oos": degraded,
        "cost_stressed_oos": cost_stressed,
    }
    first_symbol = sorted(bars_by_symbol.keys())[0]
    manifest = _dataset_manifest(
        bars_by_symbol[first_symbol],
        funding_by_symbol.get(first_symbol),
        "sol-1h" if bar_hours == 1 else "panel-19x4h",
    )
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
        cost_bps=base_cost_bps,
        reasons=reasons,
        venue_verified=venue_verified,
        snapshot_manifest_id=snapshot_manifest_id,
        probe_manifest_id=probe_manifest_id
        or (probe_manifest or {}).get("manifest_id"),
        l1_snapshot_id=l1_snapshot_id,
    )
    cell["certification_reasons"] = reasons
    return cell


def run_threshold_calibration(
    *,
    sol_bars: Sequence[OHLCVBar],
    sol_funding: Sequence[float | None],
    panel: dict[str, tuple[list[OHLCVBar], list[float | None]]],
    horizons: tuple[int, ...] = (6, 12, 24),
    snapshot_manifest_id: str | None = None,
    spread_provider: Any = None,
    probe_manifest: dict[str, Any] | None = None,
    probe_manifest_id: str | None = None,
    l1_snapshot_id: str | None = None,
) -> dict[str, Any]:
    from sigforge.layer7_evolution.research.regime_mean_reversion import build_regime_mr_hypotheses

    out: dict[str, Any] = {}
    datasets = (
        ("sol_1h", {"SOL/USDT": list(sol_bars)}, {"SOL/USDT": list(sol_funding)}, 1, "1h", "2020-09-14/2026-08-16"),
        (
            "panel_19x4h",
            {s: b for s, (b, _) in panel.items()},
            {s: f for s, (_, f) in panel.items()},
            4,
            "4h",
            "2026-04-10/2026-08-20",
        ),
    )
    for dataset_key, bars_by_symbol, funding_by_symbol, bar_hours, timeframe, window in datasets:
        symbols = tuple(sorted(bars_by_symbol.keys()))
        cells: dict[str, Any] = {}
        for horizon in horizons:
            hypotheses = build_regime_mr_hypotheses(
                horizon=horizon, symbols=symbols, timeframe=timeframe, research_window=window
            )
            block = max(1, 24 // bar_hours)
            # Pooled-IS calibration: concatenate all symbols' IS bars.
            is_bars: list[OHLCVBar] = []
            for symbol in symbols:
                n = len(bars_by_symbol[symbol])
                min_bars, is_end, _ = _window_bounds(n, horizon)
                is_bars.extend(bars_by_symbol[symbol][min_bars : is_end + 1])
            calibrated = calibrate_regime_thresholds(is_bars)
            for hypothesis in hypotheses:
                key = f"h{horizon}:{hypothesis.hypothesis_id}"
                cells[key] = {
                    "baseline": run_threshold_calibration_cell(
                        hypothesis=hypothesis,
                        bars_by_symbol=bars_by_symbol,
                        funding_by_symbol=funding_by_symbol,
                        bar_hours=bar_hours,
                        thresholds=FIXED_THRESHOLDS,
                        base_cost_bps=18.1,
                        block_timestamps=block,
                        snapshot_manifest_id=snapshot_manifest_id,
                        spread_provider=spread_provider,
                        probe_manifest=probe_manifest,
                        probe_manifest_id=probe_manifest_id,
                        l1_snapshot_id=l1_snapshot_id,
                    ),
                    "calibrated": run_threshold_calibration_cell(
                        hypothesis=hypothesis,
                        bars_by_symbol=bars_by_symbol,
                        funding_by_symbol=funding_by_symbol,
                        bar_hours=bar_hours,
                        thresholds=calibrated,
                        base_cost_bps=18.1,
                        block_timestamps=block,
                        snapshot_manifest_id=snapshot_manifest_id,
                        spread_provider=spread_provider,
                        probe_manifest=probe_manifest,
                        probe_manifest_id=probe_manifest_id,
                        l1_snapshot_id=l1_snapshot_id,
                    ),
                    "calibrated_thresholds": {"vol": calibrated[0], "trend": calibrated[1]},
                }
        out[dataset_key] = cells
    return out


def run_threshold_calibration_evaluation(
    snapshot_dir=None,
    snapshot_manifest_id=None,
    spread_provider=None,
    probe_manifest=None,
    probe_manifest_id=None,
    l1_snapshot_id=None,
) -> dict[str, Any]:
    """Full Wave 2D run; writes data/phase10c/wave2d_results.json."""
    from sigforge.layer7_evolution.research.validation import (
        load_funding_aligned,
        load_sol_bars,
    )
    from sigforge.layer7_evolution.research.microstructure import (
        MicrostructureStore,
        StoreSpreadProvider,
    )
    from sigforge.layer7_evolution.research.snapshot import (
        resolve_l1_snapshot,
        resolve_research_paths,
    )
    from sigforge.layer7_evolution.research.regime_mean_reversion import (
        PANEL_SYMBOLS,
        align_funding,
        ensure_funding_cache,
        load_panel_bars,
    )

    klines_path, funding_path, panel_db = resolve_research_paths(snapshot_dir)
    # Certification evidence wiring: when the immutable snapshot carries real
    # Data layer (store + probe manifest), auto-wire the venue gate. Without it the
    # provider stays None and every cell fails closed (SPREAD_UNKNOWN).
    if spread_provider is None and probe_manifest is None:
        l1_path, probe_manifest = resolve_l1_snapshot(snapshot_dir)
        if l1_path is not None:
            spread_provider = StoreSpreadProvider(MicrostructureStore(l1_path))
            probe_manifest_id = (probe_manifest or {}).get("manifest_id")
            l1_snapshot_id = snapshot_manifest_id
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
    results = run_threshold_calibration(
        sol_bars=sol_bars,
        sol_funding=sol_funding,
        panel=panel,
        snapshot_manifest_id=snapshot_manifest_id,
        spread_provider=spread_provider,
        probe_manifest=probe_manifest,
        probe_manifest_id=probe_manifest_id,
        l1_snapshot_id=l1_snapshot_id,
    )
    results["warnings"] = warnings
    target = Path("data/phase10c/wave2d_results.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    return results
