"""H-XSEC-4H-k24-h24 robustness review (Phase 3, non-production).

Pre-defined checks A-H (documented in
docs/research/2026-08-27-h-xsec-robustness-review.md); nothing is selected
after seeing results. Reuses the independent replication data path and the
frozen canonical evaluation components. Verdict is research-level only:
PASS / WEAK / FAIL. It is NOT a production Gate.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.evaluator import (
    TradeRecord,
    evaluate_signal_array,
)
from sigforge.layer7_evolution.research.validation import (
    base_round_trip_cost_bps,
    funding_bps_per_bar,
)
from sigforge.layer7_evolution.research.regime_mean_reversion import (
    PanelTrade,
    _pool_metrics,
    _window_bounds,
)
from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import (
    time_block_bootstrap_mean_ci,
)

# scripts/ contains sibling research helpers; make the import work both when run
# directly and when loaded from tests.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from h_xsec_4h_replication import (
    DATA_ROOT,
    HORIZON,
    K,
    SYMBOLS,
    TOP_N,
    align_funding_independent,
    build_signals_independent,
    common_grid_independent,
    load_funding_rows,
    load_klines,
)


CELL_ID = "H-XSEC-4H-k24-h24"
BLOCK_TIMESTAMPS = 24
EVIDENCE_OUT = Path(
    "docs/audits/2026-08-27-h-xsec-official-evidence/robustness_result.json"
)


def collect_trades(
    aligned: dict[str, list[OHLCVBar]],
    funding_aligned: dict[str, list[float | None]],
    signals: dict[str, list[int]],
    *,
    horizon: int,
    cost_bps: float,
    start_idx: int,
    end_idx: int,
) -> list[PanelTrade]:
    panel: list[PanelTrade] = []
    for symbol in SYMBOLS:
        bars = aligned[symbol]
        funding_bps = funding_bps_per_bar(
            funding_aligned[symbol], horizon, bar_hours=4
        )
        records: list[TradeRecord] = []
        evaluate_signal_array(
            bars=bars,
            signals=signals[symbol],
            regimes=None,
            horizon=horizon,
            cost_bps=cost_bps,
            start_idx=start_idx,
            sampling_interval=horizon,
            end_idx=end_idx,
            funding_bps=funding_bps,
            records=records,
        )
        panel.extend(
            PanelTrade(
                symbol=symbol,
                timestamp=bars[r.index].timestamp,
                direction=r.direction,
                regime=r.regime,
                gross_bps=r.gross_bps,
                net_bps=r.net_bps,
                mae_bps=r.mae_bps,
            )
            for r in records
        )
    return panel


def _stats(trades: list[PanelTrade]) -> dict[str, Any]:
    metrics = _pool_metrics(trades)
    ci_low, _m, ci_high = time_block_bootstrap_mean_ci(
        trades, block_size=BLOCK_TIMESTAMPS, seed=0, n_boot=2000
    )
    metrics["ci_low_bps"] = ci_low
    metrics["ci_high_bps"] = ci_high
    net = [t.net_bps for t in trades]
    std = float(np.std(net)) if net else 0.0
    metrics["per_trade_sharpe"] = (
        float(np.mean(net)) / std if std > 0 and net else None
    )
    return metrics


def forward_return(
    aligned: dict[str, list[OHLCVBar]],
    symbol: str,
    idx: int,
    horizon: int,
) -> float | None:
    bars = aligned[symbol]
    if idx + 1 + horizon >= len(bars):
        return None
    entry = bars[idx + 1].open
    exit_price = bars[idx + 1 + horizon].close
    if entry <= 0 or exit_price <= 0:
        return None
    return (exit_price - entry) / entry * 10000.0


def load_panel() -> dict[str, Any]:
    bars_by_symbol = {s: load_klines(DATA_ROOT, s) for s in SYMBOLS}
    funding_raw = {s: load_funding_rows(DATA_ROOT, s) for s in SYMBOLS}
    grid, aligned = common_grid_independent(bars_by_symbol)
    funding_aligned = {
        s: align_funding_independent(aligned[s], funding_raw[s]) for s in SYMBOLS
    }
    signals = build_signals_independent(aligned, k=K, top_n=TOP_N)
    n = len(grid)
    min_bars, is_end, oos_start = _window_bounds(n, HORIZON, oos_frac=0.6)
    base_cost = base_round_trip_cost_bps()
    is_trades = collect_trades(
        aligned,
        funding_aligned,
        signals,
        horizon=HORIZON,
        cost_bps=base_cost,
        start_idx=min_bars,
        end_idx=is_end,
    )
    oos_trades = collect_trades(
        aligned,
        funding_aligned,
        signals,
        horizon=HORIZON,
        cost_bps=base_cost,
        start_idx=oos_start,
        end_idx=n - 1,
    )
    degraded_start = oos_start + max(1, (n - 1 - oos_start) // 2)
    degraded_trades = collect_trades(
        aligned,
        funding_aligned,
        signals,
        horizon=HORIZON,
        cost_bps=base_cost,
        start_idx=degraded_start,
        end_idx=n - 1,
    )
    return {
        "grid": grid,
        "aligned": aligned,
        "funding_aligned": funding_aligned,
        "signals": signals,
        "n": n,
        "min_bars": min_bars,
        "is_end": is_end,
        "oos_start": oos_start,
        "degraded_start": degraded_start,
        "base_cost": base_cost,
        "is_trades": is_trades,
        "oos_trades": oos_trades,
        "degraded_trades": degraded_trades,
    }


def check_long_short(trades: list[PanelTrade]) -> dict[str, Any]:
    longs = [t for t in trades if t.direction == 1]
    shorts = [t for t in trades if t.direction == -1]
    out = {
        "long": _stats(longs),
        "short": _stats(shorts),
    }
    long_net = out["long"].get("net_edge_bps")
    short_net = out["short"].get("net_edge_bps")
    long_ci = out["long"].get("ci_low_bps")
    short_ci = out["short"].get("ci_low_bps")
    if (
        long_net is not None
        and short_net is not None
        and long_net > 0
        and short_net > 0
        and long_ci is not None
        and short_ci is not None
        and long_ci > 0
        and short_ci > 0
    ):
        verdict = "PASS"
        reason = "both legs positive with positive CI low"
    elif short_net is not None and short_net <= 0:
        verdict = "FAIL"
        reason = "short leg net edge <= 0: cross-sectional short side unsupported"
    elif long_net is not None and long_net <= 0:
        verdict = "FAIL"
        reason = "long leg net edge <= 0"
    else:
        verdict = "WEAK"
        reason = "one leg positive but CI low not positive"
    out["verdict"] = verdict
    out["reason"] = reason
    return out


def per_rebalance(trades: list[PanelTrade]) -> dict[int, float]:
    by_ts: dict[int, list[float]] = {}
    for t in trades:
        by_ts.setdefault(t.timestamp, []).append(t.net_bps)
    return {ts: float(np.mean(v)) for ts, v in sorted(by_ts.items())}


def check_btc_exposure(
    panel: dict[str, Any],
) -> dict[str, Any]:
    grid = panel["grid"]
    aligned = panel["aligned"]
    idx_by_ts = {ts: i for i, ts in enumerate(grid)}
    rebal = per_rebalance(panel["oos_trades"])
    ts_keys = sorted(rebal)
    port = np.asarray([rebal[ts] for ts in ts_keys], dtype=float)
    btc: list[float] = []
    bench: list[float] = []
    for ts in ts_keys:
        i = idx_by_ts[ts]
        btc.append(
            forward_return(aligned, "BTC/USDT", i, HORIZON)
            or 0.0
        )
        vals = [
            forward_return(aligned, s, i, HORIZON)
            for s in SYMBOLS
            if forward_return(aligned, s, i, HORIZON) is not None
        ]
        bench.append(float(np.mean(vals)))
    btc = np.asarray(btc, dtype=float)
    bench = np.asarray(bench, dtype=float)
    corr_btc = float(np.corrcoef(port, btc)[0, 1])
    corr_bench = float(np.corrcoef(port, bench)[0, 1])
    beta_btc = float(np.polyfit(btc, port, 1)[0])
    intercept = float(np.polyfit(btc, port, 1)[1])
    # long-only basket exposure
    longs = [t for t in panel["oos_trades"] if t.direction == 1]
    long_rebal = per_rebalance(longs)
    long_port = np.asarray(
        [long_rebal.get(ts, 0.0) for ts in ts_keys], dtype=float
    )
    corr_long_btc = float(np.corrcoef(long_port, btc)[0, 1])
    btc_in_long = sum(1 for t in longs if t.symbol == "BTC/USDT")
    btc_in_short = sum(1 for t in panel["oos_trades"] if t.symbol == "BTC/USDT" and t.direction == -1)
    positive_share = float(np.mean(port > 0))
    verdict = (
        "PASS"
        if abs(corr_btc) < 0.7
        else "WEAK"
    )
    return {
        "corr_portfolio_btc": corr_btc,
        "corr_portfolio_equal_weight_bench": corr_bench,
        "beta_portfolio_on_btc": beta_btc,
        "intercept_portfolio_on_btc_bps": intercept,
        "corr_long_only_btc": corr_long_btc,
        "btc_legs_long": btc_in_long,
        "btc_legs_short": btc_in_short,
        "rebalance_positive_share": positive_share,
        "verdict": verdict,
        "reason": "|corr(portfolio, BTC)| >= 0.7 => edge substantially beta-driven",
    }


def check_symbol_concentration(trades: list[PanelTrade]) -> dict[str, Any]:
    by_symbol: dict[str, list[float]] = {}
    for t in trades:
        by_symbol.setdefault(t.symbol, []).append(t.net_bps)
    contrib = {
        s: {
            "legs": len(v),
            "total_net_bps": float(np.sum(v)),
            "mean_net_bps": float(np.mean(v)),
        }
        for s, v in sorted(by_symbol.items())
    }
    top = sorted(contrib.items(), key=lambda kv: kv[1]["total_net_bps"], reverse=True)
    largest = top[0][0]
    remaining = [t for t in trades if t.symbol != largest]
    rest_stats = _stats(remaining)
    rest_net = rest_stats["net_edge_bps"]
    rest_ci = rest_stats["ci_low_bps"]
    if rest_net is None or rest_net <= 0:
        verdict = "FAIL"
        reason = f"dropping largest contributor {largest} flips net edge to <= 0"
    elif rest_ci is not None and rest_ci <= 0:
        verdict = "WEAK"
        reason = f"dropping {largest} keeps net positive but CI low <= 0"
    else:
        verdict = "PASS"
        reason = "edge survives removal of the largest contributor"
    return {
        "contributions": contrib,
        "top_contributors": [
            {"symbol": s, **v} for s, v in top[:5]
        ],
        "largest_contributor": largest,
        "after_dropping_largest": {
            "sample_count": rest_stats["sample_count"],
            "net_edge_bps": rest_net,
            "ci_low_bps": rest_ci,
        },
        "verdict": verdict,
        "reason": reason,
    }


def check_time_concentration(
    trades: list[PanelTrade],
    grid: list[int],
) -> dict[str, Any]:
    rebal = per_rebalance(trades)
    vals = np.asarray(sorted(rebal.values(), reverse=True), dtype=float)
    total_positive = float(np.sum(vals[vals > 0])) if np.any(vals > 0) else 0.0
    top_quarter = vals[: max(1, int(np.ceil(len(vals) / 4)))]
    top_share = float(np.sum(top_quarter)) / total_positive if total_positive else float("nan")
    # monthly breakdown
    import datetime

    months: dict[str, list[float]] = {}
    for t in trades:
        m = datetime.datetime.fromtimestamp(t.timestamp / 1000, tz=datetime.timezone.utc).strftime("%Y-%m")
        months.setdefault(m, []).append(t.net_bps)
    month_means = {m: float(np.mean(v)) for m, v in sorted(months.items())}
    verdict = (
        "PASS"
        if not np.isfinite(top_share) or top_share <= 0.6
        else ("WEAK" if top_share <= 0.8 else "FAIL")
    )
    return {
        "rebalance_count": len(vals),
        "top_quarter_share_of_positive_net": top_share,
        "monthly_net_means_bps": month_means,
        "verdict": verdict,
        "reason": "top-25% rebalances share of positive net: PASS<=0.6 WEAK<=0.8 FAIL>0.8",
    }


def check_cost_sensitivity(
    trades: list[PanelTrade],
    base_cost: float,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for label, mult in (("base_1x", 1.0), ("stressed_1_5x", 1.5), ("stressed_2x", 2.0)):
        cost = base_cost * mult
        adj = base_cost - cost
        adj_trades = [
            PanelTrade(
                symbol=t.symbol,
                timestamp=t.timestamp,
                direction=t.direction,
                regime=t.regime,
                gross_bps=t.gross_bps,
                net_bps=t.net_bps + adj,
                mae_bps=t.mae_bps,
            )
            for t in trades
        ]
        stats = _stats(adj_trades)
        out[label] = {
            "cost_bps": cost,
            "net_edge_bps": stats["net_edge_bps"],
            "ci_low_bps": stats["ci_low_bps"],
            "ci_high_bps": stats["ci_high_bps"],
        }
    ci15 = out["stressed_1_5x"]["ci_low_bps"]
    net15 = out["stressed_1_5x"]["net_edge_bps"]
    if ci15 is not None and ci15 >= 22.0:
        verdict = "PASS"
    elif net15 is not None and net15 > 0:
        verdict = "WEAK"
    else:
        verdict = "FAIL"
    out["verdict"] = verdict
    out["reason"] = "1.5x stress CI low >= 22 => PASS; net>0 => WEAK; else FAIL"
    return out


def check_degraded(panel: dict[str, Any]) -> dict[str, Any]:
    stats = _stats(panel["degraded_trades"])
    net = stats["net_edge_bps"]
    ci = stats["ci_low_bps"]
    if net is not None and ci is not None and net > 0 and ci > 0:
        verdict = "PASS"
    elif net is not None and net > 0:
        verdict = "WEAK"
    else:
        verdict = "FAIL"
    return {
        "degraded_oos": {
            "sample_count": stats["sample_count"],
            "net_edge_bps": net,
            "ci_low_bps": ci,
            "ci_high_bps": stats["ci_high_bps"],
        },
        "note": "degraded OOS is robustness evidence, NOT the primary certification result",
        "verdict": verdict,
        "reason": "degraded net>0 and CI low>0 => PASS; net>0 => WEAK; else FAIL",
    }


def check_uncertainty(trades: list[PanelTrade]) -> dict[str, Any]:
    stats = _stats(trades)
    net = [t.net_bps for t in trades]
    mean = float(np.mean(net))
    std = float(np.std(net))
    snr = mean / std if std > 0 else None
    ci_low = stats["ci_low_bps"]
    ci_high = stats["ci_high_bps"]
    width = (ci_high - ci_low) if (ci_low is not None and ci_high is not None) else None
    if snr is not None and width is not None:
        if snr >= 0.2 and width <= 4 * abs(mean):
            verdict = "PASS"
        elif snr >= 0.1 and width <= 6 * abs(mean):
            verdict = "WEAK"
        else:
            verdict = "FAIL"
    else:
        verdict = "FAIL"
    return {
        "sample_count": len(net),
        "mean_net_bps": mean,
        "median_net_bps": float(np.median(net)),
        "std_net_bps": std,
        "per_trade_sharpe": snr,
        "ci_low_bps": ci_low,
        "ci_high_bps": ci_high,
        "ci_width_bps": width,
        "win_rate": stats["win_rate"],
        "p5_net_bps": float(np.percentile(net, 5)),
        "p95_net_bps": float(np.percentile(net, 95)),
        "verdict": verdict,
        "reason": "SNR>=0.2 and CI width<=4x|mean| => PASS; SNR>=0.1 and width<=6x => WEAK; else FAIL",
        "note": "per_trade_sharpe is mean/std per leg, NOT annualized Sharpe",
    }


def economic_interpretation(
    long_short: dict[str, Any],
    btc: dict[str, Any],
) -> dict[str, Any]:
    short_net = long_short["short"].get("net_edge_bps")
    long_net = long_short["long"].get("net_edge_bps")
    if short_net is not None and short_net <= 0:
        verdict = "FAIL"
        conclusion = (
            "The pre-registered long/short cross-sectional relative-strength "
            "hypothesis is NOT supported on the short side; the observed OOS "
            "edge is dominated by the long leg (long-only momentum, k=24). "
            "The hypothesis is NOT renamed; as specified it fails."
        )
    else:
        verdict = "PASS"
        conclusion = "both legs positive; hypothesis as specified is supported"
    return {
        "long_net_bps": long_net,
        "short_net_bps": short_net,
        "verdict": verdict,
        "conclusion": conclusion,
        "note": "BTC exposure is reported separately; high beta does not modify the hypothesis",
    }


def overall_verdict(checks: dict[str, Any]) -> dict[str, Any]:
    order = [
        "long_short",
        "btc_exposure",
        "symbol_concentration",
        "time_concentration",
        "cost_sensitivity",
        "degraded",
        "uncertainty",
        "economic_interpretation",
    ]
    results = {k: checks[k]["verdict"] for k in order}
    fails = [k for k, v in results.items() if v == "FAIL"]
    weaks = [k for k, v in results.items() if v == "WEAK"]
    if fails:
        overall = "FAIL"
    elif weaks:
        overall = "WEAK"
    else:
        overall = "PASS"
    return {
        "per_check": results,
        "fail_checks": fails,
        "weak_checks": weaks,
        "overall": overall,
        "note": (
            "Research-level robustness verdict; it is NOT a production Gate and "
            "does not replace the certification Gate."
        ),
    }


def main() -> int:
    panel = load_panel()
    checks = {
        "long_short": check_long_short(panel["oos_trades"]),
        "btc_exposure": check_btc_exposure(panel),
        "symbol_concentration": check_symbol_concentration(panel["oos_trades"]),
        "time_concentration": check_time_concentration(
            panel["oos_trades"], panel["grid"]
        ),
        "cost_sensitivity": check_cost_sensitivity(
            panel["oos_trades"], panel["base_cost"]
        ),
        "degraded": check_degraded(panel),
        "uncertainty": check_uncertainty(panel["oos_trades"]),
        "economic_interpretation": economic_interpretation(
            check_long_short(panel["oos_trades"]),
            check_btc_exposure(panel),
        ),
    }
    verdict = overall_verdict(checks)
    out = {
        "cell_id": CELL_ID,
        "hypothesis_id": "H-XSEC-4H",
        "predefined_checks": list(checks.keys()),
        "checks": checks,
        "verdict": verdict,
        "primary_oos": {
            "sample_count": len(panel["oos_trades"]),
            "net_edge_bps": _stats(panel["oos_trades"])["net_edge_bps"],
            "ci_low_bps": _stats(panel["oos_trades"])["ci_low_bps"],
        },
        "provenance": {
            "script": "scripts/h_xsec_4h_robustness.py",
            "git_head": _git_head(),
            "reused_independent_replication_path": "scripts/h_xsec_4h_replication.py",
        },
    }
    EVIDENCE_OUT.write_text(
        json.dumps(out, indent=2, sort_keys=True), encoding="utf-8"
    )
    print("overall:", verdict["overall"])
    for k, v in verdict["per_check"].items():
        print(f"  {k:<26} {v}")
    print("wrote", EVIDENCE_OUT)
    return 0


def _git_head() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except Exception:  # noqa: BLE001 - provenance only
        return "unknown"


if __name__ == "__main__":
    raise SystemExit(main())
