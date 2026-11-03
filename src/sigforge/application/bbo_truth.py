"""HG12-B arrival-BBO truth: durable observations, lookup and binding.

AUTHORIZED SCOPE (Human Gate HG-12)
-----------------------------------

~~~text
BenchmarkObservation model + validation
append-only durable storage + lookup
fill -> arrival observation binding
clock/timestamp semantics (venue event time vs local receive time)
capture-session declaration (offline; no deployment)
reuse detection
~~~

REUSE (no second database)
--------------------------
The existing ``OrderbookTimeseriesStore`` owns ``orderbook_timeseries.db`` and
is a **rolling, prunable** cache (it has ``prune()`` and no venue/source
identity). It therefore cannot hold certification-grade observations. This
module adds a NEW append-only table (``arrival_bbo_observations``) inside the
SAME database file, leaving the existing tables and their semantics untouched.

CLOCK SEMANTICS
---------------
Attribution uses the **venue event time**. Local receive time is stored for
latency/skew diagnosis and is never silently substituted for venue time. The
existing bookTicker collector already records both (``rows.py``:
``timestamp`` = exchange event time, ``local_timestamp`` = receive time), so the
same two-timestamp model is reused here. A missing venue timestamp is a
fail-closed UNKNOWN, never a fallback to the local clock.

NOT DONE HERE
-------------
* no live collector deployment and no fabricated history: the store starts empty
  and the historical fills have no overlapping BBO coverage (NOT AVAILABLE)
* no execution-path capture: that would require ``src/sigforge/layer5_execution``
  (Frozen Zone) and is recorded as BLOCKED
* nothing is written unless the caller explicitly appends an observation
"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterator

from sigforge.application.benchmark_truth import (
    BENCHMARK_DEFINITION_ARRIVAL_BBO,
    BENCHMARK_MAX_AGE_MS,
    BENCHMARK_SOURCE_CLASS,
    SlippageResult,
    STATUS_UNKNOWN,
    FillBenchmarkBinding,
    BenchmarkObservation,
    execution_slippage_bps,
)
from sigforge.contracts.canonical_serialization import canonical_timestamp
from sigforge.contracts.data_clock_semantics import (
    ARRIVAL_BBO_CLOCK_SEMANTICS_DECLARATION,
)

BBO_TRUTH_VERSION = "hg12-arrival-bbo-truth-v1"

#: New append-only table inside the existing orderbook database file.
ARRIVAL_BBO_TABLE = "arrival_bbo_observations"
DEFAULT_BBO_DB = Path("data") / "orderbook_timeseries.db"

#: Which clock is authoritative for attribution (declared, not inferred).
#: HG-L1-4 / Q-08 adopted the real production semantics: the arrival-BBO
#: economic attribution clock is ``receive_time`` and venue event time is kept
#: for venue chronology / diagnostics. Observations written before 2026-09-27
#: carry the legacy declaration and stay immutable (Historical Semantic
#: Exception ``L1-HSE-ARRIVAL-BBO-CLOCK-1``); the store has no UPDATE/DELETE
#: path, so they cannot be rewritten by this change.
CLOCK_SEMANTICS = ARRIVAL_BBO_CLOCK_SEMANTICS_DECLARATION
#: Declared tolerance for the recorded local/venue delta (diagnostic only).
MAX_CLOCK_SKEW_MS = 1000

STREAM_BOOK_TICKER = "bookTicker"
STREAM_DIFF_DEPTH = "diffDepth"
STREAMS = (STREAM_BOOK_TICKER, STREAM_DIFF_DEPTH)

REASON_VENUE_TIMESTAMP_MISSING = "BBO_VENUE_TIMESTAMP_MISSING"
REASON_LOCAL_TIMESTAMP_MISSING = "BBO_LOCAL_TIMESTAMP_MISSING"
REASON_OBSERVATION_ID_MISSING = "BBO_OBSERVATION_ID_MISSING"
REASON_SOURCE_MISSING = "BBO_SOURCE_MISSING"
REASON_DUPLICATE_OBSERVATION = "BBO_DUPLICATE_OBSERVATION"
REASON_OBSERVATION_MISSING = "BBO_OBSERVATION_MISSING"
REASON_CLOCK_SKEW_EXCEEDS_POLICY = "BBO_CLOCK_SKEW_EXCEEDS_POLICY"
REASON_CAPTURE_SESSION_INVALID = "BBO_CAPTURE_SESSION_INVALID"
REASON_STREAM_UNSUPPORTED = "BBO_STREAM_UNSUPPORTED"
REASON_HISTORY_NOT_AVAILABLE = "BBO_HISTORICAL_COVERAGE_NOT_AVAILABLE"

#: Execution-path arrival capture would touch the Frozen Zone.
EXECUTION_PATH_CAPTURE_STATUS = (
    "BLOCKED - FROZEN ZONE HUMAN GATE REQUIRED"
)

DEFERRED_CAPABILITIES: tuple[dict[str, str], ...] = (
    {
        "id": "HG12-B-LIVE",
        "status": "DEFERRED HUMAN GATE",
        "reason": "deploying a production by-pass BBO collector (routing, storage"
        " location, retention, monitoring) is not authorized in this sprint",
    },
    {
        "id": "EXECUTION_PATH_ARRIVAL_CAPTURE",
        "status": EXECUTION_PATH_CAPTURE_STATUS,
        "reason": "capturing the arrival quote inside the execution path requires"
        " src/sigforge/layer5_execution (Frozen Zone)",
    },
)


@dataclass(frozen=True)
class BboCaptureSession:
    """Declared capture session (what a collector would record, and when)."""

    symbol: str
    venue: str
    stream: str
    source: str
    collection_start_utc: str
    collection_end_utc: str | None = None
    frequency_ms: int | None = None
    clock_semantics: str = CLOCK_SEMANTICS

    def validation_reasons(self) -> tuple[str, ...]:
        reasons: list[str] = []
        if not self.symbol or not self.venue or not self.source:
            reasons.append(REASON_CAPTURE_SESSION_INVALID)
        if self.stream not in STREAMS:
            reasons.append(REASON_STREAM_UNSUPPORTED)
        try:
            start = canonical_timestamp(self.collection_start_utc)
        except Exception:  # noqa: BLE001 - unparsable start is not a session
            reasons.append(REASON_CAPTURE_SESSION_INVALID)
            return tuple(reasons)
        if self.collection_end_utc is not None:
            try:
                end = canonical_timestamp(self.collection_end_utc)
            except Exception:  # noqa: BLE001
                reasons.append(REASON_CAPTURE_SESSION_INVALID)
                return tuple(reasons)
            if end <= start:
                reasons.append(REASON_CAPTURE_SESSION_INVALID)
        if self.frequency_ms is not None and self.frequency_ms <= 0:
            reasons.append(REASON_CAPTURE_SESSION_INVALID)
        return tuple(dict.fromkeys(reasons))

    def to_payload(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "venue": self.venue,
            "stream": self.stream,
            "source": self.source,
            "collection_start_utc": self.collection_start_utc,
            "collection_end_utc": self.collection_end_utc,
            "frequency_ms": self.frequency_ms,
            "clock_semantics": self.clock_semantics,
        }


@dataclass(frozen=True)
class ArrivalBboObservation:
    """One durable, timestamped arrival-time BBO observation."""

    observation_id: str
    venue: str
    symbol: str
    observed_at_utc: str
    received_at_utc: str
    bid: Decimal
    ask: Decimal
    source: str
    capture_id: str = ""
    sequence: int | None = None
    mid: Decimal | None = None
    definition: str = BENCHMARK_DEFINITION_ARRIVAL_BBO
    source_class: str = BENCHMARK_SOURCE_CLASS
    clock_semantics: str = CLOCK_SEMANTICS

    def validation_reasons(self) -> tuple[str, ...]:
        reasons = list(self._benchmark_observation().validation_reasons())
        if not self.observation_id:
            reasons.append(REASON_OBSERVATION_ID_MISSING)
        if not self.source:
            reasons.append(REASON_SOURCE_MISSING)
        if not str(self.observed_at_utc).strip():
            reasons.append(REASON_VENUE_TIMESTAMP_MISSING)
        if not str(self.received_at_utc).strip():
            reasons.append(REASON_LOCAL_TIMESTAMP_MISSING)
        return tuple(dict.fromkeys(reasons))

    def clock_skew_ms(self) -> float | None:
        try:
            observed = canonical_timestamp(self.observed_at_utc)
            received = canonical_timestamp(self.received_at_utc)
        except Exception:  # noqa: BLE001 - unparsable clocks have no skew figure
            return None
        from datetime import datetime

        first = datetime.fromisoformat(received.replace("Z", "+00:00"))
        second = datetime.fromisoformat(observed.replace("Z", "+00:00"))
        return (first - second).total_seconds() * 1000.0

    def _benchmark_observation(self) -> BenchmarkObservation:
        return BenchmarkObservation(
            observation_id=self.observation_id,
            symbol=self.symbol,
            venue=self.venue,
            observed_at_utc=self.observed_at_utc,
            bid=self.bid,
            ask=self.ask,
            benchmark_definition=self.definition,
            source=self.source,
            source_class=self.source_class,
        )

    def to_benchmark_observation(self) -> BenchmarkObservation:
        """The HG-11 contract view (reused for validation and the formula)."""
        return self._benchmark_observation()

    def to_payload(self) -> dict[str, Any]:
        return {
            "observation_id": self.observation_id,
            "venue": self.venue,
            "symbol": self.symbol,
            "observed_at_utc": self.observed_at_utc,
            "received_at_utc": self.received_at_utc,
            "bid": str(self.bid),
            "ask": str(self.ask),
            "mid": None if self.mid is None else str(self.mid),
            "source": self.source,
            "capture_id": self.capture_id,
            "sequence": self.sequence,
            "definition": self.definition,
            "source_class": self.source_class,
            "clock_semantics": self.clock_semantics,
        }


class ArrivalBboStore:
    """Append-only store for arrival BBO observations.

    Only ``append`` writes; there is deliberately no update, delete or prune
    API, and a duplicate ``observation_id`` is refused instead of overwritten.
    """

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    @property
    def path(self) -> Path:
        return self._path

    @classmethod
    def default(cls) -> "ArrivalBboStore":
        return cls(DEFAULT_BBO_DB)

    def _init_db(self) -> None:
        with sqlite3.connect(self._path) as conn:
            conn.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {ARRIVAL_BBO_TABLE} (
                    observation_id TEXT PRIMARY KEY,
                    venue TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    observed_at_utc TEXT NOT NULL,
                    received_at_utc TEXT NOT NULL,
                    bid TEXT NOT NULL,
                    ask TEXT NOT NULL,
                    mid TEXT,
                    source TEXT NOT NULL,
                    capture_id TEXT,
                    sequence INTEGER,
                    definition TEXT NOT NULL,
                    source_class TEXT NOT NULL,
                    clock_semantics TEXT NOT NULL
                )
                """
            )
            conn.execute(
                f"CREATE INDEX IF NOT EXISTS idx_arrival_bbo_symbol_ts "
                f"ON {ARRIVAL_BBO_TABLE}(symbol, venue, observed_at_utc)"
            )
            conn.commit()

    def append(self, observation: ArrivalBboObservation) -> bool:
        """Append one observation; ``False`` when it is invalid or a duplicate."""
        if observation.validation_reasons():
            return False
        with self._lock, sqlite3.connect(self._path) as conn:
            exists = conn.execute(
                f"SELECT 1 FROM {ARRIVAL_BBO_TABLE} WHERE observation_id = ?",
                (observation.observation_id,),
            ).fetchone()
            if exists:
                return False
            conn.execute(
                f"INSERT INTO {ARRIVAL_BBO_TABLE} (observation_id, venue, symbol,"
                " observed_at_utc, received_at_utc, bid, ask, mid, source,"
                " capture_id, sequence, definition, source_class, clock_semantics)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    observation.observation_id,
                    observation.venue,
                    observation.symbol,
                    observation.observed_at_utc,
                    observation.received_at_utc,
                    str(observation.bid),
                    str(observation.ask),
                    None if observation.mid is None else str(observation.mid),
                    observation.source,
                    observation.capture_id or None,
                    observation.sequence,
                    observation.definition,
                    observation.source_class,
                    observation.clock_semantics,
                ),
            )
            conn.commit()
        return True

    def count(self) -> int:
        with self._lock, sqlite3.connect(self._path) as conn:
            return int(
                conn.execute(f"SELECT COUNT(*) FROM {ARRIVAL_BBO_TABLE}").fetchone()[0]
            )

    def iter_all(self) -> Iterator[ArrivalBboObservation]:
        with self._lock, sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                f"SELECT * FROM {ARRIVAL_BBO_TABLE} ORDER BY observed_at_utc, observation_id"
            ).fetchall()
        for row in rows:
            yield _row_to_observation(row)

    def lookup_at_or_before(
        self, *, symbol: str, venue: str, ts_utc: str
    ) -> ArrivalBboObservation | None:
        """Latest observation at or before ``ts_utc`` (never a future quote)."""
        try:
            wanted = canonical_timestamp(ts_utc)
        except Exception:  # noqa: BLE001 - unparsable target cannot be looked up
            return None
        with self._lock, sqlite3.connect(self._path) as conn:
            row = conn.execute(
                f"SELECT * FROM {ARRIVAL_BBO_TABLE} WHERE symbol = ? AND venue = ?"
                " AND observed_at_utc <= ? ORDER BY observed_at_utc DESC,"
                " observation_id DESC LIMIT 1",
                (symbol, venue, wanted),
            ).fetchone()
        return None if row is None else _row_to_observation(row)

    def coverage(self, *, symbol: str, venue: str) -> dict[str, Any]:
        with self._lock, sqlite3.connect(self._path) as conn:
            row = conn.execute(
                f"SELECT MIN(observed_at_utc), MAX(observed_at_utc), COUNT(*)"
                f" FROM {ARRIVAL_BBO_TABLE} WHERE symbol = ? AND venue = ?",
                (symbol, venue),
            ).fetchone()
        return {
            "symbol": symbol,
            "venue": venue,
            "start_utc": row[0],
            "end_utc": row[1],
            "count": int(row[2] or 0),
        }


