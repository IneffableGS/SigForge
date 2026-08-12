"""Sprint 15: model lifecycle registry + read-only health recommender.

Model lifecycle is HUMAN-DRIVEN: suspension / revalidation are explicit CLI
events with reason + operator; nothing here auto-suspends, auto-demotes,
auto-kills, or auto-promotes. The registry is append-only and profile-isolated.

Admission consumes the effective state; a suspended model is BLOCKED at
runtime even if promotion records still allow the stage. For demo/small_live,
an explicit ``model-lifecycle init`` is REQUIRED (missing registry = fail
closed, never "missing = active").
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

EVENT_INITIALIZED = "INITIALIZED"
EVENT_SUSPENDED = "SUSPENDED"
EVENT_REVALIDATED = "REVALIDATED"
EVENT_DEMOTED = "DEMOTED"
EVENT_KILLED = "KILLED"

STATE_ACTIVE = "active"
STATE_SUSPENDED = "suspended"
STATE_DEMOTED = "demoted"
STATE_KILLED = "killed"

REQUIRE_LIFECYCLE_STAGES = frozenset({"demo", "small_live"})


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


@dataclass(frozen=True)
class LifecycleEvent:
    model_id: str
    event: str
    reason: str
    operator: str
    created_at: str
    receipt_hash: str
    to_stage: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "event": self.event,
            "reason": self.reason,
            "operator": self.operator,
            "created_at": self.created_at,
            "receipt_hash": self.receipt_hash,
            "to_stage": self.to_stage,
        }


class ModelLifecycleRegistry:
    """Append-only sqlite lifecycle ledger (INSERT + SELECT only)."""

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
                CREATE TABLE IF NOT EXISTS model_lifecycle_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_id TEXT NOT NULL,
                    event TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    operator TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    receipt_hash TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_lifecycle_model ON "
                "model_lifecycle_events(model_id)"
            )
            cols = [
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(model_lifecycle_events)")
            ]
            if "to_stage" not in cols:
                conn.execute(
                    "ALTER TABLE model_lifecycle_events "
                    "ADD COLUMN to_stage TEXT NOT NULL DEFAULT ''"
                )
            conn.commit()

    def init(self, *, operator: str) -> LifecycleEvent:
        """Explicit initialization (required for demo/small_live fail-closed)."""
        return self.record_event(
            model_id="*",
            event=EVENT_INITIALIZED,
            reason="explicit lifecycle registry initialization",
            operator=operator,
        )

    def record_event(
        self,
        model_id: str,
        event: str,
        *,
        reason: str,
        operator: str,
        created_at: str | None = None,
        to_stage: str = "",
    ) -> LifecycleEvent:
        if event not in {
            EVENT_INITIALIZED,
            EVENT_SUSPENDED,
            EVENT_REVALIDATED,
            EVENT_DEMOTED,
            EVENT_KILLED,
        }:
            raise ValueError(f"unsupported lifecycle event: {event}")
        if self.is_killed(model_id):
            raise ValueError(
                f"model {model_id} is permanently killed; no lifecycle events allowed"
            )
        if event == EVENT_DEMOTED and not to_stage:
            raise ValueError("DEMOTED requires to_stage")
        core = {
            "model_id": model_id,
            "event": event,
            "reason": reason,
            "operator": operator,
            "to_stage": to_stage,
        }
        receipt_hash = hashlib.sha256(
            _canonical_json(core).encode("utf-8")
        ).hexdigest()
        event_record = LifecycleEvent(
            model_id=model_id,
            event=event,
            reason=reason,
            operator=operator,
            created_at=created_at or datetime.now(timezone.utc).isoformat(),
            receipt_hash=receipt_hash,
            to_stage=to_stage,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO model_lifecycle_events
                    (model_id, event, reason, operator, created_at, receipt_hash, to_stage)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_record.model_id,
                    event_record.event,
                    event_record.reason,
                    event_record.operator,
                    event_record.created_at,
                    event_record.receipt_hash,
                    event_record.to_stage,
                ),
            )
            conn.commit()
        return event_record

    def history(self, model_id: str | None = None) -> list[LifecycleEvent]:
        with self._connect() as conn:
            if model_id is None:
                rows = conn.execute(
                    "SELECT * FROM model_lifecycle_events ORDER BY id ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM model_lifecycle_events WHERE model_id = ? "
                    "ORDER BY id ASC",
                    (model_id,),
                ).fetchall()
        return [self._from_row(r) for r in rows]

    def effective_state(self, model_id: str) -> str:
        """SUSPENDED unless a later REVALIDATED exists; no events => active."""
        events = self.history(model_id)
        if not events:
            return STATE_ACTIVE
        latest = events[-1]
        if latest.event == EVENT_KILLED:
            return STATE_KILLED
        if latest.event == EVENT_SUSPENDED:
            return STATE_SUSPENDED
        if latest.event == EVENT_DEMOTED:
            return STATE_DEMOTED
        return STATE_ACTIVE

    def is_killed(self, model_id: str) -> bool:
        return self.effective_state(model_id) == STATE_KILLED

    def latest_demotion(self, model_id: str):
        demotions = [
            e for e in self.history(model_id) if e.event == EVENT_DEMOTED
        ]
        return demotions[-1] if demotions else None

    @staticmethod
    def _from_row(row: sqlite3.Row) -> LifecycleEvent:
        return LifecycleEvent(
            model_id=row["model_id"],
            event=row["event"],
            reason=row["reason"],
            operator=row["operator"],
            created_at=row["created_at"],
            receipt_hash=row["receipt_hash"],
            to_stage=str(row["to_stage"] or ""),
        )


@dataclass(frozen=True)
class ModelHealthCheck:
    healthy: bool
    suspend_recommended: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "healthy": self.healthy,
            "suspend_recommended": self.suspend_recommended,
            "reasons": list(self.reasons),
        }


def evaluate_model_health(
    *,
    decay: float | None = None,
    oos_ic_mean: float | None = None,
    walk_forward_passed: bool | None = None,
    risk_breach: bool = False,
    decay_threshold: float = 0.5,
    min_oos_ic: float = 0.02,
) -> ModelHealthCheck:
    """Read-only advisory: would this model be suspend-recommended?

    Never writes, never suspends - returns a recommendation + reasons only.
    """
    reasons: list[str] = []
    if decay is not None and decay > decay_threshold:
        reasons.append(f"decay {decay} above threshold {decay_threshold}")
    if oos_ic_mean is not None and oos_ic_mean < min_oos_ic:
        reasons.append(f"oos_ic_mean {oos_ic_mean} below threshold {min_oos_ic}")
    if walk_forward_passed is False:
        reasons.append("walk-forward not passed")
    if risk_breach:
        reasons.append("risk breach")
    return ModelHealthCheck(
        healthy=not reasons,
        suspend_recommended=bool(reasons),
        reasons=tuple(reasons),
    )
