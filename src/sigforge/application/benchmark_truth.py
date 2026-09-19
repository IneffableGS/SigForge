"""HG11-3 per-lifecycle execution slippage contract (Option C, Human approved).

APPROVED DEFINITION: arrival-time BBO
-------------------------------------

~~~text
LONG  entry : benchmark = arrival ask ; cost = (fill - ask) / ask * 10000
LONG  exit  : benchmark = arrival bid ; cost = (bid - fill) / bid * 10000
SHORT entry : benchmark = arrival bid ; cost = (bid - fill) / bid * 10000
SHORT exit  : benchmark = arrival ask ; cost = (fill - ask) / ask * 10000
~~~

Sign convention (frozen): **positive = adverse execution cost**,
**negative = favorable execution**. ``abs(fill - benchmark)`` is therefore NOT
used as certification-grade directional economics.

DOUBLE-COUNTING RULE
--------------------
Arrival-BBO slippage already contains the spread paid and the instantaneous
impact of the fill. Adding a modelled ``spread`` / ``impact`` term for the same
execution would deduct the same risk twice, so :func:`double_count_reasons`
flags that combination. Research / TCA may still use a hypothetical
spread/impact model on its own - that is a model plane, not a measured one.

WHAT THIS MODULE DOES NOT DO
---------------------------
* it does not create a collector and does not fabricate history: no OHLCV bar
  close, ticker price, paper ``signal_price`` or hardcoded ``0.0`` may stand in
  for an arrival quote
* no benchmark observation exists for the historical fills, so historic
  slippage stays ``UNKNOWN`` and the lifecycle therefore stays non-COMPLETE
* it never writes a store, ledger, artifact or evidence object
* execution-path capture (inside ``layer5_execution``) is NOT touched: a
  by-pass collector is the preferred route and is recorded as deferred
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Iterable, Sequence

from sigforge.contracts.canonical_serialization import canonical_timestamp

BENCHMARK_VERSION = "hg11-arrival-bbo-slippage-v1"

#: The only certification-grade benchmark definition.
BENCHMARK_DEFINITION_ARRIVAL_BBO = "ARRIVAL_BBO"
#: Benchmark quotes are market data, never accounting truth.
BENCHMARK_SOURCE_CLASS = "MARKET_DATA"
#: Declared staleness policy: a quote older than this at arrival is STALE.
BENCHMARK_MAX_AGE_MS = 1000
#: Declared relation to the cost model (documentation + double-count rule).
BENCHMARK_CONTAINS = ("SPREAD", "MARKET_IMPACT")

LEG_ENTRY = "ENTRY"
LEG_EXIT = "EXIT"
LEG_ROLES = (LEG_ENTRY, LEG_EXIT)
SIDE_LONG = "long"
SIDE_SHORT = "short"
SIDES = (SIDE_LONG, SIDE_SHORT)

STATUS_ATTRIBUTED = "ATTRIBUTED"
STATUS_UNKNOWN = "UNKNOWN"

BENCHMARK_SIDE_ASK = "ask"
BENCHMARK_SIDE_BID = "bid"

# -- reason codes ----------------------------------------------------------

REASON_OBSERVATION_MISSING = "BENCHMARK_OBSERVATION_MISSING"
REASON_OBSERVATION_MALFORMED = "BENCHMARK_OBSERVATION_MALFORMED"
REASON_CROSSED_QUOTE = "BENCHMARK_CROSSED_QUOTE"
REASON_NON_POSITIVE_QUOTE = "BENCHMARK_NON_POSITIVE_QUOTE"
REASON_WRONG_SYMBOL = "BENCHMARK_WRONG_SYMBOL"
REASON_WRONG_VENUE = "BENCHMARK_WRONG_VENUE"
REASON_WRONG_DEFINITION = "BENCHMARK_WRONG_DEFINITION"
REASON_NOT_MARKET_DATA = "BENCHMARK_NOT_MARKET_DATA"
REASON_FUTURE_BENCHMARK = "BENCHMARK_IS_IN_THE_FUTURE"
REASON_STALE_BENCHMARK = "BENCHMARK_IS_STALE"
REASON_ARRIVAL_TS_MISSING = "BENCHMARK_ARRIVAL_TS_MISSING"
REASON_FILL_PRICE_INVALID = "FILL_PRICE_INVALID"
REASON_SIDE_INVALID = "BENCHMARK_SIDE_OR_LEG_INVALID"
REASON_BINDING_MISSING = "BENCHMARK_BINDING_MISSING"
REASON_DOUBLE_COUNTED = "COST_DOUBLE_COUNTED_SPREAD_OR_IMPACT"
REASON_OBSERVATION_REUSED = "BENCHMARK_OBSERVATION_REUSED_ACROSS_FILLS"

#: Components that a measured arrival-BBO slippage already contains.
DOUBLE_COUNT_COMPONENTS = (
    "spread_assumption",
    "spread_market_data",
    "market_impact_estimate",
)

#: Deferred capabilities (each needs its own Human Gate).
DEFERRED_CAPABILITIES: tuple[dict[str, str], ...] = (
    {
        "id": "ARRIVAL_BBO_COLLECTOR",
        "status": "DEFERRED",
        "reason": "requires a by-pass timestamped BBO capture + storage keyed by"
        " (symbol, venue, ts); no such store exists and no history may be"
        " fabricated",
    },
    {
        "id": "EXECUTION_PATH_ARRIVAL_CAPTURE",
        "status": "HUMAN GATE REQUIRED",
        "reason": "capturing the arrival quote inside the execution path would"
        " modify src/sigforge/layer5_execution (Frozen Zone)",
    },
)


@dataclass(frozen=True)
class BenchmarkObservation:
    """One timestamped arrival-time BBO observation (market data)."""

    observation_id: str
    symbol: str
    venue: str
    observed_at_utc: str
    bid: Decimal
    ask: Decimal
    benchmark_definition: str = BENCHMARK_DEFINITION_ARRIVAL_BBO
    source: str = ""
    source_class: str = BENCHMARK_SOURCE_CLASS

    def validation_reasons(self) -> tuple[str, ...]:
        reasons: list[str] = []
        if not self.observation_id or not self.symbol or not self.venue:
            reasons.append(REASON_OBSERVATION_MALFORMED)
        if self.benchmark_definition != BENCHMARK_DEFINITION_ARRIVAL_BBO:
            reasons.append(REASON_WRONG_DEFINITION)
        if self.source_class != BENCHMARK_SOURCE_CLASS:
            reasons.append(REASON_NOT_MARKET_DATA)
        for value in (self.bid, self.ask):
            if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
                reasons.append(REASON_NON_POSITIVE_QUOTE)
                break
        else:
            if self.ask < self.bid:
                reasons.append(REASON_CROSSED_QUOTE)
        try:
            canonical_timestamp(self.observed_at_utc)
        except Exception:  # noqa: BLE001 - unparsable observation time
            reasons.append(REASON_OBSERVATION_MALFORMED)
        return tuple(dict.fromkeys(reasons))

    def price_for(self, benchmark_side: str) -> Decimal:
        return self.ask if benchmark_side == BENCHMARK_SIDE_ASK else self.bid

    def to_payload(self) -> dict[str, Any]:
        return {
            "observation_id": self.observation_id,
            "symbol": self.symbol,
            "venue": self.venue,
            "observed_at_utc": self.observed_at_utc,
            "bid": str(self.bid),
            "ask": str(self.ask),
            "benchmark_definition": self.benchmark_definition,
            "source": self.source,
            "source_class": self.source_class,
        }


@dataclass(frozen=True)
class FillBenchmarkBinding:
    """Binds one fill to the arrival BBO observation used as its benchmark."""

    fill_id: str
    symbol: str
    venue: str
    side: str
    leg_role: str
    arrival_ts_utc: str
    observation_id: str
    benchmark_definition: str = BENCHMARK_DEFINITION_ARRIVAL_BBO

    def to_payload(self) -> dict[str, Any]:
        return {
            "fill_id": self.fill_id,
            "symbol": self.symbol,
            "venue": self.venue,
            "side": self.side,
            "leg_role": self.leg_role,
            "arrival_ts_utc": self.arrival_ts_utc,
            "observation_id": self.observation_id,
            "benchmark_definition": self.benchmark_definition,
        }


@dataclass(frozen=True)
class SlippageResult:
    """One leg's execution slippage (positive = adverse cost)."""

    status: str
    slippage_bps: Decimal | None = None
    benchmark_price: Decimal | None = None
    benchmark_side: str = ""
    observation_id: str = ""
    # HG12-C B3: the benchmark's LOCAL RECEIVE time is the arrival clock; it is
    # carried on the result so an execution seam can persist the exact
    # observation it bound to (additive, defaults to "unknown").
    benchmark_received_at: str = ""
    reasons: tuple[str, ...] = field(default=())
    version: str = BENCHMARK_VERSION

    @property
    def attributed(self) -> bool:
        return self.status == STATUS_ATTRIBUTED

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": self.status,
            "slippage_bps": None if self.slippage_bps is None else str(self.slippage_bps),
            "benchmark_price": (
                None if self.benchmark_price is None else str(self.benchmark_price)
            ),
            "benchmark_side": self.benchmark_side,
            "observation_id": self.observation_id,
            "benchmark_received_at": self.benchmark_received_at,
            "reasons": list(self.reasons),
        }


