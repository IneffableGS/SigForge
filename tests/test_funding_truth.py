"""HG11-2 realized funding accounting contract tests (synthetic, in-memory)."""

from __future__ import annotations

import ast
import importlib
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.funding_truth import (
    FUNDING_ADAPTERS_IMPLEMENTED,
    FUNDING_WINDOW_POLICY,
    INCOME_TYPE_FUNDING_FEE,
    REASON_EVENT_DUPLICATE,
    REASON_EVENT_MALFORMED,
    REASON_EVENT_WRONG_INCOME_TYPE,
    REASON_EVENT_WRONG_SYMBOL,
    REASON_EVENT_WRONG_VENUE,
    REASON_RATE_IS_NOT_REALIZED,
    REASON_SOURCE_NOT_ACCOUNTING_TRUTH,
    REASON_SOURCE_UNAVAILABLE,
    REASON_WINDOW_INVALID,
    REASON_WINDOW_UNCOVERED,
    STATUS_ATTRIBUTED,
    STATUS_UNKNOWN,
    STATUS_ZERO_ASSERTED,
    RealizedFundingEvent,
    RealizedFundingSource,
    aggregate_is_lifecycle_bound,
    attribute_lifecycle_funding,
    funding_cost_usdt,
    funding_source_availability,
    reject_market_data_as_realized_funding,
)

VENUE = "binance_usdm"
SYMBOL = "BTC/USDT"
ENTRY = "2026-07-22T03:14:20.000000Z"
EXIT = "2026-07-22T11:14:20.000000Z"


def _source(
    *,
    start: str = "2026-07-01T00:00:00.000000Z",
    end: str = "2026-08-01T00:00:00.000000Z",
    available: bool = True,
    source_class: str = "ACCOUNTING_TRUTH",
) -> RealizedFundingSource:
    return RealizedFundingSource(
        source_ref="venue-income-fixture",
        venue=VENUE,
        coverage_start_utc=start,
        coverage_end_utc=end,
        available=available,
        source_class=source_class,
    )


def _event(event_id: str, amount: str, occurred: str, **overrides) -> RealizedFundingEvent:
    base = dict(
        event_id=event_id,
        symbol=SYMBOL,
        venue=VENUE,
        amount_usdt=Decimal(amount),
        occurred_at_utc=occurred,
        income_type=INCOME_TYPE_FUNDING_FEE,
        source_ref="venue-income-fixture",
    )
    base.update(overrides)
    return RealizedFundingEvent(**base)


# ---------------------------------------------------------------------------
# SOURCE AVAILABILITY / AUTHORITY
# ---------------------------------------------------------------------------


def test_no_venue_income_adapter_exists_today() -> None:
    status = funding_source_availability()
    assert FUNDING_ADAPTERS_IMPLEMENTED == ()
    assert status["available"] is False
    assert {item["id"] for item in status["deferred"]} == {
        "VENUE_INCOME_ADAPTER",
        "VENUE_INCOME_SIGN_CONVENTION",
    }


def test_missing_source_is_unknown_never_zero() -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL, venue=VENUE, entry_ts_utc=ENTRY, exit_ts_utc=EXIT, source=None
    )
    assert attribution.status == STATUS_UNKNOWN
    assert attribution.amount_usdt is None
    assert REASON_SOURCE_UNAVAILABLE in attribution.reasons
    assert funding_cost_usdt(attribution) is None


def test_unavailable_source_is_unknown() -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(available=False),
    )
    assert attribution.status == STATUS_UNKNOWN
    assert REASON_SOURCE_UNAVAILABLE in attribution.reasons


def test_uncovered_window_is_unknown_even_with_no_events() -> None:
    """no data != authority says zero."""
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(start="2026-07-22T06:00:00.000000Z"),
    )
    assert attribution.status == STATUS_UNKNOWN
    assert attribution.amount_usdt is None
    assert REASON_WINDOW_UNCOVERED in attribution.reasons


