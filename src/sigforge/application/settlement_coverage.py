"""Metadata-only preflight for the fixed CS-MAPT development window.

No prices, rates, targets or PnL leave SQLite. A matching observed timestamp
does not prove a complete exchange calendar or point-in-time availability.
"""
from __future__ import annotations

import hashlib
import math
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from sigforge.core.canonical_json import canonical_json
from sigforge.indicators.series import DAY_MS
from sigforge.layer7_evolution.research.historical_precision import HistoricalPrecisionRegistry

# Bounded by the existing used derivative window and the proposal end, both UTC.
START_MS = 1761523200000  # 2025-10-27
END_MS = 1793491200000    # 2026-11-01 exclusive
_RESERVED_MS = 1796083200000  # 2026-12-01. No access beyond the earlier end.


def _digest(rows: object) -> str:
    return hashlib.sha256(canonical_json(rows).encode()).hexdigest()


@contextmanager
def _snapshot(path: Path):
    """Require a stable local file. Never attach, journal or write to a store."""
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise ValueError(f"MISSING_SOURCE:{path.name}")
    path = path.resolve(strict=True)

    def identity():
        if any(path.with_name(path.name + suffix).exists() for suffix in ("-journal", "-wal")):
            raise ValueError(f"UNSETTLED_JOURNAL:{path.name}")
        st = path.stat()
        return st.st_size, st.st_mtime_ns, st.st_ino

    before = identity()
    db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("PRAGMA cache_size=-2048")
        yield db
    finally:
        db.close()
    if identity() != before:
        raise ValueError(f"MUTATED_SOURCE:{path.name}")


def _date(ts: int) -> str:
    return datetime.fromtimestamp(ts / 1000, UTC).date().isoformat()


def _marks(db: sqlite3.Connection, symbol: str) -> set[int]:
    # CAST alone accepts a prefix of "1garbage" and coerces true to 1.
    # CASE prevents parsing malformed JSON. Only times and validity leave SQL.
    marked, seen = set(), set()
    for t, ok in db.execute(
        """SELECT funding_time, CASE
             WHEN NOT json_valid(payload) THEN 0
             WHEN json_extract(payload,'$.symbol') IS NOT symbol
               OR json_extract(payload,'$.fundingTime') IS NOT funding_time THEN 0
             WHEN json_type(payload,'$.markPrice') NOT IN ('real','integer','text') THEN 0
             WHEN NOT json_valid(json_extract(payload,'$.markPrice')) THEN 0
             WHEN json_type(json_extract(payload,'$.markPrice')) NOT IN ('real','integer') THEN 0
             ELSE CAST(json_extract(payload,'$.markPrice') AS REAL)>0
               AND CAST(json_extract(payload,'$.markPrice') AS REAL)<? END
           FROM funding_rates WHERE symbol=? AND funding_time>=? AND funding_time<?""",
        (math.inf, symbol, START_MS, END_MS),
    ):
        if t in seen:
            raise ValueError(f"DUPLICATE_SETTLEMENT_MARK:{symbol}")
        seen.add(t)
        if ok:
            marked.add(t)
    return marked


def settlement_coverage(
    data_root: Path, *, precision: HistoricalPrecisionRegistry | None = None,
) -> dict:
    """Read clocks and mark-presence flags for the 20-symbol source, not a trading universe."""
    if not START_MS < END_MS < _RESERVED_MS:
        raise ValueError("OUTSIDE_DEVELOPMENT_WINDOW")
    root = data_root.resolve(strict=True)
    with (
        _snapshot(root / "research/studies/minute_klines.db") as minute,
        _snapshot(root / "research/universe100/derivatives.db") as rates,
        _snapshot(root / "derivatives_history.db") as history,
    ):
        symbols = [s for s, in minute.execute(
            "SELECT DISTINCT symbol FROM files WHERE period>=? AND period<? ORDER BY symbol",
            ("2025-11", "2026-11"),
        )]
        if not symbols:
            raise ValueError("NO_MINUTE_SOURCES")
        rows = {}
        for symbol in symbols:
            ref = [t for t, in rates.execute(
                """SELECT funding_time FROM funding_rates
                   WHERE symbol=? AND funding_time>=? AND funding_time<? ORDER BY funding_time""",
                (symbol, START_MS, END_MS),
            )]
            if len(ref) != len(set(ref)):
                raise ValueError(f"DUPLICATE_SETTLEMENT:{symbol}")
            marked = _marks(history, symbol)
            gaps = sorted(set(ref) - marked)
            span = precision.resolve(symbol, window_start_ms=START_MS, window_end_ms=END_MS - 1) if precision else None
            rows[symbol] = {
                "rate_timestamps": len(ref), "matching_marks": len(ref) - len(gaps),
                "missing_marks": len(gaps), "extra_marks": len(marked - set(ref)),
                "first_missing_utc": _date(gaps[0]) if gaps else None,
                "last_missing_utc": _date(gaps[-1]) if gaps else None,
                "clock_sha256": _digest([ref, sorted(marked)]),
                "precision": span.status if span else "NOT_PROVIDED",
            }
    return {
        "schema": "cs_mapt_settlement_coverage/1",
        "window_utc": [_date(START_MS), _date(END_MS)],
        "duration_days": (END_MS - START_MS) // DAY_MS,
        "holdout_read": False, "returns_computed": False, "authorizes_orders": False,
        "scope": "FIXED_SOURCE_COHORT", "calendar": "UNVERIFIED", "execution": "BLOCKED",
        "symbols": rows, "metadata_sha256": _digest(rows),
        "totals": {key: sum(row[key] for row in rows.values())
                   for key in ("rate_timestamps", "matching_marks", "missing_marks", "extra_marks")},
    }
