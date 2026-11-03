"""R3 candidate research on the redefined R2 window (2023-06-01..2024-03-29).

Loads the staged 4h klines + funding, builds the regime mean-reversion hypothesis grid, and
runs every hypothesis through ``run_threshold_calibration_cell`` with the R2 data layer store as the
spread provider and the certification probe manifest. Results are written to
``data/r3_window/evaluation.json``; no candidate is certified automatically.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.book_ticker_providers import (
    BinanceOfficialBookTickerProvider,
)
from sigforge.layer7_evolution.research.microstructure import (
    MicrostructureStore,
    StoreSpreadProvider,
)
from sigforge.layer7_evolution.research.r2_window import R2_WINDOW_LABEL
from sigforge.layer7_evolution.research.regime_mean_reversion import build_regime_mr_hypotheses
from sigforge.layer7_evolution.research.regime_threshold_calibration import run_threshold_calibration_cell


PANEL = [
    "ADA/USDT", "APT/USDT", "ARB/USDT", "ATOM/USDT", "AVAX/USDT",
    "BCH/USDT", "BNB/USDT", "BTC/USDT", "DOGE/USDT", "DOT/USDT",
    "ETH/USDT", "LINK/USDT", "LTC/USDT", "NEAR/USDT", "OP/USDT",
    "SOL/USDT", "SUI/USDT", "UNI/USDT", "XRP/USDT",
]


def _load_bars(root: Path, symbol: str) -> list[OHLCVBar]:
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


def _load_funding(root: Path, symbol: str) -> list[dict]:
    exchange = symbol.replace("/", "")
    path = root / "funding" / f"{exchange}.csv"
    rows: list[dict] = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ts = row.get("timestamp_utc") or row.get("funding_time_ms")
            rate = row.get("funding_rate")
            if ts is None or rate is None:
                continue
            import datetime

            if ts.isdigit():
                ts_ms = int(ts)
            else:
                ts_ms = int(
                    datetime.datetime.fromisoformat(ts).timestamp() * 1000
                )
            rows.append({"ts_ms": ts_ms, "rate": float(rate)})
    rows.sort(key=lambda r: r["ts_ms"])
    return rows


def _align_funding(bars: list[OHLCVBar], funding: list[dict]) -> list[float | None]:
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


def main() -> int:
    root = Path("data/r3_window")
    bars_by_symbol = {s: _load_bars(root, s) for s in PANEL}
    funding_by_symbol = {
        s: _align_funding(bars_by_symbol[s], _load_funding(root, s))
        for s in PANEL
    }
    n = len(bars_by_symbol[PANEL[0]])
    print("bars per symbol:", n)
    missing = {
        s: sum(1 for x in funding_by_symbol[s] if x is None)
        for s in PANEL
    }
    print("funding None counts:", missing)

    hypotheses = build_regime_mr_hypotheses(
        horizon=6,
        symbols=tuple(PANEL),
        timeframe="4h",
        research_window=R2_WINDOW_LABEL.replace("..", "/"),
    )
    print("hypotheses:", len(hypotheses))

    store = MicrostructureStore("S:/sigforge/r2_l1/r2_l1.db")
    provider = StoreSpreadProvider(store)
    probe = json.loads(
        Path("data/r2_l1_official/evidence/probe_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    snap = json.loads(
        Path("data/r2_l1_official/snapshot/manifest.json").read_text(
            encoding="utf-8"
        )
    )

    results: list[dict] = []
    for h in hypotheses:
        cell = run_threshold_calibration_cell(
            hypothesis=h,
            bars_by_symbol=bars_by_symbol,
            funding_by_symbol=funding_by_symbol,
            bar_hours=4,
            thresholds=(0.035, 0.02),
            base_cost_bps=18.1,
            block_timestamps=24,
            spread_provider=provider,
            probe_manifest=probe,
            probe_manifest_id=probe["manifest_id"],
            l1_snapshot_id=snap["fingerprint"],
        )
        results.append(cell)
        oos = cell["oos"]
        print(
            f"{cell['hypothesis_id']} venue={cell['venue_cost_verified']} "
            f"ci_low={oos.get('ci_low_bps')} samples={oos.get('sample_count')} "
            f"net_edge={oos.get('net_edge_bps')} reasons={cell['certification_reasons']}"
        )

    passed = [
        r
        for r in results
        if r["venue_cost_verified"]
        and r["oos"].get("ci_low_bps") is not None
        and r["oos"]["ci_low_bps"] >= 22.0
        and r["oos"].get("sample_count", 0) >= 50
        and (r["oos"].get("net_edge_bps") or 0) > 0
        and "MULTIPLICITY_CORRECTION_REQUIRED"
        not in (r.get("governance", {}).get("multiplicity", {}).get("correction_required") and [])
    ]
    out = {
        "window": R2_WINDOW_LABEL,
        "bars_per_symbol": n,
        "hypotheses_evaluated": len(results),
        "certification_gate_passed": [r["hypothesis_id"] for r in passed],
        "venue_verified_all": all(r["venue_cost_verified"] for r in results),
        "results": results,
    }
    (root / "evaluation.json").write_text(
        json.dumps(out, indent=2, sort_keys=True), encoding="utf-8"
    )
    print("wrote", root / "evaluation.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
