"""Arrival-BBO collector deployment package (no capture is started here).

This module owns the *operational* half of arrival-BBO support: the plan, the
health/count report and the refuse-closed gate. It never opens a socket and
never starts a continuous collector - starting capture is a separate Human Gate
decision, and until then ``require_capture_authorized()`` refuses.

Everything downstream already exists and is reused unchanged:

* ``bbo_live_collector`` - B3 capture loop (local-receive arrival clock);
* ``ArrivalBboStore`` - append-only observations in the existing database;
* ``layer5_execution`` execution-path binding - authorized under
  CHG-2026-09-030 and already enabled; this package does not touch it.

READ-ONLY GUARANTEE
-------------------
``store_health`` checks the database file first and reports ``UNAVAILABLE`` when
it is missing, because opening the store would create it (and a fabricated
empty coverage claim along with it).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from sigforge.application.bbo_live_collector import (
    BBO_LIVE_VERSION,
    EXECUTION_PATH_CAPTURE_STATUS,
    MAX_STALENESS_MS,
    STREAM_BASE,
    STREAM_SUFFIX,
    VENUE,
    ArrivalBboCollector,
    bbo_live_status,
    capture_book_ticker_bounded,
    historical_bbo_coverage_status,
    stream_url,
)
from sigforge.application.bbo_truth import ArrivalBboStore, DEFAULT_BBO_DB
from sigforge.contracts.futures_measurement import DEFAULT_RESEARCH_UNIVERSE

BBO_DEPLOYMENT_VERSION = "futures-bbo-deployment-v1"

#: Opened by the Sample #1 Human Gate (2026-09-23): bounded capture for the
#: BM-EDGE-FUTURES-ROUNDTRIP-1 measurement window only, via
#: ``run_bounded_capture`` (no daemon, no scheduler, no auto-restart).
BBO_CAPTURE_AUTHORIZED = True

REASON_CAPTURE_NOT_AUTHORIZED = "BBO_CAPTURE_NOT_AUTHORIZED"

#: Default capture universe = the default research universe (one source, no drift).
DEFAULT_SYMBOLS: tuple[str, ...] = DEFAULT_RESEARCH_UNIVERSE

#: Gate 1 arrival-BBO policy (approved 2026-09-23). Attribution reuses the
#: existing B3 semantics unchanged; capture stays closed until its own gate.
BBO_POLICY: dict[str, Any] = {
    "authority_clock": "local_receive_time",
    "attribution": "B3 (unchanged)",
    "required_legs": ("entry", "exit"),
    "missing_or_stale_rule": (
        "UNKNOWN -> EconomicSample != COMPLETE"
        " -> not counted toward valid_sample_target"
    ),
    "forbidden_backfill": (
        "zero",
        "current_quote",
        "estimated_quote",
        "synthetic_quote",
        "fallback_quote",
    ),
    "capture_authorized": BBO_CAPTURE_AUTHORIZED,
    "continuous_capture": "BOUNDED_MEASUREMENT_WINDOW",
    "execution_path_binding": (
        "authorized (CHG-2026-09-030 / f4710bf); layer5 semantics untouched"
    ),
}


class BboCaptureNotAuthorized(RuntimeError):
    """The continuous capture source has no Human Gate authorization yet."""


def require_capture_authorized() -> None:
    """Fail-closed: continuous capture may only start after its own Gate."""
    if not BBO_CAPTURE_AUTHORIZED:
        raise BboCaptureNotAuthorized(REASON_CAPTURE_NOT_AUTHORIZED)


@dataclass(frozen=True)
class BboDeploymentPlan:
    """What a capture session would subscribe to, and under which semantics."""

    symbols: tuple[str, ...] = DEFAULT_SYMBOLS
    store_path: str = str(DEFAULT_BBO_DB)
    venue: str = VENUE
    stream_base: str = STREAM_BASE
    stream_suffix: str = STREAM_SUFFIX
    arrival_semantics: str = "local_receive_time"
    max_staleness_ms: int = MAX_STALENESS_MS
    authorized: bool = BBO_CAPTURE_AUTHORIZED
    version: str = BBO_DEPLOYMENT_VERSION

    @property
    def urls(self) -> tuple[str, ...]:
        return tuple(stream_url([symbol]) for symbol in self.symbols)

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "collector_version": BBO_LIVE_VERSION,
            "symbols": list(self.symbols),
            "streams": list(self.urls),
            "store_path": self.store_path,
            "venue": self.venue,
            "arrival_semantics": self.arrival_semantics,
            "max_staleness_ms": self.max_staleness_ms,
        "requires_api_secret": False,
        "authorized": self.authorized,
        "execution_path_capture": EXECUTION_PATH_CAPTURE_STATUS,
        "policy": dict(BBO_POLICY),
    }


def deployment_plan(
    *,
    symbols: Sequence[str] = DEFAULT_SYMBOLS,
    store_path: str | Path = DEFAULT_BBO_DB,
) -> BboDeploymentPlan:
    return BboDeploymentPlan(
        symbols=tuple(str(item).replace("/", "").upper() for item in symbols),
        store_path=str(store_path),
    )


def store_health(
    *,
    symbols: Sequence[str] = DEFAULT_SYMBOLS,
    store_path: str | Path = DEFAULT_BBO_DB,
) -> dict[str, Any]:
    """Observation counts and coverage per symbol (never opens a missing file)."""
    path = Path(store_path)
    if not path.is_file():
        return {
            "version": BBO_DEPLOYMENT_VERSION,
            "status": "UNAVAILABLE",
            "store_path": str(path),
            "observations": 0,
            "symbols": {},
            "reasons": ["BBO_STORE_MISSING"],
        }
    store = ArrivalBboStore(path)
    per_symbol = {
        str(symbol).replace("/", "").upper(): store.coverage(
            symbol=str(symbol).replace("/", "").upper(), venue=VENUE
        )
        for symbol in symbols
    }
    coverage = historical_bbo_coverage_status(store)
    return {
        "version": BBO_DEPLOYMENT_VERSION,
        "status": coverage.get("status", "UNAVAILABLE"),
        "store_path": str(path),
        "observations": store.count(),
        "coverage": coverage,
        "symbols": per_symbol,
        "reasons": [],
    }


def dry_run(
    *,
    symbols: Sequence[str] = DEFAULT_SYMBOLS,
    store_path: str | Path = DEFAULT_BBO_DB,
) -> dict[str, Any]:
    """Validate the deployment package without connecting to the venue."""
    plan = deployment_plan(symbols=symbols, store_path=store_path)
    return {
        "version": BBO_DEPLOYMENT_VERSION,
        "ok": True,
        "capture_started": False,
        "network_connected": False,
        "plan": plan.to_payload(),
        "store_health": store_health(symbols=plan.symbols, store_path=plan.store_path),
        "live_status": bbo_live_status(),
        "blocker": None if BBO_CAPTURE_AUTHORIZED else REASON_CAPTURE_NOT_AUTHORIZED,
        "next_gate": (
            None
            if BBO_CAPTURE_AUTHORIZED
            else (
                "Human Gate: authorize the continuous arrival-BBO capture source"
                " (windows and clock semantics) before any capture is started"
            )
        ),
    }


async def run_bounded_capture(
    *,
    symbols: Sequence[str] = DEFAULT_SYMBOLS,
    store_path: str | Path = DEFAULT_BBO_DB,
    max_seconds: float = 15.0,
    max_messages: int = 5000,
    capture_id_prefix: str = "arrival-bbo",
    connector: Any | None = None,
    receive_clock: Any | None = None,
    stop_event: Any | None = None,
) -> dict[str, Any]:
    """One bounded capture session per symbol - refused while the Gate is closed.

    Reuses the existing B3 capture loop unchanged (local-receive arrival clock,
    append-only store, gap/reconnect counters). ``connector`` stays injectable so
    the runner can be exercised offline without a socket.

    ``stop_event`` ends the session as soon as the caller's round-trip is complete
    (the same window then covers entry AND exit); ``max_seconds`` remains the hard
    upper bound.  Freshness semantics are untouched: the B3 authority clock stays
    ``local_receive_time`` and the 1000 ms staleness rule is unchanged.
    """
    require_capture_authorized()
    store = ArrivalBboStore(Path(store_path))
    reports: list[dict[str, Any]] = []
    for symbol in symbols:
        canonical = str(symbol).replace("/", "").upper()
        collector = ArrivalBboCollector(
            store=store,
            symbol=canonical,
            capture_id=f"{capture_id_prefix}-{canonical}",
            real_stream=True,
        )
        report = await capture_book_ticker_bounded(
            collector=collector,
            max_seconds=max_seconds,
            max_messages=max_messages,
            connector=connector,
            receive_clock=receive_clock,
            stop_event=stop_event,
        )
        reports.append(report.to_payload())
    return {
        "version": BBO_DEPLOYMENT_VERSION,
        "store_path": str(store_path),
        "observations": store.count(),
        "captures": reports,
    }
