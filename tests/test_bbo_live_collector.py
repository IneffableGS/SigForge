"""HG12-B-LIVE arrival-BBO collector tests (offline; injected messages/socket)."""

from __future__ import annotations

import asyncio
import ast
import importlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.bbo_live_collector import (
    MAX_STALENESS_MS,
    REASON_DUPLICATE_OBSERVATION,
    REASON_NO_OBSERVATION,
    REASON_QUOTE_INVALID,
    REASON_SOURCE_NOT_REAL_STREAM,
    REASON_TIMESTAMP_MISSING,
    REASON_UPDATE_ID_MISSING,
    SOURCE_CLASS_FIXTURE,
    SOURCE_CLASS_REAL_VENUE_MARKET_STREAM,
    SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM,
    ArrivalBboCollector,
    bbo_live_status,
    bind_fill_arrival_by_receive_time,
    capture_book_ticker_bounded,
    historical_bbo_coverage_status,
    lookup_arrival_bbo,
    observation_identity,
    stream_url,
)
from sigforge.application.bbo_truth import ArrivalBboStore
from sigforge.application.benchmark_truth import (
    LEG_ENTRY,
    REASON_STALE_BENCHMARK,
    STATUS_ATTRIBUTED,
    STATUS_UNKNOWN,
)

SYMBOL = "BTC/USDT"
CAPTURE = "cap-test-1"
T0_MS = 1789000000000  # fixed venue clock for deterministic assertions


def _msg(
    *,
    update_id: int = 1,
    bid: str = "60000.1",
    ask: str = "60000.2",
    symbol: str = "BTCUSDT",
    event_ms: int = T0_MS,
    wrapped: bool = True,
):
    payload = {
        "e": "bookTicker",
        "u": update_id,
        "s": symbol,
        "b": bid,
        "B": "1.5",
        "a": ask,
        "A": "2.0",
        "T": event_ms,
        "E": event_ms,
    }
    return {"stream": "btcusdt@bookTicker", "data": payload} if wrapped else payload


def _iso_from_ms(ms: int) -> str:
    from datetime import datetime, timezone

    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%f"
    ) + "Z"


def _collector(tmp_path, *, real_stream: bool = False, capture: str = CAPTURE):
    store = ArrivalBboStore(tmp_path / "arrival_bbo.db")
    collector = ArrivalBboCollector(
        store=store, symbol=SYMBOL, capture_id=capture, real_stream=real_stream
    )
    return store, collector


# ---------------------------------------------------------------------------
# ROUTE / IDENTITY
# ---------------------------------------------------------------------------


def test_stream_url_uses_the_current_official_route() -> None:
    url = stream_url([SYMBOL, "eth/usdt"])
    assert url.startswith("wss://fstream.binance.com/public/stream?streams=")
    assert "btcusdt@bookTicker" in url and "ethusdt@bookTicker" in url
    assert url.index("btcusdt@bookTicker") < url.index("ethusdt@bookTicker")  # sorted
    assert bbo_live_status()["requires_api_secret"] is False


def test_observation_identity_is_deterministic_and_requires_update_id() -> None:
    first = observation_identity(
        venue="binance_usdm", symbol=SYMBOL, update_id=42, capture_id=CAPTURE
    )
    again = observation_identity(
        venue="binance_usdm", symbol=SYMBOL, update_id=42, capture_id=CAPTURE
    )
    other_capture = observation_identity(
        venue="binance_usdm", symbol=SYMBOL, update_id=42, capture_id="cap-2"
    )
    assert first == again and len(first) == 32
    assert first != other_capture
    assert (
        observation_identity(
            venue="binance_usdm", symbol=SYMBOL, update_id=None, capture_id=CAPTURE
        )
        is None
    )


# ---------------------------------------------------------------------------
# INGEST / VALIDATION
# ---------------------------------------------------------------------------


