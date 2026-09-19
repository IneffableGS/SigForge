"""HG12-A realized funding venue truth adapter tests (offline fixtures only)."""

from __future__ import annotations

import ast
import importlib
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.funding_income_adapter import (
    EVIDENCE_CLASS_ACCOUNT_STATEMENT,
    EVIDENCE_CLASS_FIXTURE,
    REASON_ACCOUNT_SCOPE_MISMATCH,
    REASON_ADAPTER_UNAVAILABLE,
    REASON_ASSET_MISSING,
    REASON_COVERAGE_INCOMPLETE,
    REASON_PAGE_MALFORMED,
    REASON_PAGINATION_INCOMPLETE,
    REASON_PAGINATION_LOOP,
    SIGN_CONVENTION_VERIFIED,
    FixtureIncomeAdapter,
    IncomePage,
    SignConventionSample,
    VenueIncomeRecord,
    adapter_availability,
    attribute_funding_from_adapter,
    collect_income_window,
    normalize_income_rows,
    verify_sign_convention,
)
from sigforge.application.funding_truth import (
    STATUS_ATTRIBUTED,
    STATUS_UNKNOWN,
    STATUS_ZERO_ASSERTED,
)

VENUE = "binance_usdm"
SCOPE = "fixture-account"
SYMBOL = "BTC/USDT"
ENTRY = "2026-09-19T00:00:00.000000Z"
EXIT = "2026-09-19T06:00:00.000000Z"


def _record(
    event_id: str,
    amount: str,
    occurred: str,
    *,
    symbol: str = SYMBOL,
    income_type: str = "FUNDING_FEE",
    account_scope: str = SCOPE,
) -> VenueIncomeRecord:
    return VenueIncomeRecord(
        event_id=event_id,
        venue=VENUE,
        account_scope=account_scope,
        symbol=symbol,
        income_type=income_type,
        amount=Decimal(amount),
        asset="USDT",
        occurred_at_utc=occurred,
        source_ref="fixture-income",
    )


def _page(
    records,
    *,
    start: str = "2026-09-18T00:00:00.000000Z",
    end: str = "2026-09-20T00:00:00.000000Z",
    has_more: bool = False,
    next_cursor: str | None = None,
) -> IncomePage:
    return IncomePage(
        records=tuple(records),
        coverage_start_utc=start,
        coverage_end_utc=end,
        has_more=has_more,
        next_cursor=next_cursor,
        source_ref="fixture-income",
    )


def _adapter(*pages: IncomePage, available: bool = True, scope: str = SCOPE):
    return FixtureIncomeAdapter(pages=tuple(pages), account_scope=scope, available=available)


# ---------------------------------------------------------------------------
# NORMALIZATION
# ---------------------------------------------------------------------------


def test_normalization_accepts_real_binance_field_names() -> None:
    records = normalize_income_rows(
        [
            {
                "tranId": "inc-1",
                "symbol": SYMBOL,
                "incomeType": "FUNDING_FEE",
                "income": "-0.42",
                "asset": "USDT",
                "time": "2026-09-19T00:00:01.000000Z",
                "info": "raw-1",
            }
        ],
        venue=VENUE,
        account_scope=SCOPE,
        source_ref="venue-income",
    )
    assert len(records) == 1
    record = records[0]
    assert record.event_id == "inc-1"
    assert record.amount == Decimal("-0.42")
    assert record.income_type == "FUNDING_FEE"
    assert record.raw_reference == "raw-1"
    assert record.identity == f"{VENUE}|{SCOPE}|inc-1"
    event = record.to_realized_funding_event()
    assert event.event_id == "inc-1" and event.amount_usdt == Decimal("-0.42")


@pytest.mark.parametrize(
    "row",
    [
        {"symbol": SYMBOL, "income": "1", "time": "2026-09-19T00:00:01.000000Z", "asset": "USDT"},
        {"tranId": "x", "symbol": SYMBOL, "time": "2026-09-19T00:00:01.000000Z", "asset": "USDT"},
        {"tranId": "x", "symbol": SYMBOL, "income": "1", "asset": "USDT"},
        {"tranId": "x", "symbol": SYMBOL, "income": "abc", "time": "2026-09-19T00:00:01.000000Z", "asset": "USDT"},
        {"tranId": "x", "symbol": SYMBOL, "income": "1", "time": "1726704000", "asset": "USDT"},
    ],
)
def test_malformed_rows_fail_closed(row) -> None:
    with pytest.raises(ValueError) as exc:
        normalize_income_rows([row], venue=VENUE, account_scope=SCOPE)
    assert REASON_PAGE_MALFORMED in str(exc.value)


def test_missing_asset_is_rejected() -> None:
    with pytest.raises(ValueError) as exc:
        normalize_income_rows(
            [
                {
                    "tranId": "x",
                    "symbol": SYMBOL,
                    "income": "1",
                    "time": "2026-09-19T00:00:01.000000Z",
                }
            ],
            venue=VENUE,
            account_scope=SCOPE,
        )
    assert REASON_ASSET_MISSING in str(exc.value)


