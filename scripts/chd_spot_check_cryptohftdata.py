"""Live source-to-canonical spot check (fixed samples, no mock data)."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.research_data.cryptohftdata import CryptoHFTDataSource

SAMPLE_SYMBOLS = ("BTCUSDT", "SOLUSDT", "XRPUSDT")


def read_bars(root: Path, exchange: str) -> list[dict[str, float | int]]:
    with (root / f"{exchange}-klines-4h.csv").open(newline="", encoding="utf-8") as f:
        return [
            {
                "timestamp": int(r["timestamp"]),
                "open": float(r["open"]),
                "high": float(r["high"]),
                "low": float(r["low"]),
                "close": float(r["close"]),
                "volume": float(r["volume"]),
            }
            for r in csv.DictReader(f)
        ]


def read_funding(root: Path, exchange: str) -> list[dict[str, float | int]]:
    with (root / "funding" / f"{exchange}.csv").open(newline="", encoding="utf-8") as f:
        return [
            {"timestamp": int(r["funding_time_ms"]), "rate": float(r["funding_rate"])}
            for r in csv.DictReader(f)
        ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="data/cryptohftdata_window")
    parser.add_argument("--transport", default="auto", choices=("auto", "api", "s3"))
    args = parser.parse_args()
    root = Path(args.root)
    source = CryptoHFTDataSource(transport=args.transport)
    checks: list[dict[str, object]] = []
    problems: list[str] = []
    for exchange in SAMPLE_SYMBOLS:
        bars = read_bars(root, exchange)
        funding = read_funding(root, exchange)
        sample_bars = [bars[0], bars[len(bars) // 2], bars[-1]]
        live = source.fetch_candles(
            exchange,
            start_ms=int(sample_bars[0]["timestamp"]),
            end_ms=int(sample_bars[-1]["timestamp"]),
            exchange="binance_futures",
            interval="4h",
        )
        live_by_ts = {int(row.open_time): row for row in live.itertuples(index=False)}
        for bar in sample_bars:
            ts = int(bar["timestamp"])
            row = live_by_ts.get(ts)
            if row is None:
                problems.append(f"{exchange}: live candle missing at {ts}")
                continue
            expected = (
                float(bar["open"]),
                float(bar["high"]),
                float(bar["low"]),
                float(bar["close"]),
                float(bar["volume"]),
            )
            actual = (
                float(row.open),
                float(row.high),
                float(row.low),
                float(row.close),
                float(row.base_volume),
            )
            ok = expected == actual
            checks.append(
                {
                    "kind": "candle",
                    "exchange": exchange,
                    "timestamp_ms": ts,
                    "ok": ok,
                    "values": dict(zip(("open", "high", "low", "close", "volume"), actual)),
                }
            )
            if not ok:
                problems.append(f"{exchange}: candle mismatch at {ts}")

        aligned_idx = 0
        for bar in sample_bars:
            ts = int(bar["timestamp"])
            while aligned_idx + 1 < len(funding) and int(funding[aligned_idx + 1]["timestamp"]) <= ts:
                aligned_idx += 1
            selected = funding[aligned_idx]
            if int(selected["timestamp"]) > ts:
                problems.append(f"{exchange}: causal spot check selected future funding at {ts}")
                continue
            object_key, live_ts, live_rate = source.fetch_funding_boundary(
                exchange, boundary_ms=int(selected["timestamp"]), exchange="binance_futures"
            )
            ok = live_ts == int(selected["timestamp"]) and live_rate == float(selected["rate"])
            checks.append(
                {
                    "kind": "funding",
                    "exchange": exchange,
                    "bar_timestamp_ms": ts,
                    "source_object": object_key,
                    "timestamp_ms": live_ts,
                    "ok": ok,
                }
            )
            if not ok:
                problems.append(f"{exchange}: funding mismatch at {selected['timestamp']}")

    report = {
        "harness": __file__,
        "source": "cryptohftdata_live_api",
        "transport": source.transport,
        "sample_symbols": list(SAMPLE_SYMBOLS),
        "checks": checks,
        "problems": problems,
        "verdict": "PASS" if not problems else "FAIL",
        "ran_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    out = Path("docs/audits/2026-08-27-cryptohftdata-independent-verification")
    out.mkdir(parents=True, exist_ok=True)
    (out / "spot_check_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
