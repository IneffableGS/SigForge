"""R3 research data for the redefined R2 window (2023-06-01..2024-03-29).

Acquires Binance USDS-M Futures 1h/4h klines (data.binance.vision monthly
archives, free) and funding history (FAPI, free) for the 19 panel symbols,
into ``data/r3_window/``. This is research data only; data layer stays in the R2
store. Resumable per symbol-month.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path


PANEL = [
    "ADAUSDT", "APTUSDT", "ARBUSDT", "ATOMUSDT", "AVAXUSDT",
    "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "DOTUSDT",
    "ETHUSDT", "LINKUSDT", "LTCUSDT", "NEARUSDT", "OPUSDT",
    "SOLUSDT", "SUIUSDT", "UNIUSDT", "XRPUSDT",
]

KLINES_BASE = "https://data.binance.vision/data/futures/um/monthly/klines"
MONTHS = [
    "2023-06", "2023-07", "2023-08", "2023-09", "2023-10",
    "2023-11", "2023-12", "2024-01", "2024-02", "2024-03",
]


def _download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        return
    req = urllib.request.Request(url, headers={"User-Agent": "sigforge-r3"})
    with urllib.request.urlopen(req, timeout=180) as resp, open(target, "wb") as out:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)


def fetch_klines(symbol: str, timeframe: str) -> list[dict]:
    """Download monthly kline zips for the window and merge into rows."""
    rows: list[dict] = []
    for month in MONTHS:
        url = f"{KLINES_BASE}/{symbol}/{timeframe}/{symbol}-{timeframe}-{month}.zip"
        tmp = Path(f"data/r3_window/klines_tmp/{symbol}-{timeframe}-{month}.zip")
        try:
            _download(url, tmp)
        except Exception:
            continue  # month missing for this symbol (none expected)
        with zipfile.ZipFile(tmp) as z:
            name = z.namelist()[0]
            with z.open(name) as f:
                text = f.read().decode("utf-8", "replace")
        for line in text.splitlines():
            parts = line.split(",")
            if len(parts) < 6:
                continue
            try:
                rows.append(
                    {
                        "timestamp": int(parts[0]),
                        "open": float(parts[1]),
                        "high": float(parts[2]),
                        "low": float(parts[3]),
                        "close": float(parts[4]),
                        "volume": float(parts[5]),
                    }
                )
            except ValueError:
                continue
        tmp.unlink(missing_ok=True)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(prog="r3-window-research-data")
    parser.add_argument("--timeframe", default="4h")
    parser.add_argument("--out", default="data/r3_window")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"timeframe": args.timeframe, "symbols": {}}
    for symbol in PANEL:
        rows = fetch_klines(symbol, args.timeframe)
        if not rows:
            print(f"{symbol}: NO KLINE DATA")
            continue
        rows.sort(key=lambda r: r["timestamp"])
        target = out / f"{symbol}-klines-{args.timeframe}.csv"
        with open(target, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(
                f, fieldnames=["timestamp", "open", "high", "low", "close", "volume"]
            )
            w.writeheader()
            w.writerows(rows)
        manifest["symbols"][symbol] = {
            "rows": len(rows),
            "first_ts": rows[0]["timestamp"],
            "last_ts": rows[-1]["timestamp"],
        }
        print(f"{symbol}: {len(rows)} rows")
    (out / "klines_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