@dataclass(frozen=True)
class FillArrivalBinding:
    """Result of binding one fill to a stored arrival observation."""

    fill_id: str
    observation_id: str = ""
    slippage: SlippageResult | None = None
    reasons: tuple[str, ...] = field(default=())
    version: str = BBO_TRUTH_VERSION


def bind_fill_arrival(
    store: ArrivalBboStore | None,
    *,
    fill_id: str,
    symbol: str,
    venue: str,
    side: str,
    leg_role: str,
    arrival_ts_utc: str,
    fill_price: Decimal | None,
    max_age_ms: int = BENCHMARK_MAX_AGE_MS,
) -> FillArrivalBinding:
    """Look up the arrival observation and compute directional slippage.

    Delegates validation and the formula to the HG-11 contract; a missing store,
    missing observation or missing venue timestamp stays UNKNOWN.
    """
    if store is None:
        return FillArrivalBinding(
            fill_id=fill_id, reasons=(REASON_OBSERVATION_MISSING,)
        )
    observation = store.lookup_at_or_before(
        symbol=symbol, venue=venue, ts_utc=arrival_ts_utc
    )
    if observation is None:
        return FillArrivalBinding(
            fill_id=fill_id, reasons=(REASON_OBSERVATION_MISSING,)
        )
    binding = FillBenchmarkBinding(
        fill_id=fill_id,
        symbol=symbol,
        venue=venue,
        side=side,
        leg_role=leg_role,
        arrival_ts_utc=arrival_ts_utc,
        observation_id=observation.observation_id,
    )
    result = execution_slippage_bps(
        side=side,
        leg_role=leg_role,
        fill_price=fill_price,
        binding=binding,
        observation=observation.to_benchmark_observation(),
        max_age_ms=max_age_ms,
    )
    return FillArrivalBinding(
        fill_id=fill_id,
        observation_id=observation.observation_id,
        slippage=result,
        reasons=() if result.status != STATUS_UNKNOWN else result.reasons,
    )


