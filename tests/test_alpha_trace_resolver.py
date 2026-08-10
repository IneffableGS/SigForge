"""Wave G1: read-only alpha_ref trace resolver via decision ledger TRADE_INTENT."""

from __future__ import annotations

from sigforge.layer7_evolution.alpha.trace import (
    AlphaTraceResolver,
    resolve_alpha_ref_from_events,
)


def _intent_event(correlation_id: str, alpha_ref: str | None) -> dict:
    return {
        "correlation_id": correlation_id,
        "stage": "TRADE_INTENT",
        "ref_id": "intent_x",
        "payload": {"intent_id": "intent_x", "alpha_ref": alpha_ref},
    }


def test_resolve_from_events_by_correlation_id() -> None:
    events = [
        _intent_event("t1", "ob_1"),
        {"correlation_id": "t1", "stage": "RISK", "ref_id": "r1", "payload": {}},
    ]
    assert resolve_alpha_ref_from_events(events, "t1") == "ob_1"


def test_resolve_returns_none_when_missing() -> None:
    events = [_intent_event("t1", None)]
    assert resolve_alpha_ref_from_events(events, "t1") is None
    assert resolve_alpha_ref_from_events([], "t1") is None


def test_resolver_provider_wiring() -> None:
    provider_calls = []

    def provider(correlation_id: str) -> list[dict]:
        provider_calls.append(correlation_id)
        return [_intent_event(correlation_id, "ob_2")]

    resolver = AlphaTraceResolver(events_provider=provider)
    assert resolver.resolve("t9") == "ob_2"
    assert provider_calls == ["t9"]


def test_resolver_fail_closed_on_error() -> None:
    def provider(correlation_id: str) -> list[dict]:
        raise RuntimeError("ledger unavailable")

    resolver = AlphaTraceResolver(events_provider=provider)
    assert resolver.resolve("t1") is None
