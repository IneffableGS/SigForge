from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from sigforge.contracts.execution_quote import ExecutionQuote


def _quote(**overrides):
    base = dict(
        quote_id="q-btc-fake-001",
        symbol="BTC/USDT",
        venue="fake",
        price=Decimal("42000.50"),
        ts=datetime(2026, 7, 19, 12, 0, tzinfo=timezone.utc),
        source="fake_exchange",
        stale=False,
    )
    base.update(overrides)
    return ExecutionQuote(**base)


def test_execution_quote_requires_quote_id():
    with pytest.raises(ValidationError):
        _quote(quote_id="")


def test_execution_quote_requires_venue():
    with pytest.raises(ValidationError):
        _quote(venue="")


def test_execution_quote_accepts_optional_mark_price():
    quote = _quote(mark_price=Decimal("42001.00"))
    assert quote.mark_price == Decimal("42001.00")

    bare = _quote()
    assert bare.mark_price is None


def test_execution_quote_stale_flag():
    stale = _quote(stale=True)
    assert stale.stale is True


def test_execution_quote_missing_quote_id_field():
    with pytest.raises(ValidationError):
        ExecutionQuote(
            symbol="BTC/USDT",
            venue="fake",
            price=Decimal("1"),
            ts=datetime.now(timezone.utc),
            source="fake",
            stale=False,
        )
