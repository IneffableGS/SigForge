"""Build the canonical CryptoHFTData research dataset (incremental, fail-closed).

Example (no-key default, bounded real-data run for E2E):
    python scripts/chd_build_canonical.py \
        --window-start 2026-08-20T00:00:00Z --window-end 2026-08-26T20:00:00Z \
        --dest data/cryptohftdata_window

Example (full modern window):
    python scripts/chd_build_canonical.py --dest data/cryptohftdata_window

Raw provenance is cached under <dest>/raw and is resumable. Canonical CSVs,
manifest.json and fingerprint.txt are written only after full validation.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from sigforge.research_data.canonical import (
    SYMBOLS_19,
    bars_from_frame,
    build_common_grid,
    write_canonical_dataset,
)
from sigforge.research_data.cryptohftdata import (
    CANDLE_INTERVAL,
    CryptoHFTDataSource,
)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--window-start", default="2026-04-25T00:00:00Z")
    p.add_argument("--window-end", default="2026-08-26T20:00:00Z")
    p.add_argument("--exchange", default="binance_futures")
    p.add_argument("--interval", default=CANDLE_INTERVAL)
    p.add_argument("--funding-hours", default="0,8,16")
    p.add_argument("--dest", default="data/cryptohftdata_window")
    p.add_argument("--transport", default="auto", choices=("auto", "api", "s3"))
    p.add_argument("--limit-symbols", type=int, default=None)
    p.add_argument("--force-rebuild", action="store_true")
    p.add_argument(
        "--candles-only",
        action="store_true",
        help="fetch/cache candles only and report coverage; no canonical output",
    )
    p.add_argument("--api-key", default=None)
    return p.parse_args()


def parse_dt(value: str) -> datetime:
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    return datetime.fromisoformat(text).astimezone(timezone.utc)


def main() -> int:
    args = parse_args()
    start_dt = parse_dt(args.window_start)
    end_dt = parse_dt(args.window_end)
    start_ms = int(start_dt.timestamp() * 1000)
    end_ms = int(end_dt.timestamp() * 1000)
    if end_ms <= start_ms:
        raise SystemExit("window end must be after window start")
    hours = tuple(sorted(int(h) for h in args.funding_hours.split(",") if h))
    symbols = SYMBOLS_19 if not args.limit_symbols else SYMBOLS_19[: args.limit_symbols]
    dest = Path(args.dest)
    api_key = args.api_key if args.api_key is not None else os.environ.get("CRYPTOHFTDATA_API_KEY")
    source = CryptoHFTDataSource(api_key=api_key, transport=args.transport)
    print(
        f"window={start_dt.isoformat()}..{end_dt.isoformat()} "
        f"symbols={len(symbols)} transport={source.transport} dest={dest}"
    )

    raw_candles = dest / "raw" / "candles"
    raw_funding = dest / "raw" / "funding"
    raw_candles.mkdir(parents=True, exist_ok=True)
    raw_funding.mkdir(parents=True, exist_ok=True)

    bars_by_symbol: dict[str, list] = {}
    funding_by_symbol: dict[str, list[tuple[int, float]]] = {}
    per_symbol: dict[str, dict] = {}
    t0 = time.time()
    for symbol in symbols:
        exchange = f"{symbol}USDT"
        # -- candles (manifest-based, cached) -------------------------------
        candle_cache = raw_candles / (
            f"{exchange}-4h-{start_dt:%Y%m%d}-{end_dt:%Y%m%d}.parquet"
        )
        if candle_cache.exists() and not args.force_rebuild:
            frame = pd.read_parquet(candle_cache)
            print(f"{exchange}: candles from cache ({len(frame)} rows)")
        else:
            frame = source.fetch_candles(
                exchange, start_ms=start_ms, end_ms=end_ms, exchange=args.exchange
            )
            frame.to_parquet(candle_cache, index=False)
            print(f"{exchange}: candles fetched ({len(frame)} rows)")
        bars_by_symbol[symbol] = bars_from_frame(frame)

        # -- funding (per-month boundary hours, cached) ---------------------
        boundaries = source.funding_boundaries(start_ms, end_ms, hours=hours)
        by_month: dict[str, list[tuple[int, float]]] = {}
        month_keys = sorted({f"{d.year:04d}-{d.month:02d}" for d, _, _ in boundaries})
        for month in month_keys:
            cache = raw_funding / f"{exchange}-{month}.parquet"
            if cache.exists() and not args.force_rebuild:
                frame_f = pd.read_parquet(cache)
                by_month[month] = list(
                    zip(
                        frame_f["funding_time_ms"].astype("int64"),
                        frame_f["funding_rate"].astype(float),
                    )
                )
                print(f"{exchange}: funding {month} from cache ({len(by_month[month])} rows)")
            else:
                month_rows: list[tuple[int, float]] = []
                for day, hour, boundary_ms in boundaries:
                    if f"{day.year:04d}-{day.month:02d}" != month:
                        continue
                    month_rows.extend(
                        source.fetch_funding_rows(
                            exchange,
                            start_ms=boundary_ms,
                            end_ms=boundary_ms,
                            exchange=args.exchange,
                            hours=[hour],
                        )
                    )
                df = pd.DataFrame(month_rows, columns=["funding_time_ms", "funding_rate"])
                df = df.sort_values("funding_time_ms").drop_duplicates("funding_time_ms")
                df.to_parquet(cache, index=False)
                by_month[month] = list(zip(df["funding_time_ms"], df["funding_rate"]))
                print(f"{exchange}: funding {month} fetched ({len(month_rows)} rows)")
        merged: dict[int, float] = {}
        for month_rows in by_month.values():
            for ts_ms, rate in month_rows:
                if ts_ms in merged and merged[ts_ms] != rate:
                    raise SystemExit(f"{exchange}: conflicting funding rate at {ts_ms}")
                merged[ts_ms] = rate
        funding_rows = sorted(merged.items())
        funding_by_symbol[symbol] = funding_rows
        per_symbol[symbol] = {
            "bars": len(bars_by_symbol[symbol]),
            "funding_rows": len(funding_rows),
            "candles_cached": candle_cache.exists(),
        }
        print(
            f"{exchange}: bars={len(bars_by_symbol[symbol])} "
            f"funding={len(funding_rows)} elapsed={time.time() - t0:.0f}s"
        )

    if args.candles_only:
        grid_c, _ = build_common_grid(bars_by_symbol, symbols=symbols)
        summary = {
            "mode": "candles-only",
            "window_start_utc": start_dt.isoformat(),
            "window_end_utc": end_dt.isoformat(),
            "symbols": symbols,
            "common_grid_bars": len(grid_c),
            "per_symbol_bars": {s: len(bars_by_symbol[s]) for s in symbols},
            "built_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        (dest / "candles_only_report.json").write_text(
            json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
        )
        print("candles-only common grid bars:", len(grid_c))
        print("wrote", dest / "candles_only_report.json")
        return 0

    grid, aligned = build_common_grid(bars_by_symbol, symbols=symbols)
    print(f"common grid bars: {len(grid)}")
    source_meta = {
        "provider": "cryptohftdata",
        "sdk_version": source._chd.__version__,  # noqa: SLF001
        "exchange": args.exchange,
        "interval": args.interval,
        "funding_hours_utc": list(hours),
        "window_start_utc": start_dt.isoformat(),
        "window_end_utc": end_dt.isoformat(),
        "transport": source.transport,
        "api_key_used": bool(api_key),
    }
    fingerprint = write_canonical_dataset(
        dest,
        grid=grid,
        bars_by_symbol=aligned,
        funding_by_symbol=funding_by_symbol,
        source=source_meta,
        symbols=symbols,
        force=args.force_rebuild,
    )
    report = {
        "window_start_utc": start_dt.isoformat(),
        "window_end_utc": end_dt.isoformat(),
        "symbols": symbols,
        "common_grid_bars": len(grid),
        "per_symbol": per_symbol,
        "fingerprint": fingerprint,
        "source": source_meta,
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    (dest / "build_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print("fingerprint:", fingerprint)
    print("wrote", dest / "build_report.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
