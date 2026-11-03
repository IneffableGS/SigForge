"""Data-completion infrastructure: historical level-1 book ingestion + spread provider.

Real L1/orderbook/trade-tick data is currently DATA_INSUFFICIENT (stores empty).
This module provides validated ingestion, storage and provenance so real data
can be loaded later; until then SpreadProvider returns UNKNOWN (None) and cost
stays fail-closed. No proxy spread is ever manufactured.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

from sigforge.layer7_evolution.alpha.tca_record import SpreadProvider


class MicrostructureStore:
    """Validated L1 snapshot storage (best bid/ask + spread bps + provenance)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = str(db_path)
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS l1_snapshots (
                    symbol TEXT NOT NULL,
                    ts_ms INTEGER NOT NULL,
                    best_bid REAL NOT NULL,
                    best_ask REAL NOT NULL,
                    spread_bps REAL NOT NULL,
                    source TEXT NOT NULL,
                    PRIMARY KEY (symbol, ts_ms)
                );
                CREATE INDEX IF NOT EXISTS idx_l1_lookup
                    ON l1_snapshots(symbol, ts_ms);
                """
            )

    def validate_row(self, row: dict[str, Any]) -> tuple[bool, str]:
        try:
            bid = Decimal(str(row["best_bid"]))
            ask = Decimal(str(row["best_ask"]))
            int(row["ts_ms"])
            symbol = str(row["symbol"])
            source = str(row.get("source", "unknown"))
        except (KeyError, ValueError, TypeError):
            return False, "MALFORMED_ROW"
        if not symbol or not source:
            return False, "MISSING_SYMBOL_OR_SOURCE"
        if bid <= 0 or ask <= 0 or ask <= bid:
            return False, "INVALID_BID_ASK"
        spread_bps = (ask - bid) / bid * 10000
        if spread_bps <= 0:
            return False, "INVALID_SPREAD"
        return True, ""

    def ingest(self, rows: Iterable[dict[str, Any]]) -> tuple[int, list[str]]:
        inserted = 0
        rejected: list[str] = []
        with sqlite3.connect(self._path) as conn:
            for row in rows:
                ok, reason = self.validate_row(row)
                if not ok:
                    rejected.append(reason)
                    continue
                bid = Decimal(str(row["best_bid"]))
                ask = Decimal(str(row["best_ask"]))
                spread_bps = (ask - bid) / bid * 10000
                conn.execute(
                    """
                    INSERT OR REPLACE INTO l1_snapshots
                    (symbol, ts_ms, best_bid, best_ask, spread_bps, source)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(row["symbol"]),
                        int(row["ts_ms"]),
                        float(bid),
                        float(ask),
                        float(spread_bps),
                        str(row.get("source", "unknown")),
                    ),
                )
                inserted += 1
        return inserted, rejected

    def latest_spread_bps(self, *, symbol: str, ts_ms: int) -> Decimal | None:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                """
                SELECT spread_bps FROM l1_snapshots
                WHERE symbol = ? AND ts_ms <= ?
                ORDER BY ts_ms DESC LIMIT 1
                """,
                (symbol, ts_ms),
            ).fetchone()
        return Decimal(str(row[0])) if row else None

    def latest_l1_row(
        self, *, symbol: str, ts_ms: int
    ) -> dict[str, Any] | None:
        """Latest real quote at or before ts_ms (None = UNKNOWN).

        Read-only alignment lookup used for probe evidence; returns the matched
        timestamp, spread and both sides of the quote so governance can audit
        staleness. Never synthesizes a quote.
        """
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                """
                SELECT ts_ms, best_bid, best_ask, spread_bps, source
                FROM l1_snapshots
                WHERE symbol = ? AND ts_ms <= ?
                ORDER BY ts_ms DESC LIMIT 1
                """,
                (symbol, ts_ms),
            ).fetchone()
        if row is None:
            return None
        return {
            "ts_ms": int(row[0]),
            "best_bid": Decimal(str(row[1])),
            "best_ask": Decimal(str(row[2])),
            "spread_bps": Decimal(str(row[3])),
            "source": str(row[4]),
        }

    def count(self) -> int:
        with sqlite3.connect(self._path) as conn:
            return int(conn.execute("SELECT COUNT(*) FROM l1_snapshots").fetchone()[0])


class StoreSpreadProvider(SpreadProvider):
    """Reads real spread from the L1 store; None (UNKNOWN) when absent."""

    def __init__(self, store: MicrostructureStore) -> None:
        self._store = store

    def spread_bps(self, *, symbol: str, ts_ms: int) -> Decimal | None:
        return self._store.latest_spread_bps(symbol=symbol, ts_ms=ts_ms)


def extend_funding_history(
    symbol: str,
    *,
    start_ms: int,
    end_ms: int,
    cache_dir: str | Path,
) -> dict[str, Any]:
    """Append real funding history for a symbol (Binance FAPI, read-only)."""
    from sigforge.layer7_evolution.alpha.acquisition import fetch_binance_funding
    from pathlib import Path as P

    import pandas as pd

    exchange_symbol = symbol.replace("/", "")
    rows = fetch_binance_funding(exchange_symbol, start_ms=start_ms, end_ms=end_ms)
    if not rows:
        return {"symbol": symbol, "appended": 0}
    cache_dir = P(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f"{exchange_symbol}.csv"
    df = pd.DataFrame(rows)
    if target.exists():
        existing = pd.read_csv(target)
        df = pd.concat([existing, df], ignore_index=True)
        df = df.drop_duplicates(subset=["funding_time_ms"], keep="last")
        df = df.sort_values("funding_time_ms")
    df.to_csv(target, index=False)
    manifest_path = cache_dir / "manifest.json"
    manifest: dict[str, Any] = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest[exchange_symbol] = {
        "source": "binance_fapi_fundingRate",
        "first": str(df["timestamp_utc"].min()),
        "last": str(df["timestamp_utc"].max()),
        "rows": int(len(df)),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return {"symbol": symbol, "appended": len(rows), "rows": int(len(df))}
