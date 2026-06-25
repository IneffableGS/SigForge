from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.core.config.settings import NativeFallbackSettings

_FAILURE_WINDOW_SEC = 15 * 60
_PENDING_BACKLOG_COUNT = 5

CLOSE_ONLY_INTENT_TYPES = frozenset(
    {
        "close",
        "force_reduce",
        "stop_loss",
        "take_profit",
        "trailing_stop",
    }
)


@dataclass
class FallbackDecision:
    should_fallback: bool
    reason: str
    allow_open: bool


class NativeFallbackController:
    def __init__(
        self,
        settings: NativeFallbackSettings,
        *,
        force_fallback: bool = False,
    ) -> None:
        self._settings = settings
        self._force_fallback = force_fallback
        self._last_heartbeat: datetime | None = None
        self._failures: list[datetime] = []
        self._fallback_active = False
        self._pending_notification = False

    @property
    def settings(self) -> NativeFallbackSettings:
        return self._settings

    def record_freqtrade_heartbeat(self) -> None:
        self._last_heartbeat = datetime.now(timezone.utc)

    def record_freqtrade_heartbeat_at(self, ts: datetime) -> None:
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        self._last_heartbeat = ts.astimezone(timezone.utc)

    def sync_heartbeat_file(self, path: str | Path) -> None:
        file_path = Path(path)
        if not file_path.exists():
            return
        try:
            payload = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        raw_ts = payload.get("timestamp")
        if not raw_ts:
            return
        try:
            ts = datetime.fromisoformat(str(raw_ts))
        except ValueError:
            return
        self.record_freqtrade_heartbeat_at(ts)

    def record_freqtrade_failure(self) -> None:
        now = datetime.now(timezone.utc)
        self._failures.append(now)
        self._prune_failures(now)

    def evaluate(
        self,
        *,
        pending_count: int,
        oldest_pending_age_sec: float,
    ) -> FallbackDecision:
        if not self._settings.enabled and not self._force_fallback:
            self._fallback_active = False
            return FallbackDecision(False, "", self._settings.allow_open)

        reasons: list[str] = []
        if self._force_fallback:
            reasons.append("forced")

        now = datetime.now(timezone.utc)
        self._prune_failures(now)

        if self._heartbeat_timed_out(now):
            reasons.append("heartbeat_timeout")
        if self._pending_backlogged(pending_count, oldest_pending_age_sec):
            reasons.append("pending_backlog")
        if len(self._failures) >= self._settings.max_failures_15min:
            reasons.append("failure_window")

        should_fallback = bool(reasons)
        if should_fallback and not self._fallback_active:
            self._pending_notification = True
        elif not should_fallback:
            self._pending_notification = False
        self._fallback_active = should_fallback

        return FallbackDecision(
            should_fallback=should_fallback,
            reason=",".join(reasons),
            allow_open=self._settings.allow_open or self._force_fallback,
        )

    def allow_intent(self, intent_type: str, decision: FallbackDecision) -> bool:
        if not decision.should_fallback:
            return True
        if decision.allow_open:
            return True
        return intent_type in CLOSE_ONLY_INTENT_TYPES

    def consume_notification(self) -> bool:
        if not self._pending_notification:
            return False
        self._pending_notification = False
        return True

    def _heartbeat_timed_out(self, now: datetime) -> bool:
        if self._last_heartbeat is None:
            return True
        age = (now - self._last_heartbeat).total_seconds()
        return age > self._settings.heartbeat_timeout_sec

    def _pending_backlogged(self, pending_count: int, oldest_pending_age_sec: float) -> bool:
        return (
            pending_count > _PENDING_BACKLOG_COUNT
            and oldest_pending_age_sec > self._settings.max_pending_age_sec
        )

    def _prune_failures(self, now: datetime) -> None:
        cutoff = now - timedelta(seconds=_FAILURE_WINDOW_SEC)
        self._failures = [ts for ts in self._failures if ts >= cutoff]
