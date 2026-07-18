"""Aggregate state-transition catalog (contract only; no Runtime apply/rehydrate).

Event type strings: lowercase snake matching EventType values where present.
`order_accepted` / `order_rejected` / `order_submitted` / fill variants are
OMS lifecycle strings used by plan tests / §6.3 even when not yet in EventType.
"""

from __future__ import annotations

from typing import Mapping


class IllegalTransitionError(ValueError):
    """Raised when next_state is asked for a transition not in the table."""


# (aggregate_type, from_state, event_type) -> to_state
_V0_TABLE: dict[tuple[str, str, str], str] = {
    # Prediction (§6.3): Produced→Published→Superseded; no executable/order path
    ("Prediction", "Produced", "prediction_published"): "Published",
    ("Prediction", "Published", "prediction_superseded"): "Superseded",
    # Order (§6.3); OMS owns; reject event string: order_rejected
    ("Order", "Created", "order_accepted"): "Accepted",
    ("Order", "Created", "order_rejected"): "Rejected",
    ("Order", "Accepted", "order_submitted"): "Submitted",
    ("Order", "Submitted", "order_partially_filled"): "PartiallyFilled",
    ("Order", "Submitted", "order_filled"): "Filled",
    ("Order", "Submitted", "order_cancelled"): "Cancelled",
    ("Order", "Submitted", "order_rejected"): "Rejected",
    # TradeIntent (minimal subset; full table evolves)
    ("TradeIntent", "Draft", "trade_intent_submitted"): "Submitted",
    ("TradeIntent", "Accepted", "order_command_issued"): "OrderRequested",
    # PolicyVerdict (minimal subset)
    ("PolicyVerdict", "Pending", "risk_pre_passed"): "PreChecked",
    ("PolicyVerdict", "PostChecked", "approval_approved"): "Approved",
    # Position (minimal subset)
    ("Position", "Flat", "fill_recorded"): "Open",
    ("Position", "Open", "position_closed"): "Flat",
}


class AggregateTransitionCatalog:
    """Table-driven legal transitions; not an Aggregate Runtime."""

    def __init__(self, table: Mapping[tuple[str, str, str], str]) -> None:
        self._table = dict(table)

    def legal(self, aggregate_type: str, from_state: str, event_type: str) -> bool:
        return (aggregate_type, from_state, event_type) in self._table

    def next_state(self, aggregate_type: str, from_state: str, event_type: str) -> str:
        key = (aggregate_type, from_state, event_type)
        try:
            return self._table[key]
        except KeyError as exc:
            raise IllegalTransitionError(
                f"illegal transition: {aggregate_type!r} "
                f"{from_state!r} + {event_type!r}"
            ) from exc

    @classmethod
    def default(cls) -> AggregateTransitionCatalog:
        return cls(_V0_TABLE)
