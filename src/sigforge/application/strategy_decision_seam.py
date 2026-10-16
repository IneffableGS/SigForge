"""I6: minimal canonical StrategyDecision orchestration seam (application layer). Delegates persistence to the canonical producer (the sole authority). REJECT short-circuits; post-write read-back is fail-closed. No TradeIntent, OMS/venue contact, authority grant, or new domain semantics."""

from __future__ import annotations

from typing import Any

from sigforge.application.production_strategy_decision import (
    ProductionStrategyDecisionError,
    produce_canonical_strategy_decision,
)


class StrategyDecisionSeamError(RuntimeError):
    """Seam failure (fail-closed, no partial persistence)."""


def _is_reject(content: Any) -> bool:
    """True when the engine decision action is REJECT (duck-typed)."""
    action = getattr(content, "action", None)
    return str(getattr(action, "name", action)).upper() == "REJECT"


def orchestrate_strategy_decision(
    content: Any,
    *,
    authority: Any,
    candidate: Any,
    certification_decision: Any,
    strategy_definition: Any,
    strategy_decision_store: Any,
    foundation_resolver: Any,
    canonical_adapter: Any,
    symbol: str,
    clock: Any | None = None,
) -> Any:
    """One orchestration cycle: REJECT passthrough, else delegate + read-back."""
    if _is_reject(content):
        return content
    try:
        persisted = produce_canonical_strategy_decision(
            content,
            authority=authority,
            candidate=candidate,
            certification_decision=certification_decision,
            strategy_definition=strategy_definition,
            strategy_decision_store=strategy_decision_store,
            foundation_resolver=foundation_resolver,
            canonical_adapter=canonical_adapter,
            symbol=symbol,
            clock=clock,
)
    except ProductionStrategyDecisionError:
        raise
    except Exception as exc:
        raise StrategyDecisionSeamError(f"SEAM_DELEGATION_FAILED:{type(exc).__name__}") from exc
    decision_id = getattr(persisted, "strategy_decision_id", None)
    if not decision_id:
        raise StrategyDecisionSeamError("SEAM_PERSISTED_ID_MISSING")
    try:
        read_back = strategy_decision_store.find_by_id(decision_id)
    except Exception as exc:
        raise StrategyDecisionSeamError("SEAM_READBACK_FAILED") from exc
    if getattr(read_back, "strategy_decision_id", None) != decision_id:
        raise StrategyDecisionSeamError("SEAM_READBACK_MISMATCH")
    return persisted