def historical_bbo_availability(
    store: ArrivalBboStore | None, *, symbol: str, venue: str, ts_utc: str
) -> dict[str, Any]:
    """Is there a stored observation covering ``ts_utc`` for this symbol/venue?"""
    if store is None:
        return {
            "available": False,
            "reasons": [REASON_HISTORY_NOT_AVAILABLE],
            "coverage": None,
        }
    observation = store.lookup_at_or_before(symbol=symbol, venue=venue, ts_utc=ts_utc)
    coverage = store.coverage(symbol=symbol, venue=venue)
    if observation is None:
        return {
            "available": False,
            "reasons": [REASON_HISTORY_NOT_AVAILABLE],
            "coverage": coverage,
        }
    skew = observation.clock_skew_ms()
    reasons: list[str] = []
    if skew is None:
        reasons.append(REASON_VENUE_TIMESTAMP_MISSING)
    elif skew > MAX_CLOCK_SKEW_MS:
        reasons.append(REASON_CLOCK_SKEW_EXCEEDS_POLICY)
    return {
        "available": not reasons,
        "reasons": reasons,
        "coverage": coverage,
        "observation_id": observation.observation_id,
        "clock_skew_ms": skew,
    }


def capture_session_report(session: BboCaptureSession) -> dict[str, Any]:
    """Validate a declared capture session (no deployment, no claims)."""
    reasons = session.validation_reasons()
    return {
        "version": BBO_TRUTH_VERSION,
        "session": session.to_payload(),
        "valid": not reasons,
        "reasons": list(reasons),
        "is_certification_evidence": False,
        "clock_semantics": CLOCK_SEMANTICS,
    }


