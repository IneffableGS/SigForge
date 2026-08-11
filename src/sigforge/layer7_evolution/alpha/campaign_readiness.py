"""H07-style OOS accumulation campaign readiness (read-only, parameterized).

Mirrors ``phase13_accumulate.compute_readiness`` semantics for an arbitrary
hypothesis registration cutoff: only panel timestamps STRICTLY after the
cutoff qualify as OOS. Pure + zero-write; the ``alpha campaign-status`` CLI
surfaces the report. No data collection, no validation, no ledger writes.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

DEFAULT_WINDOW_DAYS = 210
DEFAULT_INDEPENDENT_WINDOWS = 3
DEFAULT_EXCHANGE = "binance"


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def classify_campaign_readiness(
    post_approval_ts_count: int,
    *,
    window_days: int = DEFAULT_WINDOW_DAYS,
    independent_windows: int = DEFAULT_INDEPENDENT_WINDOWS,
) -> str:
    """Data-readiness tier from the number of post-cutoff timestamps."""
    if post_approval_ts_count >= window_days * independent_windows:
        return "CYCLE_3_READY"
    if post_approval_ts_count >= window_days * 2:
        return "CYCLE_2_READY"
    if post_approval_ts_count >= window_days:
        return "CYCLE_1_READY"
    return "NOT_READY"


def remaining_bars(
    post_approval_ts_count: int,
    *,
    window_days: int = DEFAULT_WINDOW_DAYS,
    independent_windows: int = DEFAULT_INDEPENDENT_WINDOWS,
) -> dict[str, int]:
    """Bars remaining to reach window 1 / 2 / 3 completeness (C1/C2/C3)."""
    total = window_days * independent_windows
    return {
        "C1_remaining": max(0, window_days - post_approval_ts_count),
        "C2_remaining": max(0, window_days * 2 - post_approval_ts_count),
        "C3_remaining": max(0, total - post_approval_ts_count),
    }


def campaign_readiness(
    distinct_ts: list[str],
    approval_timestamp: str,
    *,
    window_days: int = DEFAULT_WINDOW_DAYS,
    independent_windows: int = DEFAULT_INDEPENDENT_WINDOWS,
) -> dict:
    """Readiness snapshot; only panel ts strictly after the cutoff qualify.

    ``distinct_ts`` is expected ascending (see ``load_distinct_panel_ts``);
    ``latest_closed_bar`` = last element.
    """
    approval = _parse(approval_timestamp)
    post = [ts for ts in distinct_ts if _parse(ts) > approval]
    required_total = window_days * independent_windows
    return {
        "approval_timestamp": approval_timestamp,
        "latest_closed_bar": distinct_ts[-1] if distinct_ts else None,
        "total_distinct_ts": len(distinct_ts),
        "post_approval_ts_count": len(post),
        "required_window_days": window_days,
        "required_independent_windows": independent_windows,
        "required_total_post_approval_ts": required_total,
        "independent_windows_available": len(post) // window_days,
        "readiness": classify_campaign_readiness(
            len(post), window_days=window_days, independent_windows=independent_windows
        ),
        "remaining_bars": remaining_bars(
            len(post), window_days=window_days, independent_windows=independent_windows
        ),
    }


def load_distinct_panel_ts(
    panel_db: str | Path,
    *,
    exchange: str = DEFAULT_EXCHANGE,
) -> list[str]:
    """Read-only distinct panel timestamps (ascending), or [] on missing/invalid.

    ZERO-WRITE: URI mode=ro + PRAGMA query_only; never creates the db file.
    """
    path = Path(panel_db)
    if not path.is_file():
        return []
    # SQLite header sniff: never open a non-SQLite file (avoids Windows
    # handle retention and treats garbage as absent provenance).
    with path.open("rb") as handle:
        if handle.read(16) != b"SQLite format 3\x00":
            return []
    try:
        with sqlite3.connect(path.resolve().as_uri(), uri=True) as conn:
            conn.execute("PRAGMA query_only = ON")
            table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='factor_values'"
            ).fetchone()
            if table is None:
                return []
            rows = conn.execute(
                "SELECT DISTINCT ts FROM factor_values WHERE exchange = ? ORDER BY ts",
                (exchange,),
            ).fetchall()
    except sqlite3.Error:
        return []
    return [row[0] for row in rows]
