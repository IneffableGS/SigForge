"""B3: layered venue readiness (public/account/position-mode) 3/3 rounds."""

from __future__ import annotations

from decimal import Decimal

import pytest
from ccxt.base.errors import ExchangeNotAvailable

from sigforge.application.venue_readiness import (
    VenueReadinessError,
    run_venue_readiness,
)


class _FakeExchange:
    def __init__(self, *, transient_failures=None, hard=None):
        self.calls = []
        self.hedge_mode = False
        self._failures = transient_failures or {}
        self._hard = hard

    def _maybe(self, name):
        self.calls.append(name)
        if self._hard == name:
            raise RuntimeError(f"hard failure: {name}")
        remaining = self._failures.get(name, 0)
        if remaining > 0:
            self._failures[name] = remaining - 1
            raise ExchangeNotAvailable(f"transient failure: {name}")
        return True

    def market_filters(self, symbol):
        self._maybe("market_filters")
        return {"min_qty": "0.01", "step_size": "0.01", "min_notional": "5"}

    def fetch_balance_usdt(self):
        self._maybe("fetch_balance_usdt")
        return Decimal("120.0")

    def fetch_position_mode(self):
        self._maybe("fetch_position_mode")
        return True

    def fetch_position_size(self, symbol):
        self._maybe("fetch_position_size")
        return Decimal("0")


def test_readiness_requires_three_consecutive_rounds() -> None:
    exchange = _FakeExchange()
    report = run_venue_readiness(
        exchange, ["SOL/USDT"], required_rounds=3, budget=4
    )
    assert report.ready is True
    assert report.rounds == 3
    assert exchange.hedge_mode is True
    assert exchange.calls.count("market_filters") == 3
    assert exchange.calls.count("fetch_balance_usdt") == 3
    assert exchange.calls.count("fetch_position_mode") == 3
    assert exchange.calls.count("fetch_position_size") == 3


def test_readiness_retries_transient_failure_then_succeeds() -> None:
    exchange = _FakeExchange(transient_failures={"market_filters": 1})
    report = run_venue_readiness(
        exchange, ["SOL/USDT"], required_rounds=3, budget=4
    )
    assert report.ready is True
    assert report.rounds == 4
    assert exchange.calls.count("market_filters") == 4


def test_readiness_fails_closed_when_all_rounds_transient() -> None:
    exchange = _FakeExchange(
        transient_failures={"fetch_balance_usdt": 4}
    )
    report = run_venue_readiness(
        exchange, ["SOL/USDT"], required_rounds=3, budget=4
    )
    assert report.ready is False
    assert report.rounds == 4
    assert exchange.hedge_mode is False


def test_readiness_raises_on_hard_failure() -> None:
    exchange = _FakeExchange(hard="fetch_position_mode")
    with pytest.raises(VenueReadinessError):
        run_venue_readiness(
            exchange, ["SOL/USDT"], required_rounds=3, budget=4
        )


def test_readiness_loads_ccxt_markets_before_probing(monkeypatch) -> None:
    """The execution exchange is built without load_markets(); the readiness
    gate must load them so market_filters()/create_order() work on the same
    client instance (regression for 'binance markets not loaded')."""

    load_calls: list[list[str]] = []

    class RawClient:
        def __init__(self) -> None:
            self.markets: dict = {}

        def load_markets(self, *args, **kwargs) -> None:
            load_calls.append(list(args))
            self.markets = {"SOL/USDT:USDT": {"symbol": "SOL/USDT:USDT"}}

    class ExchangeWithRaw(_FakeExchange):
        def __init__(self) -> None:
            super().__init__()
            self.raw = RawClient()

    exchange = ExchangeWithRaw()
    report = run_venue_readiness(
        exchange, ["SOL/USDT"], required_rounds=3, budget=4
    )
    assert report.ready is True
    assert load_calls == [[]]
    assert "SOL/USDT:USDT" in exchange.raw.markets
