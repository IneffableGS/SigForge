"""B1: runtime Binance venue-filter validation (reject-only, never adjusts)."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.venue_filters import (
    VenueFiltersUnavailableError,
    VenueOrderFilters,
    VenueOrderValidator,
    compute_min_executable_notional,
    parse_market_filters,
)


class _FakeExchange:
    def __init__(self, filters_by_symbol=None, step=None):
        self._filters = filters_by_symbol or {}
        self._step = step or Decimal("0.01")

    def market_filters(self, symbol):
        if symbol not in self._filters:
            raise RuntimeError(f"no filters for {symbol}")
        return self._filters[symbol]

    def amount_to_precision(self, symbol, amount):
        step = self._step
        return (amount / step).to_integral_value(rounding="ROUND_FLOOR") * step


def test_parse_market_filters_normalizes_decimal() -> None:
    raw = {"min_qty": "0.01", "step_size": "0.01", "min_notional": "5"}
    parsed = parse_market_filters(raw)
    assert parsed == VenueOrderFilters(
        Decimal("0.01"), Decimal("0.01"), Decimal("5")
    )


@pytest.mark.parametrize(
    "raw",
    [
        {"step_size": "0.01", "min_notional": "5"},
        {"min_qty": "0.01", "min_notional": "5"},
        {"min_qty": "0.01", "step_size": "0.01"},
    ],
)
def test_parse_market_filters_fails_closed_when_incomplete(raw) -> None:
    with pytest.raises(VenueFiltersUnavailableError):
        parse_market_filters(raw)


def test_min_executable_sol_is_min_notional() -> None:
    filters = VenueOrderFilters(Decimal("0.01"), Decimal("0.01"), Decimal("5"))
    assert compute_min_executable_notional(filters, Decimal("76.12")) == Decimal("5.0")


def test_min_executable_btc_is_qty_times_price() -> None:
    filters = VenueOrderFilters(Decimal("0.001"), Decimal("0.001"), Decimal("50"))
    assert (
        compute_min_executable_notional(filters, Decimal("63705.2"))
        == Decimal("63.7052")
    )


def test_validator_rejects_sol_below_min_exec_without_adjusting() -> None:
    exchange = _FakeExchange(
        {
            "SOL/USDT": {
                "min_qty": "0.01",
                "step_size": "0.01",
                "min_notional": "5",
            }
        }
    )
    validator = VenueOrderValidator(exchange)
    intent = SimpleNamespace(
        symbol="SOL/USDT",
        entry=SimpleNamespace(size_pct_equity=Decimal("0.0403")),
        leverage=1,
    )
    result = validator.validate_intent(
        intent, price=Decimal("76.12"), equity=Decimal("120.0")
    )
    assert result.ok is False
    assert result.min_executable_notional == Decimal("5.0")
    assert result.order_notional is not None
    assert result.order_notional < result.min_executable_notional
    assert "below" in result.reason
    assert "size_below_venue_min" in result.reason


def test_validator_allows_sol_above_min_exec() -> None:
    exchange = _FakeExchange(
        {
            "SOL/USDT": {
                "min_qty": "0.01",
                "step_size": "0.01",
                "min_notional": "5",
            }
        }
    )
    validator = VenueOrderValidator(exchange)
    intent = SimpleNamespace(
        symbol="SOL/USDT",
        entry=SimpleNamespace(size_pct_equity=Decimal("0.0600")),
        leverage=1,
    )
    result = validator.validate_intent(
        intent, price=Decimal("76.12"), equity=Decimal("120.0")
    )
    assert result.ok is True


def test_validator_rejects_below_min_qty() -> None:
    exchange = _FakeExchange(
        {
            "DOGE/USDT": {
                "min_qty": "1",
                "step_size": "1",
                "min_notional": "5",
            }
        },
        step=Decimal("1"),
    )
    validator = VenueOrderValidator(exchange)
    intent = SimpleNamespace(
        symbol="DOGE/USDT",
        entry=SimpleNamespace(size_pct_equity=Decimal("0.0005")),
        leverage=1,
    )
    result = validator.validate_intent(
        intent, price=Decimal("0.0705"), equity=Decimal("120.0")
    )
    assert result.ok is False
    assert "minQty" in result.reason
    # qty < minQty implies notional < minExec by construction; the provenance
    # marker is present on every under-minimum rejection.
    assert "size_below_venue_min" in result.reason


def test_validator_missing_filters_fails_closed() -> None:
    exchange = _FakeExchange({})
    validator = VenueOrderValidator(exchange)
    intent = SimpleNamespace(
        symbol="SOL/USDT",
        entry=SimpleNamespace(size_pct_equity=Decimal("0.0600")),
        leverage=1,
    )
    with pytest.raises(VenueFiltersUnavailableError):
        validator.validate_intent(
            intent, price=Decimal("76.12"), equity=Decimal("120.0")
        )
