"""Outcome audit compensation queue stub (WP-02).

Idempotent by (correlation_id + fill_id/order_id). Does not create or delete Fills.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from sigforge.contracts.outcome_lifecycle import OutcomeLifecycleState


@dataclass(frozen=True, slots=True)
class CompensationKey:
    correlation_id: str
    order_id: str | None = None
    fill_id: str | None = None

    def canonical(self) -> str:
        fill_or_order = self.fill_id or self.order_id or ""
        return f"{self.correlation_id}|{fill_or_order}"


@dataclass
class InMemoryOutcomeCompensationQueue:
    """In-memory stub; sqlite-backed store can replace later without API change."""

    _pending: dict[str, dict[str, Any]] = field(default_factory=dict)
    _done: set[str] = field(default_factory=set)

    def contains(self, key: CompensationKey) -> bool:
        ck = key.canonical()
        return ck in self._pending or ck in self._done

    def pending_count(self) -> int:
        return len(self._pending)

    def enqueue(self, key: CompensationKey, *, payload: dict[str, Any]) -> bool:
        """Return True if newly enqueued; False if already present (idempotent)."""
        ck = key.canonical()
        if ck in self._pending or ck in self._done:
            return False
        self._pending[ck] = {"key": key, "payload": payload}
        return True

    async def retry(
        self,
        key: CompensationKey,
        *,
        ensure: Callable[[], Awaitable[Any]],
    ) -> OutcomeLifecycleState:
        """Re-run ensure; on success mark Compensated (Recorded semantics)."""
        ck = key.canonical()
        result = await ensure()
        lifecycle = getattr(result, "lifecycle", None)
        if lifecycle in (
            OutcomeLifecycleState.RECORDED,
            OutcomeLifecycleState.COMPENSATED,
        ):
            self._pending.pop(ck, None)
            self._done.add(ck)
            return OutcomeLifecycleState.COMPENSATED
        if lifecycle == OutcomeLifecycleState.FAILED_AUDIT:
            self.enqueue(key, payload={})
            return OutcomeLifecycleState.FAILED_AUDIT
        # Legacy / already published without lifecycle → treat as compensated success
        self._pending.pop(ck, None)
        self._done.add(ck)
        return OutcomeLifecycleState.COMPENSATED
