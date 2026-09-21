"""M-04 — notification dedup / state-transition / recovery.

Human-disturbance model (HG-NOTIFY-IMPLEMENT-02 §12-§13)::

    first occurrence            -> notify
    persistent same state       -> no repeated immediate notification
    impact escalation           -> notify once
    state transition            -> notify once
    recovery                    -> notify once

Persistent state must not spam. A watchdog that is still failing every hour
records the occurrence count; it does not re-alert. The RECOVERED notice is the
one notification that is delivered even though the *steady-state* priority of
the recovered event is ``P3``: the human was already disturbed, and going quiet
without telling them would be worse than one stand-down message.

This module owns *only* notification-side state (``data/<env>/notifications/
dedup_state.json``). It never reads or writes business state.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.policy import rank

REASON_FIRST = "first_occurrence"
REASON_PERSISTENT = "persistent_state"
REASON_ESCALATION = "impact_escalation"
REASON_RECOVERY = "recovery"
REASON_TRANSITION = "state_transition"


def notifications_dir(data_dir: str | Path) -> Path:
    """Canonical location for notification-side persistence."""
    return Path(data_dir) / "notifications"


@dataclass(frozen=True)
class DedupDecision:
    deliver: bool
    reason: str
    occurrence: int

    @property
    def recovery(self) -> bool:
        return self.reason == REASON_RECOVERY


class NotificationDedupStore:
    """Append-updated JSON map keyed by ``event_type|entity:entity_id``."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def _load(self) -> dict[str, dict[str, Any]]:
        if not self._path.exists():
            return {}
        raw = self._path.read_text(encoding="utf-8").strip()
        if not raw:
            return {}
        return json.loads(raw)

    def _save(self, data: dict[str, dict[str, Any]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def previous_state(self, event: NotificationEvent) -> str | None:
        """Last observed state for this entity — feeds policy reversal detection."""
        row = self._load().get(event.dedup_key)
        if not row:
            return None
        state = row.get("state")
        return str(state) if state else None

    def observe(
        self,
        event: NotificationEvent,
        *,
        human_priority: str,
        deliverable: bool,
        now: datetime | None = None,
    ) -> DedupDecision:
        """Classify this occurrence and persist the observation.

        ``deliverable`` is the policy's steady-state verdict (P0/P1/P2 are
        immediate; P3 is not). It gates fresh and transition notifications but
        never gates a recovery notice.
        """
        stamp = _stamp(now)
        data = self._load()
        row = data.get(event.dedup_key) or {}
        notified_priority = row.get("notified_priority")
        previous_state = row.get("state")
        occurrence = int(row.get("occurrence") or 0) + 1

        worse = bool(notified_priority) and rank(human_priority) < rank(str(notified_priority))
        calmer = bool(notified_priority) and rank(human_priority) > rank(str(notified_priority))
        if not row:
            deliver, reason = deliverable, REASON_FIRST
        elif not notified_priority:
            # Recorded before (e.g. at P3) but never actually delivered. The
            # first occurrence that reaches a human is still a first occurrence.
            deliver, reason = (
                (True, REASON_FIRST) if deliverable else (False, REASON_PERSISTENT)
            )
        elif previous_state == event.state:
            deliver, reason = (True, REASON_ESCALATION) if worse else (False, REASON_PERSISTENT)
        elif calmer:
            # The previously disturbing condition cleared: one stand-down notice.
            deliver, reason = True, REASON_RECOVERY
        elif worse:
            deliver, reason = True, REASON_ESCALATION
        else:
            deliver, reason = deliverable, REASON_TRANSITION

        row.update(
            {
                "state": event.state,
                "priority": human_priority,
                "occurrence": occurrence,
                "last_seen_utc": stamp,
            }
        )
        row.setdefault("first_seen_utc", stamp)
        row.setdefault("notified_priority", None)
        row.setdefault("last_notified_utc", None)
        data[event.dedup_key] = row
        self._save(data)
        return DedupDecision(deliver=deliver, reason=reason, occurrence=occurrence)

    def mark_notified(
        self,
        event: NotificationEvent,
        *,
        human_priority: str,
        now: datetime | None = None,
    ) -> None:
        """Record that a notification for this entity was actually delivered."""
        data = self._load()
        row = data.get(event.dedup_key)
        if row is None:
            return
        row["notified_priority"] = human_priority
        row["last_notified_utc"] = _stamp(now)
        data[event.dedup_key] = row
        self._save(data)

    def snapshot(self) -> dict[str, dict[str, Any]]:
        return self._load()


def _stamp(now: datetime | None) -> str:
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).isoformat()
