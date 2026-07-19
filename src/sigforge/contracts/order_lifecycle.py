"""OMS order lifecycle states (WP-03).

Happy path:
Created → PendingApproval → Accepted → Submitted → PartialFilled → Filled

Exceptions: Rejected | Canceled | Failed | Expired
"""

from __future__ import annotations

from enum import StrEnum


class OrderStatus(StrEnum):
    CREATED = "created"
    PENDING_APPROVAL = "pending_approval"
    ACCEPTED = "accepted"
    SUBMITTED = "submitted"
    PARTIAL_FILLED = "partial_filled"
    FILLED = "filled"
    REJECTED = "rejected"
    CANCELED = "canceled"
    FAILED = "failed"
    EXPIRED = "expired"


_EXCEPTIONS = frozenset(
    {
        OrderStatus.REJECTED,
        OrderStatus.CANCELED,
        OrderStatus.FAILED,
        OrderStatus.EXPIRED,
    }
)

_ALLOWED: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.CREATED: frozenset(
        {OrderStatus.PENDING_APPROVAL, OrderStatus.ACCEPTED} | _EXCEPTIONS
    ),
    OrderStatus.PENDING_APPROVAL: frozenset(
        {OrderStatus.ACCEPTED} | _EXCEPTIONS
    ),
    OrderStatus.ACCEPTED: frozenset({OrderStatus.SUBMITTED} | _EXCEPTIONS),
    OrderStatus.SUBMITTED: frozenset(
        {OrderStatus.PARTIAL_FILLED, OrderStatus.FILLED} | _EXCEPTIONS
    ),
    OrderStatus.PARTIAL_FILLED: frozenset(
        {OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.FAILED}
    ),
    OrderStatus.FILLED: frozenset(),
    OrderStatus.REJECTED: frozenset(),
    OrderStatus.CANCELED: frozenset(),
    OrderStatus.FAILED: frozenset(),
    OrderStatus.EXPIRED: frozenset(),
}


def can_transition(current: OrderStatus, target: OrderStatus) -> bool:
    return target in _ALLOWED.get(current, frozenset())
