"""Independent H-OFLOW-CHD-2026-08-R1 discovery verifier (no runner memory).

Re-reads the canonical OFLOW manifest, the frozen spec/lock, and the raw
aggTrades/funding archives through a DIFFERENT code path (module concat +
independent signal builder). Recomputes fingerprints, split feasibility, all
three OOS cells, gate, PRIMARY_ONLY eligibility and outcome; compares every
field against discovery_results.json. Any mismatch -> FAIL-CLOSED.
"""

from __future__ import annotations

import hashlib
import gc
import json
import math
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
    build_oflow_bars,
    fingerprint_of,
    orderflow_feature_series,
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
RESULT = EVIDENCE_DIR / "discovery_results.json"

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


def close(a: Any, b: Any) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-6)
    return a == b


def own_trailing_imbalance_mean(imbalances: Sequence[float | None], k: int) -> list[float | None]:
    """Independent reimplementation of the frozen trailing-k mean convention."""
    n = len(imbalances)
    out: list[float | None] = [None] * n
    for t in range(k, n):
        window = list(imbalances[t - k + 1 : t + 1])
        if any(v is None for v in window):
            continue
        out[t] = float(np.mean(window))
    return out


def own_build_signals(imbal_by_symbol: dict[str, list[float | None]]) -> dict[str, list[int]]:
    """Independent cross-sectional signal builder (bottom-3 long / top-3 short)."""
    symbols = sorted(imbal_by_symbol)
    feats = {s: own_trailing_imbalance_mean(imbal_by_symbol[s], K) for s in symbols}
    signals = {s: [0] * N for s in symbols}
    for t in range(N):
        valid = [(s, feats[s][t]) for s in symbols if feats[s][t] is not None]
        if len(valid) < len(symbols):
            continue  # fail-closed: no decision
        ranked = sorted(valid, key=lambda x: (x[1], x[0]))
        for symbol, _v in ranked[:TOP_N]:
            signals[symbol][t] = 1
        for symbol, _v in ranked[-TOP_N:]:
            signals[symbol][t] = -1
    return signals