def test_valid_message_is_normalized_and_persisted(tmp_path) -> None:
    store, collector = _collector(tmp_path)
    received = _iso_from_ms(T0_MS + 120)
    observation, reasons = collector.ingest_message(_msg(), local_receive_utc=received)
    assert reasons == ()
    assert observation is not None
    assert observation.bid == Decimal("60000.1") and observation.ask == Decimal("60000.2")
    assert observation.mid == Decimal("60000.15")  # auxiliary only
    assert observation.observed_at_utc == _iso_from_ms(T0_MS)
    assert observation.received_at_utc == received  # two clocks preserved
    assert observation.capture_id == CAPTURE
    assert observation.source_class == "MARKET_DATA"  # HG-11 benchmark taxonomy
    assert observation.source.startswith("FIXTURE@")
    assert store.count() == 1
    stored = store.lookup_at_or_before(
        symbol=SYMBOL, venue="binance_usdm", ts_utc=_iso_from_ms(T0_MS)
    )
    assert stored is not None and stored.observation_id == observation.observation_id


def test_bid_equals_ask_is_a_valid_zero_spread(tmp_path) -> None:
    _store, collector = _collector(tmp_path)
    observation, reasons = collector.ingest_message(
        _msg(bid="60000.0", ask="60000.0"), local_receive_utc=_iso_from_ms(T0_MS + 1)
    )
    assert reasons == () and observation is not None


@pytest.mark.parametrize(
    "message, expected",
    [
        (_msg(bid="60000.5", ask="60000.2"), "BENCHMARK_CROSSED_QUOTE"),
        (_msg(bid="0"), "BENCHMARK_NON_POSITIVE_QUOTE"),
        (_msg(ask="0"), "BENCHMARK_NON_POSITIVE_QUOTE"),
        (_msg(bid="-1"), "BENCHMARK_NON_POSITIVE_QUOTE"),
        (_msg(symbol="ETHUSDT"), "MESSAGE_MALFORMED"),                 # wrong symbol
        ({"data": {"e": "bookTicker"}}, "MESSAGE_MALFORMED"),
    ],
)
def test_invalid_messages_are_rejected(tmp_path, message, expected) -> None:
    store, collector = _collector(tmp_path)
    observation, reasons = collector.ingest_message(
        message, local_receive_utc=_iso_from_ms(T0_MS + 5)
    )
    assert observation is None
    assert any(reason == expected or reason.startswith(expected) for reason in reasons)
    assert store.count() == 0


def test_missing_venue_timestamp_is_rejected(tmp_path) -> None:
    _store, collector = _collector(tmp_path)
    payload = _msg(wrapped=False)
    payload.pop("E")
    payload.pop("T")
    observation, reasons = collector.ingest_message(
        payload, local_receive_utc=_iso_from_ms(T0_MS + 1)
    )
    assert observation is None and REASON_TIMESTAMP_MISSING in reasons


def test_missing_update_id_is_rejected_never_persisted(tmp_path) -> None:
    store, collector = _collector(tmp_path)
    payload = _msg(wrapped=False)
    payload.pop("u")
    observation, reasons = collector.ingest_message(
        payload, local_receive_utc=_iso_from_ms(T0_MS + 1)
    )
    assert observation is None and REASON_UPDATE_ID_MISSING in reasons
    assert store.count() == 0


def test_duplicate_update_id_is_rejected_not_overwritten(tmp_path) -> None:
    store, collector = _collector(tmp_path)
    first, _ = collector.ingest_message(
        _msg(update_id=7, bid="60000.1"), local_receive_utc=_iso_from_ms(T0_MS + 1)
    )
    second, reasons = collector.ingest_message(
        _msg(update_id=7, bid="59999.9", ask="60000.0"),
        local_receive_utc=_iso_from_ms(T0_MS + 2),
    )
    assert first is not None and second is not None
    assert REASON_DUPLICATE_OBSERVATION in reasons
    assert store.count() == 1
    stored = list(store.iter_all())[0]
    assert stored.bid == Decimal("60000.1")  # original retained, never overwritten


