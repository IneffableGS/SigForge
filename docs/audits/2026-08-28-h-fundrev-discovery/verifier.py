"""Independent H-FUNDREV-CHD-2026-08-R1 discovery verifier.

Does not import the runner. Re-reads the dataset, the prereg lock, and the
published discovery_results.json, independently re-executes the frozen
protocol, and compares every recorded fact (cells, OOS metrics, gate,
multiplicity, outcome). Any mismatch -> FAIL-CLOSED.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve()
EVIDENCE_DIR = ROOT.parent
REPO = ROOT.parents[3]
import sys  # noqa: E402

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
RESULT = EVIDENCE_DIR / "discovery_results.json"
EXPECTED_FP = "ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a"
SPEC_SHA = "59145d96824353eaba12204ddf9dab83a840ce272ac45c6fc43c69895ad70158"
N = 746
HORIZONS = (6, 12, 24)
PRIMARY_H = 12
TOP_N = 3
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


def build_funding_signals(funding_aligned: dict[str, list[float | None]]) -> dict[str, list[int]]:
    n = len(funding_aligned[SYMBOLS[0]])
    signals: dict[str, list[int]] = {s: [0] * n for s in SYMBOLS}
    for t in range(n):
        valid = [(s, funding_aligned[s][t]) for s in SYMBOLS if funding_aligned[s][t] is not None]
        if len(valid) < len(SYMBOLS):
            continue
        ranked = sorted(valid, key=lambda x: (x[1], x[0]))
        for symbol, _rate in ranked[:TOP_N]:
            signals[symbol][t] = +1
        for symbol, _rate in ranked[-TOP_N:]:
            signals[symbol][t] = -1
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
    per_symbol: dict[str, int] = {}
    for symbol in SYMBOLS:
        bars = aligned[symbol]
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
    metrics["per_symbol_sample_counts"] = per_symbol
    return metrics


def close(a: Any, b: Any) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-6)
    return a == b


def main() -> int:
    problems: list[str] = []
    stored_fp = (DATA_ROOT / "fingerprint.txt").read_text(encoding="utf-8").strip()
    manifest = json.loads((DATA_ROOT / "manifest.json").read_text(encoding="utf-8"))
    stable = {k: v for k, v in manifest.items() if k != "runtime"}
    rebuilt_fp = hashlib.sha256(json.dumps(stable, sort_keys=True).encode("utf-8")).hexdigest()
    spec_sha = hashlib.sha256(PREREG.read_bytes()).hexdigest()
    if stored_fp != rebuilt_fp or stored_fp != EXPECTED_FP:
        problems.append("dataset fingerprint mismatch")
    if spec_sha != SPEC_SHA:
        problems.append("spec sha mismatch")
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    if lock["parameter_grid"]["family_decision_rule"] != "PRIMARY_ONLY_PROMOTION" or lock["parameter_grid"]["primary_horizon"] != PRIMARY_H:
        problems.append("lock multiplicity/primary mismatch")

    result = json.loads(RESULT.read_text(encoding="utf-8"))
    if len(result.get("cells", [])) != 3:
        problems.append("cells != 3")
    if result.get("dataset_fingerprint") != EXPECTED_FP or result.get("prereg_spec_sha256") != SPEC_SHA:
        problems.append("result provenance mismatch")

    bars_by_symbol = {s: load_bars(DATA_ROOT, s) for s in SYMBOLS}
    funding_raw = {s: load_funding(DATA_ROOT, s) for s in SYMBOLS}
    _grid, aligned = common_grid(bars_by_symbol)
    funding_aligned = {s: align_funding(aligned[s], funding_raw[s]) for s in SYMBOLS}
    signals = build_funding_signals(funding_aligned)

    eligible: list[str] = []
    for cell in result.get("cells", []):
        horizon = cell["horizon"]
        expected_id = f"H-FUNDREV-CHD-2026-08-R1-h{horizon}"
        if cell["cell_id"] != expected_id:
            problems.append(f"{expected_id}: cell id mismatch")
        min_bars, is_end, oos_start = _window_bounds(N, horizon, oos_frac=0.6)
        oos = window_metrics(
            aligned=aligned, funding_aligned=funding_aligned, signals=signals,
            horizon=horizon, cost_bps=base_round_trip_cost_bps(), start_idx=oos_start, end_idx=N - 1,
        )
        for key in ("sample_count", "gross_edge_bps", "net_edge_bps", "ci_low_bps", "ci_high_bps"):
            if not close(cell["oos"].get(key), oos.get(key)):
                problems.append(f"{expected_id}.oos.{key}: published={cell['oos'].get(key)} recomputed={oos.get(key)}")
        if cell["oos"].get("per_symbol_sample_counts") != oos.get("per_symbol_sample_counts"):
            problems.append(f"{expected_id}: per-symbol counts mismatch")
        gate = (
            oos.get("ci_low_bps") is not None and oos["ci_low_bps"] >= MIN_CI_LOW
            and oos.get("sample_count", 0) >= MIN_SAMPLES
            and oos.get("net_edge_bps") is not None and oos["net_edge_bps"] > 0
        )
        if cell["research_gate_pass"] != gate:
            problems.append(f"{expected_id}: gate mismatch")
        is_primary = horizon == PRIMARY_H
        exp_eligible = gate and is_primary
        if cell["primary_only_eligible"] != exp_eligible:
            problems.append(f"{expected_id}: eligibility mismatch")
        if exp_eligible:
            eligible.append(expected_id)
        if (cell["role"] == "primary") != is_primary:
            problems.append(f"{expected_id}: role mismatch")

    expected_outcome = "RESEARCH_GATE_PASS_CERTIFICATION_ELIGIBLE_CANDIDATE" if eligible else "HONESTLY_REJECTED_CLOSED"
    if result.get("outcome") != expected_outcome:
        problems.append(f"outcome mismatch: {result.get('outcome')} != {expected_outcome}")
    if result.get("multiplicity", {}).get("eligible_cells") != eligible:
        problems.append("multiplicity eligible cells mismatch")
    if eligible:
        problems.append("unexpected eligible cells (primary h12 gate failed)")

    report = {
        "harness": str(Path(__file__).relative_to(REPO)),
        "dataset_fingerprint": stored_fp,
        "spec_sha256": spec_sha,
        "cells_checked": 3,
        "recomputed_eligible": eligible,
        "recomputed_outcome": expected_outcome,
        "verdict": "PASS" if not problems else "FAIL",
        "problems": problems,
    }
    (EVIDENCE_DIR / "verify_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
