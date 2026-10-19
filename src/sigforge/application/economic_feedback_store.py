"""Durable append-only storage for human-gated Economic Feedback records.

The store requires an explicit database path and has no production default.
It stores exact EconomicSample snapshots, typed Findings, and non-dispatchable
pending Intent records in one SQLite transaction. It is not a scheduler,
outbox consumer, approval service, or ResearchIntent release adapter.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.economic_evaluation_boundary import (
    evaluation_finding_for_sample,
)
from sigforge.contracts.canonical_serialization import canonical_json
from sigforge.contracts.economic_feedback import (
    EconomicFeedbackFindingV1,
    EconomicFeedbackIntentV1,
    EconomicFeedbackTargetBasisV1,
)
from sigforge.contracts.economic_sample import EconomicSample

_SCHEMA = """
CREATE TABLE IF NOT EXISTS economic_feedback_records (
    record_kind TEXT NOT NULL CHECK (record_kind IN ('finding', 'intent')),
    record_id TEXT NOT NULL,
    source_finding_id TEXT,
    payload_json TEXT NOT NULL,
    recorded_at_utc TEXT NOT NULL,
    PRIMARY KEY (record_kind, record_id)
);
CREATE INDEX IF NOT EXISTS idx_economic_feedback_finding_source
    ON economic_feedback_records(source_finding_id);
