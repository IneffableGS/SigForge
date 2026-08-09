"""Sprint 21: model health / revalidation loop (read-only audit loop).

Produces revalidation status / due recommendations from lifecycle state and
health checks. Never writes, never suspends, never revalidates - it only
reports what a HUMAN should review next.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


def revalidation_due(
    *,
    last_revalidated_at: str | None,
    max_interval_days: int = 30,
    now: str | None = None,
) -> bool:
    """True when no revalidation or the last one is older than the interval."""
    if not last_revalidated_at:
        return True
    now_dt = _parse_ts(now) if now else datetime.now(timezone.utc)
    last_dt = _parse_ts(last_revalidated_at)
    return (now_dt - last_dt) > timedelta(days=max_interval_days)


@dataclass(frozen=True)
class RevalidationStatus:
    model_id: str
    state: str
    revalidation_due: bool
    last_revalidated_at: str | None
    recommend_revalidate: bool
    recommend_suspend: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "state": self.state,
            "revalidation_due": self.revalidation_due,
            "last_revalidated_at": self.last_revalidated_at,
            "recommend_revalidate": self.recommend_revalidate,
            "recommend_suspend": self.recommend_suspend,
            "reasons": list(self.reasons),
        }


def build_revalidation_status(
    *,
    model_id: str,
    lifecycle_registry: Any,
    health_check: Any = None,
    last_revalidated_at: str | None = None,
    max_interval_days: int = 30,
    now: str | None = None,
) -> RevalidationStatus:
    """Read-only status: lifecycle state + revalidation due + health advisory."""
    state = lifecycle_registry.effective_state(model_id)
    reasons: list[str] = []
    if last_revalidated_at is None:
        events = lifecycle_registry.history(model_id)
        revalidations = [e for e in events if e.event == "REVALIDATED"]
        if revalidations:
            last_revalidated_at = revalidations[-1].created_at
    due = revalidation_due(
        last_revalidated_at=last_revalidated_at,
        max_interval_days=max_interval_days,
        now=now,
    )
    if state == "killed":
        reasons.append("killed (terminal; no revalidation)")
    elif state == "suspended":
        reasons.append("suspended (revalidation required)")
    elif state == "demoted":
        reasons.append("demoted (re-promotion required)")
    if due and state != "killed":
        reasons.append("revalidation due")
    recommend_suspend = False
    if health_check is not None and health_check.suspend_recommended:
        recommend_suspend = True
        reasons.extend(list(getattr(health_check, "reasons", ())))
    return RevalidationStatus(
        model_id=model_id,
        state=state,
        revalidation_due=due,
        last_revalidated_at=last_revalidated_at,
        recommend_revalidate=(state == "suspended" or (due and state != "killed")),
        recommend_suspend=recommend_suspend,
        reasons=tuple(reasons),
    )
