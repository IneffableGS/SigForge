"""Sprint 7 Commit 1: append-only promotion registry (profile-isolated)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sigforge.persistence.sqlite import connect
from sigforge.core.canonical_json import canonical_json



@dataclass(frozen=True)
class PromotionRecord:
    model_id: str
    from_stage: str | None
    to_stage: str
    evidence_refs: dict[str, str]
    manifest_fingerprint: str
    promoted_at: str
    promoted_by: str
    human_approved: bool
    receipt_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "from_stage": self.from_stage,
            "to_stage": self.to_stage,
            "evidence_refs": dict(self.evidence_refs),
            "manifest_fingerprint": self.manifest_fingerprint,
            "promoted_at": self.promoted_at,
            "promoted_by": self.promoted_by,
            "human_approved": self.human_approved,
            "receipt_hash": self.receipt_hash,
        }


class PromotionRegistry:
    """Append-only sqlite promotion ledger under the active profile data dir.

    Only INSERT + SELECT are exposed; there is deliberately no update/delete.
    """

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
                CREATE TABLE IF NOT EXISTS promotion_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_id TEXT NOT NULL,
                    from_stage TEXT,
                    to_stage TEXT NOT NULL,
                    evidence_refs TEXT NOT NULL,
                    manifest_fingerprint TEXT NOT NULL,
                    promoted_at TEXT NOT NULL,
                    promoted_by TEXT NOT NULL,
                    human_approved INTEGER NOT NULL,
                    receipt_hash TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_promo_model ON promotion_records(model_id)"
            )
            conn.commit()

    def record(
        self,
        *,
        model_id: str,
        from_stage: str | None,
        to_stage: str,
        evidence_refs: dict[str, str],
        manifest_fingerprint: str,
        promoted_by: str,
        human_approved: bool,
        now: str | None = None,
    ) -> PromotionRecord:
        promoted_at = now or datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO promotion_records
                    (model_id, from_stage, to_stage, evidence_refs,
                     manifest_fingerprint, promoted_at, promoted_by,
                     human_approved, receipt_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, '')
                """,
                (
                    model_id,
                    from_stage,
                    to_stage,
                    json.dumps(evidence_refs, sort_keys=True),
                    manifest_fingerprint,
                    promoted_at,
                    promoted_by,
                    1 if human_approved else 0,
                ),
            )
            row_id = int(cur.lastrowid)
            conn.commit()
            row = conn.execute(
                "SELECT * FROM promotion_records WHERE id = ?", (row_id,)
            ).fetchone()
        receipt = canonical_json(
            {
                "id": row["id"],
                "model_id": row["model_id"],
                "from_stage": row["from_stage"],
                "to_stage": row["to_stage"],
                "evidence_refs": json.loads(row["evidence_refs"]),
                "manifest_fingerprint": row["manifest_fingerprint"],
                "promoted_at": row["promoted_at"],
                "promoted_by": row["promoted_by"],
                "human_approved": bool(row["human_approved"]),
            }
        )
        receipt_hash = hashlib.sha256(receipt.encode("utf-8")).hexdigest()
        with self._connect() as conn:
            conn.execute(
                "UPDATE promotion_records SET receipt_hash = ? WHERE id = ?",
                (receipt_hash, row_id),
            )
            conn.commit()
        return PromotionRecord(
            model_id=model_id,
            from_stage=from_stage,
            to_stage=to_stage,
            evidence_refs=dict(evidence_refs),
            manifest_fingerprint=manifest_fingerprint,
            promoted_at=promoted_at,
            promoted_by=promoted_by,
            human_approved=human_approved,
            receipt_hash=receipt_hash,
        )

    def history(self, model_id: str, *, manifest_fingerprint: str | None = None) -> list[PromotionRecord]:
        """Records for ``model_id``; with ``manifest_fingerprint`` only those bound to
        that run manifest (HG-AUDIT-1025-01: a retrain is a new candidate)."""
        query = "SELECT * FROM promotion_records WHERE model_id = ?"
        params: tuple = (model_id,)
        if manifest_fingerprint is not None:
            query += " AND manifest_fingerprint = ?"
            params = (model_id, manifest_fingerprint)
        with self._connect() as conn:
            rows = conn.execute(query + " ORDER BY id ASC", params).fetchall()
        return [
            PromotionRecord(
                model_id=r["model_id"],
                from_stage=r["from_stage"],
                to_stage=r["to_stage"],
                evidence_refs=json.loads(r["evidence_refs"]),
                manifest_fingerprint=r["manifest_fingerprint"],
                promoted_at=r["promoted_at"],
                promoted_by=r["promoted_by"],
                human_approved=bool(r["human_approved"]),
                receipt_hash=r["receipt_hash"],
            )
            for r in rows
        ]

    def current_stage(self, model_id: str, *, manifest_fingerprint: str | None = None) -> str | None:
        history = self.history(model_id, manifest_fingerprint=manifest_fingerprint)
        return history[-1].to_stage if history else None
