"""Shared SQLite connection helper (D026-partial Batch 1).

Opens connections with the ``sqlite3.Row`` factory so callers do not repeat
the boilerplate. The default ``timeout`` (5.0s) matches ``sqlite3`` defaults;
behavior is identical to the previous inline pattern.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path


def connect(db_path: str | Path, *, timeout: float = 5.0) -> sqlite3.Connection:
    """Open a SQLite connection with Row factory (default timeout)."""
    conn = sqlite3.connect(str(db_path), timeout=timeout)
    conn.row_factory = sqlite3.Row
    return conn
