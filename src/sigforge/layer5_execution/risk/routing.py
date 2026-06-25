from __future__ import annotations

from sigforge.contracts.intent import IntentType

_REQUIRES_APPROVAL = {
    IntentType.OPEN_LONG,
    IntentType.OPEN_SHORT,
    IntentType.ADD,
    IntentType.REVERSE,
    IntentType.CLOSE,
    IntentType.FORCE_REDUCE,
}


def requires_approval(intent_type: IntentType) -> bool:
    """Approval routing is code-owned, never LLM-set (design doc 02 §4.1)."""
    return intent_type in _REQUIRES_APPROVAL
