"""HG12-A-LIVE read-only Binance funding income adapter tests (offline only).

Every test here uses an injected fake transport: no network call, no real
credential, no secret material in any fixture or assertion message.
"""

from __future__ import annotations

import ast
import hashlib
import importlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.binance_funding_income import (
    BINANCE_INCOME_PATH,
    ERROR_AUTH,
    ERROR_FORBIDDEN_ENDPOINT,
    ERROR_INVALID,
    ERROR_MALFORMED,
    ERROR_NETWORK,
    ERROR_RATE_LIMIT,
    ERROR_SERVER,
    MAX_INCOME_LIMIT,
    BinanceCredentials,
    BinanceFundingIncomeAdapter,
    BinanceIncomeError,
    BinanceReadOnlyIncomeClient,
    attribute_binance_funding,
    income_window_cursor,
    resolve_binance_credentials,
)
from sigforge.application.funding_income_adapter import collect_income_window
from sigforge.application.funding_income_adapter import EVIDENCE_CLASS_ACCOUNT_STATEMENT
from sigforge.application.funding_truth import (
    STATUS_ATTRIBUTED,
    STATUS_UNKNOWN,
    STATUS_ZERO_ASSERTED,
)
from sigforge.application.funding_income_adapter import attribute_funding_from_adapter

SECRET = "test-secret-value-never-logged"
KEY = "test-key-value-never-logged"
SYMBOL = "BTC/USDT"
SCOPE = "mainnet-account"
WINDOW_START = "2026-09-18T00:00:00.000000Z"
WINDOW_END = "2026-09-19T00:00:00.000000Z"


def _row(event_id: str, income: str, time_ms: int, *, income_type: str = "FUNDING_FEE"):
    return {
        "incomeId": event_id,
        "symbol": "BTCUSDT",
        "incomeType": income_type,
        "income": income,
        "asset": "USDT",
        "time": time_ms,
        "info": "raw-ref",
    }


def _ms(value: str) -> int:
    from datetime import datetime

    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)


