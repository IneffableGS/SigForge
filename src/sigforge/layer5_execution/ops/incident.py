from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

SEVERITIES = frozenset({"SEV1", "SEV2", "SEV3"})
STATUSES = frozenset({"OPEN", "CLOSED"})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Incident:
    incident_id: str
    opened_at: str
    severity: str
    source: str
    reason: str
    status: str = "OPEN"
    closed_at: str | None = None
    close_reason: str | None = None
    check: str | None = None

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "opened_at": self.opened_at,
            "severity": self.severity,
            "source": self.source,
            "reason": self.reason,
            "status": self.status,
            "closed_at": self.closed_at,
            "close_reason": self.close_reason,
            "check": self.check,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Incident":
        return cls(
            incident_id=str(data["incident_id"]),
            opened_at=str(data.get("opened_at", "")),
            severity=str(data.get("severity", "SEV3")),
            source=str(data.get("source", "")),
            reason=str(data.get("reason", "")),
            status=str(data.get("status", "OPEN")),
            closed_at=data.get("closed_at"),
            close_reason=data.get("close_reason"),
            check=data.get("check"),
        )


class IncidentLog:
    """Durable append-only ops incident log (independent Repository blob)."""

    def __init__(self, repository, *, key: str = "ops_incidents", cap: int = 200) -> None:
        self._repo = repository
        self._key = key
        self._cap = int(cap)

    def _load(self) -> list[dict]:
        raw = self._repo.get_state(self._key, "[]")
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            return []
        return list(data) if isinstance(data, list) else []

    def _save(self, rows: list[dict]) -> None:
        if len(rows) > self._cap:
            rows = rows[-self._cap :]
        self._repo.set_state(self._key, json.dumps(rows, ensure_ascii=False))

    def open_incident(
        self,
        *,
        severity: str,
        source: str,
        reason: str,
        now: str | None = None,
        incident_id: str | None = None,
        check: str | None = None,
    ) -> Incident:
        if severity not in SEVERITIES:
            raise ValueError(f"unknown severity: {severity!r}")
        resolved_source = f"ops:{check}" if check else source
        incident = Incident(
            incident_id=incident_id or uuid4().hex,
            opened_at=now or _now(),
            severity=severity,
            source=resolved_source,
            reason=reason,
            status="OPEN",
            check=check,
        )
        rows = self._load()
        rows.append(incident.to_dict())
        self._save(rows)
        return incident

    def close_incident(self, incident_id: str, *, reason: str, now: str | None = None) -> bool:
        rows = self._load()
        changed = False
        for row in rows:
            if row.get("incident_id") == incident_id and row.get("status") == "OPEN":
                row["status"] = "CLOSED"
                row["closed_at"] = now or _now()
                row["close_reason"] = reason
                changed = True
                break
        if changed:
            self._save(rows)
        return changed

    def list_open(self) -> list[Incident]:
        return [Incident.from_dict(r) for r in self._load() if r.get("status") == "OPEN"]

    def list_all(self) -> list[Incident]:
        return [Incident.from_dict(r) for r in self._load()]

    def find_open_by_check(self, check: str):
        for inc in self.list_open():
            if inc.check == check:
                return inc
        return None

    def close_by_check(self, check: str, *, reason: str, now: str | None = None) -> bool:
        rows = self._load()
        changed = False
        for row in rows:
            if row.get("check") == check and row.get("status") == "OPEN":
                row["status"] = "CLOSED"
                row["closed_at"] = now or _now()
                row["close_reason"] = reason
                changed = True
                break
        if changed:
            self._save(rows)
        return changed
