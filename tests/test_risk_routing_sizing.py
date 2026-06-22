from decimal import Decimal

import pytest

from sigforge.contracts.intent import IntentType
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.layer5_execution.risk.sizing import compute_order_amount


def test_opening_intents_require_approval():
    assert requires_approval(IntentType.OPEN_LONG) is True
    assert requires_approval(IntentType.OPEN_SHORT) is True
    assert requires_approval(IntentType.ADD) is True
    assert requires_approval(IntentType.REVERSE) is True
    assert requires_approval(IntentType.CLOSE) is True


def test_protective_intents_auto_execute():
    assert requires_approval(IntentType.STOP_LOSS) is False
    assert requires_approval(IntentType.TAKE_PROFIT) is False
    assert requires_approval(IntentType.TRAILING_STOP) is False
    assert requires_approval(IntentType.FORCE_REDUCE) is False
    assert requires_approval(IntentType.ADJUST_SL) is False
    assert requires_approval(IntentType.ADJUST_TP) is False


def test_compute_order_amount_spot():
    amount = compute_order_amount(Decimal("1000"), Decimal("0.05"), Decimal("100"))
    assert amount == Decimal("0.50000")


def test_compute_order_amount_scales_with_leverage():
    amount = compute_order_amount(Decimal("1000"), Decimal("0.05"), Decimal("100"), leverage=3)
    assert amount == Decimal("1.50000")


def test_compute_order_amount_rejects_nonpositive_price():
    with pytest.raises(ValueError):
        compute_order_amount(Decimal("1000"), Decimal("0.05"), Decimal("0"))
