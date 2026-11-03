"""Canonical authorized path: persisted StrategyDecision -> production execution authorization -> TradeIntent.

This module implements exactly one thing: the single canonical composition
of three already-governed steps. It adds no rule, no threshold, no fallback
and no second implementation of anything:

1. ``produce_production_execution_authorization`` re-validates the whole
   canonical foundation graph (decision→intent adapter validators) and persists the
   human-approved production authorization (Model A, 1 authorization : 1 decision).
2. ``StrategyDecisionToTradeIntentAdapter.adapt`` verifies the production authorization binding
   (exact-one lookup, scope, expiry, attempt consumption) and the decision,
   then builds the canonical TradeIntent.
3. The returned intent is checked to carry this call's authorization id,
   closing the lookup-to-use window.

Attempt *consumption* (reserve / mark SUBMITTED) belongs to the submission
seam: this path authorizes and builds, it never submits.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sigforge.application.production_execution_authorization_producer import (
    produce_production_execution_authorization,
)
from sigforge.contracts.production_execution_authorization import (
    VENUE_BINANCE_FUTURES,
)


class AuthorizedTradeIntentError(RuntimeError):
    """The canonical Decision -> production authorization -> Intent path failed fail-closed."""


@dataclass(frozen=True)
class AuthorizedIntent:
    authorization: Any
    intent: Any


def produce_authorized_trade_intent(
    *,
    strategy_decision_id: str,
    approved_by: str,
    approval_provenance: str,
    account_scope: str,
    maximum_notional,
    maximum_capital,
    risk_scope,
    valid_from: datetime,
    valid_until: datetime,
    symbol: str,
    store,
    strategy_decision_store: Any,
    canonical_adapter: Any,
    attempt_cap: int = 1,
    venue: str = VENUE_BINANCE_FUTURES,
    now: datetime | None = None,
) -> AuthorizedIntent:
    """Authorize one persisted canonical decision and build its intent."""
    if not strategy_decision_id:
        raise AuthorizedTradeIntentError("STRATEGY_DECISION_ID_MISSING")
    try:
        authorization = produce_production_execution_authorization(
            strategy_decision_id=strategy_decision_id,
            approved_by=approved_by,
            approval_provenance=approval_provenance,
            symbol=symbol,
            account_scope=account_scope,
            maximum_notional=maximum_notional,
            maximum_capital=maximum_capital,
            risk_scope=risk_scope,
            valid_from=valid_from,
            valid_until=valid_until,
            store=store,
            strategy_decision_store=strategy_decision_store,
            canonical_adapter=canonical_adapter,
            attempt_cap=attempt_cap,
            venue=venue,
            now=now,
        )
    except AuthorizedTradeIntentError:
        raise
    except Exception as exc:  # noqa: BLE001 - authorization failure is fail-closed
        raise AuthorizedTradeIntentError(
            f"AUTHORIZED_INTENT_AUTHORIZATION_FAILED:{exc}"
        ) from exc
    try:
        intent = canonical_adapter.adapt(strategy_decision_id, symbol=symbol)
    except Exception as exc:  # noqa: BLE001 - adapter refusal is fail-closed
        raise AuthorizedTradeIntentError(
            f"AUTHORIZED_INTENT_ADAPT_FAILED:{exc}"
        ) from exc
    if getattr(intent, "authorization_id", None) != authorization.authorization_id:
        raise AuthorizedTradeIntentError("AUTHORIZED_INTENT_BINDING_MISMATCH")
    return AuthorizedIntent(authorization=authorization, intent=intent)
