"""H-FUNDREV-CHD-2026-08-R1 — frozen Discovery runner.

Faithful execution of docs/research/2026-08-28-h-fundrev-cryptohftdata-
preregistration.md (spec sha 59145d96...). Zero degrees of freedom added:
every cell, parameter, split, statistic, cost, and multiplicity rule is
read from the prereg/lock. The runner does NOT modify the lock, P5 state,
Frozen Zone, dataset, or any existing evidence.

Protocol summary:
- Dataset: data/cryptohftdata_long_window_s3 (fp ee6a3864...), 19 symbols,
  746 common 4h bars, 8h funding (373 rows/symbol).
- Feature: funding_f(t) = latest funding with funding_time_ms <= bar_open(t).
- Signal: cross-sectional rank of funding_f(t); bottom-3 -> long +1,
  top-3 -> short -1, lexical tie-break; missing funding -> skip decision.
- Cells: h in {6,12,24} 4h bars; primary = h12 (PRIMARY_ONLY promotion).
- Split: wave2a._window_bounds(n=746, h, oos_frac=0.6); IS=[40,446],
  OOS=[oos_start,745]; purge=h; embargo=max(h,7).
- Entry t+1 open; exit t+1+h close; sampling_interval=h.
- Cost: 18.1 bps + real funding (long pay / short receive);
  CI = time_block_bootstrap_mean_ci(block=24, seed=0, n_boot=2000).
- Research Gate (OOS): n>=50, net>0, CI-low>=22.
- Multiplicity: PRIMARY_ONLY_PROMOTION (only h12 may be eligible;
  h6/h24 reporting-only; all cells fully reported).
"""

from __future__ import annotations

import csv
import datetime as dt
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

PREREG = REPO / "docs" / "research" / "2026-08-28-h-fundrev-cryptohftdata-preregistration.md"
LOCK = REPO / "docs" / "audits" / "2026-08-28-h-fundrev-cryptohftdata-preregistration-lock.json"
DATA_ROOT = REPO / "data" / "cryptohftdata_long_window_s3"

EXPECTED_FP = "ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a"
SPEC_SHA = "59145d96824353eaba12204ddf9dab83a840ce272ac45c6fc43c69895ad70158"
N = 746
HORIZONS = (6, 12, 24)
PRIMARY_H = 12
TOP_N = 3
COST_BPS = 18.1
MIN_SAMPLES = 50
MIN_CI_LOW = 22.0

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
    """Latest funding rate with ts <= bar timestamp (causal)."""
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
    aligned = {s: [b for b in bars_by_symbol[s] if b.timestamp in grid_set] for s in SYMBOLS}
    return grid, aligned


def build_funding_signals(
    funding_aligned: dict[str, list[float | None]],
    *,
    top_n: int = TOP_N,
) -> tuple[dict[str, list[int]], int]:
    """Cross-sectional funding-rank contrarian signals (frozen rule)."""
    n = len(funding_aligned[SYMBOLS[0]])
    signals: dict[str, list[int]] = {s: [0] * n for s in SYMBOLS}
    skipped = 0
    for t in range(n):
        valid = [
            (s, funding_aligned[s][t])
            for s in SYMBOLS
            if funding_aligned[s][t] is not None
        ]
        if len(valid) < len(SYMBOLS):
            skipped += 1  # fail-closed: missing funding -> no decision at t
            continue
        ranked = sorted(valid, key=lambda x: (x[1], x[0]))
        for symbol, _rate in ranked[:top_n]:
            signals[symbol][t] = +1  # lowest funding -> long
        for symbol, _rate in ranked[-top_n:]:
            signals[symbol][t] = -1  # highest funding -> short
    return signals, skipped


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
    per_symbol: dict[str, int] = {}
    for symbol in SYMBOLS:
        bars = aligned[symbol]
        fbps = funding_bps_per_bar(funding_aligned[symbol], horizon, bar_hours=4)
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
            funding_bps=fbps,
            records=records,
        )
        per_symbol[symbol] = len(records)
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
        panel, block_size=24, seed=0, n_boot=2000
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
    metrics["per_symbol_sample_counts"] = per_symbol
    return metrics


def git_head() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:  # noqa: BLE001 - provenance only
        return "unknown"


