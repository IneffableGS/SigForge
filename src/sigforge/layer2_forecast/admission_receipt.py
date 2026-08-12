"""Sprint 17 Commit 3: persisted admission receipts (audit chain).

Receipts are append-only and profile-isolated. They are audit artifacts only:
a receipt write failure NEVER bypasses or changes the admission verdict (the
error is surfaced as receipt_error + warning). Writes are throttled (once per
artifact+stage+outcome per process) so admission never becomes high-frequency
runtime I/O.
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
class AdmissionReceipt:
    model_id: str
    artifact_fingerprint: str
    manifest_fingerprint: str
    target_stage: str
    effective_stage: str
    lifecycle_state: str
    allowed: bool
    created_at: str
    receipt_hash: str

    def __post_init__(self) -> None:
        if not self.receipt_hash:
            core = {
                "model_id": self.model_id,
                "artifact_fingerprint": self.artifact_fingerprint,
                "manifest_fingerprint": self.manifest_fingerprint,
                "target_stage": self.target_stage,
                "effective_stage": self.effective_stage,
                "lifecycle_state": self.lifecycle_state,
                "allowed": self.allowed,
            }
            object.__setattr__(
                self,
                "receipt_hash",
                hashlib.sha256(
                    _canonical_json(core).encode("utf-8")
                ).hexdigest(),
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "artifact_fingerprint": self.artifact_fingerprint,
            "manifest_fingerprint": self.manifest_fingerprint,
            "target_stage": self.target_stage,
            "effective_stage": self.effective_stage,
            "lifecycle_state": self.lifecycle_state,
            "allowed": self.allowed,
            "created_at": self.created_at,
            "receipt_hash": self.receipt_hash,
        }


class AdmissionReceiptRegistry:
    """Append-only sqlite receipt ledger (INSERT + SELECT only)."""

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
                CREATE TABLE IF NOT EXISTS admission_receipts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_id TEXT NOT NULL,
                    artifact_fingerprint TEXT NOT NULL,
                    manifest_fingerprint TEXT NOT NULL,
                    target_stage TEXT NOT NULL,
                    effective_stage TEXT NOT NULL,
                    lifecycle_state TEXT NOT NULL,
                    allowed INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    receipt_hash TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_receipt_model ON "
                "admission_receipts(model_id)"
            )
            conn.commit()

    def record(
        self,
        *,
        model_id: str,
        artifact_fingerprint: str,
        manifest_fingerprint: str,
        target_stage: str,
        effective_stage: str,
        lifecycle_state: str,
        allowed: bool,
        created_at: str | None = None,
    ) -> AdmissionReceipt:
        receipt = AdmissionReceipt(
            model_id=model_id,
            artifact_fingerprint=artifact_fingerprint,
            manifest_fingerprint=manifest_fingerprint,
            target_stage=target_stage,
            effective_stage=effective_stage,
            lifecycle_state=lifecycle_state,
            allowed=bool(allowed),
            created_at=created_at or datetime.now(timezone.utc).isoformat(),
            receipt_hash="",
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO admission_receipts
                    (model_id, artifact_fingerprint, manifest_fingerprint,
                     target_stage, effective_stage, lifecycle_state, allowed,
                     created_at, receipt_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt.model_id,
                    receipt.artifact_fingerprint,
                    receipt.manifest_fingerprint,
                    receipt.target_stage,
                    receipt.effective_stage,
                    receipt.lifecycle_state,
                    1 if receipt.allowed else 0,
                    receipt.created_at,
                    receipt.receipt_hash,
                ),
            )
            conn.commit()
        return receipt

    def history(self, model_id: str | None = None) -> list[AdmissionReceipt]:
        with self._connect() as conn:
            if model_id is None:
                rows = conn.execute(
                    "SELECT * FROM admission_receipts ORDER BY id ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM admission_receipts WHERE model_id = ? "
                    "ORDER BY id ASC",
                    (model_id,),
                ).fetchall()
        return [self._from_row(r) for r in rows]

    @staticmethod
    def _from_row(row: sqlite3.Row) -> AdmissionReceipt:
        return AdmissionReceipt(
            model_id=row["model_id"],
            artifact_fingerprint=row["artifact_fingerprint"],
            manifest_fingerprint=row["manifest_fingerprint"],
            target_stage=row["target_stage"],
            effective_stage=row["effective_stage"],
            lifecycle_state=row["lifecycle_state"],
            allowed=bool(row["allowed"]),
            created_at=row["created_at"],
            receipt_hash=row["receipt_hash"],
        )
