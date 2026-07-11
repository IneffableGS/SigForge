from __future__ import annotations

import json
import sqlite3
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.topics import make_topic

_CACHE_SCHEMA = """
CREATE TABLE IF NOT EXISTS market_data_cache (
    cache_key TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_market_data_cache_expires ON market_data_cache(expires_at);
"""


def cache_key(query: DataQuery) -> str:
    return make_topic(query)


class MarketDataCache:
    """Memory LRU + SQLite persistence for market data payloads."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        ttl_sec: float = 60.0,
        ttl_by_kind: dict[str, float] | None = None,
        max_memory_entries: int = 256,
    ) -> None:
        self._ttl_sec = ttl_sec
        self._ttl_by_kind = {k.lower(): float(v) for k, v in (ttl_by_kind or {}).items()}
        self._max_memory_entries = max_memory_entries
        self._memory: OrderedDict[str, tuple[Any, float]] = OrderedDict()
        self._db_path = Path(db_path) if db_path else None
        if self._db_path:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(self._db_path) as conn:
                conn.executescript(_CACHE_SCHEMA)

    def ttl_for(self, kind: DataKind) -> float:
        return self._ttl_by_kind.get(kind.value, self._ttl_sec)

    def get(self, query: DataQuery) -> Any | None:
        return self.get_by_topic(cache_key(query))

    def get_by_topic(self, topic: str) -> Any | None:
        now = time.time()

        if topic in self._memory:
            payload, expires_at = self._memory[topic]
            if expires_at > now:
                self._memory.move_to_end(topic)
                return payload
            del self._memory[topic]

        if not self._db_path:
            return None

        with sqlite3.connect(self._db_path) as conn:
            row = conn.execute(
                "SELECT payload, expires_at FROM market_data_cache WHERE cache_key = ?",
                (topic,),
            ).fetchone()
        if not row:
            return None
        payload_raw, expires_at = row
        if expires_at <= now:
            return None
        payload = json.loads(payload_raw)
        self._set_memory(topic, payload, expires_at)
        return payload

    def set(self, query: DataQuery, payload: Any) -> None:
        self.set_by_topic(cache_key(query), payload, kind=query.kind)

    def set_by_topic(self, topic: str, payload: Any, *, kind: DataKind) -> None:
        expires_at = time.time() + self.ttl_for(kind)
        self._set_memory(topic, payload, expires_at)
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO market_data_cache (cache_key, payload, expires_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(cache_key) DO UPDATE SET
                        payload = excluded.payload,
                        expires_at = excluded.expires_at
                    """,
                    (topic, json.dumps(payload), expires_at),
                )

    def invalidate(self, kind: DataKind | None = None, symbol: str | None = None) -> None:
        if kind is None and symbol is None:
            self._memory.clear()
            if self._db_path:
                with sqlite3.connect(self._db_path) as conn:
                    conn.execute("DELETE FROM market_data_cache")
            return

        keys = [k for k in self._memory if self._matches_invalidate(k, kind, symbol)]
        for key in keys:
            del self._memory[key]
        self._delete_sqlite_matching(kind, symbol)

    def invalidate_topic(self, topic: str) -> None:
        self._memory.pop(topic, None)
        if self._db_path:
            with sqlite3.connect(self._db_path) as conn:
                conn.execute(
                    "DELETE FROM market_data_cache WHERE cache_key = ?",
                    (topic,),
                )

    @staticmethod
    def _matches_invalidate(key: str, kind: DataKind | None, symbol: str | None) -> bool:
        if not key.startswith("crypto:"):
            return False
        chunks = key.split(":")
        if len(chunks) < 3:
            return False
        if kind is not None and symbol is not None:
            return key.startswith(f"crypto:{kind.value}:{symbol}")
        if kind is not None:
            return key.startswith(f"crypto:{kind.value}:")
        if symbol is not None:
            return chunks[2] == symbol
        return False

    def _delete_sqlite_matching(self, kind: DataKind | None, symbol: str | None) -> None:
        if not self._db_path:
            return
        with sqlite3.connect(self._db_path) as conn:
            if kind is not None and symbol is not None:
                conn.execute(
                    "DELETE FROM market_data_cache WHERE cache_key LIKE ?",
                    (f"crypto:{kind.value}:{symbol}%",),
                )
            elif kind is not None:
                conn.execute(
                    "DELETE FROM market_data_cache WHERE cache_key LIKE ?",
                    (f"crypto:{kind.value}:%",),
                )
            elif symbol is not None:
                rows = conn.execute(
                    "SELECT cache_key FROM market_data_cache WHERE cache_key LIKE 'crypto:%'",
                ).fetchall()
                for (cache_key,) in rows:
                    chunks = cache_key.split(":")
                    if len(chunks) >= 3 and chunks[2] == symbol:
                        conn.execute(
                            "DELETE FROM market_data_cache WHERE cache_key = ?",
                            (cache_key,),
                        )

    def _set_memory(self, key: str, payload: Any, expires_at: float) -> None:
        self._memory[key] = (payload, expires_at)
        self._memory.move_to_end(key)
        while len(self._memory) > self._max_memory_entries:
            self._memory.popitem(last=False)