def test_sequence_gap_is_detected(tmp_path) -> None:
    _store, collector = _collector(tmp_path)
    first, _ = collector.ingest_message(
        _msg(update_id=10), local_receive_utc=_iso_from_ms(T0_MS + 1)
    )
    assert first is not None and collector.note_sequence(first) is False
    second, _ = collector.ingest_message(
        _msg(update_id=11), local_receive_utc=_iso_from_ms(T0_MS + 2)
    )
    assert second is not None and collector.note_sequence(second) is False
    stale, _ = collector.ingest_message(
        _msg(update_id=9), local_receive_utc=_iso_from_ms(T0_MS + 3)
    )
    assert stale is not None and collector.note_sequence(stale) is True  # backwards


# ---------------------------------------------------------------------------
# ARRIVAL LOOKUP / BINDING (local receive time semantics)
# ---------------------------------------------------------------------------


def test_arrival_lookup_uses_local_receive_time_and_rejects_future(tmp_path) -> None:
    store, collector = _collector(tmp_path, real_stream=True)
    collector.ingest_message(_msg(), local_receive_utc=_iso_from_ms(T0_MS + 500))
    after = lookup_arrival_bbo(
        store, symbol=SYMBOL, venue="binance_usdm", fill_time_utc=_iso_from_ms(T0_MS + 600)
    )
    assert after is not None
    before = lookup_arrival_bbo(
        store, symbol=SYMBOL, venue="binance_usdm", fill_time_utc=_iso_from_ms(T0_MS + 400)
    )
    assert before is None  # the quote had not arrived yet -> future quote rejected


def test_staleness_boundary_and_future_rejection_via_binding(tmp_path) -> None:
    store, collector = _collector(tmp_path, real_stream=True)
    collector.ingest_message(_msg(), local_receive_utc=_iso_from_ms(T0_MS + 500))
    common = dict(
        store=store,
        fill_id="f1",
        symbol=SYMBOL,
        venue="binance_usdm",
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("60000.5"),
    )
    exact = bind_fill_arrival_by_receive_time(
        fill_time_utc=_iso_from_ms(T0_MS + 1500), **common
    )
    assert exact.status == STATUS_ATTRIBUTED  # exactly 1000 ms
    stale = bind_fill_arrival_by_receive_time(
        fill_time_utc=_iso_from_ms(T0_MS + 1501), **common
    )
    assert stale.status == STATUS_UNKNOWN and REASON_STALE_BENCHMARK in stale.reasons
    future = bind_fill_arrival_by_receive_time(
        fill_time_utc=_iso_from_ms(T0_MS + 400), **common
    )
    assert future.status == STATUS_UNKNOWN and REASON_NO_OBSERVATION in future.reasons
    assert MAX_STALENESS_MS == 1000


def test_fixture_observation_can_never_be_certification_grade(tmp_path) -> None:
    store, collector = _collector(tmp_path)  # real_stream=False
    collector.ingest_message(_msg(), local_receive_utc=_iso_from_ms(T0_MS + 500))
    result = bind_fill_arrival_by_receive_time(
        store=store,
        fill_id="f1",
        symbol=SYMBOL,
        venue="binance_usdm",
        side="long",
        leg_role=LEG_ENTRY,
        fill_time_utc=_iso_from_ms(T0_MS + 600),
        fill_price=Decimal("60000.5"),
    )
    assert result.status == STATUS_UNKNOWN
    assert REASON_SOURCE_NOT_REAL_STREAM in result.reasons
    assert collector.source_class == SOURCE_CLASS_FIXTURE
    assert SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM == "REAL_VENUE_MARKET_STREAM"
    assert SOURCE_CLASS_REAL_VENUE_MARKET_STREAM == "REAL_VENUE_MARKET_STREAM"


