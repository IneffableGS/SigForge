"""Wave G1: read-only alpha_ref trace resolver.

Resolves alpha_ref from decision-ledger TRADE_INTENT events by correlation_id
(trace_id) - closing the Decision Ledger -> Fill/PnL attribution gap without
touching OrderCommand / Outcome / layer5_execution. Fail-closed: missing
events, missing alpha_ref, or provider errors resolve to None.
"""

from __future__ import annotations

from typing import Any, Callable

TRADE_INTENT_STAGE = "TRADE_INTENT"


def resolve_alpha_ref_from_events(
    events: list[dict[str, Any]],
    correlation_id: str,
) -> str | None:
    """Find the TRADE_INTENT event for correlation_id and return payload.alpha_ref."""
    for event in events:
        if event.get("correlation_id") != correlation_id:
            continue
        if event.get("stage") != TRADE_INTENT_STAGE:
            continue
        payload = event.get("payload") or {}
        provenance = payload.get("decision_provenance")
        if isinstance(provenance, dict):
            ref = provenance.get("alpha_ref")
            if isinstance(ref, str) and ref:
                return ref
        legacy_ref = payload.get("alpha_ref")
        if isinstance(legacy_ref, str) and legacy_ref:
            return legacy_ref
        return None
    return None


class AlphaTraceResolver:
    """Resolve alpha_ref for a correlation_id via an injected events provider."""

    def __init__(
        self,
        *,
        events_provider: Callable[[str], list[dict[str, Any]]],
    ) -> None:
        self._events_provider = events_provider

    def resolve(self, correlation_id: str) -> str | None:
        try:
            events = self._events_provider(correlation_id)
        except Exception:  # noqa: BLE001 - fail closed on ledger errors
            return None
        return resolve_alpha_ref_from_events(events, correlation_id)
