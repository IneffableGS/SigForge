"""HG12-B arrival-BBO truth tests (offline, tmp_path storage only)."""

from __future__ import annotations

import ast
import importlib
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.bbo_truth import (
    ARRIVAL_BBO_TABLE,
    CLOCK_SEMANTICS,
    EXECUTION_PATH_CAPTURE_STATUS,
    MAX_CLOCK_SKEW_MS,
    REASON_CAPTURE_SESSION_INVALID,
    REASON_CLOCK_SKEW_EXCEEDS_POLICY,
    REASON_HISTORY_NOT_AVAILABLE,
    REASON_OBSERVATION_MISSING,
    REASON_STREAM_UNSUPPORTED,
    STREAM_BOOK_TICKER,
    ArrivalBboObservation,
    ArrivalBboStore,
    BboCaptureSession,
    bbo_truth_status,
    bind_fill_arrival,
    capture_session_report,
    historical_bbo_availability,
)
from sigforge.application.benchmark_truth import (
    REASON_FUTURE_BENCHMARK,
    REASON_STALE_BENCHMARK,
    STATUS_ATTRIBUTED,
    STATUS_UNKNOWN,
    FillBenchmarkBinding,
    detect_reused_observations,
)

VENUE = "binance_usdm"
SYMBOL = "BTC/USDT"
TS = "2026-09-19T00:00:00.000000Z"
REAL_FILL_TS = "2026-07-22T03:14:20.000429Z"


def _observation(
    observation_id: str = "obs-1",
    *,
    observed: str = TS,
    received: str | None = None,
    bid: str = "100.0",
    ask: str = "100.2",
    symbol: str = SYMBOL,
    venue: str = VENUE,
    source: str = "bookticker-ws",
    definition: str = "ARRIVAL_BBO",
    mid: str | None = None,
) -> ArrivalBboObservation:
    return ArrivalBboObservation(
        observation_id=observation_id,
        venue=venue,
        symbol=symbol,
        observed_at_utc=observed,
        received_at_utc=received if received is not None else observed,
        bid=Decimal(bid),
        ask=Decimal(ask),
        mid=None if mid is None else Decimal(mid),
        source=source,
        definition=definition,
        capture_id="cap-1",
        sequence=7,
    )


# ---------------------------------------------------------------------------
# STORE: append-only, lookup, coverage
# ---------------------------------------------------------------------------


def test_valid_observation_round_trips_through_the_store(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "orderbook_timeseries.db")
    assert store.append(_observation(mid="100.1")) is True
    assert store.count() == 1
    stored = store.lookup_at_or_before(symbol=SYMBOL, venue=VENUE, ts_utc=TS)
    assert stored is not None
    assert stored.observation_id == "obs-1"
    assert stored.mid == Decimal("100.1")  # auxiliary, not the benchmark
    assert stored.sequence == 7
    assert stored.clock_semantics == CLOCK_SEMANTICS
    coverage = store.coverage(symbol=SYMBOL, venue=VENUE)
    assert coverage["count"] == 1 and coverage["start_utc"] == TS


@pytest.mark.parametrize(
    "bid, ask",
    [("0", "100.2"), ("100.0", "0"),
     ("-1", "100.2"), ("100.0", "-1"), ("100.5", "100.2")],
)
def test_invalid_quotes_are_refused_by_the_store(tmp_path, bid, ask) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    assert store.append(_observation(bid=bid, ask=ask)) is False
    assert store.count() == 0


