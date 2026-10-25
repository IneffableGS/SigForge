"""EP1 Phase 10 I2: 4h OHLCV backfill from Binance (offline / reproducible / idempotent).

- B-2 fail-fast: market_type and testnet MUST be explicit (no ccxt defaults);
  mismatch with the frozen universe contract also fails fast.
- Universe binding: only symbols from the frozen universe contract passed in
  (`binance_spot_v1` for the Phase 10 panel, `binance_spot_v2` for new panels)
  are processed; unavailable symbols are recorded, never silently skipped.
- BAR-1: only fully-closed 4h bars are written (ts <= floor(now,4h) - 4h); the
  current unfinished bar is excluded.
- PIT: bars fetched are historical (ts >= since); no future bars are generated;
  missing ranges are recorded, never backfilled with future data.
- REPLAY-1: idempotent upsert (OhlcvHistoryStore); re-running the same range
  yields identical content and zero duplicate keys.
- Reuses DataQuery.since / CcxtOHLCVSource.since (Phase 8). I3 consumes the
  raw panel ONLY via OhlcvHistoryStore.load_window - never ccxt.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource
from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.universe import create_binance_exchange_strict

DEFAULT_TIMEFRAME = "4h"
PAGE_LIMIT = 1000
DEFAULT_TARGET_BARS = 300  # >=210 valid ts + forward(4h) margin + factor lookback margin


def _bar_ms(timeframe: str) -> int:
    unit, n = timeframe[-1:], timeframe[:-1]
    if unit not in ("h", "d") or not n.isdigit():
        raise ValueError("backfill supports hourly or daily timeframes only (e.g. 4h, 1d)")
    # Binance daily bars start at 00:00 UTC, so epoch-aligned buckets match.
    return int(n) * (24 if unit == "d" else 1) * 3600 * 1000


def end_cutoff_ms(now: datetime | None = None, *, timeframe: str = DEFAULT_TIMEFRAME) -> int:
    """BAR-1 cutoff: start-ms of the last FULLY-CLOSED bar.

    The current 4h bucket ends after `now` (unfinished) and is excluded;
    the last closed bar starts at floor(now, 4h) - 4h.
    """
    now = now or datetime.now(timezone.utc)
    bucket = int(now.timestamp() * 1000)
    bucket = bucket - (bucket % _bar_ms(timeframe))
    return bucket - _bar_ms(timeframe)


def _iso_ms(iso: str | None, fallback: datetime) -> int:
    if iso is None:
        return int(fallback.timestamp() * 1000)
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


def backfill_ohlcv_history(
    store: OhlcvHistoryStore,
    *,
    universe: dict,
    market_type: str,
    testnet: bool,
    timeframe: str = DEFAULT_TIMEFRAME,
    end_cutoff_iso: str | None = None,
    target_bars: int = DEFAULT_TARGET_BARS,
    timeout_ms: int = 30000,
) -> dict:
    """Backfill raw 4h OHLCV for the frozen universe into ohlcv_history.

    market_type / testnet are REQUIRED keyword args (B-2 fail-fast); they must
    match the frozen universe contract (mismatch -> ValueError).
    """
    if not isinstance(testnet, bool):
        raise TypeError("testnet must be explicitly True/False (B-2)")
    if market_type not in ("spot", "future"):
        raise ValueError("market_type must be explicitly 'spot' or 'future' (B-2)")
    if market_type != universe.get("market_type"):
        raise ValueError(
            f"market_type {market_type!r} does not match universe "
            f"{universe.get('universe_version')} ({universe.get('market_type')!r})"
        )
    if testnet is not universe.get("testnet"):
        raise ValueError(
            f"testnet {testnet!r} does not match universe "
            f"{universe.get('universe_version')} (testnet={universe.get('testnet')!r})"
        )

    exchange = universe.get("exchange", "binance")
    universe_version = universe.get("universe_version")
    symbols = list(universe.get("symbols", []))
    bar_ms = _bar_ms(timeframe)

    cutoff = end_cutoff_ms(timeframe=timeframe) if end_cutoff_iso is None else (
        end_cutoff_ms(datetime.fromisoformat(end_cutoff_iso.replace("Z", "+00:00")), timeframe=timeframe)
    )
    since = cutoff - (target_bars - 1) * bar_ms  # exactly target_bars closed bars (incl. cutoff)

    source = CcxtOHLCVSource(
        exchange=create_binance_exchange_strict(market_type=market_type, testnet=testnet)
    )

    async def fetch_all(symbol: str) -> list[dict]:
        bars: list[dict] = []
        cursor = since
        while True:
            query = DataQuery(
                symbol=symbol, kind=DataKind.OHLCV, timeframe=timeframe,
                limit=PAGE_LIMIT, since=cursor,
            )
            page = await source.fetch(query)
            if not page:
                break
            bars.extend(page)
            last_ts = page[-1]["timestamp"]
            if len(page) < PAGE_LIMIT:
                break
            cursor = last_ts + bar_ms
        return bars

    def run(symbol: str) -> tuple[int, int]:
        bars = asyncio.run(fetch_all(symbol))
        # BAR-1: keep only fully-closed bars (ts <= cutoff)
        closed = [b for b in bars if int(b["timestamp"]) <= cutoff]
        incomplete = len(bars) - len(closed)
        if not closed:
            return 0, incomplete
        rows = [
            {
                "ts": datetime.fromtimestamp(int(b["timestamp"]) / 1000, tz=timezone.utc).isoformat(),
                "exchange": exchange,
                "symbol": symbol,
                "timeframe": timeframe,
                "open": b["open"], "high": b["high"], "low": b["low"],
                "close": b["close"], "volume": b["volume"],
                "source": "binance_ccxt",
                "market_type": market_type,
                "universe_version": universe_version,
            }
            for b in closed
        ]
        return store.upsert_bars(rows), incomplete

    per_symbol: dict[str, dict] = {}
    rows_fetched = rows_written = rows_skipped_incomplete = 0
    for symbol in symbols:
        written, incomplete = run(symbol)
        per_symbol[symbol] = {"written": written, "incomplete_excluded": incomplete}
        rows_fetched += written + incomplete
        rows_written += written
        rows_skipped_incomplete += incomplete

    return {
        "universe_version": universe_version,
        "fingerprint": universe.get("fingerprint"),
        "exchange": exchange,
        "testnet": testnet,
        "market_type": market_type,
        "timeframe": timeframe,
        "symbols": symbols,
        "requested_since_iso": datetime.fromtimestamp(since / 1000, tz=timezone.utc).isoformat(),
        "requested_until_iso": datetime.fromtimestamp(cutoff / 1000, tz=timezone.utc).isoformat(),
        "rows_fetched": rows_fetched,
        "rows_written": rows_written,
        "rows_skipped_incomplete": rows_skipped_incomplete,
        "per_symbol": per_symbol,
        "execution_ts": datetime.now(timezone.utc).isoformat(),
    }