def main() -> int:
    problems: list[str] = []

    # Fail-closed dataset / prereg checks.
    stored_fp = (DATA_ROOT / "fingerprint.txt").read_text(encoding="utf-8").strip()
    manifest = json.loads((DATA_ROOT / "manifest.json").read_text(encoding="utf-8"))
    stable = {k: v for k, v in manifest.items() if k != "runtime"}
    rebuilt_fp = hashlib.sha256(json.dumps(stable, sort_keys=True).encode("utf-8")).hexdigest()
    if stored_fp != rebuilt_fp or stored_fp != EXPECTED_FP:
        problems.append(f"fingerprint mismatch stored={stored_fp} rebuilt={rebuilt_fp}")
    spec_sha = hashlib.sha256(PREREG.read_bytes()).hexdigest()
    if spec_sha != SPEC_SHA:
        problems.append(f"spec sha mismatch {spec_sha}")
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    if lock.get("spec_sha256") != SPEC_SHA:
        problems.append("lock spec sha mismatch")
    if lock["parameter_grid"]["primary_horizon"] != PRIMARY_H or lock["parameter_grid"]["family_decision_rule"] != "PRIMARY_ONLY_PROMOTION":
        problems.append("lock multiplicity/primary mismatch")
    if problems:
        raise SystemExit("FAIL-CLOSED precheck: " + "; ".join(problems))

    bars_by_symbol = {s: load_bars(DATA_ROOT, s) for s in SYMBOLS}
    funding_raw = {s: load_funding(DATA_ROOT, s) for s in SYMBOLS}
    grid, aligned = common_grid(bars_by_symbol)
    if len(grid) != N:
        raise SystemExit(f"grid={len(grid)} != {N}")
    funding_aligned = {s: align_funding(aligned[s], funding_raw[s]) for s in SYMBOLS}
    for s in SYMBOLS:
        if any(v is None for v in funding_aligned[s]):
            problems.append(f"{s}: missing funding on grid")
    if problems:
        raise SystemExit("FAIL-CLOSED funding: " + "; ".join(problems))

    signals, skipped = build_funding_signals(funding_aligned)

    cells: list[dict[str, Any]] = []
    for horizon in HORIZONS:
        min_bars, is_end, oos_start = _window_bounds(N, horizon, oos_frac=0.6)
        degraded_start = oos_start + max(1, (N - 1 - oos_start) // 2)
        is_metrics = window_metrics(
            aligned=aligned, funding_aligned=funding_aligned, signals=signals,
            horizon=horizon, cost_bps=COST_BPS, start_idx=min_bars, end_idx=is_end,
        )
        oos_metrics = window_metrics(
            aligned=aligned, funding_aligned=funding_aligned, signals=signals,
            horizon=horizon, cost_bps=COST_BPS, start_idx=oos_start, end_idx=N - 1,
        )
        degraded_metrics = window_metrics(
            aligned=aligned, funding_aligned=funding_aligned, signals=signals,
            horizon=horizon, cost_bps=COST_BPS, start_idx=degraded_start, end_idx=N - 1,
        )
        stressed_metrics = window_metrics(
            aligned=aligned, funding_aligned=funding_aligned, signals=signals,
            horizon=horizon, cost_bps=COST_BPS * 1.5, start_idx=oos_start, end_idx=N - 1,
        )
        oos = oos_metrics
        gate_pass = (
            oos.get("ci_low_bps") is not None
            and oos["ci_low_bps"] >= MIN_CI_LOW
            and oos.get("sample_count", 0) >= MIN_SAMPLES
            and oos.get("net_edge_bps") is not None
            and oos["net_edge_bps"] > 0
        )
        is_primary = horizon == PRIMARY_H
        eligible = gate_pass and is_primary  # PRIMARY_ONLY_PROMOTION
        cells.append(
            {
                "cell_id": f"H-FUNDREV-CHD-2026-08-R1-h{horizon}",
                "horizon": horizon,
                "role": "primary" if is_primary else "reporting_only",
                "window_split": {
                    "n_bars": N,
                    "min_bars": min_bars,
                    "is_end": is_end,
                    "oos_start": oos_start,
                    "purge": horizon,
                    "embargo": max(horizon, int(N * 0.01)),
                },
                "in_sample": is_metrics,
                "oos": oos_metrics,
                "degraded_oos": degraded_metrics,
                "cost_stressed_oos": stressed_metrics,
                "research_gate_pass": gate_pass,
                "primary_only_eligible": eligible,
                "gate_reasons": (
                    []
                    if gate_pass
                    else [
                        "CI_BELOW_THRESHOLD" if (oos.get("ci_low_bps") is None or oos["ci_low_bps"] < MIN_CI_LOW) else None,
                        "INSUFFICIENT_SAMPLE" if oos.get("sample_count", 0) < MIN_SAMPLES else None,
                        "NEGATIVE_NET_EDGE" if (oos.get("net_edge_bps") is None or oos["net_edge_bps"] <= 0) else None,
                    ]
                ),
            }
        )
        cells[-1]["gate_reasons"] = [r for r in cells[-1]["gate_reasons"] if r]

    primary = next(c for c in cells if c["role"] == "primary")
    outcome = (
        "RESEARCH_GATE_PASS_CERTIFICATION_ELIGIBLE_CANDIDATE"
        if primary["research_gate_pass"]
        else "HONESTLY_REJECTED_CLOSED"
    )
    result = {
        "family": "H-FUNDREV-CHD-2026-08-R1",
        "status": "DISCOVERY_COMPLETE",
        "outcome": outcome,
        "dataset_fingerprint": stored_fp,
        "prereg_spec_sha256": spec_sha,
        "execution_ts_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "git_head": git_head(),
        "common_grid_bars": len(grid),
        "funding_decisions_skipped_missing": skipped,
        "signal_semantics": "funding_f(t)=latest funding <= bar_open; bottom-3 long / top-3 short; lexical tie-break",
        "cost_bps": COST_BPS,
        "venue_cost_verified": False,
        "multiplicity": {
            "method": "design_based_primary_commitment",
            "family_decision_rule": "PRIMARY_ONLY_PROMOTION",
            "tests_conducted": 3,
            "primary": "H-FUNDREV-CHD-2026-08-R1-h12",
            "eligible_cells": [c["cell_id"] for c in cells if c["primary_only_eligible"]],
        },
        "cells": cells,
        "verdict": "PASS" if not problems else "FAIL",
        "problems": problems,
    }
    (EVIDENCE_DIR / "discovery_results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
