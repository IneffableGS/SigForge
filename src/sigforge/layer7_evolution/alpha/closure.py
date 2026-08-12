"""Sprint 25: alpha research lifecycle closure.

Closes the research -> production chain with an append-only closure receipt
that REQUIRES: hypothesis <-> model link, validation envelope fingerprints,
promotion stage + receipt, and research evidence fingerprint. Never pushes
promotion itself; it only records that the chain is closed.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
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
class AlphaClosure:
    closure_id: str
    hypothesis_id: str
    model_id: str
    validation_envelopes: dict[str, str]
    promotion_stage: str
    promotion_receipt: str
    research_evidence_fp: str
    registered_by: str
    created_at: str
    closure_fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "closure_id": self.closure_id,
            "hypothesis_id": self.hypothesis_id,
            "model_id": self.model_id,
            "validation_envelopes": dict(self.validation_envelopes),
            "promotion_stage": self.promotion_stage,
            "promotion_receipt": self.promotion_receipt,
            "research_evidence_fp": self.research_evidence_fp,
            "registered_by": self.registered_by,
            "created_at": self.created_at,
            "closure_fingerprint": self.closure_fingerprint,
        }


def build_alpha_closure(
    *,
    hypothesis_id: str,
    model_id: str,
    validation_envelopes: dict[str, str],
    promotion_stage: str,
    promotion_receipt: str,
    research_evidence_fp: str,
    registered_by: str,
    created_at: str | None = None,
) -> AlphaClosure:
    core = {
        "hypothesis_id": hypothesis_id,
        "model_id": model_id,
        "validation_envelopes": dict(sorted(validation_envelopes.items())),
        "promotion_stage": promotion_stage,
        "promotion_receipt": promotion_receipt,
        "research_evidence_fp": research_evidence_fp,
        "registered_by": registered_by,
    }
    fingerprint = hashlib.sha256(
        _canonical_json(core).encode("utf-8")
    ).hexdigest()
    return AlphaClosure(
        closure_id=f"closure_{fingerprint[:12]}",
        hypothesis_id=hypothesis_id,
        model_id=model_id,
        validation_envelopes=dict(validation_envelopes),
        promotion_stage=promotion_stage,
        promotion_receipt=promotion_receipt,
        research_evidence_fp=research_evidence_fp,
        registered_by=registered_by,
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
        closure_fingerprint=fingerprint,
    )


class AlphaClosureRegistry:
    """Append-only closure ledger (INSERT + SELECT only; fail-closed record)."""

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
                CREATE TABLE IF NOT EXISTS alpha_closures (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    closure_id TEXT NOT NULL, hypothesis_id TEXT NOT NULL,
                    model_id TEXT NOT NULL, validation_envelopes TEXT NOT NULL,
                    promotion_stage TEXT NOT NULL, promotion_receipt TEXT NOT NULL,
                    research_evidence_fp TEXT NOT NULL, registered_by TEXT NOT NULL,
                    created_at TEXT NOT NULL, closure_fingerprint TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_closure_hyp ON "
                "alpha_closures(hypothesis_id)"
            )
            conn.commit()

    def record_closure(
        self,
        *,
        closure: AlphaClosure,
        link_registry: Any,
    ) -> AlphaClosure:
        """Fail-closed: requires hypothesis<->model link + validation + promotion."""
        link = link_registry.latest(closure.model_id)
        if link is None or link.hypothesis_id != closure.hypothesis_id:
            raise ValueError(
                "closure denied: model<->hypothesis link missing or mismatched"
            )
        if not closure.validation_envelopes:
            raise ValueError("closure denied: validation envelopes missing")
        if not closure.promotion_stage or not closure.promotion_receipt:
            raise ValueError("closure denied: promotion stage/receipt missing")
        if not closure.research_evidence_fp:
            raise ValueError("closure denied: research evidence fingerprint missing")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO alpha_closures
                    (closure_id, hypothesis_id, model_id, validation_envelopes,
                     promotion_stage, promotion_receipt, research_evidence_fp,
                     registered_by, created_at, closure_fingerprint)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    closure.closure_id,
                    closure.hypothesis_id,
                    closure.model_id,
                    json.dumps(closure.validation_envelopes, sort_keys=True),
                    closure.promotion_stage,
                    closure.promotion_receipt,
                    closure.research_evidence_fp,
                    closure.registered_by,
                    closure.created_at,
                    closure.closure_fingerprint,
                ),
            )
            conn.commit()
        return closure

    def history(self, hypothesis_id: str) -> list[AlphaClosure]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM alpha_closures WHERE hypothesis_id = ? "
                "ORDER BY id ASC",
                (hypothesis_id,),
            ).fetchall()
        return [self._from_row(r) for r in rows]

    def latest(self, hypothesis_id: str) -> AlphaClosure | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM alpha_closures WHERE hypothesis_id = ? "
                "ORDER BY id DESC LIMIT 1",
                (hypothesis_id,),
            ).fetchone()
        return self._from_row(row) if row is not None else None

    @staticmethod
    def _from_row(row: sqlite3.Row) -> AlphaClosure:
        return AlphaClosure(
            closure_id=row["closure_id"],
            hypothesis_id=row["hypothesis_id"],
            model_id=row["model_id"],
            validation_envelopes=dict(json.loads(row["validation_envelopes"])),
            promotion_stage=row["promotion_stage"],
            promotion_receipt=row["promotion_receipt"],
            research_evidence_fp=row["research_evidence_fp"],
            registered_by=row["registered_by"],
            created_at=row["created_at"],
            closure_fingerprint=row["closure_fingerprint"],
        )


@dataclass(frozen=True)
class AlphaClosureStatus:
    hypothesis_id: str
    count: int
    latest: AlphaClosure | None
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "count": self.count,
            "latest": self.latest.to_dict() if self.latest is not None else None,
            "reasons": list(self.reasons),
        }


def build_alpha_closure_status(
    registry: AlphaClosureRegistry,
    hypothesis_id: str,
) -> AlphaClosureStatus:
    history = registry.history(hypothesis_id)
    return AlphaClosureStatus(
        hypothesis_id=hypothesis_id,
        count=len(history),
        latest=history[-1] if history else None,
        reasons=() if history else ("no closure receipt for hypothesis",),
    )