def test_market_data_rate_can_never_be_realized_funding() -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(source_class="MARKET_DATA"),
    )
    assert attribution.status == STATUS_UNKNOWN
    assert REASON_RATE_IS_NOT_REALIZED in attribution.reasons
    assert reject_market_data_as_realized_funding("MARKET_DATA") == (
        REASON_RATE_IS_NOT_REALIZED,
    )
    assert reject_market_data_as_realized_funding("ACCOUNTING_TRUTH") == ()


def test_non_accounting_source_class_is_rejected() -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(source_class="CONSERVATIVE_MODEL"),
    )
    assert attribution.status == STATUS_UNKNOWN
    assert REASON_SOURCE_NOT_ACCOUNTING_TRUTH in attribution.reasons


def test_invalid_window_is_rejected() -> None:
    for entry, exit_ in ((EXIT, ENTRY), ("not-a-time", EXIT), (ENTRY, ENTRY)):
        attribution = attribute_lifecycle_funding(
            symbol=SYMBOL,
            venue=VENUE,
            entry_ts_utc=entry,
            exit_ts_utc=exit_,
            source=_source(),
        )
        assert attribution.status == STATUS_UNKNOWN
        assert REASON_WINDOW_INVALID in attribution.reasons


# ---------------------------------------------------------------------------
# ZERO vs ATTRIBUTED
# ---------------------------------------------------------------------------


def test_complete_coverage_with_no_events_asserts_authoritative_zero() -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(),
        events=(),
    )
    assert attribution.status == STATUS_ZERO_ASSERTED
    assert attribution.amount_usdt == Decimal("0")
    assert attribution.authoritative is True
    assert funding_cost_usdt(attribution) == Decimal("0")


def test_single_long_funding_payment_is_a_positive_cost() -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(),
        events=(_event("inc-1", "-0.42", "2026-07-22T08:00:00.000000Z"),),
    )
    assert attribution.status == STATUS_ATTRIBUTED
    assert attribution.amount_usdt == Decimal("0.42")
    assert attribution.event_ids == ("inc-1",)


def test_short_funding_receipt_is_a_negative_cost() -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(),
        events=(_event("inc-2", "0.31", "2026-07-22T08:00:00.000000Z"),),
    )
    assert attribution.amount_usdt == Decimal("-0.31")


def test_multiple_funding_events_sum() -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(),
        events=(
            _event("inc-a", "-0.10", "2026-07-22T08:00:00.000000Z"),
            _event("inc-b", "-0.20", "2026-07-22T08:00:00.100000Z"),
            _event("inc-c", "0.05", "2026-07-22T09:30:00.000000Z"),
        ),
    )
    assert attribution.amount_usdt == Decimal("0.25")
    assert attribution.event_ids == ("inc-a", "inc-b", "inc-c")


def test_events_outside_the_window_are_excluded_not_counted() -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(),
        events=(
            _event("before", "-1.00", "2026-07-22T00:00:00.000000Z"),
            _event("after", "-2.00", "2026-07-22T12:00:00.000000Z"),
        ),
    )
    assert attribution.status == STATUS_ZERO_ASSERTED
    assert attribution.amount_usdt == Decimal("0")
    assert attribution.excluded_event_ids == ("after", "before")


def test_boundary_timestamps_follow_the_declared_half_open_policy() -> None:
    assert FUNDING_WINDOW_POLICY == "half_open__entry_inclusive_exit_exclusive"
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(),
        events=(
            _event("at-entry", "-0.10", ENTRY),
            _event("at-exit", "-9.99", EXIT),
        ),
    )
    assert attribution.event_ids == ("at-entry",)
    assert attribution.amount_usdt == Decimal("0.10")
    assert attribution.excluded_event_ids == ("at-exit",)


def test_partial_close_window_attributes_only_its_own_interval() -> None:
    """A lifecycle that ends at a partial close keeps its own funding window."""
    partial_exit = "2026-07-22T07:00:00.000000Z"
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=partial_exit,
        source=_source(),
        events=(
            _event("inc-inside", "-0.11", "2026-07-22T06:00:00.000000Z"),
            _event("inc-after", "-0.99", "2026-07-22T08:00:00.000000Z"),
        ),
    )
    assert attribution.amount_usdt == Decimal("0.11")
    assert attribution.excluded_event_ids == ("inc-after",)


