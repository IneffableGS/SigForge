"""Deribit DVOL (30-day implied volatility index, BTC / ETH) hourly candles (OI-36).

Public endpoint ``public/get_volatility_index_data`` (no key; verified
2026-10-26). Research-only: a market-implied benchmark for the HAR realized-vol
model and a volatility-regime input to study; nothing feeds a live decision.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

URL = "https://www.deribit.com/api/v2/public/get_volatility_index_data"
CURRENCIES = ("BTC", "ETH")
RESOLUTION_S = 3600
DB_PATH = Path("deribit") / "dvol.db"
_HOUR_MS = 3_600_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS dvol_1h (
    currency TEXT NOT NULL, ts_ms INTEGER NOT NULL,
    open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
    PRIMARY KEY (currency, ts_ms)
);
"""


class DvolStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as conn:
            conn.executescript(_SCHEMA)

    def last_ts(self, currency: str) -> int | None:
        with sqlite3.connect(self.path) as conn:
            return conn.execute("SELECT MAX(ts_ms) FROM dvol_1h WHERE currency=?", (currency,)).fetchone()[0]

    def upsert(self, currency: str, candles: Iterable[list]) -> int:
        rows = [(currency, int(c[0]), float(c[1]), float(c[2]), float(c[3]), float(c[4])) for c in candles]
        with sqlite3.connect(self.path) as conn:
            conn.executemany("INSERT OR REPLACE INTO dvol_1h VALUES (?, ?, ?, ?, ?, ?)", rows)
        return len(rows)


def closed_candles(candles: Iterable[list], now_ms: int) -> list[list]:
    """Only hours that have ended (the current hour's candle is still moving)."""
    return [c for c in candles if int(c[0]) + _HOUR_MS <= now_ms]


def sync(store: DvolStore, *, get: Callable[[dict], dict], backfill_days: int = 365,
         now: datetime | None = None, currencies: Iterable[str] = CURRENCIES) -> dict[str, Any]:
    now_ms = int((now or datetime.now(timezone.utc)).timestamp() * 1000)
    report: dict[str, Any] = {"rows": {}, "errors": []}
    for cur in currencies:
        last = store.last_ts(cur)
        start = (last + _HOUR_MS) if last is not None else now_ms - backfill_days * 86_400_000
        end, written, pages = now_ms, 0, 0
        try:
            # The endpoint returns the newest points first in pages; walk back with continuation.
            while end > start and pages < 50:
                result = get({"currency": cur, "start_timestamp": start, "end_timestamp": end,
                              "resolution": RESOLUTION_S})["result"]
                data = result.get("data") or []
                written += store.upsert(cur, closed_candles(data, now_ms))
                pages += 1
                cont = result.get("continuation")
                if not cont or not data:
                    break
                end = int(cont)
            report["rows"][cur] = written
        except Exception as exc:  # noqa: BLE001 - one currency failing must not stop the other
            report["errors"].append(f"{cur}: {type(exc).__name__}: {exc}"[:300])
    return report
