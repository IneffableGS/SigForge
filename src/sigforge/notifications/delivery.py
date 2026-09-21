"""M-06 — delivery reliability and the independent Notification Delivery Ledger.

Delivery reliability owns *how* a notification is delivered: attempts, bounded
retry, backoff, idempotency and terminal failure. It owns no business
semantics at all.

Hard boundary (HG-NOTIFY-IMPLEMENT-02 §5, §19): ``Notification delivery
failure != Business state change``. The ledger records notification delivery
evidence only. It must never write or derive execution truth, DecisionLedger,
OMS, ``approval_events``, PendingApproval, risk/policy state, certification,
authority, TradeIntent or strategy state.

Primary delivery idempotency key is ``event_id + channel``: the same event may
legitimately be delivered once per channel, so ``event_id`` alone is not a
global delivery identity. ``event_id + channel + attempt`` identifies a single
*attempt* and never replaces the primary key. A retry never creates a new
business event.

Retry parameters are provisional operational defaults, not a closed governance
policy. They are centralized and overridable through environment variables so
they stay auditable and testable without touching business code.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_INITIAL_BACKOFF_SECONDS = 1.0
DEFAULT_BACKOFF_MULTIPLIER = 2.0
DEFAULT_MAX_BACKOFF_SECONDS = 10.0


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def idempotency_key(event_id: str, channel: str) -> str:
    """Primary delivery idempotency key."""
    return f"{event_id}|{channel}"


def attempt_key(event_id: str, channel: str, attempt: int) -> str:
    """Attempt-level identity. Descriptive only; never the primary key."""
    return f"{event_id}|{channel}|{attempt}"


@dataclass(frozen=True)
class DeliveryConfig:
    """Provisional delivery reliability knobs (conservative defaults)."""

    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    initial_backoff_seconds: float = DEFAULT_INITIAL_BACKOFF_SECONDS
    backoff_multiplier: float = DEFAULT_BACKOFF_MULTIPLIER
    max_backoff_seconds: float = DEFAULT_MAX_BACKOFF_SECONDS

    @property
    def resolved_max_attempts(self) -> int:
        return max(1, min(int(self.max_attempts), 10))

    def backoff_for(self, attempt: int) -> float:
        """Backoff before the next attempt, where ``attempt`` is 1-based."""
        delay = float(self.initial_backoff_seconds) * (float(self.backoff_multiplier) ** (attempt - 1))
        return max(0.0, min(delay, float(self.max_backoff_seconds), 60.0))

    @classmethod
    def from_env(cls) -> DeliveryConfig:
        def _float(name: str, default: float) -> float:
            raw = os.getenv(name, "").strip()
            if not raw:
                return default
            try:
                return float(raw)
            except ValueError:
                return default

        return cls(
            max_attempts=int(_float("SIGFORGE_NOTIFY_MAX_ATTEMPTS", DEFAULT_MAX_ATTEMPTS)),
            initial_backoff_seconds=_float(
                "SIGFORGE_NOTIFY_BACKOFF_SECONDS", DEFAULT_INITIAL_BACKOFF_SECONDS
            ),
            backoff_multiplier=_float(
                "SIGFORGE_NOTIFY_BACKOFF_MULTIPLIER", DEFAULT_BACKOFF_MULTIPLIER
            ),
            max_backoff_seconds=_float(
                "SIGFORGE_NOTIFY_MAX_BACKOFF_SECONDS", DEFAULT_MAX_BACKOFF_SECONDS
            ),
        )


@dataclass(frozen=True)
class DeliveryRecord:
    notification_event_id: str
    channel: str
    attempt: int
    attempted_at: str
    success: bool
    error: str | None
    retry_count: int
    terminal: bool
    recovered: bool
    idempotency_key: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "notification_event_id": self.notification_event_id,
            "channel": self.channel,
            "attempt": self.attempt,
            "attempted_at": self.attempted_at,
            "success": self.success,
            "error": self.error,
            "retry_count": self.retry_count,
            "terminal": self.terminal,
            "recovered": self.recovered,
            "idempotency_key": self.idempotency_key,
        }


class DeliveryLedger:
    """Append-only JSONL ledger of notification delivery evidence."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def record(self, record: DeliveryRecord) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")

    def entries(self) -> list[dict[str, Any]]:
        if not self._path.exists():
            return []
        rows: list[dict[str, Any]] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                rows.append(json.loads(line))
        return rows

    def find(self, key: str) -> list[dict[str, Any]]:
        # ponytail: linear scan of an ops-scale ledger; index it if it ever
        # grows past a few thousand rows.
        return [row for row in self.entries() if row.get("idempotency_key") == key]

    def has_success(self, key: str) -> bool:
        return any(row.get("success") for row in self.find(key))

    def has_terminal_failure(self, key: str) -> bool:
        return any(
            row.get("terminal") and not row.get("success") for row in self.find(key)
        )


@dataclass(frozen=True)
class DeliveryOutcome:
    delivered: bool
    channel: str
    attempts: int
    terminal: bool
    recovered: bool
    idempotency_key: str
    error: str | None = None
    skipped: bool = False


def deliver_message(
    send: Callable[[], dict[str, Any]],
    *,
    event_id: str,
    channel: str,
    ledger: DeliveryLedger,
    config: DeliveryConfig | None = None,
    sleep: Callable[[float], None] = time.sleep,
    now: Callable[[], datetime] = utc_now,
) -> DeliveryOutcome:
    """Deliver one message with bounded retry and idempotency.

    ``send`` is a zero-argument callable returning ``{"ok": bool, ...}``. It is
    the only thing this function knows about the channel.
    """
    cfg = config or DeliveryConfig()
    key = idempotency_key(event_id, channel)
    if ledger.has_success(key):
        # Idempotent replay: the event was already delivered on this channel.
        return DeliveryOutcome(
            delivered=True,
            channel=channel,
            attempts=0,
            terminal=True,
            recovered=False,
            idempotency_key=key,
            skipped=True,
        )
    recovered_after_failure = ledger.has_terminal_failure(key)
    attempts = cfg.resolved_max_attempts
    last_error: str | None = None
    for attempt in range(1, attempts + 1):
        result = send()
        ok = bool(result.get("ok"))
        terminal = ok or attempt == attempts
        if not ok:
            last_error = str(result.get("error") or result.get("response") or "unknown")
        ledger.record(
            DeliveryRecord(
                notification_event_id=event_id,
                channel=channel,
                attempt=attempt,
                attempted_at=now().isoformat(),
                success=ok,
                error=None if ok else last_error,
                retry_count=attempt - 1,
                terminal=terminal,
                recovered=bool(ok and recovered_after_failure),
                idempotency_key=key,
            )
        )
        if ok:
            return DeliveryOutcome(
                delivered=True,
                channel=channel,
                attempts=attempt,
                terminal=True,
                recovered=recovered_after_failure,
                idempotency_key=key,
            )
        if not terminal:
            sleep(cfg.backoff_for(attempt))
    return DeliveryOutcome(
        delivered=False,
        channel=channel,
        attempts=attempts,
        terminal=True,
        recovered=False,
        idempotency_key=key,
        error=last_error,
    )
