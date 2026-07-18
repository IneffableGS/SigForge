"""WP7: AggregateTransitionCatalog contract (no Runtime)."""

from __future__ import annotations

import pytest

from sigforge.core.events.aggregate_transitions import (
    AggregateTransitionCatalog,
    IllegalTransitionError,
)


def test_prediction_has_no_executable_state():
    cat = AggregateTransitionCatalog.default()
    assert cat.legal("Prediction", "Published", "order_accepted") is False


def test_order_accepted_from_created():
    cat = AggregateTransitionCatalog.default()
    assert cat.next_state("Order", "Created", "order_accepted") == "Accepted"


def test_illegal_next_state_raises():
    cat = AggregateTransitionCatalog.default()
    with pytest.raises(IllegalTransitionError):
        cat.next_state("Prediction", "Published", "order_accepted")


def test_prediction_produced_to_published():
    cat = AggregateTransitionCatalog.default()
    assert cat.legal("Prediction", "Produced", "prediction_published") is True
    assert cat.next_state("Prediction", "Produced", "prediction_published") == "Published"


def test_order_created_to_rejected():
    cat = AggregateTransitionCatalog.default()
    assert cat.next_state("Order", "Created", "order_rejected") == "Rejected"


def test_trade_intent_draft_to_submitted():
    cat = AggregateTransitionCatalog.default()
    assert cat.next_state("TradeIntent", "Draft", "trade_intent_submitted") == "Submitted"