def test_duplicate_observation_is_refused_not_overwritten(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    assert store.append(_observation(bid="100.0", ask="100.2")) is True
    assert store.append(_observation(bid="999.0", ask="999.2")) is False
    stored = store.lookup_at_or_before(symbol=SYMBOL, venue=VENUE, ts_utc=TS)
    assert stored is not None and stored.bid == Decimal("100.0")
    assert store.count() == 1


def test_store_is_append_only(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    for forbidden in ("prune", "delete", "update", "remove"):
        assert not hasattr(store, forbidden)
    assert ARRIVAL_BBO_TABLE == "arrival_bbo_observations"
    status = bbo_truth_status()
    assert status["table"] == ARRIVAL_BBO_TABLE
    assert status["live_collector_deployed"] is False
    assert status["clock_semantics"] == CLOCK_SEMANTICS


def test_invalid_observations_are_refused(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    assert store.append(_observation(observed="")) is False
    assert store.append(_observation(received="")) is False
    assert store.append(_observation(definition="OHLCV_CLOSE")) is False
    assert store.append(_observation(source="")) is False
    assert store.count() == 0


# ---------------------------------------------------------------------------
# BINDING: staleness, direction, lookup semantics
# ---------------------------------------------------------------------------


def test_binding_computes_directional_slippage(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    store.append(_observation())
    bound = bind_fill_arrival(
        store,
        fill_id="f1",
        symbol=SYMBOL,
        venue=VENUE,
        side="long",
        leg_role="ENTRY",
        arrival_ts_utc=TS,
        fill_price=Decimal("100.5"),
    )
    assert bound.slippage is not None
    assert bound.slippage.status == STATUS_ATTRIBUTED
    assert bound.slippage.slippage_bps > 0
    assert bound.observation_id == "obs-1"


@pytest.mark.parametrize(
    "arrival", [TS, "2026-09-19T00:00:01.000000Z"]
)
def test_staleness_boundary_is_inclusive(tmp_path, arrival) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    store.append(_observation(observed="2026-09-19T00:00:00.000000Z"))
    bound = bind_fill_arrival(
        store,
        fill_id="f1",
        symbol=SYMBOL,
        venue=VENUE,
        side="long",
        leg_role="ENTRY",
        arrival_ts_utc=arrival,
        fill_price=Decimal("100.5"),
    )
    assert bound.slippage is not None
    assert bound.slippage.status == STATUS_ATTRIBUTED  # 0 ms and the 1000 ms bound


def test_1001ms_is_stale_and_future_quotes_are_impossible(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    store.append(_observation(observed="2026-09-19T00:00:00.000000Z"))
    stale = bind_fill_arrival(
        store,
        fill_id="f1",
        symbol=SYMBOL,
        venue=VENUE,
        side="long",
        leg_role="ENTRY",
        arrival_ts_utc="2026-09-19T00:00:01.001000Z",
        fill_price=Decimal("100.5"),
    )
    assert stale.slippage is not None
    assert stale.slippage.status == STATUS_UNKNOWN
    assert REASON_STALE_BENCHMARK in stale.slippage.reasons

    # a lookup can only ever return an observation at or before the arrival ts,
    # so a future quote cannot be selected by construction
    future_only = ArrivalBboStore(tmp_path / "future.db")
    future_only.append(_observation(observed="2026-09-19T00:00:05.000000Z"))
    bound = bind_fill_arrival(
        future_only,
        fill_id="f2",
        symbol=SYMBOL,
        venue=VENUE,
        side="long",
        leg_role="ENTRY",
        arrival_ts_utc=TS,
        fill_price=Decimal("100.5"),
    )
    assert bound.slippage is None
    assert REASON_OBSERVATION_MISSING in bound.reasons

    direct = bind_fill_arrival(
        future_only,
        fill_id="f3",
        symbol=SYMBOL,
        venue=VENUE,
        side="long",
        leg_role="ENTRY",
        arrival_ts_utc="2026-09-19T00:00:06.000000Z",
        fill_price=Decimal("100.5"),
    )
    assert direct.slippage is not None
    assert direct.slippage.status == STATUS_ATTRIBUTED
    assert REASON_FUTURE_BENCHMARK not in direct.slippage.reasons


def test_missing_store_or_observation_is_unknown(tmp_path) -> None:
    missing_store = bind_fill_arrival(
        None,
        fill_id="f1",
        symbol=SYMBOL,
        venue=VENUE,
        side="long",
        leg_role="ENTRY",
        arrival_ts_utc=TS,
        fill_price=Decimal("100"),
    )
    assert REASON_OBSERVATION_MISSING in missing_store.reasons
    empty_store = ArrivalBboStore(tmp_path / "bbo.db")
    bound = bind_fill_arrival(
        empty_store,
        fill_id="f1",
        symbol=SYMBOL,
        venue=VENUE,
        side="long",
        leg_role="ENTRY",
        arrival_ts_utc=TS,
        fill_price=Decimal("100"),
    )
    assert bound.slippage is None
    assert REASON_OBSERVATION_MISSING in bound.reasons


def test_wrong_symbol_or_venue_never_binds(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    store.append(_observation())
    for kwargs in (
        {"symbol": "ETH/USDT", "venue": VENUE},
        {"symbol": SYMBOL, "venue": "gate_usdt"},
    ):
        bound = bind_fill_arrival(
            store,
            fill_id="f1",
            side="long",
            leg_role="ENTRY",
            arrival_ts_utc=TS,
            fill_price=Decimal("100"),
            **kwargs,
        )
        assert bound.slippage is None
        assert REASON_OBSERVATION_MISSING in bound.reasons
    # a wrong benchmark definition is refused at append time (see the invalid
    # observation test) and by the HG-11 contract at binding time
    wrong_definition = ArrivalBboStore(tmp_path / "def.db")
    assert wrong_definition.append(_observation(definition="TICKER_LAST")) is False
    assert wrong_definition.count() == 0


def test_reused_observation_across_fills_is_detected(tmp_path) -> None:
    bindings = (
        FillBenchmarkBinding(
            fill_id="f1", symbol=SYMBOL, venue=VENUE, side="long",
            leg_role="ENTRY", arrival_ts_utc=TS, observation_id="obs-shared",
        ),
        FillBenchmarkBinding(
            fill_id="f2", symbol=SYMBOL, venue=VENUE, side="long",
            leg_role="EXIT", arrival_ts_utc=TS, observation_id="obs-shared",
        ),
    )
    reasons = detect_reused_observations(bindings)
    assert reasons and reasons[0].startswith("BENCHMARK_OBSERVATION_REUSED")


# ---------------------------------------------------------------------------
# CLOCK SEMANTICS / COVERAGE / CAPTURE SESSION
# ---------------------------------------------------------------------------


def test_clock_skew_is_recorded_and_enforced(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    store.append(_observation(observed=TS, received="2026-09-19T00:00:00.500000Z"))
    available = historical_bbo_availability(
        store, symbol=SYMBOL, venue=VENUE, ts_utc="2026-09-19T00:00:01.000000Z"
    )
    assert available["available"] is True
    assert available["clock_skew_ms"] == pytest.approx(500.0)

    skewed = ArrivalBboStore(tmp_path / "skew.db")
    skewed.append(_observation(observed=TS, received="2026-09-19T00:00:05.000000Z"))
    blocked = historical_bbo_availability(
        skewed, symbol=SYMBOL, venue=VENUE, ts_utc="2026-09-19T00:00:06.000000Z"
    )
    assert blocked["available"] is False
    assert REASON_CLOCK_SKEW_EXCEEDS_POLICY in blocked["reasons"]
    assert MAX_CLOCK_SKEW_MS == 1000


def test_historical_coverage_is_not_available_for_the_real_fills(tmp_path) -> None:
    store = ArrivalBboStore(tmp_path / "bbo.db")
    availability = historical_bbo_availability(
        store, symbol=SYMBOL, venue=VENUE, ts_utc=REAL_FILL_TS
    )
    assert availability["available"] is False
    assert REASON_HISTORY_NOT_AVAILABLE in availability["reasons"]


def test_capture_session_declaration_is_validated() -> None:
    session = BboCaptureSession(
        symbol=SYMBOL,
        venue=VENUE,
        stream=STREAM_BOOK_TICKER,
        source="bookticker-ws",
        collection_start_utc=TS,
        frequency_ms=250,
    )
    report = capture_session_report(session)
    assert report["valid"] is True
    assert report["is_certification_evidence"] is False
    assert report["clock_semantics"] == CLOCK_SEMANTICS

    bad_stream = BboCaptureSession(
        symbol=SYMBOL, venue=VENUE, stream="aggTrade", source="x",
        collection_start_utc=TS,
    )
    assert REASON_STREAM_UNSUPPORTED in capture_session_report(bad_stream)["reasons"]
    bad_window = BboCaptureSession(
        symbol=SYMBOL, venue=VENUE, stream=STREAM_BOOK_TICKER, source="x",
        collection_start_utc=TS, collection_end_utc="2026-09-18T00:00:00.000000Z",
    )
    assert REASON_CAPTURE_SESSION_INVALID in capture_session_report(bad_window)["reasons"]
    bad_frequency = BboCaptureSession(
        symbol=SYMBOL, venue=VENUE, stream=STREAM_BOOK_TICKER, source="x",
        collection_start_utc=TS, frequency_ms=0,
    )
    assert REASON_CAPTURE_SESSION_INVALID in capture_session_report(bad_frequency)["reasons"]


def test_execution_path_capture_is_recorded_as_blocked() -> None:
    status = bbo_truth_status()
    deferred = {item["id"]: item for item in status["deferred"]}
    assert deferred["EXECUTION_PATH_ARRIVAL_CAPTURE"]["status"] == (
        EXECUTION_PATH_CAPTURE_STATUS
    )
    assert "FROZEN ZONE" in EXECUTION_PATH_CAPTURE_STATUS
    assert deferred["HG12-B-LIVE"]["status"] == "DEFERRED HUMAN GATE"


def test_module_imports_no_execution_or_authority_module() -> None:
    module = importlib.import_module("sigforge.application.bbo_truth")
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
        "evidence_package",
        "research_certification",
        "qualification",
        "layer7_evolution.ledger",
    )
    assert sorted(n for n in imported if any(f in n for f in forbidden)) == []
