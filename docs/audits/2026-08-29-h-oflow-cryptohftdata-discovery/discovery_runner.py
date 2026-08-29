"""H-OFLOW-CHD-2026-08-R1 — frozen Discovery runner.

Faithful execution of docs/research/2026-08-29-h-oflow-cryptohftdata-
preregistration.md (spec sha fce91c8a...) and the independent lock.
Feature: trailing k=12 per-bar completed-window order-flow imbalance
(buy-sell)/(buy+sell) from Binance official aggTrades. Signal: bottom-3
(lowest net-buy pressure) long / top-3 (highest) short, lexical tie-break.
Cells h in {6,12,24}, primary h12, PRIMARY_ONLY_PROMOTION. All split /
purge / embargo / entry-exit / CI / pooling / cost / funding / gate are
frozen project semantics. No research freedom is added.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve()
EVIDENCE_DIR = ROOT.parent
REPO = ROOT.parents[3]
sys.path.insert(0, str(REPO / "src"))

from sigforge.layer1_data.models import OHLCVBar  # noqa: E402
from sigforge.layer7_evolution.research.evaluator import (  # noqa: E402
    TradeRecord,
    evaluate_signal_array,
)
from sigforge.layer7_evolution.research.orderflow import (  # noqa: E402
    align_funding_to_bars,
    build_oflow_signals,
    fingerprint_of,
    read_aggtrades,
    read_funding,
)
from sigforge.layer7_evolution.research.validation import (  # noqa: E402
    base_round_trip_cost_bps,
    funding_bps_per_bar,
)
from sigforge.layer7_evolution.research.wave2a import (  # noqa: E402
    PanelTrade,
    _pool_metrics,
    _window_bounds,
)
from sigforge.layer7_evolution.research.wave2b import (  # noqa: E402
    time_block_bootstrap_mean_ci,
)

PREREG = REPO / "docs" / "research" / "2026-08-29-h-oflow-cryptohftdata-preregistration.md"
LOCK = REPO / "docs" / "audits" / "2026-08-29-h-oflow-cryptohftdata-preregistration-lock.json"
DATA_ROOT = REPO / "data" / "orderflow" / "aggtrades_v1"

EXPECTED_FP = "46d08129624bd847d026acff841220a6c22da5d4bf11a311ec8493bd1f30ae97"
EXPECTED_SPEC_SHA = "fce91c8ab4237ec10ca78e2624952b5e0d08a216b375339d5be4e377660e8bd3"
N = 366
K = 12
HORIZONS = (6, 12, 24)
PRIMARY_H = 12
TOP_N = 3
COST_BPS = 18.1
MIN_SAMPLES = 50
MIN_CI_LOW = 22.0
BAR_MS = 14_400_000

SYMBOLS = [
    "ADAUSDT", "APTUSDT", "ARBUSDT", "ATOMUSDT", "AVAXUSDT",
    "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "DOTUSDT",
    "ETHUSDT", "LINKUSDT", "LTCUSDT", "NEARUSDT", "OPUSDT",
    "SOLUSDT", "SUIUSDT", "UNIUSDT", "XRPUSDT",
]


def days_between(start: str, end: str) -> list[str]:
    d0 = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    d1 = datetime.strptime(end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    out: list[str] = []
    d = d0
    while d <= d1:
        out.append(d.strftime("%Y-%m-%d"))
        d += timedelta(days=1)
    return out


DAYS = days_between("2023-06-01", "2023-07-31")


def git_head() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:  # noqa: BLE001 - provenance only
        return "unknown"


def precheck() -> None:
    """Fail-closed integrity gate before any evaluation."""
    problems: list[str] = []
    manifest = json.loads((DATA_ROOT / "oflow_manifest.json").read_text(encoding="utf-8"))
    stored_fp = (DATA_ROOT / "oflow_fingerprint.txt").read_text(encoding="utf-8").strip()
    rebuilt_fp = fingerprint_of(manifest)
    if stored_fp != rebuilt_fp or stored_fp != EXPECTED_FP:
        problems.append(f"dataset fingerprint mismatch stored={stored_fp} rebuilt={rebuilt_fp}")
    spec_sha = hashlib.sha256(PREREG.read_bytes()).hexdigest()
    if spec_sha != EXPECTED_SPEC_SHA:
        problems.append(f"spec sha mismatch {spec_sha}")
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    if lock.get("spec_sha256") != EXPECTED_SPEC_SHA:
        problems.append("lock spec_sha256 mismatch")
    if lock["parameter_grid"]["primary_horizon"] != PRIMARY_H:
        problems.append("lock primary != 12")
    if lock["parameter_grid"]["family_decision_rule"] != "PRIMARY_ONLY_PROMOTION":
        problems.append("lock rule != PRIMARY_ONLY_PROMOTION")
    if any(lock.get("execution", {}).values()):
        problems.append("lock execution flags not all false")
    # Input completeness: every manifest entry must exist on disk.
    expected_files = 0
    missing: list[str] = []
    for symbol, entries in manifest["aggtrades"]["symbols"].items():
        for day in entries:
            expected_files += 1
            p = DATA_ROOT / "zips" / symbol / f"{symbol}-aggTrades-{day}.zip"
            if not p.exists():
                missing.append(f"agg:{symbol}-{day}")
    for symbol, entries in manifest["funding"]["symbols"].items():
        for month in entries:
            expected_files += 1
            p = DATA_ROOT / "zips" / symbol / f"{symbol}-fundingRate-{month}.zip"
            if not p.exists():
                missing.append(f"fund:{symbol}-{month}")
    if missing:
        problems.append(f"missing input files ({len(missing)}): {missing[:5]}")
    if expected_files != 1159 + 38:
        problems.append(f"manifest file count {expected_files} != 1197")
    if problems:
        raise SystemExit("FAIL-CLOSED precheck: " + "; ".join(problems))


def build_panel_incremental(symbol: str) -> tuple[list[dict[str, Any]], list[float | None]]:
    """Memory-bounded per-day panel build for one symbol.

    Feature blocks (frozen prereg §3): imbal(t_i) uses trades in (t_{i-1}, t_i],
    i.e. boundary trades at t_i belong to the completed window (equivalent to
    orderflow_feature_series). Price bars (frozen prereg §4) use strict buckets
    [t_i, t_i+4h): a trade at exactly t_{i+1} belongs to bar i+1.
    Returns (bars, imbalances) where imbal(t_i) = block i-1 (i>=1), None for i=0.
    """
    t0 = int(datetime.strptime(DAYS[0], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
    n_bars = len(DAYS) * 6
    feat_blocks: list[dict[str, Any]] = [None] * n_bars  # type: ignore[list-item]
    bar_blocks: list[dict[str, Any]] = [None] * n_bars  # type: ignore[list-item]
    for di, day in enumerate(DAYS):
        df = read_aggtrades(DATA_ROOT / "zips" / symbol / f"{symbol}-aggTrades-{day}.zip")
        ts = df["event_time"].to_numpy()
        price = df["price"].to_numpy()
        qty = df["quantity"].to_numpy()
        maker = df["is_buyer_maker"].to_numpy()
        ids = df["agg_trade_id"].to_numpy()
        base = di * 6
        local = (ts - (t0 + base * BAR_MS)) // BAR_MS
        on_boundary = (ts - (t0 + base * BAR_MS)) % BAR_MS == 0
        feat_local = np.where(on_boundary & (local > 0), local - 1, local)
        valid_f = (feat_local >= 0) & (feat_local < 6)
        valid_b = (local >= 0) & (local < 6)
        if not valid_f.all() or not valid_b.all():
            raise SystemExit(f"FAIL-CLOSED {symbol}-{day}: trades outside day grid")
        idx_f = base + feat_local
        idx_b = base + local
        for b in range(base, base + 6):
            mf = idx_f == b
            if mf.any():
                seg_q = qty[mf]
                buy = float(seg_q[~maker[mf]].sum())
                sell = float(seg_q[maker[mf]].sum())
                feat_blocks[b] = {"buy": buy, "sell": sell, "total": buy + sell}
            mb = idx_b == b
            if not mb.any():
                continue
            seg_p = price[mb]
            first_local = int(np.argmin(ids[mb]))
            bar_blocks[b] = {
                "open": float(seg_p[first_local]),
                "close": float(seg_p[-1]),
                "high": float(seg_p.max()),
                "low": float(seg_p.min()),
                "volume": float(qty[mb].sum()),
                "timestamp": t0 + b * BAR_MS,
            }
    bars: list[dict[str, Any]] = []
    imbal: list[float | None] = [None] * n_bars
    for i in range(n_bars):
        blk = bar_blocks[i]
        if blk is None:
            raise SystemExit(f"FAIL-CLOSED {symbol}: no trades in bar {i} (empty bucket)")
        bars.append(
            {
                "timestamp": blk["timestamp"],
                "open": blk["open"],
                "high": blk["high"],
                "low": blk["low"],
                "close": blk["close"],
                "volume": blk["volume"],
            }
        )
        if i >= 1:
            prev = feat_blocks[i - 1]
            if prev is not None and prev["total"] > 0:
                imbal[i] = (prev["buy"] - prev["sell"]) / prev["total"]
    return bars, imbal


def load_funding_rows(symbol: str) -> list[dict[str, Any]]:
    frames = [
        read_funding(DATA_ROOT / "zips" / symbol / f"{symbol}-fundingRate-2023-06.zip"),
        read_funding(DATA_ROOT / "zips" / symbol / f"{symbol}-fundingRate-2023-07.zip"),
    ]
    df = pd.concat(frames, ignore_index=True).sort_values("funding_time_ms").reset_index(drop=True)
    return [
        {"funding_time_ms": int(r.funding_time_ms), "funding_rate": float(r.last_funding_rate)}
        for r in df.itertuples(index=False)
    ]


def window_metrics(
    *,
    bars_by_symbol: dict[str, list[OHLCVBar]],
    funding_aligned: dict[str, list[float | None]],
    signals: dict[str, list[int]],
    horizon: int,
    cost_bps: float,
    start_idx: int,
    end_idx: int,
) -> dict[str, Any]:
    panel: list[PanelTrade] = []
    per_symbol: dict[str, int] = {}
    for symbol in SYMBOLS:
        bars = bars_by_symbol[symbol]
        fbps = funding_bps_per_bar(funding_aligned[symbol], horizon, bar_hours=4)
        records: list[TradeRecord] = []
        evaluate_signal_array(
            bars=bars, signals=signals[symbol], regimes=None, horizon=horizon,
            cost_bps=cost_bps, start_idx=start_idx, sampling_interval=horizon,
            end_idx=end_idx, funding_bps=fbps, records=records,
        )
        per_symbol[symbol] = len(records)
        panel.extend(
            PanelTrade(
                symbol=symbol, timestamp=bars[r.index].timestamp, direction=r.direction,
                regime=r.regime, gross_bps=r.gross_bps, net_bps=r.net_bps, mae_bps=r.mae_bps,
            )
            for r in records
        )
    metrics = _pool_metrics(panel)
    ci_low, _mean, ci_high = time_block_bootstrap_mean_ci(panel, block_size=24, seed=0, n_boot=2000)
    metrics["ci_low_bps"] = ci_low
    metrics["ci_high_bps"] = ci_high
    net = [t.net_bps for t in panel]
    std = float(np.std(net)) if net else 0.0
    metrics["per_trade_sharpe"] = float(np.mean(net)) / std if std > 0 and net else None
    gross_mean = metrics["gross_edge_bps"]
    net_mean = metrics["net_edge_bps"]
    mean_funding = (
        gross_mean - net_mean - cost_bps
        if gross_mean is not None and net_mean is not None
        else None
    )
    metrics["base_cost_bps"] = cost_bps
    metrics["mean_funding_bps"] = mean_funding
    metrics["total_cost_bps"] = cost_bps + mean_funding if mean_funding is not None else None
    metrics["per_symbol_sample_counts"] = per_symbol
    return metrics


def main() -> int:
    precheck()
    print("precheck PASS", flush=True)

    t0 = int(datetime.strptime(DAYS[0], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
    bar_times = [t0 + i * BAR_MS for i in range(N)]

    bars_by_symbol: dict[str, list[OHLCVBar]] = {}
    imbal_by_symbol: dict[str, list[float | None]] = {}
    for symbol in SYMBOLS:
        bars_raw, imbal = build_panel_incremental(symbol)
        bars_by_symbol[symbol] = [
            OHLCVBar(
                timestamp=b["timestamp"], open=b["open"], high=b["high"],
                low=b["low"], close=b["close"], volume=b["volume"],
            )
            for b in bars_raw
        ]
        imbal_by_symbol[symbol] = imbal
        print(f"panel {symbol} bars={len(bars_raw)}", flush=True)

    funding_aligned: dict[str, list[float | None]] = {}
    for symbol in SYMBOLS:
        rows = load_funding_rows(symbol)
        aligned = align_funding_to_bars(rows, bar_times)
        if any(v is None for v in aligned):
            raise SystemExit(f"FAIL-CLOSED funding missing for {symbol}")
        funding_aligned[symbol] = aligned

    signals, skipped = build_oflow_signals(imbal_by_symbol, k=K, top_n=TOP_N)
    print(f"signals built; skipped timestamps={skipped}", flush=True)

    cells: list[dict[str, Any]] = []
    for horizon in HORIZONS:
        min_bars, is_end, oos_start = _window_bounds(N, horizon, oos_frac=0.6)
        degraded_start = oos_start + max(1, (N - 1 - oos_start) // 2)
        is_metrics = window_metrics(
            bars_by_symbol=bars_by_symbol, funding_aligned=funding_aligned, signals=signals,
            horizon=horizon, cost_bps=COST_BPS, start_idx=min_bars, end_idx=is_end,
        )
        oos_metrics = window_metrics(
            bars_by_symbol=bars_by_symbol, funding_aligned=funding_aligned, signals=signals,
            horizon=horizon, cost_bps=COST_BPS, start_idx=oos_start, end_idx=N - 1,
        )
        degraded_metrics = window_metrics(
            bars_by_symbol=bars_by_symbol, funding_aligned=funding_aligned, signals=signals,
            horizon=horizon, cost_bps=COST_BPS, start_idx=degraded_start, end_idx=N - 1,
        )
        stressed_metrics = window_metrics(
            bars_by_symbol=bars_by_symbol, funding_aligned=funding_aligned, signals=signals,
            horizon=horizon, cost_bps=COST_BPS * 1.5, start_idx=oos_start, end_idx=N - 1,
        )
        oos = oos_metrics
        gate_pass = (
            oos.get("ci_low_bps") is not None and oos["ci_low_bps"] >= MIN_CI_LOW
            and oos.get("sample_count", 0) >= MIN_SAMPLES
            and oos.get("net_edge_bps") is not None and oos["net_edge_bps"] > 0
        )
        is_primary = horizon == PRIMARY_H
        cells.append(
            {
                "cell_id": f"H-OFLOW-CHD-2026-08-R1-h{horizon}",
                "horizon": horizon,
                "role": "primary" if is_primary else "reporting_only",
                "window_split": {
                    "n_bars": N, "min_bars": min_bars, "is_end": is_end,
                    "oos_start": oos_start, "purge": horizon,
                    "embargo": max(horizon, int(N * 0.01)),
                },
                "in_sample": is_metrics,
                "oos": oos_metrics,
                "degraded_oos": degraded_metrics,
                "cost_stressed_oos": stressed_metrics,
                "research_gate_pass": gate_pass,
                "primary_only_eligible": gate_pass and is_primary,
                "gate_reasons": [
                    r for r in [
                        "CI_BELOW_THRESHOLD" if (oos.get("ci_low_bps") is None or oos["ci_low_bps"] < MIN_CI_LOW) else None,
                        "INSUFFICIENT_SAMPLE" if oos.get("sample_count", 0) < MIN_SAMPLES else None,
                        "NEGATIVE_NET_EDGE" if (oos.get("net_edge_bps") is None or oos["net_edge_bps"] <= 0) else None,
                    ] if r
                ],
            }
        )
        print(f"cell h{horizon} oos samples={oos_metrics.get('sample_count')} net={oos_metrics.get('net_edge_bps')} ci_low={oos_metrics.get('ci_low_bps')}", flush=True)

    primary = next(c for c in cells if c["role"] == "primary")
    outcome = (
        "RESEARCH_GATE_PASS_CERTIFICATION_ELIGIBLE_CANDIDATE"
        if primary["research_gate_pass"]
        else "HONESTLY_REJECTED_CLOSED"
    )
    result = {
        "family": "H-OFLOW-CHD-2026-08-R1",
        "status": "DISCOVERY_COMPLETE",
        "outcome": outcome,
        "dataset_fingerprint": (DATA_ROOT / "oflow_fingerprint.txt").read_text(encoding="utf-8").strip(),
        "prereg_spec_sha256": hashlib.sha256(PREREG.read_bytes()).hexdigest(),
        "execution_ts_utc": datetime.now(timezone.utc).isoformat(),
        "git_head": git_head(),
        "common_grid_bars": N,
        "feature": "trailing_k12_orderflow_imbalance_mean",
        "feature_definition": "per-bar completed-window (buy-sell)/(buy+sell) over aggTrades; mean of trailing 12 windows",
        "signal_semantics": "bottom-3 lowest net-buy pressure long / top-3 highest short; lexical tie-break; equal weight",
        "imbalance_decisions_skipped_insufficient_history": skipped,
        "cost_bps": COST_BPS,
        "venue_cost_verified": False,
        "funding": "real_binance_fundingrate_causal_long_pay_short_receive",
        "multiplicity": {
            "method": "design_based_primary_commitment",
            "family_decision_rule": "PRIMARY_ONLY_PROMOTION",
            "tests_conducted": 3,
            "primary": "H-OFLOW-CHD-2026-08-R1-h12",
            "eligible_cells": [c["cell_id"] for c in cells if c["primary_only_eligible"]],
        },
        "cells": cells,
        "verdict": "PASS",
        "problems": [],
    }
    (EVIDENCE_DIR / "discovery_results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
