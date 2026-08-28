"""H-XSEC-4H-CHD-2026-08-R1 — independent OOS verifier.

Does not import the runner and does not reuse its in-memory state. It re-reads
the published dataset and the published OOS results JSON, then independently
re-executes the frozen protocol (signals, wave2a._window_bounds splits,
evaluate_signal_array, _pool_metrics, time_block_bootstrap_mean_ci) and
compares every per-cell fact for deterministic reproducibility.

Checks: dataset fingerprint, 19-symbol/746-bar/373-funding counts, causal
alignment, per-cell window splits, IS/OOS/degraded/stressed sample counts,
pooled metrics, CI, per-symbol sample counts, gate verdicts, spec hash,
git HEAD, result completeness (9/9 cells, no partial publication).
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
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

DATA_ROOT = REPO / "data" / "cryptohftdata_long_window_s3"
RESULTS_PATH = EVIDENCE_DIR / "oos_results.json"
FROZEN_DATASET_FINGERPRINT = "ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a"
SPEC_SHA256 = "1acdff05625e31a8cf121bf38b7d7657ea6a6b8fa99cda6433d131c6341fc648"
EXPECTED_BARS = 746
EXPECTED_FUNDING = 373
TOP_N = 3
K_GRID = (6, 12, 24)
HORIZON_GRID = (6, 12, 24)
BLOCK_TIMESTAMPS = 24
MIN_SAMPLES = 50
MIN_NET_CI_LOW_BPS = 22.0

SYMBOLS = [
    "ADA/USDT", "APT/USDT", "ARB/USDT", "ATOM/USDT", "AVAX/USDT",
    "BCH/USDT", "BNB/USDT", "BTC/USDT", "DOGE/USDT", "DOT/USDT",
    "ETH/USDT", "LINK/USDT", "LTC/USDT", "NEAR/USDT", "OP/USDT",
    "SOL/USDT", "SUI/USDT", "UNI/USDT", "XRP/USDT",
]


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
            rows.append({"ts_ms": int(row["funding_time_ms"]), "rate": float(row["funding_rate"])})
    rows.sort(key=lambda r: r["ts_ms"])
    return rows


def align_funding(bars: Sequence[OHLCVBar], funding: list[dict[str, Any]]) -> list[float | None]:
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


def common_grid(bars_by_symbol: dict[str, list[OHLCVBar]]) -> tuple[list[int], dict[str, list[OHLCVBar]]]:
    common = set(b.timestamp for b in bars_by_symbol[SYMBOLS[0]])
    for symbol in SYMBOLS[1:]:
        common &= set(b.timestamp for b in bars_by_symbol[symbol])
    grid = sorted(common)
    grid_set = set(grid)
    aligned = {
        s: [b for b in bars_by_symbol[s] if b.timestamp in grid_set] for s in SYMBOLS
    }
    return grid, aligned


def build_rank_signals(aligned: dict[str, list[OHLCVBar]], *, k: int, top_n: int = TOP_N) -> dict[str, list[int]]:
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


def window_metrics(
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


def close(a: Any, b: Any, rel: float = 1e-9, abs_tol: float = 1e-6) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(float(a), float(b), rel_tol=rel, abs_tol=abs_tol)
    return a == b


def compare_metrics(published: dict[str, Any], recomputed: dict[str, Any], label: str, problems: list[str]) -> None:
    for key in (
        "sample_count",
        "gross_edge_bps",
        "net_edge_bps",
        "win_rate",
        "profit_factor",
        "max_drawdown_bps",
        "mean_mae_bps",
        "tail_loss_bps",
        "long_count",
        "short_count",
        "long_net_bps",
        "short_net_bps",
        "ci_low_bps",
        "ci_high_bps",
        "per_trade_sharpe",
        "mean_funding_bps",
        "total_cost_bps",
        "base_cost_bps",
    ):
        if not close(published.get(key), recomputed.get(key)):
            problems.append(f"{label}: {key} mismatch published={published.get(key)} recomputed={recomputed.get(key)}")
    if published.get("per_symbol_sample_counts") != recomputed.get("per_symbol_sample_counts"):
        problems.append(f"{label}: per-symbol sample counts mismatch")
    if published.get("regime_split") != recomputed.get("regime_split"):
        problems.append(f"{label}: regime_split mismatch")


def main() -> int:
    problems: list[str] = []
    checks: dict[str, Any] = {}

    # Dataset re-read (detached from runner).
    manifest = json.loads((DATA_ROOT / "manifest.json").read_text(encoding="utf-8"))
    stored_fp = (DATA_ROOT / "fingerprint.txt").read_text(encoding="utf-8").strip()
    stable = {k: v for k, v in manifest.items() if k != "runtime"}
    rebuilt_fp = hashlib.sha256(json.dumps(stable, sort_keys=True).encode("utf-8")).hexdigest()
    checks["dataset_fingerprint"] = {
        "stored": stored_fp,
        "rebuilt": rebuilt_fp,
        "expected": FROZEN_DATASET_FINGERPRINT,
        "match": stored_fp == rebuilt_fp == FROZEN_DATASET_FINGERPRINT,
    }
    if not checks["dataset_fingerprint"]["match"]:
        problems.append("dataset fingerprint mismatch")

    bars_by_symbol = {s: load_bars(DATA_ROOT, s) for s in SYMBOLS}
    funding_raw = {s: load_funding(DATA_ROOT, s) for s in SYMBOLS}
    grid, aligned = common_grid(bars_by_symbol)
    funding_aligned = {s: align_funding(aligned[s], funding_raw[s]) for s in SYMBOLS}
    funding_known = {s: sum(1 for v in funding_aligned[s] if v is not None) for s in SYMBOLS}
    if len(grid) != EXPECTED_BARS:
        problems.append(f"grid bars={len(grid)} expected={EXPECTED_BARS}")
    for s in SYMBOLS:
        if len(aligned[s]) != EXPECTED_BARS:
            problems.append(f"{s}: aligned bars={len(aligned[s])}")
        if len(funding_raw[s]) != EXPECTED_FUNDING:
            problems.append(f"{s}: funding rows={len(funding_raw[s])}")
        if funding_known[s] != EXPECTED_BARS:
            problems.append(f"{s}: funding coverage={funding_known[s]}")
    checks["loader"] = {
        "common_grid_bars": len(grid),
        "funding_known_on_grid": funding_known,
    }

    # Published results re-read.
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    checks["results"] = {
        "hypothesis_id": results.get("hypothesis_id"),
        "dataset_fingerprint": results.get("dataset_fingerprint"),
        "spec_sha256": results.get("spec_sha256"),
        "git_head": results.get("git_head"),
        "cells": len(results.get("cells", [])),
    }
    if results.get("dataset_fingerprint") != FROZEN_DATASET_FINGERPRINT:
        problems.append("results dataset_fingerprint mismatch")
    if results.get("spec_sha256") != SPEC_SHA256:
        problems.append("results spec_sha256 mismatch")
    if not isinstance(results.get("git_head"), str) or len(results["git_head"]) != 40:
        problems.append("results git_head missing/invalid")
    if len(results.get("cells", [])) != 9:
        problems.append("results cells != 9 (partial publication)")

    signals_by_k = {k: build_rank_signals(aligned, k=k, top_n=TOP_N) for k in K_GRID}
    for cell in results.get("cells", []):
        k = cell["k"]
        horizon = cell["holding_horizon"]
        cell_id = cell["cell_id"]
        min_bars, is_end, oos_start = _window_bounds(EXPECTED_BARS, horizon, oos_frac=0.6)
        ws = cell["window_split"]
        expected_ws = {
            "n_bars": EXPECTED_BARS,
            "min_bars": min_bars,
            "is_end": is_end,
            "oos_start": oos_start,
            "purge": horizon,
            "embargo": max(horizon, int(EXPECTED_BARS * 0.01)),
        }
        if ws != expected_ws:
            problems.append(f"{cell_id}: window_split mismatch {ws} != {expected_ws}")
        n = EXPECTED_BARS
        cost_bps = base_round_trip_cost_bps()
        signals = signals_by_k[k]
        degraded_start = oos_start + max(1, (n - 1 - oos_start) // 2)
        recomputed = {
            "in_sample": window_metrics(
                aligned=aligned, funding_aligned=funding_aligned, signals=signals,
                horizon=horizon, cost_bps=cost_bps, start_idx=min_bars, end_idx=is_end,
            ),
            "oos": window_metrics(
                aligned=aligned, funding_aligned=funding_aligned, signals=signals,
                horizon=horizon, cost_bps=cost_bps, start_idx=oos_start, end_idx=n - 1,
            ),
            "degraded_oos": window_metrics(
                aligned=aligned, funding_aligned=funding_aligned, signals=signals,
                horizon=horizon, cost_bps=cost_bps, start_idx=degraded_start, end_idx=n - 1,
            ),
            "cost_stressed_oos": window_metrics(
                aligned=aligned, funding_aligned=funding_aligned, signals=signals,
                horizon=horizon, cost_bps=cost_bps * 1.5, start_idx=oos_start, end_idx=n - 1,
            ),
        }
        for window_name, metrics in recomputed.items():
            compare_metrics(cell[window_name], metrics, f"{cell_id}.{window_name}", problems)
        oos = cell["oos"]
        eligible = (
            oos.get("ci_low_bps") is not None
            and oos["ci_low_bps"] >= MIN_NET_CI_LOW_BPS
            and oos.get("sample_count", 0) >= MIN_SAMPLES
            and oos.get("net_edge_bps") is not None
            and oos["net_edge_bps"] > 0
        )
        if cell.get("certification_eligible") != eligible:
            problems.append(f"{cell_id}: gate verdict mismatch")
        if cell.get("status") not in ("FAIL", "CERTIFICATION_ELIGIBLE"):
            problems.append(f"{cell_id}: unexpected status {cell.get('status')}")

    checks["deterministic_reproducibility"] = "PASS" if not problems else "FAIL"
    checks["verdict"] = "PASS" if not problems else "FAIL"
    checks["problems"] = problems
    report = {
        "harness": str(Path(__file__).relative_to(REPO)),
        "runner_results": str(RESULTS_PATH.relative_to(REPO)),
        "dataset_root": str(DATA_ROOT.relative_to(REPO)),
        "fingerprint": stored_fp,
        "cells_checked": len(results.get("cells", [])),
        "verdict": checks["verdict"],
        "problems": problems,
        "checks": checks,
    }
    (EVIDENCE_DIR / "oos_verify_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