def bbo_truth_status() -> dict[str, Any]:
    """Runtime facts: no live collector, no historical coverage, capture blocked."""
    return {
        "version": BBO_TRUTH_VERSION,
        "table": ARRIVAL_BBO_TABLE,
        "database": str(DEFAULT_BBO_DB),
        "clock_semantics": CLOCK_SEMANTICS,
        "max_clock_skew_ms": MAX_CLOCK_SKEW_MS,
        "live_collector_deployed": False,
        "deferred": [dict(item) for item in DEFERRED_CAPABILITIES],
    }


def _row_to_observation(row: tuple) -> ArrivalBboObservation:
    (
        observation_id,
        venue,
        symbol,
        observed_at_utc,
        received_at_utc,
        bid,
        ask,
        mid,
        source,
        capture_id,
        sequence,
        definition,
        source_class,
        clock_semantics,
    ) = row
    return ArrivalBboObservation(
        observation_id=observation_id,
        venue=venue,
        symbol=symbol,
        observed_at_utc=observed_at_utc,
        received_at_utc=received_at_utc,
        bid=_dec(bid),
        ask=_dec(ask),
        mid=None if mid is None else _dec(mid),
        source=source,
        capture_id=capture_id or "",
        sequence=sequence,
        definition=definition,
        source_class=source_class,
        clock_semantics=clock_semantics,
    )


def _dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:  # pragma: no cover - defensive
        raise ValueError("INVALID_DECIMAL_IN_STORE") from exc
