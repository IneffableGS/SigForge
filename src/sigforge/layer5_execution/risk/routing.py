from __future__ import annotations

from collections.abc import Collection

from sigforge.contracts.intent import IntentType
from sigforge.layer5_execution.approval_policy import (
    legacy_requires_approval,
    requires_approval as policy_requires_approval,
)

# Kept for tests / callers that introspect the legacy freeze set.
_REQUIRES_APPROVAL = {
    IntentType.OPEN_LONG,
    IntentType.OPEN_SHORT,
    IntentType.ADD,
    IntentType.REVERSE,
    IntentType.CLOSE,
    IntentType.FORCE_REDUCE,
}


def requires_approval(
    intent_type: IntentType,
    *,
    mode: str = "paper",
    approval_expired_v0: bool = False,
    auto_close_reduce: bool = True,
    auto_confirm_modes: Collection[str] | None = None,
) -> bool:
    """Approval routing is code-owned, never LLM-set (design doc 02 §4.1).

    When ``approval_expired_v0`` is False, returns legacy membership in
    ``_REQUIRES_APPROVAL``. When True, applies the WP-04 HITL matrix.
    """
    if not approval_expired_v0:
        return legacy_requires_approval(intent_type)
    return policy_requires_approval(
        intent_type,
        mode=mode,
        approval_expired_v0=True,
        auto_close_reduce=auto_close_reduce,
        auto_confirm_modes=auto_confirm_modes,
    )
