"""Binance official announcements as a risk-event feed (OI-36).

Polls the public CMS article list (no key) for the catalogs that change what
can be traded: 161 Delisting and 48 New Cryptocurrency Listing (both verified
2026-10-26 against the live catalogName) and 49 Latest Binance News, where the
monitoring-tag notices appear (verified 2026-11-06). Each article is stored once
with the universe symbols its title names (``BTCUSDT`` style pairs or bare tickers).

Exit events for the event-risk guard (CHG-2026-11-031): ``exit_kind`` recognizes a
futures delisting, a spot delisting and a monitoring tag from the title; for those,
the article body is read once (``DETAIL_URL``) and the contracts it names are stored
(``body_symbols``), since a "Multiple ... Perpetual Contracts" title names none.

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
DETAIL_URL = "https://www.binance.com/bapi/composite/v1/public/cms/article/detail/query"
CATALOGS = {161: "Delisting", 48: "New Cryptocurrency Listing", 49: "Latest Binance News"}
MAX_DETAILS_PER_SYNC = 30
_EXTRA_COLUMNS = {"body_symbols": "TEXT", "detail_at": "TEXT"}
_NOT_AN_EXIT = re.compile(r"Binance Alpha|Notice of Removal of (Spot|Margin) Trading Pairs|Margin And Loans|"
                          r"Remov(e|al of) the Monitoring Tag", re.I)
_CONTRACT = re.compile(r"\b([A-Z0-9]{2,25}USDT)\b")
DB_PATH = Path("announcements") / "binance.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY, code TEXT, catalog_id INTEGER NOT NULL, catalog_name TEXT NOT NULL,
    title TEXT NOT NULL, release_ms INTEGER NOT NULL, symbols TEXT NOT NULL, fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ann_release ON announcements(release_ms);
"""


def exit_kind(title: str) -> str | None:
    """``PERP_DELIST`` / ``SPOT_DELIST`` / ``MONITORING_TAG`` for an announcement that should end a position in
    the named contracts, ``None`` otherwise (pair removals, Binance Alpha, margin notices, listings)."""
    if _NOT_AN_EXIT.search(title):
        return None
    if re.search(r"\bFutures Will Delist\b", title, re.I) or (re.search(r"\bDelist", title, re.I)
                                                              and re.search(r"Perpetual", title, re.I)):
        return "PERP_DELIST"
    if re.match(r"\s*Binance Will Delist\b", title, re.I):
        return "SPOT_DELIST"
    if re.search(r"Monitoring Tag", title, re.I) and re.search(r"\b(Add|Adds|Extend|Extends|Include|Apply|Applies)\b",
                                                               title, re.I):
        return "MONITORING_TAG"
    return None


def contracts_in(text: str) -> list[str]:
    """USDT contracts named in ``text`` (``PROMPTUSDT``, ``1000000BOBUSDT``), each exactly as written."""
    return sorted(set(_CONTRACT.findall(text)))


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
            have = {r[1] for r in conn.execute("PRAGMA table_info(announcements)")}
            for col, kind in _EXTRA_COLUMNS.items():
                if col not in have:
                    conn.execute(f"ALTER TABLE announcements ADD COLUMN {col} {kind}")

    def add(self, articles: list[dict[str, Any]], bases: Iterable[str]) -> int:
        bases = list(bases)
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as conn:
            before = conn.total_changes
            conn.executemany(
                "INSERT OR IGNORE INTO announcements (id, code, catalog_id, catalog_name, title, release_ms, symbols, "
                "fetched_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(a["id"], a["code"], a["catalog_id"], a["catalog_name"], a["title"], a["release_ms"],
                  json.dumps(universe_symbols_in(a["title"], bases)), now) for a in articles])
            return conn.total_changes - before

    def body_symbols(self, article_id: int) -> list[str] | None:
        """The contracts the body names, or ``None`` when the body was not read (yet)."""
        with sqlite3.connect(self.path) as conn:
            row = conn.execute("SELECT body_symbols FROM announcements WHERE id = ?", (article_id,)).fetchone()
        return json.loads(row[0]) if row and row[0] is not None else None

    def set_body_symbols(self, article_id: int, symbols: Iterable[str]) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute("UPDATE announcements SET body_symbols = ?, detail_at = ? WHERE id = ?",
                         (json.dumps(sorted(set(symbols))), datetime.now(timezone.utc).isoformat(), article_id))

    def pending_details(self, limit: int = MAX_DETAILS_PER_SYNC) -> list[tuple[int, str]]:
        """(id, code) of exit-event articles whose body was not read yet, newest first."""
        with sqlite3.connect(self.path) as conn:
            rows = conn.execute("SELECT id, code, title FROM announcements WHERE detail_at IS NULL AND code IS NOT NULL "
                                "ORDER BY release_ms DESC").fetchall()
        return [(i, c) for i, c, t in rows if exit_kind(t)][:limit]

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
    report["details"], report["detail_errors"] = 0, []
    for article_id, code in store.pending_details():
        try:
            body = ((get(DETAIL_URL, {"articleCode": code}) or {}).get("data") or {}).get("body")
            if body is None:
                raise ValueError("no body")
            store.set_body_symbols(article_id, contracts_in(body if isinstance(body, str) else json.dumps(body)))
            report["details"] += 1
        except Exception as exc:  # noqa: BLE001 - read again on the next run
            report["detail_errors"].append(f"article {article_id}: {type(exc).__name__}: {exc}"[:300])
    return report


def backfill(store: AnnouncementStore, bases: Iterable[str], *, get: Callable[[str, dict], dict],
             catalogs: Iterable[int] = tuple(CATALOGS), max_pages: int = 60, page_size: int = 50) -> dict[str, Any]:
    """Older announcements, page by page until an empty page (data only; CHG-2026-11-035)."""
    report: dict[str, Any] = {"new": 0, "pages": 0, "errors": []}
    bases = list(bases)
    for catalog_id in catalogs:
        for page in range(1, max_pages + 1):
            try:
                articles = parse_articles(get(LIST_URL, {"type": 1, "pageNo": page, "pageSize": page_size,
                                                         "catalogId": catalog_id}), catalog_id)
            except Exception as exc:  # noqa: BLE001 - a page failing stops this catalog, not the others
                report["errors"].append(f"catalog {catalog_id} page {page}: {type(exc).__name__}: {exc}"[:300])
                break
            if not articles:
                break
            report["new"] += store.add(articles, bases)
            report["pages"] += 1
    return report
