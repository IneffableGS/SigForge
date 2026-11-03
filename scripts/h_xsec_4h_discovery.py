"""H-XSEC-4H Alpha Discovery Round 1 (pre-registered, 9 cells).

Cross-sectional relative strength on the real 19-symbol r3_window 4h panel:
trailing k-bar return rank, long top-3 / short bottom-3, equal weight, holding
6/12/24 bars. Strictly reuses the existing purged-OOS evaluator
(``evaluate_signal_array``), pooled metrics (``regime_mean_reversion._pool_metrics``),
time-block bootstrap CI (``mean_reversion_cost_sensitivity.time_block_bootstrap_mean_ci``), the frozen
60/40 purge+embargo split (``regime_mean_reversion._window_bounds``), and the canonical cost
model (18.1 bps round trip + per-bar real funding). No gate is relaxed; no
candidate is certified automatically. See
docs/research/2026-08-27-h-xsec-4h-preregistration.md (IMMUTABLE).
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.evaluator import (
    TradeRecord,
    evaluate_signal_array,
)
from sigforge.layer7_evolution.research.governance import (
    dataset_fingerprint,
    governance_meta,
    venue_cost_verified_from_provider,
)
from sigforge.layer7_evolution.research.microstructure import (
    MicrostructureStore,
    StoreSpreadProvider,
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


HYPOTHESIS_ID = "H-XSEC-4H"
DATASET = "panel-19x4h-r3-window"
WINDOW_LABEL = "2023-06-01..2024-03-29"
TOP_N = 3
K_GRID = (6, 12, 24)
HORIZON_GRID = (6, 12, 24)
BLOCK_TIMESTAMPS = 24  # 4h * 24 = 1 day blocks, same as R3 panel path
MIN_SAMPLES = 50
MIN_NET_CI_LOW_BPS = 22.0
TESTS_CONDUCTED = 9  # the pre-registered multiplicity count

SYMBOLS = [
    "ADA/USDT", "APT/USDT", "ARB/USDT", "ATOM/USDT", "AVAX/USDT",
    "BCH/USDT", "BNB/USDT", "BTC/USDT", "DOGE/USDT", "DOT/USDT",
    "ETH/USDT", "LINK/USDT", "LTC/USDT", "NEAR/USDT", "OP/USDT",
    "SOL/USDT", "SUI/USDT", "UNI/USDT", "XRP/USDT",
]

DATA_ROOT = Path("data/r3_window")
L1_DB = Path("S:/sigforge/r2_l1/r2_l1.db")
PROBE_MANIFEST = Path("data/r2_l1_official/evidence/probe_manifest.json")
SNAPSHOT_MANIFEST = Path("data/r2_l1_official/snapshot/manifest.json")
RESULTS_TARGET = Path("data/r3_window/h_xsec_4h_results.json")
# Frozen in the immutable pre-registration (docs/research/
# 2026-08-27-h-xsec-4h-preregistration.md), computed from per-file sha256 of
# the real r3_window klines + funding before any OOS evaluation.
FROZEN_DATASET_FINGERPRINT = (
    "1a2d41e47d4a3a3233aa0b282093cd5d89f3ebf3605219c1d29e3d811cfb1822"
)


def cell_grid() -> list[tuple[int, int]]:
    """The frozen 3x3 grid (k, horizon). Order is fixed."""
    return [(k, h) for k in K_GRID for h in HORIZON_GRID]


def load_bars(root: Path, symbol: str) -> list[OHLCVBar]:
    exchange = symbol.replace("/", "")
    path = root / f"{exchange}-klines-4h.csv"
    bars: list[OHLCVBar] = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            bars.append(
                OHLCVBar(
                    timestamp=int(row["timestamp"]),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                )
            )
    return bars


def load_funding(root: Path, symbol: str) -> list[dict[str, Any]]:
    exchange = symbol.replace("/", "")
    path = root / "funding" / f"{exchange}.csv"
    rows: list[dict[str, Any]] = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ts = row.get("timestamp_utc") or row.get("funding_time_ms")
            rate = row.get("funding_rate")
            if ts is None or rate is None:
                continue
            if str(ts).isdigit():
                ts_ms = int(ts)
            else:
                ts_ms = int(datetime.datetime.fromisoformat(ts).timestamp() * 1000)
            rows.append({"ts_ms": ts_ms, "rate": float(rate)})
    rows.sort(key=lambda r: r["ts_ms"])
    return rows


def align_funding(bars: Sequence[OHLCVBar], funding: list[dict[str, Any]]) -> list[float | None]:
    """Latest funding rate with ts <= bar timestamp; None when unavailable."""
    aligned: list[float | None] = []
    fi = 0
    for bar in bars:
        while fi + 1 < len(funding) and funding[fi + 1]["ts_ms"] <= bar.timestamp:
            fi += 1
        if funding and funding[fi]["ts_ms"] <= bar.timestamp:
            aligned.append(funding[fi]["rate"])
        else:
            aligned.append(None)
    return aligned


def common_grid(
    bars_by_symbol: dict[str, list[OHLCVBar]],
) -> tuple[list[int], dict[str, list[OHLCVBar]]]:
    """Intersection of timestamps across all symbols; aligned bars per symbol."""
    common = set(b.timestamp for b in bars_by_symbol[SYMBOLS[0]])
    for symbol in SYMBOLS[1:]:
        common &= set(b.timestamp for b in bars_by_symbol[symbol])
    grid = sorted(common)
    grid_set = set(grid)
    aligned: dict[str, list[OHLCVBar]] = {}
    for symbol in SYMBOLS:
        aligned[symbol] = [b for b in bars_by_symbol[symbol] if b.timestamp in grid_set]
    return grid, aligned


def build_rank_signals(
    aligned: dict[str, list[OHLCVBar]],
    *,
    k: int,
    top_n: int = TOP_N,
) -> dict[str, list[int]]:
    """Causal cross-sectional rank signals on the common grid.

    signal_s[t] = +1 if ret_s(t) is in the top-`top_n`, -1 if in the bottom-`top_n`,
    else 0. ret_s(t) = close[t]/close[t-k] - 1 uses only closes <= t. Ties are
    broken deterministically by symbol lexicographic order (frozen rule).
    """
    n = len(aligned[SYMBOLS[0]])
    rets: dict[str, list[float | None]] = {
        symbol: [None] * n for symbol in SYMBOLS
    }
    for symbol in SYMBOLS:
        closes = [b.close for b in aligned[symbol]]
        for i in range(k, n):
            prev = closes[i - k]
            if prev > 0:
                rets[symbol][i] = closes[i] / prev - 1.0
    signals: dict[str, list[int]] = {symbol: [0] * n for symbol in SYMBOLS}
    for i in range(n):
        valid = [
            (symbol, rets[symbol][i])
            for symbol in SYMBOLS
            if rets[symbol][i] is not None
        ]
        if len(valid) < 2 * top_n:
            continue
        ranked = sorted(valid, key=lambda x: (x[1], x[0]))
        for symbol, _ret in ranked[:top_n]:
            signals[symbol][i] = -1
        for symbol, _ret in ranked[-top_n:]:
            signals[symbol][i] = +1
    return signals


def panel_manifest(
    root: Path,
    aligned: dict[str, list[OHLCVBar]],
) -> dict[str, Any]:
    """Frozen-shape panel manifest (identical to the pre-registration one).

    The fingerprint must equal FROZEN_DATASET_FINGERPRINT; any change in the
    real data files fails closed in main().
    """
    manifest: dict[str, Any] = {
        "dataset": DATASET,
        "timeframe": "4h",
        "symbols": {},
        "funding": {},
    }
    for symbol in SYMBOLS:
        exchange = symbol.replace("/", "")
        path = root / f"{exchange}-klines-4h.csv"
        manifest["symbols"][exchange] = {
            "rows": sum(1 for _ in open(path, encoding="utf-8")) - 1,
            "first_ts_ms": aligned[symbol][0].timestamp,
            "last_ts_ms": aligned[symbol][-1].timestamp,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        fpath = root / "funding" / f"{exchange}.csv"
        manifest["funding"][exchange] = {
            "rows": sum(1 for _ in open(fpath, encoding="utf-8")) - 1,
            "sha256": hashlib.sha256(fpath.read_bytes()).hexdigest(),
        }
    return manifest


def _window_metrics(
    *,
    aligned: dict[str, list[OHLCVBar]],
    funding_aligned: dict[str, list[float | None]],
    signals: dict[str, list[int]],
    horizon: int,
    cost_bps: float,
    start_idx: int,
    end_idx: int,
) -> dict[str, Any]:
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
    metrics = _pool_metrics(panel)
    ci_low, _mean, ci_high = time_block_bootstrap_mean_ci(
        panel, block_size=BLOCK_TIMESTAMPS, seed=0, n_boot=2000
    )
    metrics["ci_low_bps"] = ci_low
    metrics["ci_high_bps"] = ci_high
    net = [t.net_bps for t in panel]
    std = float(np.std(net)) if net else 0.0
    metrics["per_trade_sharpe"] = (
        float(np.mean(net)) / std if std > 0 and net else None
    )
    gross_mean = metrics["gross_edge_bps"]
    net_mean = metrics["net_edge_bps"]
    mean_funding = (
        gross_mean - net_mean - cost_bps
        if gross_mean is not None and net_mean is not None
        else None
    )
    metrics["base_cost_bps"] = cost_bps
    metrics["mean_funding_bps"] = mean_funding
    metrics["total_cost_bps"] = (
        cost_bps + mean_funding if mean_funding is not None else None
    )
    return metrics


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


def _venue_verified(probe_manifest: dict[str, Any], provider: Any) -> bool:
    probes = probe_manifest.get("probes", {})
    if any(symbol not in probes for symbol in SYMBOLS):
        return False
    return all(
        venue_cost_verified_from_provider(
            provider, symbol=symbol, probe_ts_ms=probes[symbol]
        )
        for symbol in SYMBOLS
    )


def evaluate_cell(
    *,
    k: int,
    horizon: int,
    aligned: dict[str, list[OHLCVBar]],
    funding_aligned: dict[str, list[float | None]],
    signals_by_k: dict[int, dict[str, list[int]]],
    panel_manifest: dict[str, Any],
    manifest_fingerprint: str,
    venue_verified: bool,
    probe_manifest_id: str,
    snapshot_fingerprint: str,
    provenance: dict[str, Any],
) -> dict[str, Any]:
    n = len(aligned[SYMBOLS[0]])
    min_bars, is_end, oos_start = _window_bounds(n, horizon, oos_frac=0.6)
    degraded_start = oos_start + max(1, (n - 1 - oos_start) // 2)
    cost_bps = base_round_trip_cost_bps()
    signals = signals_by_k[k]

    is_metrics = _window_metrics(
        aligned=aligned,
        funding_aligned=funding_aligned,
        signals=signals,
        horizon=horizon,
        cost_bps=cost_bps,
        start_idx=min_bars,
        end_idx=is_end,
    )
    oos_metrics = _window_metrics(
        aligned=aligned,
        funding_aligned=funding_aligned,
        signals=signals,
        horizon=horizon,
        cost_bps=cost_bps,
        start_idx=oos_start,
        end_idx=n - 1,
    )
    degraded_metrics = _window_metrics(
        aligned=aligned,
        funding_aligned=funding_aligned,
        signals=signals,
        horizon=horizon,
        cost_bps=cost_bps,
        start_idx=degraded_start,
        end_idx=n - 1,
    )
    stressed_metrics = _window_metrics(
        aligned=aligned,
        funding_aligned=funding_aligned,
        signals=signals,
        horizon=horizon,
        cost_bps=cost_bps * 1.5,
        start_idx=oos_start,
        end_idx=n - 1,
    )

    cell_id = f"{HYPOTHESIS_ID}-k{k}-h{horizon}"
    gov = governance_meta(
        hypothesis_id=cell_id,
        dataset=DATASET,
        dataset_manifest=panel_manifest,
        horizon=horizon,
        direction="long-short-top3-bottom3",
        model_version="rule-v1",
        feature_version="xsec-kbar-v1",
        cost_model_version="canonical-v1",
        tests_conducted=TESTS_CONDUCTED,
        primary_hypothesis_id=HYPOTHESIS_ID,
        cost_bps=cost_bps,
        venue_verified=venue_verified,
        snapshot_manifest_id=snapshot_fingerprint,
        probe_manifest_id=probe_manifest_id,
        l1_snapshot_id=snapshot_fingerprint,
    )

    reasons: list[str] = (
        ["VENUE_COST_VERIFIED"]
        if venue_verified
        else ["SPREAD_UNKNOWN_FAIL_CLOSED"]
    )
    oos = oos_metrics
    if oos.get("ci_low_bps") is None:
        reasons.append("CI_UNAVAILABLE")
    elif oos["ci_low_bps"] < MIN_NET_CI_LOW_BPS:
        reasons.append(f"CI_BELOW_THRESHOLD:{oos['ci_low_bps']:.2f}")
    if oos.get("sample_count", 0) < MIN_SAMPLES:
        reasons.append(f"INSUFFICIENT_SAMPLE:{oos['sample_count']}")
    if oos.get("net_edge_bps") is None or oos["net_edge_bps"] <= 0:
        reasons.append("NEGATIVE_NET_EDGE")
    reasons.append("MULTIPLICITY_CORRECTION_REQUIRED")

    eligible = (
        oos.get("ci_low_bps") is not None
        and oos["ci_low_bps"] >= MIN_NET_CI_LOW_BPS
        and oos.get("sample_count", 0) >= MIN_SAMPLES
        and oos.get("net_edge_bps") is not None
        and oos["net_edge_bps"] > 0
    )
    failure_reason = (
        None
        if eligible
        else "; ".join(r for r in reasons if r not in ("VENUE_COST_VERIFIED", "SPREAD_UNKNOWN_FAIL_CLOSED", "MULTIPLICITY_CORRECTION_REQUIRED"))
        or "NO_TRADES"
    )

    return {
        "hypothesis_id": HYPOTHESIS_ID,
        "cell_id": cell_id,
        "k": k,
        "top_n": TOP_N,
        "holding_horizon": horizon,
        "dataset": DATASET,
        "window": WINDOW_LABEL,
        "dataset_fingerprint": manifest_fingerprint,
        "venue_cost_verified": bool(venue_verified),
        "probe_manifest_id": probe_manifest_id,
        "l1_snapshot_id": snapshot_fingerprint,
        "certified": False,
        "status": "CERTIFICATION_ELIGIBLE" if eligible else "FAIL",
        "certification_eligible": eligible,
        "failure_reason": failure_reason,
        "certification_reasons": reasons,
        "measurement_source": "research:real-ohlcv+funding, purged-oos, one-shot",
        "ci_method": "time_block_bootstrap_mean_ci(block_size=24, seed=0, n_boot=2000)",
        "window_split": {
            "n_bars": n,
            "min_bars": min_bars,
            "is_end": is_end,
            "oos_start": oos_start,
            "purge": horizon,
            "embargo": max(horizon, int(n * 0.01)),
        },
        "in_sample": is_metrics,
        "oos": oos_metrics,
        "degraded_oos": degraded_metrics,
        "cost_stressed_oos": stressed_metrics,
        "provenance": provenance,
        "governance": gov,
        "evidence_id": gov["evidence_id"],
    }


def main() -> int:
    bars_by_symbol = {s: load_bars(DATA_ROOT, s) for s in SYMBOLS}
    funding_raw = {s: load_funding(DATA_ROOT, s) for s in SYMBOLS}
    grid, aligned = common_grid(bars_by_symbol)
    funding_aligned = {
        s: align_funding(aligned[s], funding_raw[s]) for s in SYMBOLS
    }
    manifest = panel_manifest(DATA_ROOT, aligned)
    manifest_fingerprint = dataset_fingerprint(manifest)
    if manifest_fingerprint != FROZEN_DATASET_FINGERPRINT:
        raise RuntimeError(
            "dataset fingerprint mismatch vs frozen pre-registration: "
            f"{manifest_fingerprint} != {FROZEN_DATASET_FINGERPRINT}; "
            "data files changed - do not run OOS"
        )
    funding_known = {
        s: sum(1 for v in funding_aligned[s] if v is not None) for s in SYMBOLS
    }

    probe = json.loads(PROBE_MANIFEST.read_text(encoding="utf-8"))
    snapshot = json.loads(SNAPSHOT_MANIFEST.read_text(encoding="utf-8"))
    snapshot_fingerprint = snapshot["fingerprint"]
    provider = StoreSpreadProvider(MicrostructureStore(str(L1_DB)))
    venue_verified = _venue_verified(probe, provider)

    signals_by_k = {
        k: build_rank_signals(aligned, k=k, top_n=TOP_N) for k in K_GRID
    }
    provenance: dict[str, Any] = {
        "script": "scripts/h_xsec_4h_discovery.py",
        "git_head": _git_head(),
        "pre_registration": "docs/research/2026-08-27-h-xsec-4h-preregistration.md",
        "data": {
            "klines": "data/r3_window/*-klines-4h.csv",
            "funding": "data/r3_window/funding/*.csv",
            "l1_store": str(L1_DB),
        },
        "evaluator_chain": (
            "evaluate_signal_array -> _pool_metrics -> "
            "time_block_bootstrap_mean_ci; cost: "
            "base_round_trip_cost_bps()=18.1 + funding_bps_per_bar"
        ),
        "venue_cost_semantics": (
            "venue_cost_verified_from_provider is a DATA-AVAILABILITY boolean "
            "gate only; measured spread is NOT added to research cost"
        ),
    }

    cells: list[dict[str, Any]] = []
    for k, h in cell_grid():
        cells.append(
            evaluate_cell(
                k=k,
                horizon=h,
                aligned=aligned,
                funding_aligned=funding_aligned,
                signals_by_k=signals_by_k,
                panel_manifest=manifest,
                manifest_fingerprint=manifest_fingerprint,
                venue_verified=venue_verified,
                probe_manifest_id=probe["manifest_id"],
                snapshot_fingerprint=snapshot_fingerprint,
                provenance=provenance,
            )
        )

    out = {
        "hypothesis_id": HYPOTHESIS_ID,
        "round": 1,
        "window": WINDOW_LABEL,
        "dataset": DATASET,
        "dataset_fingerprint": manifest_fingerprint,
        "common_grid_bars": len(grid),
        "common_grid_first_ts_ms": grid[0],
        "common_grid_last_ts_ms": grid[-1],
        "funding_known_on_grid": funding_known,
        "cost_bps": base_round_trip_cost_bps(),
        "cost_semantics": {
            "assumed_round_trip_cost_bps": 18.1,
            "funding": "measured per-bar (long pays, short receives)",
            "venue_spread": "data-availability boolean gate only, NOT added to cost",
        },
        "multiplicity": {
            "tests_conducted": TESTS_CONDUCTED,
            "correction_required": True,
            "note": "9 pre-registered cells; no single cell is an alpha discovery",
        },
        "certification_gate": {
            "ci_lower_min_bps": MIN_NET_CI_LOW_BPS,
            "oos_samples_min": MIN_SAMPLES,
            "net_edge_positive": True,
        },
        "certification_eligible_cells": [
            c["cell_id"] for c in cells if c["certification_eligible"]
        ],
        "venue_verified_all": all(c["venue_cost_verified"] for c in cells),
        "cells": cells,
    }
    RESULTS_TARGET.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_TARGET.write_text(
        json.dumps(out, indent=2, sort_keys=True), encoding="utf-8"
    )

    print(
        f"{'cell':<22}{'k':<3}{'h':<4}{'ISn':<6}{'OOSn':<6}"
        f"{'gross':<9}{'cost':<9}{'net':<9}{'ci_low':<10}{'SNR':<8}status"
    )
    for c in cells:
        oos = c["oos"]
        print(
            f"{c['cell_id']:<22}{c['k']:<3}{c['holding_horizon']:<4}"
            f"{c['in_sample'].get('sample_count', 0):<6}"
            f"{oos.get('sample_count', 0):<6}"
            f"{('-' if oos.get('gross_edge_bps') is None else round(oos['gross_edge_bps'], 1)):<9}"
            f"{('-' if oos.get('total_cost_bps') is None else round(oos['total_cost_bps'], 1)):<9}"
            f"{('-' if oos.get('net_edge_bps') is None else round(oos['net_edge_bps'], 1)):<9}"
            f"{('-' if oos.get('ci_low_bps') is None else round(oos['ci_low_bps'], 1)):<10}"
            f"{('-' if oos.get('per_trade_sharpe') is None else round(oos['per_trade_sharpe'], 2)):<8}"
            f"{c['status']}"
        )
    print("venue_verified_all:", out["venue_verified_all"])
    print(
        "certification_eligible_cells:",
        out["certification_eligible_cells"] or "NONE",
    )
    print("wrote", RESULTS_TARGET)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
