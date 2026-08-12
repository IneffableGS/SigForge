"""Shared append-only closure registry base (D017 registry extraction).

Extracted from alpha closure / factor closure / generation closure: holds the
byte-identical canonical-json, fingerprint, and init/connect shell. Per-domain
schemas, guards, INSERT/SELECT and row mapping stay in each registry.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from sigforge.persistence.sqlite import connect


def canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def compute_fingerprint(core: dict[str, Any]) -> str:
    """Full sha256 fingerprint of the canonicalized core payload."""
    return hashlib.sha256(canonical_json(core).encode("utf-8")).hexdigest()


class AppendOnlyClosureRegistry:
    """Append-only closure ledger shell (INSERT + SELECT only).

    Subclasses own ``_init_db`` (schema), ``record_closure`` (guards + INSERT),
    ``history`` / ``latest`` (SELECT) and ``_from_row`` (row mapping).
    """

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = connect(self._path)
        return conn
