"""Event-risk guard of the experimental trader (事件风险守卫; owner 2026-11-06: "加密货币……受外部新闻等因素影响的程度高";
CHG-2026-11-031).

A weekly rebalance cannot react to a delisting or a monitoring tag announced mid-week. The 5-minute monitor
therefore reads the Binance announcement store (``layer1_data/sources/binance_announcements``) and:

- ``guard``: finds the exit events of the last ``WINDOW_DAYS`` that name a candidate contract, exactly by its
  code (title or body) or, for a spot delisting or a monitoring tag, by its base ticker as a whole word
  (``1000PEPEUSDT`` -> ``PEPE``; one-letter bases only by the exact contract);
- ``record_exclusions`` / ``load_exclusions``: keeps every hit in ``<state dir>/event_exclusions.json`` so the book
  never reopens it; the owner removes an entry to allow the contract again.

News is a risk filter here, never a direction signal: the guard only closes (reduce only) and excludes.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from collections.abc import Iterable, Mapping
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sigforge.layer1_data.sources.binance_announcements import contracts_in, exit_kind

WINDOW_DAYS = 30
EXCLUSIONS_FILE = "event_exclusions.json"
_BASE_ONLY_KINDS = ("SPOT_DELIST", "MONITORING_TAG")


def base_of(contract: str) -> str:
    base = contract[:-4] if contract.endswith("USDT") else contract
    return re.sub(r"^(1000000|1000)", "", base)


def affected(article: Mapping[str, Any], candidates: Iterable[str]) -> list[str]:
    title = str(article.get("title") or "")
    kind = exit_kind(title)
    if kind is None:
        return []
    named = set(contracts_in(title)) | set(article.get("body_symbols") or ())
    hits = set()
    for contract in candidates:
        if contract in named:
            hits.add(contract)
            continue
        base = base_of(contract)
        if kind in _BASE_ONLY_KINDS and len(base) >= 2 and re.search(rf"(?<![A-Z0-9]){re.escape(base)}(?![A-Z0-9])",
                                                                       title):
            hits.add(contract)
    return sorted(hits)


def guard(db_path: Path | str, candidates: Iterable[str], *, now: datetime,
          window_days: int = WINDOW_DAYS) -> dict[str, dict[str, Any]]:
    """contract -> the newest exit event naming it within the window (empty when the store is missing)."""
    path = Path(db_path)
    if not path.exists():
        return {}
    since = int((now - timedelta(days=window_days)).timestamp() * 1000)
    with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(announcements)")}
        body = "body_symbols" if "body_symbols" in cols else "NULL"
        rows = conn.execute(f"SELECT id, title, release_ms, {body} FROM announcements WHERE release_ms >= ? "
                            "ORDER BY release_ms DESC", (since,)).fetchall()
    cands = list(candidates)
    out: dict[str, dict[str, Any]] = {}
    for article_id, title, release_ms, body_symbols in rows:
        article = {"title": title, "body_symbols": json.loads(body_symbols) if body_symbols else None}
        for contract in affected(article, cands):
            out.setdefault(contract, {"kind": exit_kind(title), "title": title, "article_id": article_id,
                                      "release_ms": release_ms})
    return dict(sorted(out.items()))


def load_exclusions(state_dir: Path | str) -> dict[str, dict[str, Any]]:
    path = Path(state_dir) / EXCLUSIONS_FILE
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def record_exclusions(state_dir: Path | str, hits: Mapping[str, Mapping[str, Any]], *,
                      now: datetime) -> dict[str, dict[str, Any]]:
    """Add the new hits (an existing entry is kept as first recorded); returns the full list."""
    current = load_exclusions(state_dir)
    for contract, event in hits.items():
        current.setdefault(contract, {**dict(event), "recorded_at": now.isoformat()})
    path = Path(state_dir) / EXCLUSIONS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(sorted(current.items())), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return current
