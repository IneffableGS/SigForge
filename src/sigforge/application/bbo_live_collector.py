"""HG12-B-LIVE: real Binance USDⓈ-M arrival-BBO collection (keyless, no trade).

SCOPE (Human Gate HG12-B-LIVE)
------------------------------

~~~text
B1  real public market stream collection          -> this module
B2  arrival-BBO truth storage / binding           -> existing ArrivalBboStore
B3  execution-path arrival capture                -> BLOCKED (Frozen Zone)
~~~

REUSE (no second WebSocket infrastructure)
------------------------------------------
The repository already has a keyless combined-stream bookTicker collector on the
CURRENT official route (``wss://fstream.binance.com/public/stream?streams=
<symbol>@bookTicker``) together with a pure row mapper that yields both the
**venue event time** and the **local receive time**. This module reuses that
route, that mapper and the existing append-only ``ArrivalBboStore``; it adds only
what the Gate actually requires: a bounded capture loop, deterministic
observation identity, gap detection, and arrival binding by RECEIVE time.

ARRIVAL SEMANTICS (Gate section 17/20/21/22)
--------------------------------------------

~~~text
arrival_time      = local_receive_time      (never the venue event time)
arrival lookup    = latest observation with local_receive_time <= fill_time
future quote      = local_receive_time > fill_time   -> REJECT
stale quote       = fill_time - local_receive_time > 1000 ms -> UNKNOWN
~~~

The venue event time is retained for venue chronology and latency diagnostics
only. ``lookup_at_or_before`` (venue-time) is deliberately left untouched: the
new behaviour is additive.

NO FABRICATION / NO LOOK-AHEAD / NO BACKFILL
--------------------------------------------
Only real stream messages are persisted. A missing observation stays UNKNOWN; a
disconnect produces a recorded gap, never a carried-forward quote, and the
historical BTC lifecycle is never backfilled.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable, Mapping, Sequence

from sigforge.application.bbo_truth import (
    CLOCK_SEMANTICS,
    ArrivalBboObservation,
    ArrivalBboStore,
)
from sigforge.application.benchmark_truth import (
    BENCHMARK_MAX_AGE_MS,
    BENCHMARK_SOURCE_CLASS,
    FillBenchmarkBinding,
    SlippageResult,
    execution_slippage_bps,
)
from sigforge.contracts.canonical_serialization import canonical_timestamp

BBO_LIVE_VERSION = "hg12-b-live-arrival-collector-v1"

#: Reused from the existing keyless collector (current official route).
STREAM_BASE = "wss://fstream.binance.com/public/stream"
STREAM_SUFFIX = "bookTicker"
VENUE = "binance_usdm"

#: Gate-level provenance tokens, carried inside ``source`` so the HG-11
#: benchmark ``source_class`` (MARKET_DATA) stays untouched:
#: ``source = "<TOKEN>@<venue>:<stream>"``.
SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM = "REAL_VENUE_MARKET_STREAM"
SOURCE_TOKEN_FIXTURE = "FIXTURE"
#: The Gate's names for the two provenance classes (reporting level).
SOURCE_CLASS_REAL_VENUE_MARKET_STREAM = "REAL_VENUE_MARKET_STREAM"
SOURCE_CLASS_FIXTURE = "FIXTURE"

MAX_STALENESS_MS = BENCHMARK_MAX_AGE_MS  # inherited from HG-11 (1000 ms)

REASON_UPDATE_ID_MISSING = "OBSERVATION_UPDATE_ID_MISSING"
REASON_MESSAGE_MALFORMED = "MESSAGE_MALFORMED"
REASON_QUOTE_INVALID = "QUOTE_INVALID"
REASON_TIMESTAMP_MISSING = "TIMESTAMP_MISSING"
REASON_DUPLICATE_OBSERVATION = "DUPLICATE_OBSERVATION"
REASON_NO_OBSERVATION = "NO_ARRIVAL_OBSERVATION"
REASON_SOURCE_NOT_REAL_STREAM = "SOURCE_NOT_REAL_VENUE_MARKET_STREAM"

#: Capturing the arrival quote *inside* the execution path would require the
#: Frozen Zone and is still not implemented. HG12-D FINAL CLOSE note: the
#: execution seam BINDING an already-captured observation is enabled under
#: CHG-2026-09-030 (``execution_provenance_v0``), while a continuous capture
#: source writing the canonical arrival-BBO store is still not deployed - so no
#: observation exists today and every binding stays UNKNOWN.
EXECUTION_PATH_CAPTURE_STATUS = "BLOCKED_BY_FROZEN_ZONE"

#: Why the status above is not "implemented" yet (kept separate so the status
#: string, which older records reference, never has to be re-interpreted).
EXECUTION_PATH_CAPTURE_NOTE = (
    "capture inside the execution path is not implemented; the binding seam is"
    " enabled (CHG-2026-09-030) and a continuous capture source is not deployed"
)


def stream_url(symbols: Sequence[str], *, base: str = STREAM_BASE) -> str:
    """Combined-stream URL for the given symbols (lowercase venue form)."""
    streams = "/".join(
        f"{_venue_symbol(symbol).lower()}@{STREAM_SUFFIX}" for symbol in sorted(set(symbols))
    )
    return f"{base}?streams={streams}"


def observation_identity(
    *, venue: str, symbol: str, update_id: Any, capture_id: str
) -> str | None:
    """Deterministic, reproducible observation identity (never a random UUID).

    ``venue|symbol|stream|update_id|capture_id`` - a venue update id is required,
    so an unidentified message is rejected instead of being persisted.
    """
    if update_id in (None, ""):
        return None
    payload = f"{venue}|{symbol}|{STREAM_SUFFIX}|{update_id}|{capture_id}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


@dataclass(frozen=True)
class CaptureReport:
    """Evidence for one bounded capture session (Gate section 34)."""

    capture_id: str
    symbol: str
    venue: str
    stream: str
    start_utc: str = ""
    end_utc: str = ""
    messages_received: int = 0
    valid_observations: int = 0
    invalid_messages: int = 0
    duplicates: int = 0
    disconnects: int = 0
    reconnects: int = 0
    gaps: int = 0
    first_venue_event_time: str = ""
    last_venue_event_time: str = ""
    first_local_receive_time: str = ""
    last_local_receive_time: str = ""
    max_receive_latency_ms: float | None = None
    source_class: str = SOURCE_CLASS_FIXTURE
    #: True when the bounded session ended because the caller signalled "round-trip
    #: finished" (Option A continuous capture) rather than by deadline/message cap.
    stopped_by_signal: bool = False
    version: str = BBO_LIVE_VERSION

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "capture_id": self.capture_id,
            "symbol": self.symbol,
            "venue": self.venue,
            "stream": self.stream,
            "start_utc": self.start_utc,
            "end_utc": self.end_utc,
            "messages_received": self.messages_received,
            "valid_observations": self.valid_observations,
            "invalid_messages": self.invalid_messages,
            "duplicates": self.duplicates,
            "disconnects": self.disconnects,
            "reconnects": self.reconnects,
            "gaps": self.gaps,
            "first_venue_event_time": self.first_venue_event_time,
            "last_venue_event_time": self.last_venue_event_time,
            "first_local_receive_time": self.first_local_receive_time,
            "last_local_receive_time": self.last_local_receive_time,
            "max_receive_latency_ms": self.max_receive_latency_ms,
            "source_class": self.source_class,
            "stopped_by_signal": self.stopped_by_signal,
        }


class ArrivalBboCollector:
    """Bounded bookTicker capture into the append-only arrival-BBO store.

    ``real_stream`` may only be set by the live entry point that actually
    connects to the Binance route; offline fixtures must leave it False so a
    fixture can never claim ``REAL_VENUE_MARKET_STREAM``.
    """

    def __init__(
        self,
        *,
        store: ArrivalBboStore,
        symbol: str,
        capture_id: str,
        real_stream: bool = False,
        venue: str = VENUE,
    ) -> None:
        self._store = store
        self.symbol = symbol
        self.capture_id = capture_id
        self.venue = venue
        self.real_stream = bool(real_stream)
        self._last_update_id: int | None = None

    @property
    def source_class(self) -> str:
        """Gate-level provenance class of this capture session."""
        return (
            SOURCE_CLASS_REAL_VENUE_MARKET_STREAM
            if self.real_stream
            else SOURCE_CLASS_FIXTURE
        )

    @property
    def source_token(self) -> str:
        """Token embedded in ``source`` so a receipt can be classified later."""
        return (
            SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM
            if self.real_stream
            else SOURCE_TOKEN_FIXTURE
        )

    def ingest_message(
        self, message: Mapping[str, Any], *, local_receive_utc: str
    ) -> tuple[ArrivalBboObservation | None, tuple[str, ...]]:
        """Normalize + validate + persist one message (fail-closed per message)."""
        row, reasons = _message_to_row(
            message, symbol=self.symbol, venue=self.venue
        )
        if row is None:
            return None, reasons
        update_id = row["update_id"]
        observation_id = observation_identity(
            venue=self.venue,
            symbol=self.symbol,
            update_id=update_id,
            capture_id=self.capture_id,
        )
        if observation_id is None:
            return None, (REASON_UPDATE_ID_MISSING,)
        try:
            bid = Decimal(str(row["bid"]))
            ask = Decimal(str(row["ask"]))
        except (InvalidOperation, ValueError):
            return None, (REASON_QUOTE_INVALID,)
        observation = ArrivalBboObservation(
            observation_id=observation_id,
            venue=self.venue,
            symbol=self.symbol,
            observed_at_utc=row["venue_event_utc"],
            received_at_utc=canonical_timestamp(local_receive_utc),
            bid=bid,
            ask=ask,
            mid=(bid + ask) / Decimal("2"),
            # Gate provenance lives in ``source``; ``source_class`` stays the
            # HG-11 MARKET_DATA class required by the benchmark contract.
            source=f"{self.source_token}@{self.venue}:{STREAM_SUFFIX}",
            capture_id=self.capture_id,
            sequence=int(update_id) if str(update_id).isdigit() else None,
            source_class=BENCHMARK_SOURCE_CLASS,
            clock_semantics=CLOCK_SEMANTICS,
        )
        invalid = observation.validation_reasons()
        if invalid:
            return None, invalid
        if not self._store.append(observation):
            return observation, (REASON_DUPLICATE_OBSERVATION,)
        return observation, ()

    def note_sequence(self, observation: ArrivalBboObservation) -> bool:
        """Track update-id continuity; ``True`` when a gap is detected."""
        current = observation.sequence
        gap = False
        if current is not None and self._last_update_id is not None:
            gap = current <= self._last_update_id
        if current is not None:
            self._last_update_id = current
        return gap


def _message_to_row(
    message: Mapping[str, Any], *, symbol: str, venue: str
) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
    """Map one combined-stream bookTicker payload (venue field names)."""
    payload = message.get("data") if isinstance(message.get("data"), Mapping) else message
    if not isinstance(payload, Mapping):
        return None, (REASON_MESSAGE_MALFORMED,)
    venue_symbol = str(payload.get("s") or "")
    if not venue_symbol or _venue_symbol(symbol) != venue_symbol.upper():
        return None, (REASON_MESSAGE_MALFORMED,)
    bid = payload.get("b")
    ask = payload.get("a")
    if bid in (None, "") or ask in (None, ""):
        return None, (REASON_QUOTE_INVALID,)
    event_ms = payload.get("E", payload.get("T"))
    try:
        event_ms = int(event_ms)
    except (TypeError, ValueError):
        return None, (REASON_TIMESTAMP_MISSING,)
    if event_ms <= 0:
        return None, (REASON_TIMESTAMP_MISSING,)
    try:
        venue_event_utc = _ms_to_iso(event_ms)
    except Exception:  # noqa: BLE001 - an unusable venue clock is invalid
        return None, (REASON_TIMESTAMP_MISSING,)
    return (
        {
            "venue_event_utc": venue_event_utc,
            "update_id": payload.get("u"),
            "bid": bid,
            "ask": ask,
            "venue": venue,
        },
        (),
    )


def lookup_arrival_bbo(
    store: ArrivalBboStore,
    *,
    symbol: str,
    venue: str,
    fill_time_utc: str,
) -> ArrivalBboObservation | None:
    """Latest observation received at or before ``fill_time`` (never future).

    Uses ``local_receive_time`` per the Gate's arrival semantics; the venue-time
    lookup in ``bbo_truth`` remains available for venue chronology.
    """
    try:
        wanted = canonical_timestamp(fill_time_utc)
    except Exception:  # noqa: BLE001 - an unparsable fill time has no arrival BBO
        return None
    candidates = [
        observation
        for observation in store.iter_all()
        if observation.symbol == symbol
        and observation.venue == venue
        and observation.received_at_utc <= wanted
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda item: item.received_at_utc)


def bind_fill_arrival_by_receive_time(
    store: ArrivalBboStore | None,
    *,
    fill_id: str,
    symbol: str,
    venue: str,
    side: str,
    leg_role: str,
    fill_time_utc: str,
    fill_price: Decimal | None,
    max_staleness_ms: int = MAX_STALENESS_MS,
) -> SlippageResult:
    """Arrival-bound directional slippage or UNKNOWN (never zero, never future)."""
    if store is None:
        return SlippageResult(status="UNKNOWN", reasons=(REASON_NO_OBSERVATION,))
    observation = lookup_arrival_bbo(
        store, symbol=symbol, venue=venue, fill_time_utc=fill_time_utc
    )
    if observation is None:
        return SlippageResult(status="UNKNOWN", reasons=(REASON_NO_OBSERVATION,))
    if not str(observation.source).startswith(
        SOURCE_TOKEN_REAL_VENUE_MARKET_STREAM + "@"
    ):
        return SlippageResult(
            status="UNKNOWN",
            observation_id=observation.observation_id,
            reasons=(REASON_SOURCE_NOT_REAL_STREAM,),
        )
    # The Gate's arrival clock is the LOCAL RECEIVE time, so staleness is
    # evaluated here against that clock; the directional formula is the HG-11
    # one and is asserted to agree with the venue-time path when both clocks
    # coincide (see the test matrix).
    age_ms = _delta_ms(observation.received_at_utc, canonical_timestamp(fill_time_utc))
    if age_ms is None:
        return SlippageResult(
            status="UNKNOWN",
            observation_id=observation.observation_id,
            reasons=(REASON_TIMESTAMP_MISSING,),
        )
    if age_ms < 0:  # observation arrived after the fill -> future quote
        return SlippageResult(
            status="UNKNOWN",
            observation_id=observation.observation_id,
            reasons=(REASON_NO_OBSERVATION,),
        )
    if age_ms > int(max_staleness_ms):
        return SlippageResult(
            status="UNKNOWN",
            observation_id=observation.observation_id,
            reasons=("BENCHMARK_IS_STALE",),
        )
    if (
        fill_price is None
        or not isinstance(fill_price, Decimal)
        or not fill_price.is_finite()
        or fill_price <= 0
    ):
        return SlippageResult(
            status="UNKNOWN",
            observation_id=observation.observation_id,
            reasons=("FILL_PRICE_INVALID",),
        )
    benchmark_side = (
        "ask"
        if (str(side).lower(), str(leg_role).upper())
        in (("long", "ENTRY"), ("short", "EXIT"))
        else "bid"
    )
    benchmark = observation.ask if benchmark_side == "ask" else observation.bid
    if benchmark_side == "ask":
        cost = (fill_price - benchmark) / benchmark * Decimal("10000")
    else:
        cost = (benchmark - fill_price) / benchmark * Decimal("10000")
    return SlippageResult(
        status="ATTRIBUTED",
        slippage_bps=cost,
        benchmark_price=benchmark,
        benchmark_side=benchmark_side,
        observation_id=observation.observation_id,
        benchmark_received_at=observation.received_at_utc,
    )


async def capture_book_ticker_bounded(
    *,
    collector: ArrivalBboCollector,
    max_seconds: float = 15.0,
    max_messages: int = 5000,
    url: str | None = None,
    receive_clock: Callable[[], str] | None = None,
    connector: Callable[..., Any] | None = None,
    stop_event: Any | None = None,
) -> CaptureReport:
    """Bounded live capture: connect, subscribe, receive, validate, persist.

    ``connector`` is injectable so offline tests can exercise the loop without a
    socket; the live entry point uses the real Binance route.

    ``stop_event`` (any object with ``is_set()``, e.g. ``asyncio.Event``) lets the
    caller end the session as soon as the round-trip is done: the same one bounded
    capture then covers ENTRY and EXIT (Option A) instead of expiring before the
    exit leg.  ``max_seconds`` stays the hard upper bound.
    """
    import websockets  # imported lazily: offline tests must not need a socket

    target = url or stream_url([collector.symbol])
    clock = receive_clock or (lambda: datetime.now(timezone.utc).isoformat())
    open_connection = connector or websockets.connect
    start = canonical_timestamp(clock())
    counters = {
        "messages": 0,
        "valid": 0,
        "invalid": 0,
        "duplicates": 0,
        "gaps": 0,
        "disconnects": 0,
        "reconnects": 0,
    }
    first_venue = last_venue = first_local = last_local = ""
    max_latency: float | None = None
    deadline = asyncio.get_running_loop().time() + float(max_seconds)
    stopped_by_signal = False

    def _stop_requested() -> bool:
        return stop_event is not None and bool(stop_event.is_set())

    while True:
        if _stop_requested():
            stopped_by_signal = True
            break
        try:
            async with open_connection(target, open_timeout=10.0) as socket:
                while asyncio.get_running_loop().time() < deadline:
                    if counters["messages"] >= int(max_messages):
                        break
                    if _stop_requested():
                        stopped_by_signal = True
                        break
                    try:
                        raw = await asyncio.wait_for(socket.recv(), timeout=5.0)
                    except asyncio.TimeoutError:
                        continue
                    received = canonical_timestamp(clock())
                    counters["messages"] += 1
                    try:
                        message = json.loads(raw)
                    except (json.JSONDecodeError, TypeError):
                        counters["invalid"] += 1
                        continue
                    observation, reasons = collector.ingest_message(
                        message, local_receive_utc=received
                    )
                    if observation is None:
                        counters["invalid"] += 1
                        continue
                    if REASON_DUPLICATE_OBSERVATION in reasons:
                        counters["duplicates"] += 1
                        continue
                    counters["valid"] += 1
                    if collector.note_sequence(observation):
                        counters["gaps"] += 1
                    first_venue = first_venue or observation.observed_at_utc
                    last_venue = observation.observed_at_utc
                    first_local = first_local or observation.received_at_utc
                    last_local = observation.received_at_utc
                    latency = _latency_ms(
                        observation.observed_at_utc, observation.received_at_utc
                    )
                    if latency is not None:
                        max_latency = (
                            latency if max_latency is None else max(max_latency, latency)
                        )
        except Exception:  # noqa: BLE001 - a disconnect is recorded, never hidden
            counters["disconnects"] += 1
        if stopped_by_signal or _stop_requested():
            stopped_by_signal = True
            break
        if asyncio.get_running_loop().time() >= deadline:
            break
        if counters["messages"] >= int(max_messages):
            break
        counters["reconnects"] += 1
        await asyncio.sleep(0.5)

    return CaptureReport(
        capture_id=collector.capture_id,
        symbol=collector.symbol,
        venue=collector.venue,
        stream=STREAM_SUFFIX,
        start_utc=start,
        end_utc=canonical_timestamp(clock()),
        messages_received=counters["messages"],
        valid_observations=counters["valid"],
        invalid_messages=counters["invalid"],
        duplicates=counters["duplicates"],
        disconnects=counters["disconnects"],
        reconnects=counters["reconnects"],
        gaps=counters["gaps"],
        first_venue_event_time=first_venue,
        last_venue_event_time=last_venue,
        first_local_receive_time=first_local,
        last_local_receive_time=last_local,
        max_receive_latency_ms=max_latency,
        source_class=collector.source_class,
        stopped_by_signal=stopped_by_signal,
    )


def historical_bbo_coverage_status(store: ArrivalBboStore | None) -> dict[str, Any]:
    """Read-only historical coverage statement (never inferred)."""
    if store is None:
        return {"status": "UNAVAILABLE", "observations": 0}
    observations = list(store.iter_all())
    if not observations:
        return {"status": "UNAVAILABLE", "observations": 0}
    return {
        "status": "AVAILABLE",
        "observations": len(observations),
        "earliest": min(item.received_at_utc for item in observations),
        "latest": max(item.received_at_utc for item in observations),
        "symbols": sorted({item.symbol for item in observations}),
    }


def bbo_live_status() -> dict[str, Any]:
    return {
        "version": BBO_LIVE_VERSION,
        "stream_base": STREAM_BASE,
        "stream_suffix": STREAM_SUFFIX,
        "arrival_semantics": "local_receive_time",
        "max_staleness_ms": MAX_STALENESS_MS,
        "execution_path_capture": EXECUTION_PATH_CAPTURE_STATUS,
        "execution_path_capture_note": EXECUTION_PATH_CAPTURE_NOTE,
        "requires_api_secret": False,
    }


def _venue_symbol(symbol: str) -> str:
    return str(symbol).replace("/", "").upper()


def _ms_to_iso(ms: int) -> str:
    return canonical_timestamp(
        datetime.fromtimestamp(int(ms) / 1000.0, tz=timezone.utc).isoformat()
    )


def _latency_ms(venue_utc: str, receive_utc: str) -> float | None:
    """Local receive time minus venue event time (diagnostic only)."""
    try:
        first = datetime.fromisoformat(venue_utc.replace("Z", "+00:00"))
        second = datetime.fromisoformat(receive_utc.replace("Z", "+00:00"))
    except ValueError:  # pragma: no cover - defensive
        return None
    return (second - first).total_seconds() * 1000.0


def _delta_ms(start_utc: str, end_utc: str) -> float | None:
    """``end - start`` in milliseconds (None when either clock is unparsable)."""
    try:
        first = datetime.fromisoformat(start_utc.replace("Z", "+00:00"))
        second = datetime.fromisoformat(end_utc.replace("Z", "+00:00"))
    except ValueError:  # pragma: no cover - defensive
        return None
    return (second - first).total_seconds() * 1000.0
