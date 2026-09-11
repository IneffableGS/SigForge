"""Research-only collector health / stale detection (fail-closed).

Separates liveness semantics:
  process_alive != websocket_connected != exchange_event_advancing != healthy
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

STALE_AFTER_SEC = 120.0
FATAL_AFTER_SEC = 600.0
WRITER_STALL_AFTER_SEC = 120.0


@dataclass
class CollectorHealth:
    started_monotonic: float = 0.0
    last_event_monotonic: float | None = None
    last_exchange_event_ms: int | None = None
    last_persisted_count: int = 0
    last_persist_change_monotonic: float = 0.0
    last_received: int = 0
    reconnect_count: int = 0
    fatal_reason: str | None = None
    _started_set: bool = field(default=False, repr=False)

    def _ensure_started(self, now: float) -> None:
        if not self._started_set:
            self.started_monotonic = now
            self.last_persist_change_monotonic = now
            self._started_set = True

    def observe_event(self, *, now: float, exchange_ms: int) -> None:
        self._ensure_started(now)
        self.last_event_monotonic = now
        self.last_exchange_event_ms = exchange_ms

    def observe_writer(self, *, now: float, received: int, persisted: int) -> None:
        self._ensure_started(now)
        self.last_received = received
        if persisted != self.last_persisted_count:
            self.last_persisted_count = persisted
            self.last_persist_change_monotonic = now

    def note_reconnect(self) -> None:
        self.reconnect_count += 1

    def snapshot(self, *, now: float, connected: bool) -> dict:
        self._ensure_started(now)
        if self.fatal_reason is not None:
            return self._snap(now, connected, fatal=True)
        if self.last_event_monotonic is None:
            return self._snap(now, connected, fatal=False)
        age = now - self.last_event_monotonic
        writer_stall_age = now - self.last_persist_change_monotonic
        if (
            self.last_received > self.last_persisted_count
            and writer_stall_age > WRITER_STALL_AFTER_SEC
        ):
            self.fatal_reason = (
                f"writer stalled: received={self.last_received} "
                f"persisted={self.last_persisted_count} "
                f"for {writer_stall_age:.0f}s"
            )
            return self._snap(now, connected, fatal=True)
        if age > FATAL_AFTER_SEC:
            self.fatal_reason = (
                f"stale exchange events for {age:.0f}s "
                f"(>{FATAL_AFTER_SEC:.0f}s)"
            )
            return self._snap(now, connected, fatal=True)
        return self._snap(now, connected, fatal=False, event_age=age)

    def _snap(
        self,
        now: float,
        connected: bool,
        *,
        fatal: bool,
        event_age: float | None = None,
    ) -> dict:
        if event_age is None and self.last_event_monotonic is not None:
            event_age = now - self.last_event_monotonic
        stale = bool(event_age is not None and event_age > STALE_AFTER_SEC)
        advancing = bool(event_age is not None and event_age <= STALE_AFTER_SEC)
        return {
            "process_alive": True,
            "websocket_connected": bool(connected),
            "exchange_event_advancing": advancing,
            "stale": stale,
            "fatal": fatal,
            "fatal_reason": self.fatal_reason,
            "healthy": bool(connected and advancing and not fatal and not stale),
            "last_exchange_event_time_ms": self.last_exchange_event_ms,
            "last_persisted_event_time_ms": self.last_exchange_event_ms,
            "last_heartbeat_time": datetime.now(timezone.utc).isoformat(),
            "event_age_sec": round(event_age, 1) if event_age is not None else None,
            "reconnect_count": self.reconnect_count,
        }
