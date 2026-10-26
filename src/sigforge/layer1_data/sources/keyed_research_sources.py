"""Keyed research sources: LunarCrush (social) and Arkham (entity balances). Data only.

Neither has a usable free tier (checked 2026-10-26): LunarCrush's free plan
serves market-data endpoints only (social metrics need Individual, $90/mo);
Arkham API access is by application, usage-based from $100/mo. Both run only
when their key is set (``LUNARCRUSH_API_KEY`` / ``ARKHAM_API_KEY``) and nothing
here feeds a decision.

The response shapes were not verifiable without a key, so every snapshot keeps
the raw JSON next to the few fields parsed best-effort; an unauthorized or
plan-limited answer (401 / 402 / 403) is reported as such, never as data.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LUNARCRUSH_COINS_URL = "https://lunarcrush.com/api4/public/coins/list/v2"
LUNARCRUSH_FIELDS = ("galaxy_score", "alt_rank", "social_dominance", "interactions_24h", "sentiment",
                     "social_volume_24h")
ARKHAM_BALANCES_URL = "https://api.arkm.com/balances/entity/{entity}"
ARKHAM_ENTITIES = ("binance", "coinbase", "okx", "bybit", "kraken", "bitfinex")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS lunarcrush_coins (
    snapshot_at TEXT NOT NULL, symbol TEXT NOT NULL,
    galaxy_score REAL, alt_rank REAL, social_dominance REAL, interactions_24h REAL, sentiment REAL,
    social_volume_24h REAL, payload TEXT NOT NULL,
    PRIMARY KEY (snapshot_at, symbol)
);
CREATE TABLE IF NOT EXISTS arkham_entity_balances (
    snapshot_at TEXT NOT NULL, entity TEXT NOT NULL, total_usd REAL, payload TEXT NOT NULL,
    PRIMARY KEY (snapshot_at, entity)
);
"""


class AccessDenied(RuntimeError):
    """401 / 402 / 403: missing permission or plan."""


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class KeyedSourceStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as conn:
            conn.executescript(_SCHEMA)

    def insert(self, table: str, rows: list[tuple]) -> int:
        width = {"lunarcrush_coins": 9, "arkham_entity_balances": 4}[table]
        with sqlite3.connect(self.path) as conn:
            conn.executemany(f"INSERT OR REPLACE INTO {table} VALUES ({','.join('?' * width)})", rows)
        return len(rows)


def parse_lunarcrush(payload: dict, bases: Iterable[str], snapshot_at: str) -> list[tuple]:
    wanted = {b.upper() for b in bases}
    rows = []
    for coin in payload.get("data") or []:
        symbol = str(coin.get("symbol", "")).upper()
        if symbol not in wanted:
            continue
        rows.append((snapshot_at, symbol, *(_float(coin.get(f)) for f in LUNARCRUSH_FIELDS),
                     json.dumps(coin, sort_keys=True)))
    return rows


def arkham_total_usd(payload: dict) -> float | None:
    """Best-effort total: ``totalBalance`` as a number or a {chain: usd} map."""
    total = payload.get("totalBalance")
    if isinstance(total, (int, float)):
        return float(total)
    if isinstance(total, dict):
        values = [_float(v) for v in total.values()]
        values = [v for v in values if v is not None]
        return sum(values) if values else None
    return None


def sync_lunarcrush(store: KeyedSourceStore, get: Callable[[str, dict], Any], bases: Iterable[str]) -> dict:
    snap = datetime.now(timezone.utc).isoformat()
    payload = get(LUNARCRUSH_COINS_URL, {"limit": 1000})
    rows = parse_lunarcrush(payload, bases, snap)
    social = sum(1 for r in rows if any(v is not None for v in r[2:8]))
    return {"rows": store.insert("lunarcrush_coins", rows), "rows_with_social_fields": social}


def sync_arkham(store: KeyedSourceStore, get: Callable[[str, dict], Any],
                entities: Iterable[str] = ARKHAM_ENTITIES) -> dict:
    snap = datetime.now(timezone.utc).isoformat()
    rows, errors = [], []
    for entity in entities:
        try:
            payload = get(ARKHAM_BALANCES_URL.format(entity=entity), {})
            rows.append((snap, entity, arkham_total_usd(payload), json.dumps(payload, sort_keys=True)))
        except AccessDenied:
            raise
        except Exception as exc:  # noqa: BLE001 - one entity failing must not stop the rest
            errors.append(f"arkham {entity}: {type(exc).__name__}: {exc}"[:200])
    return {"rows": store.insert("arkham_entity_balances", rows), "errors": errors}