# ---------------------------------------------------------------------------
# PAGINATION / DEDUPLICATION / COVERAGE
# ---------------------------------------------------------------------------


def test_single_page_window_is_complete_and_attributes() -> None:
    adapter = _adapter(_page([_record("inc-1", "-0.42", "2026-09-19T00:00:01.000000Z")]))
    attribution, evidence = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert attribution.status == STATUS_ATTRIBUTED
    assert attribution.amount_usdt == Decimal("0.42")
    assert evidence.verified is False


def test_complete_empty_window_is_zero_asserted() -> None:
    adapter = _adapter(_page([]))
    attribution, _evidence = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert attribution.status == STATUS_ZERO_ASSERTED
    assert attribution.amount_usdt == Decimal("0")


def test_pagination_overlap_is_deduplicated_not_double_counted() -> None:
    first = _page(
        [_record("a", "-0.10", "2026-09-19T00:00:01.000000Z")],
        has_more=True,
        next_cursor="1",
    )
    second = _page(
        [
            _record("a", "-0.10", "2026-09-19T00:00:01.000000Z"),
            _record("b", "-0.20", "2026-09-19T00:00:02.000000Z"),
        ]
    )
    window = collect_income_window(
        _adapter(first, second), start_utc=ENTRY, end_utc=EXIT
    )
    assert window.complete is True
    assert [record.event_id for record in window.records] == ["a", "b"]
    assert window.duplicate_identities == (f"{VENUE}|{SCOPE}|a",)
    attribution, _ = attribute_funding_from_adapter(
        _adapter(first, second), symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert attribution.amount_usdt == Decimal("0.30")


def test_missing_next_cursor_with_more_flag_is_incomplete() -> None:
    page = _page([_record("a", "-0.10", "2026-09-19T00:00:01.000000Z")], has_more=True)
    window = collect_income_window(_adapter(page), start_utc=ENTRY, end_utc=EXIT)
    assert window.complete is False
    assert REASON_PAGINATION_INCOMPLETE in window.reasons


def test_cursor_loop_is_detected() -> None:
    page = _page(
        [_record("a", "-0.10", "2026-09-19T00:00:01.000000Z")],
        has_more=True,
        next_cursor="0",
    )
    window = collect_income_window(
        _adapter(page, page, page), start_utc=ENTRY, end_utc=EXIT, max_pages=5
    )
    assert window.complete is False
    assert REASON_PAGINATION_LOOP in window.reasons


def test_max_pages_without_completion_is_incomplete() -> None:
    page = _page([_record("a", "-0.10", "2026-09-19T00:00:01.000000Z")], has_more=True)
    window = collect_income_window(
        _adapter(page), start_utc=ENTRY, end_utc=EXIT, max_pages=1
    )
    assert window.complete is False
    assert REASON_PAGINATION_INCOMPLETE in window.reasons


def test_partial_coverage_yields_unknown_not_zero() -> None:
    adapter = _adapter(
        _page([], start="2026-09-19T02:00:00.000000Z", end="2026-09-20T00:00:00.000000Z")
    )
    attribution, _ = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert attribution.status == STATUS_UNKNOWN
    assert attribution.amount_usdt is None
    assert REASON_COVERAGE_INCOMPLETE in attribution.reasons


def test_unavailable_adapter_is_unknown() -> None:
    attribution, _ = attribute_funding_from_adapter(
        None, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert attribution.status == STATUS_UNKNOWN
    assert REASON_ADAPTER_UNAVAILABLE in attribution.reasons
    unavailable = _adapter(_page([]), available=False)
    second, _ = attribute_funding_from_adapter(
        unavailable, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert second.status == STATUS_UNKNOWN


def test_account_scope_mismatch_is_rejected() -> None:
    adapter = _adapter(_page([_record("a", "-0.10", "2026-09-19T00:00:01.000000Z",
                                     account_scope="other-account")]))
    window = collect_income_window(adapter, start_utc=ENTRY, end_utc=EXIT)
    assert window.complete is False
    assert REASON_ACCOUNT_SCOPE_MISMATCH in window.reasons
    attribution, _ = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert attribution.status == STATUS_UNKNOWN


# ---------------------------------------------------------------------------
# WINDOW / EVENT SEMANTICS (delegated to the HG-11 contract)
# ---------------------------------------------------------------------------


def test_outside_window_events_are_excluded_and_boundaries_are_half_open() -> None:
    adapter = _adapter(
        _page(
            [
                _record("before", "-1.00", "2026-09-18T23:59:59.000000Z"),
                _record("at-entry", "-0.10", ENTRY),
                _record("at-exit", "-9.99", EXIT),
                _record("after", "-2.00", "2026-09-19T06:00:01.000000Z"),
            ]
        )
    )
    attribution, _ = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert attribution.event_ids == ("at-entry",)
    assert attribution.amount_usdt == Decimal("0.10")
    assert set(attribution.excluded_event_ids) == {"after", "at-exit", "before"}


@pytest.mark.parametrize(
    "overrides, expected",
    [
        ({"symbol": "ETH/USDT"}, "FUNDING_EVENT_WRONG_SYMBOL"),
        ({"income_type": "COMMISSION"}, "FUNDING_EVENT_WRONG_INCOME_TYPE"),
    ],
)
def test_wrong_symbol_or_income_type_fails_closed(overrides, expected) -> None:
    adapter = _adapter(
        _page([_record("a", "-0.10", "2026-09-19T00:00:01.000000Z", **overrides)])
    )
    attribution, _ = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert attribution.status == STATUS_UNKNOWN
    assert any(reason.startswith(expected) for reason in attribution.reasons)


def test_long_payment_and_short_receipt_have_opposite_cost_signs() -> None:
    long_adapter = _adapter(_page([_record("l", "-0.50", "2026-09-19T00:00:01.000000Z")]))
    short_adapter = _adapter(_page([_record("s", "0.50", "2026-09-19T00:00:01.000000Z")]))
    long_attribution, _ = attribute_funding_from_adapter(
        long_adapter, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    short_attribution, _ = attribute_funding_from_adapter(
        short_adapter, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert long_attribution.amount_usdt == Decimal("0.50")
    assert short_attribution.amount_usdt == Decimal("-0.50")


def test_zero_amount_event_is_an_explicit_value() -> None:
    adapter = _adapter(_page([_record("z", "0", "2026-09-19T00:00:01.000000Z")]))
    attribution, _ = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=EXIT
    )
    assert attribution.status == STATUS_ATTRIBUTED
    assert attribution.amount_usdt == Decimal("0")
    assert attribution.event_ids == ("z",)


def test_partial_close_and_reopen_use_their_own_windows() -> None:
    partial_exit = "2026-09-19T03:00:00.000000Z"
    adapter = _adapter(
        _page(
            [
                _record("w1", "-0.10", "2026-09-19T01:00:00.000000Z"),
                _record("w2", "-0.20", "2026-09-19T04:00:00.000000Z"),
            ]
        )
    )
    first, _ = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=ENTRY, exit_ts_utc=partial_exit
    )
    second, _ = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=partial_exit, exit_ts_utc=EXIT
    )
    assert first.event_ids == ("w1",)
    assert second.event_ids == ("w2",)
    assert first.amount_usdt + second.amount_usdt == Decimal("0.30")


# ---------------------------------------------------------------------------
# SIGN CONVENTION / AVAILABILITY
# ---------------------------------------------------------------------------


def test_fixture_samples_can_never_verify_the_sign_convention() -> None:
    evidence = verify_sign_convention(
        [SignConventionSample(side="long", venue_amount=Decimal("-0.5"))]
    )
    assert evidence.verified is False
    assert "FIXTURE_EVIDENCE_NOT_ACCOUNT_STATEMENT" in evidence.reasons
    assert verify_sign_convention(()).verified is False
    assert SIGN_CONVENTION_VERIFIED is False


def test_account_statement_samples_verify_or_contradict_the_convention() -> None:
    verified = verify_sign_convention(
        [
            SignConventionSample(
                side="long",
                venue_amount=Decimal("-0.5"),
                evidence_class=EVIDENCE_CLASS_ACCOUNT_STATEMENT,
                evidence_ref="statement-1",
            )
        ]
    )
    assert verified.verified is True
    contradicted = verify_sign_convention(
        [
            SignConventionSample(
                side="long",
                venue_amount=Decimal("0.5"),
                evidence_class=EVIDENCE_CLASS_ACCOUNT_STATEMENT,
            )
        ]
    )
    assert contradicted.verified is False
    assert "SIGN_CONVENTION_CONTRADICTED_BY_VENUE_ROW" in contradicted.reasons


def test_adapter_availability_reports_no_live_adapter() -> None:
    status = adapter_availability()
    assert status["sign_convention_verified"] is False
    assert status["adapters"] == []
    assert status["window_policy"] == "half_open__entry_inclusive_exit_exclusive"
    assert status["deferred"][0]["id"] == "HG12-A-LIVE"
    assert EVIDENCE_CLASS_FIXTURE == "FIXTURE"


def test_module_imports_no_exchange_secret_or_network_module() -> None:
    module = importlib.import_module("sigforge.application.funding_income_adapter")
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
        "ccxt",
        "httpx",
        "requests",
        "binance",
        "evidence_package",
        "research_certification",
        "qualification",
        "layer7_evolution.ledger",
    )
    assert sorted(n for n in imported if any(f in n for f in forbidden)) == []
