"""Minimal task lifecycle observability (no scheduler/supervisor; ADR-0515 / T3).

Records started_at / last_tick / cadence / exception_count / status for
background tasks started by the serve lifespan. Pure observation: it never
starts, stops, restarts or changes task execution semantics.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class TaskRecord:
    name: str
    owner: str
    cadence_sec: int
    started_at: str
    last_tick: str | None = None
    exception_count: int = 0
    status: str = "running"  # running | failed_at_start | stopped | failed
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "owner": self.owner,
            "cadence_sec": self.cadence_sec,
            "started_at": self.started_at,
            "last_tick": self.last_tick,
            "exception_count": self.exception_count,
            "status": self.status,
            "last_error": self.last_error,
        }


class TaskRegistry:
    def __init__(self) -> None:
        self._records: dict[str, TaskRecord] = {}

    def register(self, name: str, *, owner: str, cadence_sec: int) -> None:
        self._records[name] = TaskRecord(
            name=name,
            owner=owner,
            cadence_sec=int(cadence_sec),
            started_at=datetime.now(timezone.utc).isoformat(),
        )

    def tick(self, name: str) -> None:
        rec = self._records.get(name)
        if rec is not None:
            rec.last_tick = datetime.now(timezone.utc).isoformat()

    def exception(self, name: str, exc: BaseException | None = None) -> None:
        rec = self._records.get(name)
        if rec is None:
            return
        rec.exception_count += 1
        rec.last_error = f"{type(exc).__name__}: {exc}" if exc is not None else "tick error"

    def fail_start(self, name: str, exc: BaseException) -> None:
        rec = self._records.get(name)
        if rec is not None:
            rec.status = "failed_at_start"
            rec.last_error = f"{type(exc).__name__}: {exc}"

    def stop(self, name: str) -> None:
        rec = self._records.get(name)
        if rec is not None and rec.status == "running":
            rec.status = "stopped"

    def fail(self, name: str, exc: BaseException) -> None:
        rec = self._records.get(name)
        if rec is not None:
            rec.status = "failed"
            rec.last_error = f"{type(exc).__name__}: {exc}"

    def dead(self, name: str) -> None:
        """Silent death: the task completed normally while it was expected to
        keep running (loop exited without cancellation or exception)."""
        rec = self._records.get(name)
        if rec is not None and rec.status == "running":
            rec.status = "dead"

    def snapshot(self) -> list[dict[str, Any]]:
        return [r.to_dict() for r in self._records.values()]