def arrival_benchmark_side(*, side: str, leg_role: str) -> str | None:
    """Approved directional mapping: entry/exit x long/short -> ask/bid."""
    key = (str(side).lower(), str(leg_role).upper())
    table = {
        (SIDE_LONG, LEG_ENTRY): BENCHMARK_SIDE_ASK,
        (SIDE_LONG, LEG_EXIT): BENCHMARK_SIDE_BID,
        (SIDE_SHORT, LEG_ENTRY): BENCHMARK_SIDE_BID,
        (SIDE_SHORT, LEG_EXIT): BENCHMARK_SIDE_ASK,
    }
    return table.get(key)


def execution_slippage_bps(
    *,
    side: str,
    leg_role: str,
    fill_price: Decimal | None,
    binding: FillBenchmarkBinding | None,
    observation: BenchmarkObservation | None,
    max_age_ms: int = BENCHMARK_MAX_AGE_MS,
) -> SlippageResult:
    """Directional arrival-BBO slippage for one fill (fail-closed).

    ``UNKNOWN`` (never zero) whenever the benchmark, the binding, the arrival
    timestamp or the quote validity cannot be established.
    """
    benchmark_side = arrival_benchmark_side(side=side, leg_role=leg_role)
    if benchmark_side is None:
        return SlippageResult(status=STATUS_UNKNOWN, reasons=(REASON_SIDE_INVALID,))
    if (
        fill_price is None
        or not isinstance(fill_price, Decimal)
        or not fill_price.is_finite()
        or fill_price <= 0
    ):
        return SlippageResult(status=STATUS_UNKNOWN, reasons=(REASON_FILL_PRICE_INVALID,))
    if binding is None:
        return SlippageResult(
            status=STATUS_UNKNOWN,
            benchmark_side=benchmark_side,
            reasons=(REASON_BINDING_MISSING,),
        )
    if observation is None:
        return SlippageResult(
            status=STATUS_UNKNOWN,
            benchmark_side=benchmark_side,
            reasons=(REASON_OBSERVATION_MISSING,),
        )
    if binding.benchmark_definition != BENCHMARK_DEFINITION_ARRIVAL_BBO:
        return SlippageResult(
            status=STATUS_UNKNOWN,
            benchmark_side=benchmark_side,
            observation_id=observation.observation_id,
            reasons=(REASON_WRONG_DEFINITION,),
        )
    invalid = observation.validation_reasons()
    if invalid:
        return SlippageResult(
            status=STATUS_UNKNOWN,
            benchmark_side=benchmark_side,
            observation_id=observation.observation_id,
            reasons=invalid,
        )
    if str(observation.symbol) != str(binding.symbol):
        return SlippageResult(
            status=STATUS_UNKNOWN,
            benchmark_side=benchmark_side,
            observation_id=observation.observation_id,
            reasons=(REASON_WRONG_SYMBOL,),
        )
    if str(observation.venue) != str(binding.venue):
        return SlippageResult(
            status=STATUS_UNKNOWN,
            benchmark_side=benchmark_side,
            observation_id=observation.observation_id,
            reasons=(REASON_WRONG_VENUE,),
        )
    if not str(binding.arrival_ts_utc).strip():
        return SlippageResult(
            status=STATUS_UNKNOWN,
            benchmark_side=benchmark_side,
            observation_id=observation.observation_id,
            reasons=(REASON_ARRIVAL_TS_MISSING,),
        )
    try:
        arrival = canonical_timestamp(binding.arrival_ts_utc)
        observed = canonical_timestamp(observation.observed_at_utc)
    except Exception:  # noqa: BLE001 - unparsable timestamps cannot be compared
        return SlippageResult(
            status=STATUS_UNKNOWN,
            benchmark_side=benchmark_side,
            observation_id=observation.observation_id,
            reasons=(REASON_OBSERVATION_MALFORMED,),
        )
    if observed > arrival:
        return SlippageResult(
            status=STATUS_UNKNOWN,
            benchmark_side=benchmark_side,
            observation_id=observation.observation_id,
            reasons=(REASON_FUTURE_BENCHMARK,),
        )
    if _age_ms(observed, arrival) > int(max_age_ms):
        return SlippageResult(
            status=STATUS_UNKNOWN,
            benchmark_side=benchmark_side,
            observation_id=observation.observation_id,
            reasons=(REASON_STALE_BENCHMARK,),
        )

    benchmark = observation.price_for(benchmark_side)
    fill = Decimal(fill_price)
    if benchmark_side == BENCHMARK_SIDE_ASK:
        cost = (fill - benchmark) / benchmark * Decimal("10000")
    else:
        cost = (benchmark - fill) / benchmark * Decimal("10000")
    return SlippageResult(
        status=STATUS_ATTRIBUTED,
        slippage_bps=cost,
        benchmark_price=benchmark,
        benchmark_side=benchmark_side,
        observation_id=observation.observation_id,
    )


