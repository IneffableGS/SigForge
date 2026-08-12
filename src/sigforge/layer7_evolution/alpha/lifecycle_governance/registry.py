"""Wave H1: alpha lifecycle registry (alpha_ref identity + append-only events).

Governs alpha_ref (signal-level) identity and lifecycle state. Distinct from
the model-level promotion registry: this tracks signals, not models. Append-
only, profile-isolated, fail-closed. No trading semantics touched.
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

INITIAL_STATE = "research"
VALID_STATES = frozenset(
    {"research", "shadow", "live", "suspended", "retired"}
)


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def _fingerprint(core: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(core).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class AlphaRecord:
    alpha_ref: str
    hypothesis_id: str
    model_id: str
    source: str
    evidence_fingerprints: dict[str, str]
    generation_run_id: str
    closure_receipt: str
    initial_state: str
    created_at: str
    receipt_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "hypothesis_id": self.hypothesis_id,
            "model_id": self.model_id,
            "source": self.source,
            "evidence_fingerprints": dict(self.evidence_fingerprints),
            "generation_run_id": self.generation_run_id,
            "closure_receipt": self.closure_receipt,
            "initial_state": self.initial_state,
            "created_at": self.created_at,
            "receipt_hash": self.receipt_hash,
        }


@dataclass(frozen=True)
class AlphaLifecycleEvent:
    event_id: str
    alpha_ref: str
    from_state: str
    to_state: str
    reason: str
    operator: str
    human_approved: bool
    evidence_refs: dict[str, str]
    created_at: str
    receipt_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "alpha_ref": self.alpha_ref,
            "from_state": self.from_state,
            "to_state": self.to_state,
            "reason": self.reason,
            "operator": self.operator,
            "human_approved": self.human_approved,
            "evidence_refs": dict(self.evidence_refs),
            "created_at": self.created_at,
            "receipt_hash": self.receipt_hash,
        }


class AlphaLifecycleRegistry:
    """Append-only sqlite registry (alpha_records + alpha_lifecycle_events)."""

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
                CREATE TABLE IF NOT EXISTS alpha_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    alpha_ref TEXT NOT NULL,
                    hypothesis_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    evidence_fingerprints TEXT NOT NULL,
                    generation_run_id TEXT NOT NULL,
                    closure_receipt TEXT NOT NULL,
                    initial_state TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    receipt_hash TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alpha_lifecycle_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL,
                    alpha_ref TEXT NOT NULL,
                    from_state TEXT NOT NULL,
                    to_state TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    operator TEXT NOT NULL,
                    human_approved INTEGER NOT NULL,
                    evidence_refs TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    receipt_hash TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_alpha_ref ON "
                "alpha_records(alpha_ref)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_alpha_event_ref ON "
                "alpha_lifecycle_events(alpha_ref)"
            )
            conn.commit()

    def register(
        self,
        *,
        alpha_ref: str,
        hypothesis_id: str,
        model_id: str = "",
        source: str,
        evidence_fingerprints: dict[str, str],
        generation_run_id: str = "",
        closure_receipt: str = "",
        created_at: str | None = None,
    ) -> AlphaRecord:
        if not alpha_ref:
            raise ValueError("alpha_ref required (fail-closed)")
        if not hypothesis_id and not generation_run_id:
            raise ValueError(
                "alpha requires hypothesis_id or generation_run_id (fail-closed)"
            )
        if not evidence_fingerprints:
            raise ValueError("alpha requires evidence fingerprints (fail-closed)")
        core = {
            "alpha_ref": alpha_ref,
            "hypothesis_id": hypothesis_id,
            "model_id": model_id,
            "source": source,
            "evidence_fingerprints": dict(sorted(evidence_fingerprints.items())),
            "generation_run_id": generation_run_id,
            "closure_receipt": closure_receipt,
            "initial_state": INITIAL_STATE,
        }
        record = AlphaRecord(
            alpha_ref=alpha_ref,
            hypothesis_id=hypothesis_id,
            model_id=model_id,
            source=source,
            evidence_fingerprints=dict(evidence_fingerprints),
            generation_run_id=generation_run_id,
            closure_receipt=closure_receipt,
            initial_state=INITIAL_STATE,
            created_at=created_at or datetime.now(timezone.utc).isoformat(),
            receipt_hash=_fingerprint(core),
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO alpha_records
                    (alpha_ref, hypothesis_id, model_id, source,
                     evidence_fingerprints, generation_run_id, closure_receipt,
                     initial_state, created_at, receipt_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.alpha_ref,
                    record.hypothesis_id,
                    record.model_id,
                    record.source,
                    json.dumps(record.evidence_fingerprints, sort_keys=True),
                    record.generation_run_id,
                    record.closure_receipt,
                    record.initial_state,
                    record.created_at,
                    record.receipt_hash,
                ),
            )
            conn.commit()
        return record

    def append_event(
        self,
        *,
        alpha_ref: str,
        from_state: str,
        to_state: str,
        reason: str,
        operator: str,
        human_approved: bool,
        evidence_refs: dict[str, str] | None = None,
        created_at: str | None = None,
    ) -> AlphaLifecycleEvent:
        if to_state not in VALID_STATES:
            raise ValueError(f"invalid alpha state: {to_state}")
        core = {
            "alpha_ref": alpha_ref,
            "from_state": from_state,
            "to_state": to_state,
            "reason": reason,
            "operator": operator,
            "human_approved": bool(human_approved),
            "evidence_refs": dict(sorted((evidence_refs or {}).items())),
        }
        fingerprint = _fingerprint(core)
        event = AlphaLifecycleEvent(
            event_id=f"ae_{fingerprint[:12]}",
            alpha_ref=alpha_ref,
            from_state=from_state,
            to_state=to_state,
            reason=reason,
            operator=operator,
            human_approved=bool(human_approved),
            evidence_refs=dict(evidence_refs or {}),
            created_at=created_at or datetime.now(timezone.utc).isoformat(),
            receipt_hash=fingerprint,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO alpha_lifecycle_events
                    (event_id, alpha_ref, from_state, to_state, reason,
                     operator, human_approved, evidence_refs, created_at,
                     receipt_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.alpha_ref,
                    event.from_state,
                    event.to_state,
                    event.reason,
                    event.operator,
                    1 if event.human_approved else 0,
                    json.dumps(event.evidence_refs, sort_keys=True),
                    event.created_at,
                    event.receipt_hash,
                ),
            )
            conn.commit()
        return event

    def history(self, alpha_ref: str) -> list[AlphaRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM alpha_records WHERE alpha_ref = ? ORDER BY id ASC",
                (alpha_ref,),
            ).fetchall()
        return [self._record_from_row(r) for r in rows]

    def history_events(self, alpha_ref: str) -> list[AlphaLifecycleEvent]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM alpha_lifecycle_events WHERE alpha_ref = ? "
                "ORDER BY id ASC",
                (alpha_ref,),
            ).fetchall()
        return [self._event_from_row(r) for r in rows]

    def all_refs(self) -> list[str]:
        """Read-only list of every registered alpha_ref (governance scope)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT alpha_ref FROM alpha_records ORDER BY alpha_ref"
            ).fetchall()
            return [row[0] for row in rows]

    def effective_state(self, alpha_ref: str) -> str:
        events = self.history_events(alpha_ref)
        if events:
            return events[-1].to_state
        return INITIAL_STATE

    def status(self, alpha_ref: str) -> dict[str, Any]:
        records = self.history(alpha_ref)
        events = self.history_events(alpha_ref)
        latest = records[-1] if records else None
        return {
            "alpha_ref": alpha_ref,
            "available": bool(latest),
            "state": self.effective_state(alpha_ref),
            "record": latest.to_dict() if latest is not None else None,
            "event_count": len(events),
            "events": [e.to_dict() for e in events],
        }

    @staticmethod
    def _record_from_row(row: sqlite3.Row) -> AlphaRecord:
        return AlphaRecord(
            alpha_ref=row["alpha_ref"],
            hypothesis_id=row["hypothesis_id"],
            model_id=row["model_id"],
            source=row["source"],
            evidence_fingerprints=dict(json.loads(row["evidence_fingerprints"])),
            generation_run_id=row["generation_run_id"],
            closure_receipt=row["closure_receipt"],
            initial_state=row["initial_state"],
            created_at=row["created_at"],
            receipt_hash=row["receipt_hash"],
        )

    @staticmethod
    def _event_from_row(row: sqlite3.Row) -> AlphaLifecycleEvent:
        return AlphaLifecycleEvent(
            event_id=row["event_id"],
            alpha_ref=row["alpha_ref"],
            from_state=row["from_state"],
            to_state=row["to_state"],
            reason=row["reason"],
            operator=row["operator"],
            human_approved=bool(row["human_approved"]),
            evidence_refs=dict(json.loads(row["evidence_refs"])),
            created_at=row["created_at"],
            receipt_hash=row["receipt_hash"],
        )
