"""HG-1 funding window x venue-resolution coverage (B2).

The runner declares the funding window from the two reconciled legs (HG11-2 policy:
half-open ``[entry, exit)``).  The venue income endpoint answers at 1 ms resolution and the
attribution layer proves coverage from the requested millisecond bounds, so the requested
window must be expressed on that grid in the OUTWARD direction.

Everything here is offline: the real adapter runs against an injected fake transport, so the
venue's millisecond semantics are exercised without a network call, credential or order.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from sigforge.application.binance_funding_income import (
    BinanceCredentials,
    BinanceFundingIncomeAdapter,
    BinanceReadOnlyIncomeClient,
    _decode_cursor,
    income_window_cursor,
)
from sigforge.application.funding_income_adapter import (
    attribute_funding_from_adapter,
)
from sigforge.application.funding_truth import (
    STATUS_ATTRIBUTED,
    STATUS_UNKNOWN,
    STATUS_ZERO_ASSERTED,
)
from sigforge.application.futures_declaration_measurement import funding_window
from sigforge.application.futures_provenance import futures_funding_provenance
from sigforge.contracts.canonical_serialization import canonical_timestamp

KEY = "test-key-never-logged"
SECRET = "test-secret-never-logged"
SYMBOL = "SOLUSDT"
SCOPE = "FUT-ACCT-SCOPE-1"

#: The REAL timestamps of HG-1 Attempt #4 (r6): local receive clocks are microsecond-precise.
ENTRY_LOCAL = "2026-09-26T05:07:48.061145Z"
EXIT_LOCAL = "2026-09-26T05:07:49.714619Z"
ENTRY_VENUE = "2026-09-26T05:07:47.165000Z"
EXIT_VENUE = "2026-09-26T05:07:48.812000Z"


class _Transport:
    """Replays scripted HTTP responses (never a real socket)."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests: list[str] = []

    def __call__(self, url, headers, timeout_s):
        self.requests.append(url)
        if not self.responses:
            raise AssertionError("unexpected extra request")
        response = self.responses.pop(0)
        return response


def _adapter(responses, *, real_venue: bool = True):
    transport = _Transport(responses)
    client = BinanceReadOnlyIncomeClient(
        credentials=BinanceCredentials(api_key=KEY, api_secret=SECRET),
        transport=transport,
        max_retries=0,
        clock_ms=lambda: 1_790_400_000_000,
        sleep=lambda _seconds: None,
    )
    adapter = BinanceFundingIncomeAdapter(
        client=client, symbol=SYMBOL, account_scope=SCOPE, real_venue=real_venue
    )
    return adapter, transport


def _uncredentialed_adapter():
    """No credentials -> the adapter is unavailable and may never invent funding."""
    client = BinanceReadOnlyIncomeClient(credentials=None, transport=_Transport([]))
    return BinanceFundingIncomeAdapter(
        client=client, symbol=SYMBOL, account_scope=SCOPE, real_venue=False
    )


def _fill(local: str, venue: str):
    return type("_Fill", (), {"local_timestamp": local, "venue_timestamp": venue})()


def _r6_window() -> tuple[str, str]:
    return funding_window(_fill(ENTRY_LOCAL, ENTRY_VENUE), _fill(EXIT_LOCAL, EXIT_VENUE))


def _event(income_id: str, income: str, at_utc: str) -> dict:
    parsed = datetime.fromisoformat(at_utc.replace("Z", "+00:00")).astimezone(timezone.utc)
    return {
        "incomeId": income_id,
        "symbol": SYMBOL,
        "incomeType": "FUNDING_FEE",
        "income": income,
        "asset": "USDT",
        "time": int(parsed.timestamp() * 1000),
        "info": "raw-ref",
    }


# --------------------------------------------------------------- the window itself


def test_window_is_decodable_and_coverable_at_the_venue_millisecond_resolution():
    start, end = _r6_window()
    bounds = _decode_cursor(income_window_cursor(start_utc=start, end_utc=end))
    assert bounds is not None, "the venue income adapter must be able to decode the window"
    covered_start = canonical_timestamp(
        datetime.fromtimestamp(bounds[0] / 1000.0, tz=timezone.utc).isoformat()
    )
    covered_end = canonical_timestamp(
        datetime.fromtimestamp(bounds[1] / 1000.0, tz=timezone.utc).isoformat()
    )
    assert covered_start <= start
    assert covered_end >= end
    assert _ms(covered_end) == _ms(end)


def _ms(value: str) -> int:
    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)


def test_window_still_spans_the_real_round_trip():
    start, end = _r6_window()
    assert start <= ENTRY_LOCAL
    assert end >= EXIT_LOCAL
    assert start < end


