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


def should_auto_confirm(
    intent_type: IntentType | None,
    *,
    mode: str,
    auto_confirm_modes: Collection[str] | None,
    approval_expired_v0: bool = False,
    preauthorized: bool = False,
) -> bool:
    """Whether application-layer settings may auto-confirm a PendingApproval.

    Explicit ``--confirm`` / ``auto_confirm=True`` bypasses this helper.

    Flag OFF → mode ∈ ``auto_confirm_modes`` (G01-B legacy).
    Flag ON → same, except testnet/live × OPEN*/ADD/REVERSE never auto
    via settings (must HITL) UNLESS ``preauthorized=True`` from a verified
    ``PreAuthorizationMandate`` (HG-RC2-AUTONOMOUS-1214-FZ). Paper open types
    may still auto.
    """
    if preauthorized:
        return True
    normalized_mode = (mode or "paper").strip().lower()
    modes = {(m or "").strip().lower() for m in (auto_confirm_modes or [])}
    if normalized_mode not in modes:
        return False
    if (
        approval_expired_v0
        and intent_type is not None
        and intent_type in _MUST_HITL_TYPES
        and normalized_mode in _REAL_ORDER_MODES
    ):
        return False
    return True


def requires_approval(
    intent_type: IntentType,
    *,
    mode: str = "paper",
    approval_expired_v0: bool = False,
    auto_close_reduce: bool = True,
    auto_confirm_modes: Collection[str] | None = None,
    preauthorized: bool = False,
) -> bool:
    """Return True when a PendingApproval is required before OrderCommand.

    Flag OFF → legacy set (ignore mode / auto_close_reduce), unless an explicit
    verified ``PreAuthorizationMandate`` sets ``preauthorized=True``.

    Flag ON (MVP matrix):
    - testnet/live + OPEN_LONG/OPEN_SHORT/ADD/REVERSE → always HITL unless
      ``preauthorized=True`` (HG-RC2-AUTONOMOUS-1214-FZ)
    - CLOSE / FORCE_REDUCE → HITL iff ``auto_close_reduce`` is False
    - paper open types → still require PendingApproval (auto via
      ``should_auto_confirm`` / ``auto_confirm_modes`` at application layer;
      ``auto_confirm_modes`` does not skip HITL for testnet/live open types)
    """
    # auto_confirm_modes is application-layer only (see should_auto_confirm);
    # routing always creates PendingApproval for must-HITL / paper open types.
    _ = auto_confirm_modes

    if preauthorized:
        return False

    if not approval_expired_v0:
        return legacy_requires_approval(intent_type)

    normalized_mode = (mode or "paper").strip().lower()

    if intent_type in _MUST_HITL_TYPES:
        if normalized_mode in _REAL_ORDER_MODES:
            return True
        # paper: keep pending so should_auto_confirm can confirm without human.
        return True

    if intent_type in _CLOSE_REDUCE_TYPES:
        return not auto_close_reduce

    return legacy_requires_approval(intent_type)
