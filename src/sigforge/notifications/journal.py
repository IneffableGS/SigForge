"""Append-only journal of every notification event the dispatcher evaluates (alerts page, CHG-2026-11-021).

The delivery ledger records delivery attempts only, by event id; an event the policy demoted (P3) or the
dedup store suppressed left no trace. On 2026-11-05 an unmapped alert state fell to P3 that way and nobody
could see it. The journal keeps, per evaluated event: type, entity, state, the policy's priority and reason,
whether it was delivered or why not, the title and a cut body. The daily report's HTML is not copied.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sigforge.notifications.event import NotificationEvent

BODY_MAX_CHARS = 2000
JOURNAL_FILENAME = "events.jsonl"


class NotificationJournal:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def record(self, event: NotificationEvent, *, human_priority: str, policy_reason: str, delivered: bool,
               suppressed: str | None, recorded_at: datetime, error: str | None = None) -> None:
        payload = event.payload or {}
        body = str(payload.get("body") or "")
        row: dict[str, Any] = {
            "recorded_at": recorded_at.isoformat(), "event_id": event.event_id, "event_type": event.event_type,
            "entity": event.entity, "entity_id": event.entity_id, "state": event.state,
            "observed_at": event.observed_at_utc.isoformat(), "evidence_ref": event.evidence_ref,
            "human_priority": human_priority, "policy_reason": policy_reason, "delivered": delivered,
            "suppressed": suppressed, "error": error,
            "title": str(payload.get("title") or payload.get("subject") or ""),
            "body": body if len(body) <= BODY_MAX_CHARS else body[:BODY_MAX_CHARS] + "…",
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def read(self) -> list[dict[str, Any]]:
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        rows = []
        for line in lines:
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
        return rows