class _Transport:
    """Records requests and replays scripted responses (never a real socket)."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests: list[tuple[str, dict]] = []

    def __call__(self, url, headers, timeout_s):
        self.requests.append((url, dict(headers)))
        if not self.responses:
            raise AssertionError("unexpected extra request")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _client(responses, *, max_retries: int = 0):
    transport = _Transport(responses)
    client = BinanceReadOnlyIncomeClient(
        credentials=BinanceCredentials(api_key=KEY, api_secret=SECRET),
        transport=transport,
        max_retries=max_retries,
        clock_ms=lambda: 1_789_824_000_000,
        sleep=lambda _seconds: None,
    )
    return client, transport


def _adapter(responses, *, page_limit: int = MAX_INCOME_LIMIT, max_retries: int = 0):
    client, transport = _client(responses, max_retries=max_retries)
    adapter = BinanceFundingIncomeAdapter(
        client=client, symbol=SYMBOL, account_scope=SCOPE, page_limit=page_limit
    )
    return adapter, transport


# ---------------------------------------------------------------------------
# CREDENTIAL SAFETY
# ---------------------------------------------------------------------------


def test_credentials_are_redacted_everywhere() -> None:
    credentials = BinanceCredentials(api_key=KEY, api_secret=SECRET)
    for text in (repr(credentials), str(credentials), json.dumps(credentials.to_payload())):
        assert KEY not in text
        assert SECRET not in text
    fingerprint = credentials.fingerprint
    assert fingerprint == hashlib.sha256(KEY.encode()).hexdigest()[:8]
    assert credentials.to_payload()["api_secret"] == "<redacted>"
    assert credentials.environment == "mainnet"


def test_resolution_requires_both_values_and_never_guesses() -> None:
    assert resolve_binance_credentials({}) is None
    assert resolve_binance_credentials({"BINANCE_API_KEY": "k"}) is None
    assert resolve_binance_credentials({"BINANCE_API_SECRET": "s"}) is None
    resolved = resolve_binance_credentials(
        {"BINANCE_API_KEY": "k", "BINANCE_API_SECRET": "s"}
    )
    assert resolved is not None and resolved.environment == "mainnet"


def test_signed_request_carries_no_secret_material() -> None:
    client, transport = _client(
        [(200, json.dumps([_row("1", "-0.1", _ms(WINDOW_START) + 1)]))]
    )
    adapter = BinanceFundingIncomeAdapter(
        client=client, symbol=SYMBOL, account_scope=SCOPE
    )
    adapter.fetch_page(income_window_cursor(start_utc=WINDOW_START, end_utc=WINDOW_END))
    url, headers = transport.requests[0]
    assert SECRET not in url
    assert KEY not in url
    assert headers["X-MBX-APIKEY"] == KEY  # header only; never in the query string
    assert "timestamp=" in url and "recvWindow=" in url and "signature=" in url
    signature = url.split("signature=")[1]
    assert len(signature) == 64 and all(c in "0123456789abcdef" for c in signature)
    assert f"incomeType=FUNDING_FEE" in url
    assert BINANCE_INCOME_PATH in url


def test_only_read_only_endpoints_are_reachable() -> None:
    client, transport = _client([])
    with pytest.raises(BinanceIncomeError) as exc:
        client._signed_get("/fapi/v1/order", {"symbol": "BTCUSDT"})
    assert exc.value.kind == ERROR_FORBIDDEN_ENDPOINT
    with pytest.raises(BinanceIncomeError):
        client._signed_get("/fapi/v1/batchOrders", {})
    assert transport.requests == []  # refused before any transport call


# ---------------------------------------------------------------------------
# NORMALIZATION
# ---------------------------------------------------------------------------


def test_binance_rows_normalize_into_the_hg12_contract() -> None:
    start = _ms(WINDOW_START)
    adapter, _transport = _adapter([(200, json.dumps([_row("77", "-0.42", start + 1000)]))])
    page = adapter.fetch_page(income_window_cursor(start_utc=WINDOW_START, end_utc=WINDOW_END))
    assert len(page.records) == 1
    record = page.records[0]
    assert record.event_id == "77"
    assert record.amount == Decimal("-0.42")
    assert record.asset == "USDT"
    assert record.income_type == "FUNDING_FEE"
    assert record.venue == "binance_usdm"
    assert record.account_scope == SCOPE
    assert record.occurred_at_utc.endswith("Z")
    assert record.source_ref.startswith("binance:fapi/v1/income:")
    assert adapter.source_ref.endswith("key=" + hashlib.sha256(KEY.encode()).hexdigest()[:8])


def test_wrong_income_type_never_becomes_realized_funding() -> None:
    start = _ms(WINDOW_START)
    adapter, _ = _adapter(
        [(200, json.dumps([_row("9", "1.5", start + 1000, income_type="REALIZED_PNL")]))]
    )
    attribution, _window, _evidence = attribute_binance_funding(
        adapter, symbol=SYMBOL, entry_ts_utc=WINDOW_START, exit_ts_utc=WINDOW_END
    )
    assert attribution.status == STATUS_UNKNOWN
    assert attribution.amount_usdt is None


def test_malformed_income_rows_fail_closed() -> None:
    start = _ms(WINDOW_START)
    bad_rows = [
        {**_row("1", "-0.1", start + 1), "incomeId": ""},
        {**_row("2", "-0.1", start + 1), "income": "abc"},
        {**_row("3", "-0.1", start + 1), "time": None},
        {**_row("4", "-0.1", start + 1), "asset": ""},
    ]
    for bad in bad_rows:
        adapter, _ = _adapter([(200, json.dumps([bad]))])
        with pytest.raises(ValueError):
            adapter.fetch_page(
                income_window_cursor(start_utc=WINDOW_START, end_utc=WINDOW_END)
            )


# ---------------------------------------------------------------------------
# ERROR TAXONOMY (never "no events")
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "status, body, expected, retryable",
    [
        (429, "{}", ERROR_RATE_LIMIT, True),
        (418, "{}", ERROR_RATE_LIMIT, True),
        (500, "{}", ERROR_SERVER, True),
        (401, "{}", ERROR_AUTH, False),
        (403, "{}", ERROR_AUTH, False),
        (400, '{"code":-1121}', ERROR_INVALID, False),
        (200, "not-json", ERROR_MALFORMED, False),
    ],
)
def test_http_failures_are_typed(status, body, expected, retryable) -> None:
    client, _ = _client([(status, body)])
    with pytest.raises(BinanceIncomeError) as exc:
        client.fetch_income_rows(start_ms=1, end_ms=2)
    assert exc.value.kind == expected
    assert exc.value.retryable is retryable
    assert SECRET not in str(exc.value)


def test_transport_failure_is_network_error_and_retries_are_bounded() -> None:
    client, transport = _client(
        [OSError("boom"), OSError("boom"), OSError("boom")], max_retries=2
    )
    with pytest.raises(BinanceIncomeError) as exc:
        client.fetch_income_rows(start_ms=1, end_ms=2)
    assert exc.value.kind == ERROR_NETWORK
    assert len(transport.requests) == 3  # 1 attempt + 2 bounded retries


def test_rate_limit_retries_then_succeeds() -> None:
    start = _ms(WINDOW_START)
    client, transport = _client(
        [(429, "{}"), (200, json.dumps([_row("1", "-0.1", start + 1)]))], max_retries=2
    )
    rows = client.fetch_income_rows(start_ms=start, end_ms=start + 1000)
    assert len(rows) == 1
    assert len(transport.requests) == 2


def test_api_failure_never_becomes_zero_funding() -> None:
    adapter, _ = _adapter([(500, "{}")])
    adapter.set_query_window(start_utc=WINDOW_START, end_utc=WINDOW_END)
    with pytest.raises(BinanceIncomeError):
        collect_income_window(
            adapter, start_utc=WINDOW_START, end_utc=WINDOW_END, max_pages=3
        )
    # an error must propagate; ZERO_ASSERTED is only reachable from coverage
    adapter2, _ = _adapter([(200, "[]")])
    attribution, _window, _evidence = attribute_binance_funding(
        adapter2, symbol=SYMBOL, entry_ts_utc=WINDOW_START, exit_ts_utc=WINDOW_END
    )
    assert attribution.status == STATUS_ZERO_ASSERTED  # authoritative empty window


# ---------------------------------------------------------------------------
# PAGINATION / COVERAGE
# ---------------------------------------------------------------------------


def test_multi_page_pagination_advances_and_deduplicates() -> None:
    start = _ms(WINDOW_START)
    page_one = [_row(str(index), "-0.01", start + index * 1000) for index in (1, 2)]
    page_two = [
        _row("2", "-0.01", start + 2000),
    ]
    adapter, transport = _adapter(
        [(200, json.dumps(page_one)), (200, json.dumps(page_two))], page_limit=2
    )
    adapter.set_query_window(start_utc=WINDOW_START, end_utc=WINDOW_END)
    window = collect_income_window(
        adapter, start_utc=WINDOW_START, end_utc=WINDOW_END, max_pages=5
    )
    assert len(transport.requests) == 2
    assert window.complete is True
    assert [record.event_id for record in window.records] == ["1", "2"]
    assert window.duplicate_identities == (f"binance_usdm|{SCOPE}|2",)


def test_full_page_forever_is_incomplete_at_max_pages() -> None:
    start = _ms(WINDOW_START)
    pages = [
        (200, json.dumps([_row(str(offset + 1), "-0.01", start + (offset + 1) * 1000),
                          _row(str(offset + 2), "-0.01", start + (offset + 2) * 1000)]))
        for offset in (0, 10, 20)
    ]
    adapter, _ = _adapter(pages, page_limit=2)
    adapter.set_query_window(start_utc=WINDOW_START, end_utc=WINDOW_END)
    window = collect_income_window(
        adapter, start_utc=WINDOW_START, end_utc=WINDOW_END, max_pages=3
    )
    assert window.complete is False
    assert "FUNDING_PAGINATION_INCOMPLETE" in window.reasons


def test_complete_window_with_events_attributes_realized_funding() -> None:
    start = _ms(WINDOW_START)
    adapter, _ = _adapter([(200, json.dumps([_row("5", "-0.25", start + 60_000)]))])
    attribution, window, evidence = attribute_binance_funding(
        adapter, symbol=SYMBOL, entry_ts_utc=WINDOW_START, exit_ts_utc=WINDOW_END
    )
    assert attribution.status == STATUS_ATTRIBUTED
    assert attribution.amount_usdt == Decimal("0.25")
    assert attribution.event_ids == ("5",)
    assert window.complete is True
    assert evidence.verified is False  # injected transport can never verify


def test_query_window_must_be_set_before_fetching() -> None:
    adapter, transport = _adapter([])
    with pytest.raises(BinanceIncomeError) as exc:
        adapter.fetch_page(None)
    assert exc.value.kind == ERROR_INVALID
    assert transport.requests == []


def test_wrong_symbol_is_not_relabelled() -> None:
    start = _ms(WINDOW_START)
    row = {**_row("11", "-0.1", start + 1000), "symbol": "ETHUSDT"}
    adapter, _ = _adapter([(200, json.dumps([row]))])
    attribution, _window, _evidence = attribute_binance_funding(
        adapter, symbol=SYMBOL, entry_ts_utc=WINDOW_START, exit_ts_utc=WINDOW_END
    )
    assert attribution.status == STATUS_UNKNOWN
    assert any(
        reason.startswith("FUNDING_EVENT_WRONG_SYMBOL") for reason in attribution.reasons
    )


def test_real_venue_flag_is_required_for_account_statement_evidence() -> None:
    adapter, _ = _adapter([(200, "[]")])
    assert adapter.evidence_class() == "FIXTURE"
    client, _ = _client([])
    trusted = BinanceFundingIncomeAdapter(
        client=client, symbol=SYMBOL, account_scope=SCOPE, real_venue=True
    )
    assert trusted.evidence_class() == EVIDENCE_CLASS_ACCOUNT_STATEMENT


def test_cursor_helpers_round_trip() -> None:
    cursor = income_window_cursor(start_utc=WINDOW_START, end_utc=WINDOW_END)
    start_text, end_text = cursor.split(":")
    assert int(end_text) > int(start_text)
    assert _ms(WINDOW_START) == int(start_text)


def test_module_imports_no_execution_or_authority_module() -> None:
    module = importlib.import_module("sigforge.application.binance_funding_income")
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden = (
        "layer5_execution",
        "core.config.binance_env",
        "core.secrets",
        "ccxt",
        "evidence_package",
        "research_certification",
        "qualification",
        "layer7_evolution.ledger",
    )
    assert sorted(n for n in imported if any(f in n for f in forbidden)) == []
