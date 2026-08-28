"""H-XSEC-4H-CHD-2026-08-R1 — frozen OOS execution runner (long-window dataset).

Strictly mirrors scripts/h_xsec_4h_discovery.py (the frozen R1 panel runner)
with the dataset/identity swapped to the authenticated-hybrid long-window
canonical dataset (data/cryptohftdata_long_window_s3). It reuses the frozen
components verbatim: evaluate_signal_array, wave2a._window_bounds,
wave2a._pool_metrics, wave2b.time_block_bootstrap_mean_ci,
base_round_trip_cost_bps, funding_bps_per_bar, governance_meta.

Protocol (frozen, no deviation):
- 9 cells (k x h = {6,12,24} x {6,12,24}), top-3/bottom-3, fixed grid order.
- Split: wave2a._window_bounds(n=746, horizon, oos_frac=0.6); purge=horizon;
  embargo=max(horizon, int(n*0.01)); IS=[40, oos_start_raw-1]; OOS=[oos_start, n-1].
- Signal: causal cross-sectional trailing k-bar return ranks, ties broken by
  symbol lexicographic order. Entry t+1 open, exit t+1+h close, non-overlapping.
- Cost: 18.1 bps assumed round trip + real per-bar funding (long-pay/short-receive).
- venue_cost_verified=false (CHD prereg section 6): measured spread NOT added.
- No Discovery, parameter search/adjustment, alpha scan, or result-driven cell
  selection. All 9 cells always run and are reported.

Outputs are written to the dataset research dir and copied to this evidence dir.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve()
EVIDENCE_DIR = ROOT.parent
REPO = ROOT.parents[3]
sys.path.insert(0, str(REPO / "src"))

import numpy as np  # noqa: E402

from sigforge.layer1_data.models import OHLCVBar  # noqa: E402
from sigforge.layer7_evolution.research.evaluator import (  # noqa: E402
    TradeRecord,
    evaluate_signal_array,
)
from sigforge.layer7_evolution.research.governance import (  # noqa: E402
    dataset_fingerprint,
    governance_meta,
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

HYPOTHESIS_ID = "H-XSEC-4H-CHD-2026-08-R1"
DATASET = "panel-19x4h-cryptohftdata-modern-long-window"
WINDOW_LABEL = "2026-04-25T00:00:00Z..2026-08-27T04:00:00Z"
TOP_N = 3
K_GRID = (6, 12, 24)
HORIZON_GRID = (6, 12, 24)
BLOCK_TIMESTAMPS = 24  # 4h * 24 = 1 day blocks (frozen)
MIN_SAMPLES = 50
MIN_NET_CI_LOW_BPS = 22.0
TESTS_CONDUCTED = 9

SYMBOLS = [
    "ADA/USDT", "APT/USDT", "ARB/USDT", "ATOM/USDT", "AVAX/USDT",
    "BCH/USDT", "BNB/USDT", "BTC/USDT", "DOGE/USDT", "DOT/USDT",
    "ETH/USDT", "LINK/USDT", "LTC/USDT", "NEAR/USDT", "OP/USDT",
    "SOL/USDT", "SUI/USDT", "UNI/USDT", "XRP/USDT",
]

DATA_ROOT = REPO / "data" / "cryptohftdata_long_window_s3"
PREREG_PATH = REPO / "docs" / "research" / "2026-08-27-h-xsec-4h-cryptohftdata-preregistration.md"
RESULTS_TARGET = DATA_ROOT / "research" / "h_xsec_chd_2026_08_r1_results.json"
FROZEN_DATASET_FINGERPRINT = "ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a"
SPEC_SHA256 = "1acdff05625e31a8cf121bf38b7d7657ea6a6b8fa99cda6433d131c6341fc648"
EXPECTED_BARS = 746
EXPECTED_FUNDING = 373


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
            ts = row.get("funding_time_ms")
            rate = row.get("funding_rate")
            if ts is None or rate is None:
                continue
            rows.append({"ts_ms": int(ts), "rate": float(rate)})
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
    """Causal cross-sectional rank signals on the common grid (frozen rule)."""
    n = len(aligned[SYMBOLS[0]])
    rets: dict[str, list[float | None]] = {symbol: [None] * n for symbol in SYMBOLS}
    for symbol in SYMBOLS:
        closes = [b.close for b in aligned[symbol]]
        for i in range(k, n):
            prev = closes[i - k]
            if prev > 0:
                rets[symbol][i] = closes[i] / prev - 1.0
    signals: dict[str, list[int]] = {symbol: [0] * n for symbol in SYMBOLS}
    for i in range(n):
        valid = [(symbol, rets[symbol][i]) for symbol in SYMBOLS if rets[symbol][i] is not None]
        if len(valid) < 2 * top_n:
            continue
        ranked = sorted(valid, key=lambda x: (x[1], x[0]))
        for symbol, _ret in ranked[:top_n]:
            signals[symbol][i] = -1
        for symbol, _ret in ranked[-top_n:]:
            signals[symbol][i] = +1
    return signals


def panel_manifest(root: Path, aligned: dict[str, list[OHLCVBar]]) -> dict[str, Any]:
    """Frozen-shape panel manifest over the canonical long-window files."""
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
    per_symbol_counts: dict[str, int] = {}
    for symbol in SYMBOLS:
        bars = aligned[symbol]
        funding_bps = funding_bps_per_bar(funding_aligned[symbol], horizon, bar_hours=4)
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
        per_symbol_counts[symbol] = len(records)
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
    metrics["per_symbol_sample_counts"] = per_symbol_counts
    return metrics


def _git_head() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except Exception:  # noqa: BLE001 - provenance only
        return "unknown"


def evaluate_cell(
    *,
    k: int,
    horizon: int,
    aligned: dict[str, list[OHLCVBar]],
    funding_aligned: dict[str, list[float | None]],
    signals_by_k: dict[int, dict[str, list[int]]],
    panel_manifest_doc: dict[str, Any],
    manifest_fingerprint: str,
    provenance: dict[str, Any],
) -> dict[str, Any]:
    n = len(aligned[SYMBOLS[0]])
    min_bars, is_end, oos_start = _window_bounds(n, horizon, oos_frac=0.6)
    degraded_start = oos_start + max(1, (n - 1 - oos_start) // 2)
    cost_bps = base_round_trip_cost_bps()
    signals = signals_by_k[k]

    is_metrics = _window_metrics(
        aligned=aligned, funding_aligned=funding_aligned, signals=signals,
        horizon=horizon, cost_bps=cost_bps, start_idx=min_bars, end_idx=is_end,
    )
    oos_metrics = _window_metrics(
        aligned=aligned, funding_aligned=funding_aligned, signals=signals,
        horizon=horizon, cost_bps=cost_bps, start_idx=oos_start, end_idx=n - 1,
    )
    degraded_metrics = _window_metrics(
        aligned=aligned, funding_aligned=funding_aligned, signals=signals,
        horizon=horizon, cost_bps=cost_bps, start_idx=degraded_start, end_idx=n - 1,
    )
    stressed_metrics = _window_metrics(
        aligned=aligned, funding_aligned=funding_aligned, signals=signals,
        horizon=horizon, cost_bps=cost_bps * 1.5, start_idx=oos_start, end_idx=n - 1,
    )

    cell_id = f"{HYPOTHESIS_ID}-k{k}-h{horizon}"
    gov = governance_meta(
        hypothesis_id=cell_id,
        dataset=DATASET,
        dataset_manifest=panel_manifest_doc,
        horizon=horizon,
        direction="long-short-top3-bottom3",
        model_version="rule-v1",
        feature_version="xsec-kbar-v1",
        cost_model_version="canonical-v1",
        tests_conducted=TESTS_CONDUCTED,
        primary_hypothesis_id=HYPOTHESIS_ID,
        cost_bps=cost_bps,
        venue_verified=False,
    )

    reasons: list[str] = ["SPREAD_UNKNOWN_FAIL_CLOSED"]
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
        else "; ".join(
            r for r in reasons
            if r not in ("SPREAD_UNKNOWN_FAIL_CLOSED", "MULTIPLICITY_CORRECTION_REQUIRED")
        )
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
        "venue_cost_verified": False,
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
    # Fail-closed canonical dataset checks.
    canonical_manifest = json.loads((DATA_ROOT / "manifest.json").read_text(encoding="utf-8"))
    stored_fp = (DATA_ROOT / "fingerprint.txt").read_text(encoding="utf-8").strip()
    stable = {k: v for k, v in canonical_manifest.items() if k != "runtime"}
    rebuilt_fp = hashlib.sha256(json.dumps(stable, sort_keys=True).encode("utf-8")).hexdigest()
    if stored_fp != rebuilt_fp or stored_fp != FROZEN_DATASET_FINGERPRINT:
        raise RuntimeError(
            f"canonical fingerprint mismatch: stored={stored_fp} rebuilt={rebuilt_fp} "
            f"expected={FROZEN_DATASET_FINGERPRINT}"
        )

    bars_by_symbol = {s: load_bars(DATA_ROOT, s) for s in SYMBOLS}
    funding_raw = {s: load_funding(DATA_ROOT, s) for s in SYMBOLS}
    grid, aligned = common_grid(bars_by_symbol)
    if len(grid) != EXPECTED_BARS:
        raise RuntimeError(f"common grid bars={len(grid)} expected={EXPECTED_BARS}")
    funding_aligned = {s: align_funding(aligned[s], funding_raw[s]) for s in SYMBOLS}
    funding_known = {s: sum(1 for v in funding_aligned[s] if v is not None) for s in SYMBOLS}
    if any(v != EXPECTED_BARS for v in funding_known.values()):
        raise RuntimeError(f"funding coverage incomplete: {funding_known}")
    for symbol in SYMBOLS:
        if len(aligned[symbol]) != EXPECTED_BARS or len(funding_raw[symbol]) != EXPECTED_FUNDING:
            raise RuntimeError(f"{symbol}: bars/funding rows mismatch")

    manifest = panel_manifest(DATA_ROOT, aligned)
    panel_fp = dataset_fingerprint(manifest)
    spec_sha = hashlib.sha256(PREREG_PATH.read_bytes()).hexdigest()
    if spec_sha != SPEC_SHA256:
        raise RuntimeError(f"spec hash mismatch: {spec_sha} != {SPEC_SHA256}")

    signals_by_k = {k: build_rank_signals(aligned, k=k, top_n=TOP_N) for k in K_GRID}
    provenance: dict[str, Any] = {
        "script": str(Path(__file__).relative_to(REPO)),
        "git_head": _git_head(),
        "pre_registration": "docs/research/2026-08-27-h-xsec-4h-cryptohftdata-preregistration.md",
        "spec_sha256": spec_sha,
        "dataset_root": str(DATA_ROOT.relative_to(REPO)),
        "canonical_dataset_fingerprint": stored_fp,
        "panel_fingerprint_frozen_shape": panel_fp,
        "data": {
            "klines": "data/cryptohftdata_long_window_s3/*-klines-4h.csv",
            "funding": "data/cryptohftdata_long_window_s3/funding/*.csv",
        },
        "evaluator_chain": (
            "evaluate_signal_array -> _pool_metrics -> "
            "time_block_bootstrap_mean_ci; cost: "
            "base_round_trip_cost_bps()=18.1 + funding_bps_per_bar"
        ),
        "venue_cost_semantics": "venue_cost_verified=false; assumed 18.1 bps only; measured spread NOT added",
        "transport": {
            "candles": "keyed_worker",
            "funding": "keyed_s3",
            "no_key_fallback": False,
        },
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
                panel_manifest_doc=manifest,
                manifest_fingerprint=stored_fp,
                provenance=provenance,
            )
        )

    out = {
        "hypothesis_id": HYPOTHESIS_ID,
        "round": 1,
        "window": WINDOW_LABEL,
        "dataset": DATASET,
        "dataset_fingerprint": stored_fp,
        "spec_sha256": spec_sha,
        "git_head": provenance["git_head"],
        "common_grid_bars": len(grid),
        "common_grid_first_ts_ms": grid[0],
        "common_grid_last_ts_ms": grid[-1],
        "funding_known_on_grid": funding_known,
        "cost_bps": base_round_trip_cost_bps(),
        "cost_semantics": {
            "assumed_round_trip_cost_bps": 18.1,
            "funding": "measured per-bar (long pays, short receives)",
            "venue_spread": "venue_cost_verified=false; NOT added to cost",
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
    RESULTS_TARGET.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")
    (EVIDENCE_DIR / "oos_results.json").write_text(
        json.dumps(out, indent=2, sort_keys=True), encoding="utf-8"
    )

    print(
        f"{'cell':<30}{'k':<3}{'h':<4}{'ISn':<6}{'OOSn':<6}"
        f"{'gross':<9}{'cost':<9}{'net':<9}{'ci_low':<10}{'SNR':<8}status"
    )
    for c in cells:
        oos = c["oos"]
        print(
            f"{c['cell_id']:<30}{c['k']:<3}{c['holding_horizon']:<4}"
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
    print("certification_eligible_cells:", out["certification_eligible_cells"] or "NONE")
    print("wrote", RESULTS_TARGET)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