def lifecycle_execution_slippage(
    entry: SlippageResult | None, exit_: SlippageResult | None
) -> Decimal | None:
    """Lifecycle slippage = entry + exit; ``None`` unless BOTH legs attributed."""
    if entry is None or exit_ is None:
        return None
    if not entry.attributed or not exit_.attributed:
        return None
    if entry.slippage_bps is None or exit_.slippage_bps is None:
        return None
    return entry.slippage_bps + exit_.slippage_bps


def double_count_reasons(component_names: Iterable[str]) -> tuple[str, ...]:
    """Flag a measured arrival-BBO slippage combined with spread/impact terms."""
    names = {str(name) for name in component_names}
    if "execution_slippage" not in names:
        return ()
    overlapping = sorted(names.intersection(DOUBLE_COUNT_COMPONENTS))
    if not overlapping:
        return ()
    return (f"{REASON_DOUBLE_COUNTED}:{overlapping}",)


def detect_reused_observations(
    bindings: Sequence[FillBenchmarkBinding],
) -> tuple[str, ...]:
    """One arrival observation must not be shared by several fills."""
    counts: dict[str, int] = {}
    for binding in bindings:
        counts[binding.observation_id] = counts.get(binding.observation_id, 0) + 1
    return tuple(
        f"{REASON_OBSERVATION_REUSED}:{observation_id}"
        for observation_id, count in sorted(counts.items())
        if count > 1
    )


def benchmark_capture_status() -> dict[str, Any]:
    """Runtime fact: no arrival-BBO observation store exists today."""
    return {
        "version": BENCHMARK_VERSION,
        "definition": BENCHMARK_DEFINITION_ARRIVAL_BBO,
        "max_age_ms": BENCHMARK_MAX_AGE_MS,
        "contains": list(BENCHMARK_CONTAINS),
        "observations_available": False,
        "deferred": [dict(item) for item in DEFERRED_CAPABILITIES],
    }


def _age_ms(observed: str, arrival: str) -> float:
    first = datetime.fromisoformat(observed.replace("Z", "+00:00"))
    second = datetime.fromisoformat(arrival.replace("Z", "+00:00"))
    return (second - first).total_seconds() * 1000.0