# ------------------------------------------------------- coverage against the venue


def test_empty_income_page_over_the_runner_window_is_a_proven_zero():
    """Case A/B: a complete covered window with no event is ZERO_ASSERTED, never UNKNOWN."""
    adapter, _transport = _adapter([(200, json.dumps([]))])
    start, end = _r6_window()
    adapter.set_query_window(start_utc=start, end_utc=end)
    attribution, _evidence = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=start, exit_ts_utc=end
    )
    assert attribution.status == STATUS_ZERO_ASSERTED
    assert attribution.amount_usdt == 0


def test_runner_window_yields_real_funding_provenance_not_unknown():
    """The provenance entry point must reach a REAL status for the runner's window."""
    adapter, _transport = _adapter([(200, json.dumps([]))])
    start, end = _r6_window()
    outcome = futures_funding_provenance(
        symbol=SYMBOL,
        entry_ts_utc=start,
        exit_ts_utc=end,
        account_scope=SCOPE,
        adapter=adapter,
    )
    assert outcome.status == "NONE_OBSERVED"
    assert outcome.reasons == ()
    assert outcome.provenance.amount_usdt == 0


def test_truncated_microsecond_window_can_never_prove_coverage():
    """Regression: the pre-fix raw window asks the venue to cover LESS than declared."""
    adapter, _transport = _adapter([(200, json.dumps([])), (200, json.dumps([]))])
    adapter.set_query_window(start_utc=ENTRY_LOCAL, end_utc=EXIT_LOCAL)
    attribution, _evidence = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=ENTRY_LOCAL, exit_ts_utc=EXIT_LOCAL
    )
    assert attribution.status == STATUS_UNKNOWN
    assert "FUNDING_COVERAGE_INCOMPLETE" in attribution.reasons

    # the same round trip, expressed on the venue's grid, is provable
    start, end = _r6_window()
    assert start != ENTRY_LOCAL and end != EXIT_LOCAL
    adapter.set_query_window(start_utc=start, end_utc=end)
    recovered, _evidence = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=start, exit_ts_utc=end
    )
    assert recovered.status == STATUS_ZERO_ASSERTED


def test_funding_event_inside_the_window_is_attributed():
    """Case A: a covered window containing an event is attributed, not zeroed."""
    start, end = _r6_window()
    inside = "2026-09-26T05:07:49.000000Z"
    adapter, _transport = _adapter([(200, json.dumps([_event("f-1", "-0.42", inside)]))])
    adapter.set_query_window(start_utc=start, end_utc=end)
    attribution, _evidence = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=start, exit_ts_utc=end
    )
    assert attribution.status == STATUS_ATTRIBUTED
    # the account paid 0.42 -> the canonical cost is positive
    assert str(attribution.amount_usdt) == "0.42"
    assert attribution.event_ids == ("f-1",)


def test_incomplete_coverage_stays_unknown():
    """Case C: a window the venue cannot prove stays UNKNOWN (and blocks the sample)."""
    from sigforge.application.funding_income_adapter import (
        FixtureIncomeAdapter,
        IncomePage,
    )

    start, end = _r6_window()
    # a page that claims a coverage strictly narrower than the declared window
    adapter = FixtureIncomeAdapter(
        pages=(
            IncomePage(
                records=(),
                coverage_start_utc=start,
                coverage_end_utc=canonical_timestamp("2026-09-26T05:07:49.000000Z"),
                source_ref="fixture-income",
            ),
        ),
        account_scope=SCOPE,
        available=True,
    )
    attribution, _evidence = attribute_funding_from_adapter(
        adapter, symbol=SYMBOL, entry_ts_utc=start, exit_ts_utc=end
    )
    assert attribution.status == STATUS_UNKNOWN
    assert "FUNDING_COVERAGE_INCOMPLETE" in attribution.reasons


def test_unavailable_venue_observes_no_funding_and_invents_none():
    """Case D: without credentials nothing is observed and nothing is synthesised."""
    adapter = _uncredentialed_adapter()
    assert adapter.available is False
    start, end = _r6_window()
    adapter.set_query_window(start_utc=start, end_utc=end)
    outcome = futures_funding_provenance(
        symbol=SYMBOL,
        entry_ts_utc=start,
        exit_ts_utc=end,
        account_scope=SCOPE,
        adapter=adapter,
    )
    assert outcome.status == "UNKNOWN"
    assert outcome.reasons == ("FUNDING_ADAPTER_UNAVAILABLE",)
    assert outcome.provenance.amount_usdt is None
    assert outcome.provenance.event_ids == ()
