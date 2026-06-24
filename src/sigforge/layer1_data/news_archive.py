from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS news_archive (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT,
    source TEXT,
    published_at TEXT,
    archived_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_news_archive_symbol ON news_archive(symbol);
"""


class NewsArchive:
    """SQLite archive for fetched news headlines."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)

    def store(self, symbol: str, items: list[dict]) -> int:
        if not items:
            return 0
        now = datetime.now(timezone.utc).isoformat()
        rows = [
            (
                symbol,
                str(item.get("title", "")),
                str(item.get("url", "")),
                str(item.get("source", "")),
                item.get("published_at"),
                now,
            )
            for item in items
            if item.get("title")
        ]
        if not rows:
            return 0
        with sqlite3.connect(self._path) as conn:
            conn.executemany(
                """
                INSERT INTO news_archive (symbol, title, url, source, published_at, archived_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def recent(self, symbol: str, limit: int = 20) -> list[dict]:
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                """
                SELECT title, url, source, published_at, archived_at
                FROM news_archive
                WHERE symbol = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (symbol, limit),
            ).fetchall()
        return [
            {
                "title": title,
                "url": url,
                "source": source,
                "published_at": published_at,
                "archived_at": archived_at,
            }
            for title, url, source, published_at, archived_at in rows
        ]

    def count(self, symbol: str | None = None) -> int:
        with sqlite3.connect(self._path) as conn:
            if symbol:
                row = conn.execute(
                    "SELECT COUNT(*) FROM news_archive WHERE symbol = ?",
                    (symbol,),
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) FROM news_archive").fetchone()
        return int(row[0]) if row else 0