CREATE TRIGGER IF NOT EXISTS economic_feedback_intent_requires_finding
BEFORE INSERT ON economic_feedback_records
WHEN NEW.record_kind = 'intent' AND NOT EXISTS (
    SELECT 1 FROM economic_feedback_records
    WHERE record_kind = 'finding' AND record_id = NEW.source_finding_id
)
BEGIN SELECT RAISE(ABORT, 'economic_feedback_finding_missing'); END;
CREATE TRIGGER IF NOT EXISTS economic_feedback_no_update
BEFORE UPDATE ON economic_feedback_records
BEGIN SELECT RAISE(ABORT, 'economic_feedback_append_only'); END;
CREATE TRIGGER IF NOT EXISTS economic_feedback_no_delete
BEFORE DELETE ON economic_feedback_records
BEGIN SELECT RAISE(ABORT, 'economic_feedback_append_only'); END;
"""


class EconomicFeedbackStoreError(RuntimeError):
    """Fail-closed durable feedback-store error."""


@dataclass(frozen=True)
class EconomicFeedbackRecordMetadata:
    """Immutable persistence metadata; excluded from record identity."""

    record_kind: str
    record_id: str
    recorded_at_utc: str


class EconomicFeedbackStore:
    """Append-only, content-addressed feedback records; no dispatch behavior."""

    def __init__(self, path: Path | str) -> None:
        if path in (None, ""):
            raise EconomicFeedbackStoreError("DATABASE_PATH_REQUIRED")
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self._connect() as connection:
                connection.executescript(_SCHEMA)
        except sqlite3.Error as exc:
            raise EconomicFeedbackStoreError("STORE_SCHEMA_UNAVAILABLE") from exc

    @property
    def path(self) -> Path:
        return self._path

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self._path), timeout=30.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def record_sample(
        self,
        sample: EconomicSample,
        *,
        target_resolution_basis: EconomicFeedbackTargetBasisV1 | None = None,
    ) -> tuple[EconomicFeedbackFindingV1, EconomicFeedbackIntentV1]:
        """Persist one exact sample snapshot, finding and pending intent atomically.

        A supplied target basis is only an unverified claim for human review.
        The resulting record always remains pending and cannot be released here.
        """
        if not isinstance(sample, EconomicSample):
            raise EconomicFeedbackStoreError("SAMPLE_NOT_CANONICAL")
        if target_resolution_basis is not None and not isinstance(
            target_resolution_basis, EconomicFeedbackTargetBasisV1
        ):
            raise EconomicFeedbackStoreError("TARGET_BASIS_NON_CANONICAL")

        try:
            projection = evaluation_finding_for_sample(sample)
            finding = EconomicFeedbackFindingV1.from_boundary_projection(
                sample=sample,
                projection=projection,
            )
            intent = EconomicFeedbackIntentV1.from_finding(
                finding,
                target_resolution_basis=target_resolution_basis,
            )
        except Exception as exc:  # noqa: BLE001 - invalid provenance fails closed
            raise EconomicFeedbackStoreError(
                f"FEEDBACK_RECORD_INVALID:{exc}"
            ) from exc

        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                self._insert_once(
                    connection,
                    record_kind="finding",
                    record_id=finding.finding_id,
                    source_finding_id=finding.finding_id,
                    payload=finding.model_dump(mode="json"),
                )
                self._insert_once(
                    connection,
                    record_kind="intent",
                    record_id=intent.intent_id,
                    source_finding_id=finding.finding_id,
                    payload=intent.model_dump(mode="json"),
                )
                connection.commit()
        except EconomicFeedbackStoreError:
            raise
        except sqlite3.Error as exc:
            try:
                connection.rollback()
            except (UnboundLocalError, sqlite3.Error):
                pass
            raise EconomicFeedbackStoreError(
                f"TRANSACTION_FAILED:{exc}"
            ) from exc
        return finding, intent

    @staticmethod
    def _insert_once(
        connection: sqlite3.Connection,
        *,
        record_kind: str,
        record_id: str,
        source_finding_id: str,
        payload: dict[str, Any],
    ) -> bool:
        serialized = canonical_json(payload)
        existing = connection.execute(
            """SELECT payload_json FROM economic_feedback_records
               WHERE record_kind = ? AND record_id = ?""",
            (record_kind, record_id),
        ).fetchone()
        if existing is not None:
            if existing["payload_json"] == serialized:
                return False
            raise EconomicFeedbackStoreError("RECORD_ID_COLLISION")
        connection.execute(
            """INSERT INTO economic_feedback_records
               (record_kind, record_id, source_finding_id, payload_json, recorded_at_utc)
               VALUES (?, ?, ?, ?, ?)""",
            (
                record_kind,
                record_id,
                source_finding_id,
                serialized,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        return True

    def find_finding(self, finding_id: str) -> EconomicFeedbackFindingV1:
        return self._find(
            record_kind="finding",
            record_id=finding_id,
            model=EconomicFeedbackFindingV1,
        )

    def find_intent(self, intent_id: str) -> EconomicFeedbackIntentV1:
        return self._find(
            record_kind="intent",
            record_id=intent_id,
            model=EconomicFeedbackIntentV1,
        )

    def _find(self, *, record_kind: str, record_id: str, model: type):
        if not isinstance(record_id, str) or not record_id.strip():
            raise EconomicFeedbackStoreError("RECORD_ID_MISSING")
        try:
            with self._connect() as connection:
                row = connection.execute(
                    """SELECT payload_json, source_finding_id FROM economic_feedback_records
                       WHERE record_kind = ? AND record_id = ?""",
                    (record_kind, record_id),
                ).fetchone()
        except sqlite3.Error as exc:
            raise EconomicFeedbackStoreError("STORE_READ_FAILED") from exc
        if row is None:
            raise EconomicFeedbackStoreError(f"{record_kind.upper()}_NOT_FOUND")
        try:
            record = model.model_validate_json(row["payload_json"])
        except Exception as exc:  # noqa: BLE001 - corrupt record fails closed
            raise EconomicFeedbackStoreError("STORE_RECORD_CORRUPT") from exc
        stored_id = record.finding_id if record_kind == "finding" else record.intent_id
        if stored_id != record_id:
            raise EconomicFeedbackStoreError("STORE_RECORD_ID_MISMATCH")
        if row["source_finding_id"] != record.finding_id:
            raise EconomicFeedbackStoreError("SOURCE_BINDING_MISMATCH")
        if canonical_json(record.model_dump(mode="json")) != row["payload_json"]:
            raise EconomicFeedbackStoreError("STORE_RECORD_CORRUPT")
        if record_kind == "intent":
            finding = self.find_finding(record.finding_id)
            if (
                record.economic_sample_id != finding.economic_sample_id
                or record.sample_snapshot_fingerprint
                != finding.sample_snapshot_fingerprint
            ):
                raise EconomicFeedbackStoreError("INTENT_FINDING_BINDING_MISMATCH")
        return record

    def record_metadata(
        self, record_kind: str, record_id: str
    ) -> EconomicFeedbackRecordMetadata:
        if record_kind not in ("finding", "intent"):
            raise EconomicFeedbackStoreError("RECORD_KIND_INVALID")
        if not isinstance(record_id, str) or not record_id.strip():
            raise EconomicFeedbackStoreError("RECORD_ID_MISSING")
        try:
            with self._connect() as connection:
                row = connection.execute(
                    """SELECT recorded_at_utc FROM economic_feedback_records
                       WHERE record_kind = ? AND record_id = ?""",
                    (record_kind, record_id),
                ).fetchone()
        except sqlite3.Error as exc:
            raise EconomicFeedbackStoreError("STORE_READ_FAILED") from exc
        if row is None:
            raise EconomicFeedbackStoreError("RECORD_NOT_FOUND")
        try:
            recorded_at = datetime.fromisoformat(row["recorded_at_utc"])
        except (TypeError, ValueError) as exc:
            raise EconomicFeedbackStoreError("RECORD_TIMESTAMP_INVALID") from exc
        if recorded_at.tzinfo is None or recorded_at.utcoffset() is None:
            raise EconomicFeedbackStoreError("RECORD_TIMESTAMP_NOT_UTC_AWARE")
        return EconomicFeedbackRecordMetadata(
            record_kind=record_kind,
            record_id=record_id,
            recorded_at_utc=recorded_at.astimezone(timezone.utc).isoformat(),
        )

    def intents_for_finding(
        self, finding_id: str
    ) -> tuple[EconomicFeedbackIntentV1, ...]:
        if not isinstance(finding_id, str) or not finding_id.strip():
            raise EconomicFeedbackStoreError("FINDING_ID_MISSING")
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """SELECT record_id, payload_json FROM economic_feedback_records
                       WHERE record_kind = 'intent' AND source_finding_id = ?
                       ORDER BY record_id""",
                    (finding_id,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise EconomicFeedbackStoreError("STORE_READ_FAILED") from exc
        intents = []
        for row in rows:
            intent = self.find_intent(row["record_id"])
            if intent.finding_id != finding_id:
                raise EconomicFeedbackStoreError("INTENT_FINDING_BINDING_MISMATCH")
            intents.append(intent)
        return tuple(intents)

    def pending_intents(self) -> tuple[EconomicFeedbackIntentV1, ...]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """SELECT record_id FROM economic_feedback_records
                       WHERE record_kind = 'intent' ORDER BY record_id"""
                ).fetchall()
        except sqlite3.Error as exc:
            raise EconomicFeedbackStoreError("STORE_READ_FAILED") from exc
        intents = tuple(self.find_intent(row["record_id"]) for row in rows)
        if any(intent.human_review_status != "PENDING_HUMAN_REVIEW" for intent in intents):
            raise EconomicFeedbackStoreError("NON_PENDING_INTENT_IN_STORE")
        return intents

    def counts(self) -> dict[str, int]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """SELECT record_kind, COUNT(*) AS count
                       FROM economic_feedback_records GROUP BY record_kind"""
                ).fetchall()
        except sqlite3.Error as exc:
            raise EconomicFeedbackStoreError("STORE_READ_FAILED") from exc
        counts = {"findings": 0, "intents": 0}
        for row in rows:
            if row["record_kind"] == "finding":
                counts["findings"] = int(row["count"])
            elif row["record_kind"] == "intent":
                counts["intents"] = int(row["count"])
        return counts
