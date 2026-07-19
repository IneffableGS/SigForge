"""ApprovalPolicy — mode × IntentType HITL matrix (WP-04).

When ``approval_expired_v0`` is OFF, behavior matches legacy
``routing.requires_approval`` (G01-B).
"""

from __future__ import annotations

from collections.abc import Collection

from sigforge.contracts.intent import IntentType

# MVP freeze: must HITL on testnet/live.
_MUST_HITL_TYPES: frozenset[IntentType] = frozenset(
    {
        IntentType.OPEN_LONG,
        IntentType.OPEN_SHORT,
        IntentType.ADD,
        IntentType.REVERSE,
    }
)

# CLOSE / REDUCE — may auto when configured.
_CLOSE_REDUCE_TYPES: frozenset[IntentType] = frozenset(
    {
        IntentType.CLOSE,
        IntentType.FORCE_REDUCE,
    }
)

# Legacy set (frozen for flag-OFF parity with routing._REQUIRES_APPROVAL).
_LEGACY_REQUIRES_APPROVAL: frozenset[IntentType] = frozenset(
    {
        IntentType.OPEN_LONG,
        IntentType.OPEN_SHORT,
        IntentType.ADD,
        IntentType.REVERSE,
        IntentType.CLOSE,
        IntentType.FORCE_REDUCE,
    }
)

_REAL_ORDER_MODES: frozenset[str] = frozenset({"testnet", "live"})


def legacy_requires_approval(intent_type: IntentType) -> bool:
    """Pre-WP-04 routing: all open/close/reduce types require approval."""
    return intent_type in _LEGACY_REQUIRES_APPROVAL


def requires_approval(
    intent_type: IntentType,
    *,
    mode: str = "paper",
    approval_expired_v0: bool = False,
    auto_close_reduce: bool = True,
    auto_confirm_modes: Collection[str] | None = None,
) -> bool:
    """Return True when a PendingApproval is required before OrderCommand.

    Flag OFF → legacy set (ignore mode / auto_close_reduce).

    Flag ON (MVP matrix):
    - testnet/live + OPEN_LONG/OPEN_SHORT/ADD/REVERSE → always HITL
    - CLOSE / FORCE_REDUCE → HITL iff ``auto_close_reduce`` is False
    - paper open types → still require PendingApproval (auto via
      ``auto_confirm_modes`` at application layer; ``auto_confirm_modes``
      does not skip HITL for testnet/live open types)
    """
    if not approval_expired_v0:
        return legacy_requires_approval(intent_type)

    normalized_mode = (mode or "paper").strip().lower()

    if intent_type in _MUST_HITL_TYPES:
        if normalized_mode in _REAL_ORDER_MODES:
            return True
        # paper: keep pending so auto_confirm_modes can confirm without human.
        _ = auto_confirm_modes  # documented hook; routing still requires pending
        return True

    if intent_type in _CLOSE_REDUCE_TYPES:
        return not auto_close_reduce

    return legacy_requires_approval(intent_type)
