"""SOLUSDT support in the canonical futures measurement contract (HG-1 A-path).

Human Decision 2026-09-25: SOLUSDT joins the governed venue floors with the value
observed from a fresh Binance mainnet exchangeInfo read (MIN_NOTIONAL = 5 USDT).
BTC/ETH behaviour is unchanged; there is exactly one supported-symbol source.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.contracts.futures_measurement import (
    DEFAULT_RESEARCH_UNIVERSE,
    GOVERNED_MIN_NOTIONAL,
    SUPPORTED_FUTURES_SYMBOLS,
    FuturesScope,
    VenueFilter,
)


def _filter(symbol: str, min_notional: str) -> VenueFilter:
    return VenueFilter(
        symbol=symbol,
        min_notional=min_notional,
        min_qty="0.001",
        qty_step="0.001",
    )


@pytest.mark.parametrize(
    "symbol,floor",
    [("BTCUSDT", Decimal("50")), ("ETHUSDT", Decimal("20")), ("SOLUSDT", Decimal("5"))],
)
def test_supported_symbols_accept_their_governed_floor(symbol, floor):
    assert symbol in SUPPORTED_FUTURES_SYMBOLS
    assert GOVERNED_MIN_NOTIONAL[symbol] == floor
    assert set(SUPPORTED_FUTURES_SYMBOLS) == set(GOVERNED_MIN_NOTIONAL)
    venue = _filter(symbol, str(floor))
    assert venue.symbol == symbol
    assert venue.min_notional == floor


@pytest.mark.parametrize(
    "symbol,floor",
    [("BTCUSDT", Decimal("50")), ("ETHUSDT", Decimal("20")), ("SOLUSDT", Decimal("5"))],
)
def test_below_governed_floor_fails_closed(symbol, floor):
    with pytest.raises(ValueError, match=f"{symbol}_MIN_NOTIONAL_BELOW_GOVERNED_FLOOR"):
        _filter(symbol, str(floor - Decimal("0.01")))


def test_sol_realtime_filter_is_now_accepted():
    """Live SOLUSDT filter values observed from mainnet (MIN_NOTIONAL 5, step 0.01)."""
    venue = VenueFilter(
        symbol="SOLUSDT", min_notional="5", min_qty="0.01", qty_step="0.01"
    )
    assert venue.status == "TRADING"
    assert venue.accepts(quantity=Decimal("0.41"), notional=Decimal("49.02"))
    assert not venue.accepts(quantity=Decimal("0.01"), notional=Decimal("1.19"))


def test_unknown_symbol_still_unsupported():
    for symbol in ("XRPUSDT", "DOGEUSDT"):
        with pytest.raises(ValueError, match="UNSUPPORTED_FUTURES_SYMBOL"):
            _filter(symbol, "5")
        with pytest.raises(ValueError, match="UNSUPPORTED_FUTURES_SYMBOL"):
            FuturesScope(symbols=(symbol,))


def test_scope_accepts_sol_but_default_universe_is_unchanged():
    assert FuturesScope(symbols=("SOLUSDT",)).symbols == ("SOLUSDT",)
    assert FuturesScope().symbols == ("BTCUSDT", "ETHUSDT")


def test_governed_support_and_default_universe_are_distinct_concepts():
    """One governed symbol source; the Gate-1 default universe is NOT widened."""
    assert SUPPORTED_FUTURES_SYMBOLS == frozenset(GOVERNED_MIN_NOTIONAL)
    assert DEFAULT_RESEARCH_UNIVERSE == ("BTCUSDT", "ETHUSDT")
    assert "SOLUSDT" in SUPPORTED_FUTURES_SYMBOLS
    assert "SOLUSDT" not in DEFAULT_RESEARCH_UNIVERSE
    assert FuturesScope().symbols == DEFAULT_RESEARCH_UNIVERSE
    assert tuple(sorted(SUPPORTED_FUTURES_SYMBOLS)) == (
        "BTCUSDT",
        "ETHUSDT",
        "SOLUSDT",
    )


def test_every_default_symbol_site_derives_from_the_single_source():
    """No module keeps a second BTC/ETH symbol list (anti-drift)."""
    from sigforge.application import futures_bbo_deployment as bbo
    from sigforge.application import futures_preflight as preflight
    from sigforge.application import futures_research_identity as ident
    import inspect

    assert bbo.DEFAULT_SYMBOLS == DEFAULT_RESEARCH_UNIVERSE
    sig = inspect.signature(preflight.run_preflight)
    assert sig.parameters["symbols"].default == DEFAULT_RESEARCH_UNIVERSE
    sig = inspect.signature(ident.draft_futures_identity)
    assert sig.parameters["symbols"].default == DEFAULT_RESEARCH_UNIVERSE


def test_research_identity_floor_applies_to_sol_notional_policy():
    """ResearchIdentity reuses the same governed floor (no second rule)."""
    from sigforge.application.futures_research_identity import draft_futures_identity

    common = dict(
        research_unit_ref="BM-EDGE-FUTURES-ROUNDTRIP-1",
        hypothesis_family_id="EXECUTION_ECONOMIC_EDGE",
        factor_family_ids=(),
        strategy_logic_fingerprint="NOT_APPLICABLE",
        research_timeframe="EVENT_DRIVEN",
        strategy_timeframe="EVENT_DRIVEN",
        measurement_procedure_identity="bm-economic-edge-roundtrip-v1",
        symbols=("SOLUSDT",),
    )
    draft = draft_futures_identity(notional_policy={"SOLUSDT": "50"}, **common)
    assert draft is not None
    with pytest.raises(Exception, match="NOTIONAL_BELOW_VENUE_FLOOR"):
        draft_futures_identity(notional_policy={"SOLUSDT": "1"}, **common)