def test_missing_store_or_observation_is_unknown_not_zero(tmp_path) -> None:
    empty_store = ArrivalBboStore(tmp_path / "empty.db")
    result = bind_fill_arrival_by_receive_time(
        store=empty_store,
        fill_id="f1",
        symbol=SYMBOL,
        venue="binance_usdm",
        side="long",
        leg_role=LEG_ENTRY,
        fill_time_utc=_iso_from_ms(T0_MS + 1),
        fill_price=Decimal("60000"),
    )
    assert result.slippage_bps is None
    assert result.status == STATUS_UNKNOWN


# ---------------------------------------------------------------------------
# BOUNDED CAPTURE LOOP / COVERAGE
# ---------------------------------------------------------------------------


class _FakeSocket:
    def __init__(self, messages, *, fail_after: int | None = None):
        self._messages = list(messages)
        self._fail_after = fail_after

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def recv(self):
        if self._fail_after is not None and self._fail_after <= 0:
            raise ConnectionError("socket closed")
        if self._fail_after is not None:
            self._fail_after -= 1
        if not self._messages:
            raise asyncio.TimeoutError
        return self._messages.pop(0)


def test_bounded_capture_reports_evidence(tmp_path) -> None:
    store, collector = _collector(tmp_path, real_stream=True)
    messages = [
        json.dumps(_msg(update_id=index, event_ms=T0_MS + index))
        for index in (1, 2, 3, 2)
    ]
    clock_values = iter([_iso_from_ms(T0_MS + 10 + i) for i in range(40)])

    report = asyncio.run(
        capture_book_ticker_bounded(
            collector=collector,
            max_seconds=5.0,
            max_messages=4,
            connector=lambda *a, **k: _FakeSocket(messages),
            receive_clock=lambda: next(clock_values),
        )
    )
    assert report.messages_received == 4
    assert report.valid_observations == 3
    assert report.duplicates == 1  # repeated update id 2
    assert report.gaps == 0  # a duplicate is not a gap
    assert report.source_class == SOURCE_CLASS_REAL_VENUE_MARKET_STREAM
    assert report.first_local_receive_time and report.last_local_receive_time
    assert report.max_receive_latency_ms is not None
    assert store.count() == 3


def test_disconnect_is_recorded_as_a_gap_not_a_quote(tmp_path) -> None:
    store, collector = _collector(tmp_path, real_stream=True)
    before = store.count()
    report = asyncio.run(
        capture_book_ticker_bounded(
            collector=collector,
            max_seconds=1.0,
            max_messages=1,
            connector=lambda *a, **k: _FakeSocket([], fail_after=0),
            receive_clock=lambda: _iso_from_ms(T0_MS),
        )
    )
    assert report.disconnects >= 1
    assert report.valid_observations == 0
    assert store.count() == before  # nothing fabricated, nothing carried forward


def test_historical_coverage_is_unavailable_without_observations(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "empty.db")
    status = historical_bbo_coverage_status(store)
    assert status["status"] == "UNAVAILABLE" and status["observations"] == 0
    collector = ArrivalBboCollector(
        store=store, symbol=SYMBOL, capture_id=CAPTURE, real_stream=True
    )
    collector.ingest_message(_msg(), local_receive_utc=_iso_from_ms(T0_MS + 5))
    filled = historical_bbo_coverage_status(store)
    assert filled["status"] == "AVAILABLE" and filled["symbols"] == [SYMBOL]


def test_status_reports_blocked_execution_path_capture() -> None:
    status = bbo_live_status()
    assert status["arrival_semantics"] == "local_receive_time"
    assert status["execution_path_capture"] == "BLOCKED_BY_FROZEN_ZONE"
    assert status["stream_base"] == "wss://fstream.binance.com/public/stream"


def test_module_imports_no_execution_or_authority_module() -> None:
    module = importlib.import_module("sigforge.application.bbo_live_collector")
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
        "evidence_package",
        "research_certification",
        "qualification",
        "layer7_evolution.ledger",
    )
    assert sorted(n for n in imported if any(f in n for f in forbidden)) == []
