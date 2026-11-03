"""Canonical production-bound TradeIntent admission gate."""

from __future__ import annotations

from typing import Any

from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.intent_source import IntentSource


class ProductionCanonicalGateError(RuntimeError):
    """A production TradeIntent failed decision→intent adapter canonical admission."""


class ProductionCanonicalTradeIntentGate:
    """Admit only TradeIntent objects reverse-resolvable through decision→intent adapter."""

    def __init__(self, resolver: Any | None) -> None:
        self._resolver = resolver

    def validate(self, intent: TradeIntent) -> None:
        if not isinstance(intent, TradeIntent):
            raise ProductionCanonicalGateError("TRADE_INTENT_NON_CANONICAL")
        if intent.intent_source is not IntentSource.STRATEGY_DECISION:
            raise ProductionCanonicalGateError("TRADE_INTENT_SOURCE_NON_CANONICAL")
        provenance = intent.decision_provenance
        if provenance is None or not provenance.is_canonical_strategy_decision:
            raise ProductionCanonicalGateError("TRADE_INTENT_PROVENANCE_INCOMPLETE")
        # Production authorization: a production TradeIntent must be bound to a canonical
        # ProductionExecutionAuthorization; the reverse resolver below performs the
        # full fail-closed verification of that binding (scope + freshness).
        if not str(getattr(intent, "authorization_id", "") or ""):
            raise ProductionCanonicalGateError("AUTHORIZATION_ID_MISSING")
        if intent.intent_id != intent.computed_intent_id:
            raise ProductionCanonicalGateError("TRADE_INTENT_ID_TAMPERED")
        if self._resolver is None:
            raise ProductionCanonicalGateError("C06_REVERSE_RESOLVER_MISSING")
        try:
            resolved = self._resolver.resolve(intent)
        except Exception as exc:  # noqa: BLE001 - production admission fails closed
            raise ProductionCanonicalGateError(
                "C06_REVERSE_PROVENANCE_FAILED"
            ) from exc
        if resolved is None or getattr(resolved, "ok", True) is False:
            raise ProductionCanonicalGateError("C06_REVERSE_PROVENANCE_FAILED")