def test_reopen_produces_two_independent_attributions() -> None:
    first = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc="2026-07-22T06:00:00.000000Z",
        source=_source(),
        events=(_event("r1", "-0.10", "2026-07-22T04:00:00.000000Z"),),
    )
    second = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc="2026-07-22T06:00:00.000000Z",
        exit_ts_utc=EXIT,
        source=_source(),
        events=(_event("r2", "-0.20", "2026-07-22T08:00:00.000000Z"),),
    )
    assert first.amount_usdt == Decimal("0.10")
    assert second.amount_usdt == Decimal("0.20")
    assert aggregate_is_lifecycle_bound([first, second]) is True


# ---------------------------------------------------------------------------
# MALFORMED / DUPLICATE / MISMATCHED EVENTS
# ---------------------------------------------------------------------------


def test_duplicate_income_id_fails_closed() -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(),
        events=(
            _event("dup", "-0.10", "2026-07-22T08:00:00.000000Z"),
            _event("dup", "-0.10", "2026-07-22T09:00:00.000000Z"),
        ),
    )
    assert attribution.status == STATUS_UNKNOWN
    assert any(reason.startswith(REASON_EVENT_DUPLICATE) for reason in attribution.reasons)


@pytest.mark.parametrize(
    "overrides, expected",
    [
        ({"symbol": "ETH/USDT"}, REASON_EVENT_WRONG_SYMBOL),
        ({"venue": "gate_usdt"}, REASON_EVENT_WRONG_VENUE),
        ({"income_type": "COMMISSION"}, REASON_EVENT_WRONG_INCOME_TYPE),
        ({"occurred_at_utc": "not-a-time"}, REASON_EVENT_MALFORMED),
    ],
)
def test_event_validation_fails_closed(overrides, expected) -> None:
    attribution = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY,
        exit_ts_utc=EXIT,
        source=_source(),
        events=(_event("bad", "-0.10", "2026-07-22T08:00:00.000000Z", **overrides),),
    )
    assert attribution.status == STATUS_UNKNOWN
    assert any(reason.startswith(expected) for reason in attribution.reasons)


def test_event_parser_rejects_malformed_rows() -> None:
    with pytest.raises(ValueError):
        RealizedFundingEvent.from_mapping({"symbol": SYMBOL}, venue=VENUE)
    with pytest.raises(ValueError):
        RealizedFundingEvent.from_mapping(
            {"event_id": "x", "symbol": SYMBOL, "time": "1721612345", "income": "1"},
            venue=VENUE,
        )
    parsed = RealizedFundingEvent.from_mapping(
        {
            "tranId": "inc-9",
            "symbol": SYMBOL,
            "time": "2026-07-22T08:00:00.000000Z",
            "income": "-0.25",
        },
        venue=VENUE,
        source_ref="venue-income-fixture",
    )
    assert parsed.event_id == "inc-9"
    assert parsed.amount_usdt == Decimal("-0.25")
    assert parsed.income_type == INCOME_TYPE_FUNDING_FEE


def test_aggregate_without_bound_attributions_is_invalid() -> None:
    unknown = attribute_lifecycle_funding(
        symbol=SYMBOL, venue=VENUE, entry_ts_utc=ENTRY, exit_ts_utc=EXIT, source=None
    )
    assert aggregate_is_lifecycle_bound([unknown]) is False
    assert aggregate_is_lifecycle_bound([]) is False


# ---------------------------------------------------------------------------
# BOUNDARY
# ---------------------------------------------------------------------------


def test_module_imports_no_exchange_or_secret_module() -> None:
    module = importlib.import_module("sigforge.application.funding_truth")
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden = (
        "layer5_execution",
        "secrets",
        "binance",
        "ccxt",
        "httpx",
        "requests",
        "layer7_evolution.ledger",
        "evidence_package",
        "research_certification",
        "qualification",
    )
    assert sorted(n for n in imported if any(f in n for f in forbidden)) == []
