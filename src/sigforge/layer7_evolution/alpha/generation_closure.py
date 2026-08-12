"""Sprint 30: generation -> validation -> promotion closure + eligibility.

Closes an alpha generation run with validation envelope fingerprints and a
promotion receipt (append-only). Online-learning eligibility is a read-only
fail-closed gate: ALL of generation closure, stable scorecard, drift/decay
monitoring, model versioning, and dry-run policy are required. Never enables
learning, never promotes, never trades.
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
class AlphaGenerationClosure:
    closure_id: str
    generation_run_id: str
    validation_envelopes: dict[str, str]
    promotion_stage: str
    promotion_receipt: str
    registered_by: str
    created_at: str
    closure_fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "closure_id": self.closure_id,
            "generation_run_id": self.generation_run_id,
            "validation_envelopes": dict(self.validation_envelopes),
            "promotion_stage": self.promotion_stage,
            "promotion_receipt": self.promotion_receipt,
            "registered_by": self.registered_by,
            "created_at": self.created_at,
            "closure_fingerprint": self.closure_fingerprint,
        }


def build_alpha_generation_closure(
    *,
    generation_run_id: str,
    validation_envelopes: dict[str, str],
    promotion_stage: str,
    promotion_receipt: str,
    registered_by: str,
    created_at: str | None = None,
) -> AlphaGenerationClosure:
    core = {
        "generation_run_id": generation_run_id,
        "validation_envelopes": dict(sorted(validation_envelopes.items())),
        "promotion_stage": promotion_stage,
        "promotion_receipt": promotion_receipt,
        "registered_by": registered_by,
    }
    fingerprint = hashlib.sha256(
        _canonical_json(core).encode("utf-8")
    ).hexdigest()
    return AlphaGenerationClosure(
        closure_id=f"gc_{fingerprint[:12]}",
        generation_run_id=generation_run_id,
        validation_envelopes=dict(validation_envelopes),
        promotion_stage=promotion_stage,
        promotion_receipt=promotion_receipt,
        registered_by=registered_by,
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
        closure_fingerprint=fingerprint,
    )


class AlphaGenerationClosureRegistry:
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
                CREATE TABLE IF NOT EXISTS alpha_generation_closures (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    closure_id TEXT NOT NULL,
                    generation_run_id TEXT NOT NULL,
                    validation_envelopes TEXT NOT NULL,
                    promotion_stage TEXT NOT NULL,
                    promotion_receipt TEXT NOT NULL,
                    registered_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    closure_fingerprint TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def record_closure(
        self,
        *,
        closure: AlphaGenerationClosure,
        generation_run_exists: Callable[[str], bool],
    ) -> AlphaGenerationClosure:
        if not generation_run_exists(closure.generation_run_id):
            raise ValueError(
                "closure denied: generation run does not exist (fail-closed)"
            )
        if not closure.validation_envelopes:
            raise ValueError("closure denied: validation envelopes missing")
        if not closure.promotion_stage or not closure.promotion_receipt:
            raise ValueError("closure denied: promotion stage/receipt missing")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO alpha_generation_closures
                    (closure_id, generation_run_id, validation_envelopes,
                     promotion_stage, promotion_receipt, registered_by,
                     created_at, closure_fingerprint)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    closure.closure_id,
                    closure.generation_run_id,
                    json.dumps(closure.validation_envelopes, sort_keys=True),
                    closure.promotion_stage,
                    closure.promotion_receipt,
                    closure.registered_by,
                    closure.created_at,
                    closure.closure_fingerprint,
                ),
            )
            conn.commit()
        return closure

    def history(self) -> list[AlphaGenerationClosure]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM alpha_generation_closures ORDER BY id ASC"
            ).fetchall()
        return [self._from_row(r) for r in rows]

    def latest(self) -> AlphaGenerationClosure | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM alpha_generation_closures ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return self._from_row(row) if row is not None else None

    @staticmethod
    def _from_row(row: sqlite3.Row) -> AlphaGenerationClosure:
        return AlphaGenerationClosure(
            closure_id=row["closure_id"],
            generation_run_id=row["generation_run_id"],
            validation_envelopes=dict(json.loads(row["validation_envelopes"])),
            promotion_stage=row["promotion_stage"],
            promotion_receipt=row["promotion_receipt"],
            registered_by=row["registered_by"],
            created_at=row["created_at"],
            closure_fingerprint=row["closure_fingerprint"],
        )


@dataclass(frozen=True)
class OnlineLearningEligibility:
    eligible: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"eligible": self.eligible, "reasons": list(self.reasons)}


def evaluate_online_learning_eligibility(
    *,
    generation_closed: bool,
    scorecard_stable: bool,
    drift_monitored: bool,
    model_versioning_exists: bool,
    policy_dry_run: bool,
) -> OnlineLearningEligibility:
    """Read-only gate: ALL preconditions required (ADR-0303)."""
    missing: list[str] = []
    if not generation_closed:
        missing.append("generation closure missing")
    if not scorecard_stable:
        missing.append("scorecard not stable")
    if not drift_monitored:
        missing.append("drift/decay monitoring missing")
    if not model_versioning_exists:
        missing.append("model versioning missing")
    if not policy_dry_run:
        missing.append("online-learning policy not dry_run")
    return OnlineLearningEligibility(
        eligible=not missing,
        reasons=tuple(missing),
    )
