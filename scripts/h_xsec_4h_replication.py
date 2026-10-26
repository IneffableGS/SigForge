"""H-XSEC-4H-k24-h24 INDEPENDENT replication (Phase 2).

Independence scope (must NOT import scripts/h_xsec_4h_discovery.py):
  - own CSV loading
  - own common-grid construction
  - own cross-sectional ranking (pandas rank, lexicographic tie-break)
  - own funding alignment
  - own direct gross-return cross-check (entry t+1 open, exit t+1+horizon close)

Reused frozen canonical components (unchanged):
  - evaluate_signal_array (t+1 open in / t+1+horizon close out)
  - _window_bounds (60/40 + purge + embargo)
  - _pool_metrics and time_block_bootstrap_mean_ci (block 24, seed 0, 2000)
  - base_round_trip_cost_bps (18.1) + funding_bps_per_bar

No first-round result is used to choose parameters (k/h/top_n are frozen in the
pre-registration). First-round results are loaded ONLY for the final comparison.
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
import pandas as pd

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


HYPOTHESIS_ID = "H-XSEC-4H"
CELL_ID = "H-XSEC-4H-k24-h24"
K = 24
HORIZON = 24
TOP_N = 3
BLOCK_TIMESTAMPS = 24
FROZEN_DATASET_FINGERPRINT = (
    "1a2d41e47d4a3a3233aa0b282093cd5d89f3ebf3605219c1d29e3d811cfb1822"
)

SYMBOLS = [
    "ADA/USDT", "APT/USDT", "ARB/USDT", "ATOM/USDT", "AVAX/USDT",
    "BCH/USDT", "BNB/USDT", "BTC/USDT", "DOGE/USDT", "DOT/USDT",
    "ETH/USDT", "LINK/USDT", "LTC/USDT", "NEAR/USDT", "OP/USDT",
    "SOL/USDT", "SUI/USDT", "UNI/USDT", "XRP/USDT",
]

DATA_ROOT = Path("data/r3_window")
FIRST_RESULTS = Path(
    "docs/audits/2026-08-27-h-xsec-official-evidence/discovery_results.json"
)
EVIDENCE_OUT = Path(
    "docs/audits/2026-08-27-h-xsec-official-evidence/replication_result.json"
)


def load_klines(root: Path, symbol: str) -> list[OHLCVBar]:
    """Independent reader: same files, own parsing."""
    path = root / f"{symbol.replace('/', '')}-klines-4h.csv"
    bars: list[OHLCVBar] = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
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


def load_funding_rows(root: Path, symbol: str) -> list[tuple[int, float]]:
    path = root / "funding" / f"{symbol.replace('/', '')}.csv"
    rows: list[tuple[int, float]] = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ts = row.get("timestamp_utc") or row.get("funding_time_ms")
            rate = row.get("funding_rate")
            if ts is None or rate is None:
                continue
            if str(ts).isdigit():
                ts_ms = int(ts)
            else:
                ts_ms = int(datetime.datetime.fromisoformat(ts).timestamp() * 1000)
            rows.append((ts_ms, float(rate)))
    rows.sort(key=lambda r: r[0])
    return rows


def common_grid_independent(
    bars_by_symbol: dict[str, list[OHLCVBar]],
) -> tuple[list[int], dict[str, list[OHLCVBar]]]:
    """Independent intersection construction."""
    timestamps: set[int] | None = None
    for symbol in SYMBOLS:
        ts = {b.timestamp for b in bars_by_symbol[symbol]}
        timestamps = ts if timestamps is None else (timestamps & ts)
    assert timestamps is not None
    grid = sorted(timestamps)
    grid_set = set(grid)
    aligned: dict[str, list[OHLCVBar]] = {}
    for symbol in SYMBOLS:
        aligned[symbol] = [b for b in bars_by_symbol[symbol] if b.timestamp in grid_set]
    return grid, aligned


def align_funding_independent(
    bars: Sequence[OHLCVBar],
    funding: Sequence[tuple[int, float]],
) -> list[float | None]:
    """Independent latest-rate alignment (ts <= bar timestamp)."""
    out: list[float | None] = []
    idx = 0
    for bar in bars:
        while idx + 1 < len(funding) and funding[idx + 1][0] <= bar.timestamp:
            idx += 1
        if funding and funding[idx][0] <= bar.timestamp:
            out.append(funding[idx][1])
        else:
            out.append(None)
    return out


def build_signals_independent(
    aligned: dict[str, list[OHLCVBar]],
    *,
    k: int,
    top_n: int = TOP_N,
) -> dict[str, list[int]]:
    """Independent ranking via pandas rank (lexicographic tie-break)."""
    n = len(aligned[SYMBOLS[0]])
    frame = pd.DataFrame(
        {s: [b.close for b in aligned[s]] for s in SYMBOLS}
    )
    # trailing k-bar return: ret[t] = close[t]/close[t-k] - 1 (causal).
    rets = frame / frame.shift(k) - 1.0
    signals: dict[str, list[int]] = {s: [0] * n for s in SYMBOLS}
    for t in range(k, n):
        row = rets.iloc[t]
        if row.notna().sum() < 2 * top_n:
            continue
        # rank ascending; ties broken by symbol lexicographic order because the
        # frame columns are sorted lexicographically.
        ranks = row.rank(method="first", ascending=True)
        for symbol in SYMBOLS:
            r = int(ranks[symbol])
            if r <= top_n:
                signals[symbol][t] = -1
            elif r > len(SYMBOLS) - top_n:
                signals[symbol][t] = +1
    return signals


def direct_gross_mean(
    aligned: dict[str, list[OHLCVBar]],
    signals: dict[str, list[int]],
    *,
    horizon: int,
    start_idx: int,
    end_idx: int,
) -> float:
    """Independent gross-return cross-check (same semantics, own code)."""
    n = len(aligned[SYMBOLS[0]])
    last = min(end_idx, n - horizon - 2)
    gross: list[float] = []
    for symbol in SYMBOLS:
        bars = aligned[symbol]
        for t in range(start_idx, last + 1, horizon):
            target = signals[symbol][t]
            if target not in (-1, 1):
                continue
            entry = bars[t + 1].open
            exit_price = bars[t + 1 + horizon].close
            if entry <= 0 or exit_price <= 0:
                continue
            ret = (
                (exit_price - entry) / entry
                if target == 1
                else (entry - exit_price) / entry
            )
            gross.append(ret * 10000.0)
    return float(np.mean(gross)) if gross else float("nan")


def run_replication(
    *,
    k: int = K,
    horizon: int = HORIZON,
) -> dict[str, Any]:
    bars_by_symbol = {s: load_klines(DATA_ROOT, s) for s in SYMBOLS}
    funding_raw = {s: load_funding_rows(DATA_ROOT, s) for s in SYMBOLS}
    grid, aligned = common_grid_independent(bars_by_symbol)
    funding_aligned = {
        s: align_funding_independent(aligned[s], funding_raw[s]) for s in SYMBOLS
    }
    signals = build_signals_independent(aligned, k=k, top_n=TOP_N)

    n = len(grid)
    min_bars, is_end, oos_start = _window_bounds(n, horizon, oos_frac=0.6)
    cost_bps = base_round_trip_cost_bps()

    def _window(start: int, end: int) -> dict[str, Any]:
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
                start_idx=start,
                sampling_interval=horizon,
                end_idx=end,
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
        metrics["mean_funding_bps"] = mean_funding
        metrics["total_cost_bps"] = (
            cost_bps + mean_funding if mean_funding is not None else None
        )
        return metrics

    is_metrics = _window(min_bars, is_end)
    oos_metrics = _window(oos_start, n - 1)
    direct_gross = direct_gross_mean(
        aligned, signals, horizon=horizon, start_idx=oos_start, end_idx=n - 1
    )
    return {
        "cell_id": CELL_ID,
        "k": k,
        "top_n": TOP_N,
        "holding_horizon": horizon,
        "common_grid_bars": len(grid),
        "dataset_fingerprint": _dataset_fingerprint_manifest(),
        "in_sample": is_metrics,
        "oos": oos_metrics,
        "direct_gross_oos_bps": direct_gross,
        "window_split": {
            "min_bars": min_bars,
            "is_end": is_end,
            "oos_start": oos_start,
        },
        "provenance": {
            "script": "scripts/h_xsec_4h_replication.py",
            "git_head": _git_head(),
            "independent_of": "scripts/h_xsec_4h_discovery.py",
            "reused_canonical": [
                "evaluate_signal_array",
                "_window_bounds",
                "_pool_metrics",
                "time_block_bootstrap_mean_ci",
                "base_round_trip_cost_bps",
                "funding_bps_per_bar",
            ],
        },
    }


def _dataset_fingerprint_manifest() -> str:
    """Full-panel manifest fingerprint (same frozen shape)."""
    manifest: dict[str, Any] = {
        "dataset": "panel-19x4h-r3-window",
        "timeframe": "4h",
        "symbols": {},
        "funding": {},
    }
    for symbol in SYMBOLS:
        exchange = symbol.replace("/", "")
        path = DATA_ROOT / f"{exchange}-klines-4h.csv"
        with path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        manifest["symbols"][exchange] = {
            "rows": len(rows),
            "first_ts_ms": int(rows[0]["timestamp"]),
            "last_ts_ms": int(rows[-1]["timestamp"]),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        fpath = DATA_ROOT / "funding" / f"{exchange}.csv"
        with fpath.open(newline="", encoding="utf-8") as f:
            n = sum(1 for _ in f) - 1
        manifest["funding"][exchange] = {
            "rows": n,
            "sha256": hashlib.sha256(fpath.read_bytes()).hexdigest(),
        }
    return hashlib.sha256(
        json.dumps(manifest, sort_keys=True).encode("utf-8")
    ).hexdigest()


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


def compare(
    first: dict[str, Any],
    replicated: dict[str, Any],
    *,
    tolerance_bps: float = 1e-6,
) -> dict[str, Any]:
    f_oos = first["oos"]
    r_oos = replicated["oos"]
    f_is = first["in_sample"]
    r_is = replicated["in_sample"]

    fields = [
        ("oos.sample_count", f_oos["sample_count"], r_oos["sample_count"], 0),
        ("oos.long_count", f_oos["long_count"], r_oos["long_count"], 0),
        ("oos.short_count", f_oos["short_count"], r_oos["short_count"], 0),
        ("oos.gross_edge_bps", f_oos["gross_edge_bps"], r_oos["gross_edge_bps"], tolerance_bps),
        ("oos.total_cost_bps", f_oos["total_cost_bps"], r_oos["total_cost_bps"], tolerance_bps),
        ("oos.net_edge_bps", f_oos["net_edge_bps"], r_oos["net_edge_bps"], tolerance_bps),
        ("oos.ci_low_bps", f_oos["ci_low_bps"], r_oos["ci_low_bps"], tolerance_bps),
        ("oos.ci_high_bps", f_oos["ci_high_bps"], r_oos["ci_high_bps"], tolerance_bps),
        ("oos.per_trade_sharpe", f_oos["per_trade_sharpe"], r_oos["per_trade_sharpe"], tolerance_bps),
        ("oos.win_rate", f_oos["win_rate"], r_oos["win_rate"], 1e-9),
        ("oos.long_net_bps", f_oos["long_net_bps"], r_oos["long_net_bps"], tolerance_bps),
        ("oos.short_net_bps", f_oos["short_net_bps"], r_oos["short_net_bps"], tolerance_bps),
        ("in_sample.sample_count", f_is["sample_count"], r_is["sample_count"], 0),
        ("in_sample.net_edge_bps", f_is["net_edge_bps"], r_is["net_edge_bps"], tolerance_bps),
    ]
    deltas = {}
    failures: list[str] = []
    for name, fv, rv, tol in fields:
        delta = None if (fv is None or rv is None) else float(rv) - float(fv)
        ok = (fv is None and rv is None) or (
            fv is not None
            and rv is not None
            and abs(delta) <= tol
        )
        deltas[name] = {"first": fv, "replicated": rv, "delta": delta, "tolerance": tol, "ok": ok}
        if not ok:
            failures.append(name)
    return {
        "comparison": deltas,
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "tolerance_explanation": (
            "deterministic canonical pipeline; edges/CI/total cost expected to "
            f"match within {tolerance_bps} bps; counts expected exact"
        ),
    }


def main() -> int:
    first_all = json.loads(FIRST_RESULTS.read_text(encoding="utf-8"))
    first = next(c for c in first_all["cells"] if c["cell_id"] == CELL_ID)
    replicated = run_replication()
    if replicated["dataset_fingerprint"] != FROZEN_DATASET_FINGERPRINT:
        raise RuntimeError("dataset fingerprint mismatch; do not compare")
    comp = compare(first, replicated)
    out = {
        "hypothesis_id": HYPOTHESIS_ID,
        "cell_id": CELL_ID,
        "fingerprints": {
            "dataset": replicated["dataset_fingerprint"],
            "frozen": FROZEN_DATASET_FINGERPRINT,
            "l1_snapshot": "2228d3245a469e293b5859d715121e76930bff54c2be70925e58c1d062827d60",
            "probe_manifest": "cda1e9110c9eba80b5e23e2f",
        },
        "first_result": {
            "in_sample": first["in_sample"],
            "oos": first["oos"],
        },
        "replicated_result": {
            "in_sample": replicated["in_sample"],
            "oos": replicated["oos"],
        },
        "direct_gross_cross_check_oos_bps": replicated["direct_gross_oos_bps"],
        "delta_and_tolerance": comp["comparison"],
        "reproducibility_verdict": comp["verdict"],
        "reproducibility_failures": comp["failures"],
        "tolerance_explanation": comp["tolerance_explanation"],
        "provenance": replicated["provenance"],
    }
    EVIDENCE_OUT.write_text(
        json.dumps(out, indent=2, sort_keys=True), encoding="utf-8"
    )
    print("verdict:", comp["verdict"], "| failures:", comp["failures"] or "NONE")
    for name, d in comp["comparison"].items():
        print(f"{name:<28} first={d['first']} rep={d['replicated']} delta={d['delta']} ok={d['ok']}")
    print("direct gross cross-check:", replicated["direct_gross_oos_bps"])
    print("wrote", EVIDENCE_OUT)
    return 0 if comp["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