def load_panel(symbol: str) -> tuple[list[OHLCVBar], list[float | None]]:
    t0 = int(datetime.strptime(DAYS[0], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
    bar_times = [t0 + i * BAR_MS for i in range(N)]
    cols = ["agg_trade_id", "price", "quantity", "event_time", "is_buyer_maker"]
    frames: list[pd.DataFrame] = []
    for d in DAYS:
        df = read_aggtrades(DATA_ROOT / "zips" / symbol / f"{symbol}-aggTrades-{d}.zip")
        frames.append(df[cols])
    full = pd.concat(frames, ignore_index=True)
    del frames
    gc.collect()
    ts = full["event_time"].to_numpy()
    if np.any(ts[1:] < ts[:-1]):
        raise SystemExit(f"FAIL-CLOSED {symbol}: concat not monotonic")
    bars_raw = build_oflow_bars(full, bar_times)
    if any(b is None for b in bars_raw):
        raise SystemExit(f"FAIL-CLOSED {symbol}: empty price bucket")
    bars = [
        OHLCVBar(
            timestamp=b["timestamp"], open=b["open"], high=b["high"],
            low=b["low"], close=b["close"], volume=b["volume"],
        )
        for b in bars_raw  # type: ignore[union-attr]
    ]
    imbal = orderflow_feature_series(full, bar_times, k=K)["imbalance"]
    del full
    gc.collect()
    return bars, imbal


def load_funding_aligned(symbol: str, bar_times: list[int]) -> list[float | None]:
    frames = [
        read_funding(DATA_ROOT / "zips" / symbol / f"{symbol}-fundingRate-2023-06.zip"),
        read_funding(DATA_ROOT / "zips" / symbol / f"{symbol}-fundingRate-2023-07.zip"),
    ]
    df = pd.concat(frames, ignore_index=True).sort_values("funding_time_ms").reset_index(drop=True)
    rows = [
        {"funding_time_ms": int(r.funding_time_ms), "funding_rate": float(r.last_funding_rate)}
        for r in df.itertuples(index=False)
    ]
    out: list[float | None] = []
    fi = 0
    for t in bar_times:
        while fi + 1 < len(rows) and rows[fi + 1]["funding_time_ms"] <= t:
            fi += 1
        if rows and rows[fi]["funding_time_ms"] <= t:
            out.append(float(rows[fi]["funding_rate"]))
        else:
            out.append(None)
    return out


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
    metrics["per_symbol_sample_counts"] = per_symbol
    return metrics


def main() -> int:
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
        problems.append("lock rule mismatch")
    if any(lock.get("execution", {}).values()):
        problems.append("lock execution flags not all false")
    agg_files = sum(len(v) for v in manifest["aggtrades"]["symbols"].values())
    fund_files = sum(len(v) for v in manifest["funding"]["symbols"].values())
    if agg_files != 1159 or fund_files != 38:
        problems.append(f"manifest file counts {agg_files}/{fund_files}")

    result = json.loads(RESULT.read_text(encoding="utf-8"))
    if result.get("dataset_fingerprint") != EXPECTED_FP or result.get("prereg_spec_sha256") != EXPECTED_SPEC_SHA:
        problems.append("result provenance mismatch")
    if len(result.get("cells", [])) != 3:
        problems.append("cells != 3")

    t0 = int(datetime.strptime(DAYS[0], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
    bar_times = [t0 + i * BAR_MS for i in range(N)]
    bars_by_symbol: dict[str, list[OHLCVBar]] = {}
    imbal_by_symbol: dict[str, list[float | None]] = {}
    for symbol in SYMBOLS:
        bars, imbal = load_panel(symbol)
        bars_by_symbol[symbol] = bars
        imbal_by_symbol[symbol] = imbal
        print(f"verifier panel {symbol}", flush=True)
    funding_aligned = {s: load_funding_aligned(s, bar_times) for s in SYMBOLS}
    if any(v is None for s in SYMBOLS for v in funding_aligned[s]):
        problems.append("funding missing in verifier")
    signals = own_build_signals(imbal_by_symbol)

    eligible: list[str] = []
    for cell in result.get("cells", []):
        horizon = cell["horizon"]
        expected_id = f"H-OFLOW-CHD-2026-08-R1-h{horizon}"
        if cell["cell_id"] != expected_id:
            problems.append(f"{expected_id}: id mismatch")
        _min_bars, _is_end, oos_start = _window_bounds(N, horizon, oos_frac=0.6)
        oos = window_metrics(
            bars_by_symbol=bars_by_symbol, funding_aligned=funding_aligned, signals=signals,
            horizon=horizon, cost_bps=base_round_trip_cost_bps(), start_idx=oos_start, end_idx=N - 1,
        )
        for key in ("sample_count", "gross_edge_bps", "net_edge_bps", "ci_low_bps", "ci_high_bps"):
            if not close(cell["oos"].get(key), oos.get(key)):
                problems.append(f"{expected_id}.oos.{key}: {cell['oos'].get(key)} != {oos.get(key)}")
        if cell["oos"].get("per_symbol_sample_counts") != oos.get("per_symbol_sample_counts"):
            problems.append(f"{expected_id}: per-symbol mismatch")
        gate = (
            oos.get("ci_low_bps") is not None and oos["ci_low_bps"] >= MIN_CI_LOW
            and oos.get("sample_count", 0) >= MIN_SAMPLES
            and oos.get("net_edge_bps") is not None and oos["net_edge_bps"] > 0
        )
        exp_eligible = gate and horizon == PRIMARY_H
        if cell["research_gate_pass"] != gate or cell["primary_only_eligible"] != exp_eligible:
            problems.append(f"{expected_id}: gate/eligibility mismatch")
        if exp_eligible:
            eligible.append(expected_id)

    expected_outcome = (
        "RESEARCH_GATE_PASS_CERTIFICATION_ELIGIBLE_CANDIDATE"
        if eligible
        else "HONESTLY_REJECTED_CLOSED"
    )
    if result.get("outcome") != expected_outcome:
        problems.append(f"outcome mismatch {result.get('outcome')} != {expected_outcome}")
    if result.get("multiplicity", {}).get("eligible_cells") != eligible:
        problems.append("multiplicity eligible mismatch")
    if result.get("status") != "DISCOVERY_COMPLETE":
        problems.append("status mismatch")
    if "h24" not in "".join(c["cell_id"] for c in result.get("cells", [])):
        problems.append("h24 missing from cells")
    h24_cell = next(c for c in result.get("cells", []) if c["horizon"] == 24)
    if h24_cell["primary_only_eligible"] is not False:
        problems.append("h24 must never be eligible")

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
