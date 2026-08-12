"""Sprint 27: factor -> hypothesis -> signal closure.

Append-only closure receipt binding a factor's IC evidence envelope to a
hypothesis and a signal spec. Fail-closed: requires IC envelope fingerprint,
an existing hypothesis, and a non-empty signal spec. Never auto-generates
signals or trades.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from sigforge.persistence.sqlite import connect


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


@dataclass(frozen=True)
class FactorHypothesisSignalClosure:
    closure_id: str
    factor_id: str
    ic_envelope_fp: str
    hypothesis_id: str
    signal_spec: str
    model_id: str
    registered_by: str
    created_at: str
    closure_fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "closure_id": self.closure_id,
            "factor_id": self.factor_id,
            "ic_envelope_fp": self.ic_envelope_fp,
            "hypothesis_id": self.hypothesis_id,
            "signal_spec": self.signal_spec,
            "model_id": self.model_id,
            "registered_by": self.registered_by,
            "created_at": self.created_at,
            "closure_fingerprint": self.closure_fingerprint,
        }


def build_factor_hypothesis_closure(
    *,
    factor_id: str,
    ic_envelope_fp: str,
    hypothesis_id: str,
    signal_spec: str,
    model_id: str = "",
    registered_by: str,
    created_at: str | None = None,
) -> FactorHypothesisSignalClosure:
    core = {
        "factor_id": factor_id,
        "ic_envelope_fp": ic_envelope_fp,
        "hypothesis_id": hypothesis_id,
        "signal_spec": signal_spec,
        "model_id": model_id,
        "registered_by": registered_by,
    }
    fingerprint = hashlib.sha256(
        _canonical_json(core).encode("utf-8")
    ).hexdigest()
    return FactorHypothesisSignalClosure(
        closure_id=f"fc_{fingerprint[:12]}",
        factor_id=factor_id,
        ic_envelope_fp=ic_envelope_fp,
        hypothesis_id=hypothesis_id,
        signal_spec=signal_spec,
        model_id=model_id,
        registered_by=registered_by,
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
        closure_fingerprint=fingerprint,
    )


class FactorHypothesisSignalClosureRegistry:
    """Append-only closure ledger (INSERT + SELECT only)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = connect(self._path)
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS factor_closures (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    closure_id TEXT NOT NULL, factor_id TEXT NOT NULL,
                    ic_envelope_fp TEXT NOT NULL, hypothesis_id TEXT NOT NULL,
                    signal_spec TEXT NOT NULL, model_id TEXT NOT NULL,
                    registered_by TEXT NOT NULL, created_at TEXT NOT NULL,
                    closure_fingerprint TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_fc_hyp ON "
                "factor_closures(hypothesis_id)"
            )
            conn.commit()

    def record_closure(
        self,
        *,
        closure: FactorHypothesisSignalClosure,
        hypothesis_exists: Callable[[str], bool],
    ) -> FactorHypothesisSignalClosure:
        if not closure.ic_envelope_fp:
            raise ValueError("closure denied: IC envelope fingerprint missing")
        if not closure.signal_spec:
            raise ValueError("closure denied: signal spec missing")
        if not hypothesis_exists(closure.hypothesis_id):
            raise ValueError(
                f"closure denied: hypothesis {closure.hypothesis_id} does not exist"
            )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO factor_closures
                    (closure_id, factor_id, ic_envelope_fp, hypothesis_id,
                     signal_spec, model_id, registered_by, created_at,
                     closure_fingerprint)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    closure.closure_id,
                    closure.factor_id,
                    closure.ic_envelope_fp,
                    closure.hypothesis_id,
                    closure.signal_spec,
                    closure.model_id,
                    closure.registered_by,
                    closure.created_at,
                    closure.closure_fingerprint,
                ),
            )
            conn.commit()
        return closure

    def history(self, hypothesis_id: str) -> list[FactorHypothesisSignalClosure]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM factor_closures WHERE hypothesis_id = ? "
                "ORDER BY id ASC",
                (hypothesis_id,),
            ).fetchall()
        return [self._from_row(r) for r in rows]

    def latest(self, hypothesis_id: str) -> FactorHypothesisSignalClosure | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM factor_closures WHERE hypothesis_id = ? "
                "ORDER BY id DESC LIMIT 1",
                (hypothesis_id,),
            ).fetchone()
        return self._from_row(row) if row is not None else None

    @staticmethod
    def _from_row(row: sqlite3.Row) -> FactorHypothesisSignalClosure:
        return FactorHypothesisSignalClosure(
            closure_id=row["closure_id"],
            factor_id=row["factor_id"],
            ic_envelope_fp=row["ic_envelope_fp"],
            hypothesis_id=row["hypothesis_id"],
            signal_spec=row["signal_spec"],
            model_id=row["model_id"],
            registered_by=row["registered_by"],
            created_at=row["created_at"],
            closure_fingerprint=row["closure_fingerprint"],
        )
