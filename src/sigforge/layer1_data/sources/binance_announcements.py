"""Binance official announcements as a risk-event feed (OI-36).

Polls the public CMS article list (no key) for the catalogs that change what
can be traded: 161 Delisting and 48 New Cryptocurrency Listing (both verified
2026-10-26 against the live catalogName). Each article is stored once with the
universe symbols its title names (``BTCUSDT`` style pairs or bare tickers).

This is a risk signal, never an alpha input; how a delisting affects decisions
is a separate owner decision (risk policy).
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

LIST_URL = "https://www.binance.com/bapi/composite/v1/public/cms/article/list/query"
CATALOGS = {161: "Delisting", 48: "New Cryptocurrency Listing"}
DB_PATH = Path("announcements") / "binance.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY, code TEXT, catalog_id INTEGER NOT NULL, catalog_name TEXT NOT NULL,
    title TEXT NOT NULL, release_ms INTEGER NOT NULL, symbols TEXT NOT NULL, fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ann_release ON announcements(release_ms);
"""


def universe_symbols_in(title: str, bases: Iterable[str]) -> list[str]:
    """Universe bases named in ``title`` as ``BASEUSDT`` or as an upper-case word."""
    found = []
    for base in bases:
        if re.search(rf"\b{re.escape(base)}(USDT|USDC)?\b", title):
            found.append(base)
    return sorted(found)


def parse_articles(payload: dict, catalog_id: int) -> list[dict[str, Any]]:
    catalogs = ((payload or {}).get("data") or {}).get("catalogs") or []
    out = []
    for cat in catalogs:
        if cat.get("catalogId") != catalog_id:
            continue
        for a in cat.get("articles") or []:
            if a.get("id") is None or not a.get("title") or a.get("releaseDate") is None:
                continue
            out.append({"id": int(a["id"]), "code": a.get("code"), "catalog_id": catalog_id,
                        "catalog_name": cat.get("catalogName") or CATALOGS.get(catalog_id, ""),
                        "title": str(a["title"]), "release_ms": int(a["releaseDate"])})
    return out


class AnnouncementStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as conn:
            conn.executescript(_SCHEMA)

    def add(self, articles: list[dict[str, Any]], bases: Iterable[str]) -> int:
        bases = list(bases)
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as conn:
            before = conn.total_changes
            conn.executemany(
                "INSERT OR IGNORE INTO announcements VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(a["id"], a["code"], a["catalog_id"], a["catalog_name"], a["title"], a["release_ms"],
                  json.dumps(universe_symbols_in(a["title"], bases)), now) for a in articles])
            return conn.total_changes - before

    def recent_for(self, base: str, *, days: int = 30, now: datetime | None = None) -> list[dict[str, Any]]:
        """Announcements of the last ``days`` that name ``base`` (newest first)."""
        now = now or datetime.now(timezone.utc)
        since = int((now - timedelta(days=days)).timestamp() * 1000)
        with sqlite3.connect(f"file:{self.path.as_posix()}?mode=ro", uri=True) as conn:
            rows = conn.execute("SELECT catalog_name, title, release_ms, symbols FROM announcements "
                                "WHERE release_ms >= ? ORDER BY release_ms DESC", (since,)).fetchall()
        return [{"catalog": c, "title": t, "release_ms": r} for c, t, r, s in rows if base.upper() in json.loads(s)]


def sync(store: AnnouncementStore, bases: Iterable[str], *, get: Callable[[str, dict], dict],
         page_size: int = 50) -> dict[str, Any]:
    report: dict[str, Any] = {"new": 0, "errors": []}
    bases = list(bases)
    for catalog_id in CATALOGS:
        try:
            payload = get(LIST_URL, {"type": 1, "pageNo": 1, "pageSize": page_size, "catalogId": catalog_id})
            articles = parse_articles(payload, catalog_id)
            if not articles:
                raise ValueError("no articles parsed")
            report["new"] += store.add(articles, bases)
        except Exception as exc:  # noqa: BLE001 - one catalog failing must not stop the other
            report["errors"].append(f"catalog {catalog_id}: {type(exc).__name__}: {exc}"[:300])
    return report
