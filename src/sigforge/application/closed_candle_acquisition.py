"""H03 closed-candle acquisition — the LOCKED H1-H8 semantics.

    H1 SYNTACTIC CLOSED   close_time = open_time + timeframe_duration
    H2 INCLUSIVE          closed iff close_time <= observed_at
    H3 VENUE SERVER TIME  observed_at comes from the venue; failure is FATAL
                          (there is deliberately no local-clock fallback)
    H4 acquisition manifest, referenced by DatasetTruth.acquisition_manifest_ref
    H5 explicit [start, end) window (never "latest N")
    H6 per ResearchRequirement (required_closed_candles = true)
    H7 exact requirement_id selection (req-h03-direct-v2)
    H8 acquisition metadata recorded; ReplayManifest authority untouched

Identity rule: observed_at is provenance (HOW/WHEN/WHY) and never identity
(WHAT). DatasetIdentity keeps hashing exactly the produced bytes.

This module makes NO order, NO demo/mainnet/testnet call, and never re-acquires
data at replay time.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from sigforge.application.canonical_research_entry import (
    ResearchIntent,
    build_entry_run,
    persist_dataset,
)
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.application.research_market import (
    manifest_market_type_for as _acq_market_type,
    provider_for as _acq_provider,
    resolve_market as _acq_resolve_market,
    venue_for as _acq_venue,
)
from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource

CLOSED_CANDLE_POLICY = "SYNTACTIC_INCLUSIVE"
CLOSED_CANDLE_POLICY_VERSION = "closed-candle-syntactic-inclusive-v1"
WINDOW_SEMANTICS = "HALF_OPEN_START_INCLUSIVE_END_EXCLUSIVE"
CLOCK_SEMANTICS = "venue-ms-utc"
NORMALIZATION_VERSION = "none-raw-klines-v1"
ACQUISITION_MANIFEST_VERSION = "h03-acquisition-manifest-v1"
PRODUCER_REF = "sigforge.application.closed_candle_acquisition"

#: timeframe -> duration in ms. (The repo has two partial maps elsewhere:
#: `canonical_research_entry._TIMEFRAME_MS` covers 1h/4h/1d and
#: `experiments.data_adapter.INTERVAL_MS_BY_TIMEFRAME` covers 5m only; neither is
#: reused here to avoid changing another plane's semantics.)
TIMEFRAME_MS: dict[str, int] = {
    "5m": 300_000,
    "15m": 900_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
}
PAGE_LIMIT = 1000  # venue page cap; pagination is used when the window exceeds it


class ClosedCandleAcquisitionError(RuntimeError):
    """Fail-closed acquisition error (machine-readable reason)."""


def timeframe_ms(timeframe: str) -> int:
    try:
        return TIMEFRAME_MS[timeframe]
    except KeyError as exc:
        raise ClosedCandleAcquisitionError(
            f"TIMEFRAME_UNSUPPORTED:{timeframe}"
        ) from exc


def ms_to_iso(ms: int) -> str:
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat()


def floor_hour_ms(ms: int) -> int:
    """Largest hour boundary <= ms (venue-ms-utc, no local-clock arithmetic)."""
    return (int(ms) // 3_600_000) * 3_600_000


def close_time_ms(open_ms: int, *, timeframe: str) -> int:
    """H1: derived interval closure (the data carries open time only)."""
    return int(open_ms) + timeframe_ms(timeframe)


def is_closed(open_ms: int, *, timeframe: str, observed_at_ms: int) -> bool:
    """H1 + H2: syntactic closure with the inclusive boundary."""
    return close_time_ms(open_ms, timeframe=timeframe) <= int(observed_at_ms)


def filter_closed_window(
    bars: Sequence[dict[str, Any]],
    *,
    timeframe: str,
    start_ms: int,
    end_ms: int,
    observed_at_ms: int,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Keep only bars inside [start, end) that are closed at observed_at."""
    accepted: list[dict[str, Any]] = []
    out_of_window = 0
    unclosed = 0
    for bar in bars:
        ts = int(bar["timestamp"])
        if ts < start_ms or ts >= end_ms:
            out_of_window += 1
            continue
        if not is_closed(ts, timeframe=timeframe, observed_at_ms=observed_at_ms):
            unclosed += 1
            continue
        accepted.append(bar)
    accepted.sort(key=lambda item: int(item["timestamp"]))
    return accepted, {
        "excluded_out_of_window": out_of_window,
        "excluded_unclosed_tail": unclosed,
    }


def verify_window(
    bars: Sequence[dict[str, Any]],
    *,
    timeframe: str,
    start_ms: int,
    end_ms: int,
    observed_at_ms: int,
) -> dict[str, Any]:
    """Fail-closed window/dataset verification (T9, T10, T11, T12, T13)."""
    if not bars:
        raise ClosedCandleAcquisitionError("ACQUISITION_NO_ACCEPTED_BARS")
    stamps = [int(bar["timestamp"]) for bar in bars]
    if len(set(stamps)) != len(stamps):
        raise ClosedCandleAcquisitionError("ACQUISITION_DUPLICATE_TIMESTAMPS")
    if any(later <= earlier for earlier, later in zip(stamps, stamps[1:])):
        raise ClosedCandleAcquisitionError("ACQUISITION_NOT_STRICTLY_ORDERED")
    if stamps[0] < start_ms or stamps[-1] >= end_ms:
        raise ClosedCandleAcquisitionError("ACQUISITION_OUTSIDE_REQUESTED_WINDOW")
    for ts in stamps:
        if not is_closed(ts, timeframe=timeframe, observed_at_ms=observed_at_ms):
            raise ClosedCandleAcquisitionError("ACQUISITION_UNCLOSED_BAR_PRESENT")
    step = timeframe_ms(timeframe)
    gaps = sum(
        max(0, (later - earlier) // step - 1)
        for earlier, later in zip(stamps, stamps[1:])
    )
    return {
        "accepted_bars": len(stamps),
        "first_accepted_ts_ms": stamps[0],
        "last_accepted_ts_ms": stamps[-1],
        "last_accepted_close_time_ms": close_time_ms(
            stamps[-1], timeframe=timeframe
        ),
        "missing_intervals": gaps,
    }


async def fetch_window(
    source: CcxtOHLCVSource,
    *,
    symbol: str,
    timeframe: str,
    start_ms: int,
    end_ms: int,
    page_limit: int = PAGE_LIMIT,
) -> list[dict[str, Any]]:
    """Paginate the venue until the explicit [start, end) window is covered."""
    if end_ms <= start_ms:
        raise ClosedCandleAcquisitionError("ACQUISITION_WINDOW_INVALID")
    step = timeframe_ms(timeframe)
    collected: dict[int, dict[str, Any]] = {}
    cursor = int(start_ms)
    while cursor < end_ms:
        page = await source.fetch(
            DataQuery(
                symbol=symbol,
                kind=DataKind.OHLCV,
                timeframe=timeframe,
                limit=page_limit,
                since=cursor,
            )
        )
        if not page:
            break
        page_stamps = [int(bar["timestamp"]) for bar in page]
        for bar in page:
            ts = int(bar["timestamp"])
            if start_ms <= ts < end_ms:
                collected.setdefault(ts, bar)
        last_ts = max(page_stamps)
        if last_ts + step >= end_ms:
            break
        next_cursor = last_ts + step
        if next_cursor <= cursor:  # no forward progress -> stop (fail-safe)
            break
        cursor = next_cursor
    return [collected[key] for key in sorted(collected)]


async def acquire_closed_candle_window(
    *,
    source: CcxtOHLCVSource,
    symbol: str,
    timeframe: str,
    start_ms: int,
    end_ms: int,
    started_at_ms: int | None = None,
    market: Any | None = None,
) -> dict[str, Any]:
    """Venue time -> paginated fetch -> closed-candle filter -> verified window."""
    observed_at_ms = await source.fetch_server_time_ms()  # H3, fail closed
    if started_at_ms is None:
        started_at_ms = observed_at_ms
    raw = await fetch_window(
        source,
        symbol=symbol,
        timeframe=timeframe,
        start_ms=start_ms,
        end_ms=end_ms,
    )
    accepted, exclusions = filter_closed_window(
        raw,
        timeframe=timeframe,
        start_ms=start_ms,
        end_ms=end_ms,
        observed_at_ms=observed_at_ms,
    )
    facts = verify_window(
        accepted,
        timeframe=timeframe,
        start_ms=start_ms,
        end_ms=end_ms,
        observed_at_ms=observed_at_ms,
    )
    completed_at_ms = await source.fetch_server_time_ms()
    return {
        "bars": accepted,
        "exclusions": exclusions,
        "observed_at_ms": observed_at_ms,
        "started_at_ms": started_at_ms,
        "completed_at_ms": completed_at_ms,
        "requested_start_ms": int(start_ms),
        "requested_end_ms": int(end_ms),
        "raw_bars": len(raw),
        "market": _acq_resolve_market(market, source=source, default="spot"),
        "acquisition_manifest": build_acquisition_manifest(
            symbol=symbol,
            timeframe=timeframe,
            start_ms=int(start_ms),
            end_ms=int(end_ms),
            observed_at_ms=observed_at_ms,
            started_at_ms=started_at_ms,
            completed_at_ms=completed_at_ms,
            raw_bars=len(raw),
            exclusions=exclusions,
            facts=facts,
            source_id=getattr(source, "source_id", ""),
            market=_acq_resolve_market(market, source=source, default="spot"),
        ),
        **facts,
    }


def build_acquisition_manifest(
    *,
    symbol: str,
    timeframe: str,
    start_ms: int,
    end_ms: int,
    observed_at_ms: int,
    started_at_ms: int,
    completed_at_ms: int,
    raw_bars: int,
    exclusions: dict[str, int],
    facts: dict[str, Any],
    source_id: str,
    market: Any | None = None,
) -> dict[str, Any]:
    """H4/H8: the acquisition record (provenance, never identity)."""
    return {
        "manifest_version": ACQUISITION_MANIFEST_VERSION,
        "producer": PRODUCER_REF,
        "source": source_id,
        "provider": _acq_provider(_acq_resolve_market(market, default="spot")),
        "venue": _acq_venue(_acq_resolve_market(market, default="spot")),
        "market_type": _acq_market_type(_acq_resolve_market(market, default="spot")),
        "market": _acq_resolve_market(market, default="spot"),
        "symbol": symbol,
        "timeframe": timeframe,
        "requested_start_ms": int(start_ms),
        "requested_end_ms": int(end_ms),
        "requested_start_utc": ms_to_iso(start_ms),
        "requested_end_utc": ms_to_iso(end_ms),
        "window_semantics": WINDOW_SEMANTICS,
        "acquisition_started_at_utc": ms_to_iso(started_at_ms),
        "acquisition_completed_at_utc": ms_to_iso(completed_at_ms),
        "observed_at_ms": int(observed_at_ms),
        "observed_at_utc": ms_to_iso(observed_at_ms),
        "observed_at_semantics": "VENUE_SERVER_TIME",
        "closed_candle_policy": CLOSED_CANDLE_POLICY,
        "closed_candle_policy_version": CLOSED_CANDLE_POLICY_VERSION,
        "normalization_version": NORMALIZATION_VERSION,
        "clock_semantics": CLOCK_SEMANTICS,
        "raw_bars_fetched": int(raw_bars),
        "accepted_bars": int(facts["accepted_bars"]),
        "first_accepted_ts_ms": int(facts["first_accepted_ts_ms"]),
        "last_accepted_ts_ms": int(facts["last_accepted_ts_ms"]),
        "last_accepted_close_time_ms": int(facts["last_accepted_close_time_ms"]),
        "missing_intervals": int(facts["missing_intervals"]),
        "excluded_unclosed_tail": int(exclusions["excluded_unclosed_tail"]),
        "excluded_out_of_window": int(exclusions["excluded_out_of_window"]),
        "dataset_artifact": "dataset/bars.jsonl",
    }


async def run_closed_candle_acquisition(
    *,
    intent: ResearchIntent,
    start_ms: int,
    end_ms: int,
    requirements_path: Path | str,
    requirement_id: str,
    source: CcxtOHLCVSource | None = None,
    market: Any | None = None,
) -> dict[str, Any]:
    """Full H03 chain: acquisition -> dataset -> identity -> replay -> admission -> run.

    Uses the EXISTING canonical admission machinery (``build_entry_run`` ->
    ``produce_admission`` -> ``build_canonical_research_run``); it never builds a
    ``ResearchRun`` by hand and never bypasses admission.
    """
    if source is None and market is None:
        source = CcxtOHLCVSource(testnet=False, default_type="spot")
    elif source is None:
        from sigforge.application.research_market import make_ohlcv_source
        source = make_ohlcv_source(market, testnet=False)
    _run_market = _acq_resolve_market(market, source=source, default="spot")
    acquisition = await acquire_closed_candle_window(
        source=source,
        symbol=intent.symbol,
        timeframe=intent.timeframe,
        start_ms=start_ms,
        end_ms=end_ms,
        market=_run_market,
    )
    run_root = Path(intent.run_root)
    dataset = persist_dataset(
        acquisition["bars"],
        run_root=run_root,
        intent=intent,
        acquisition=acquisition["acquisition_manifest"],
        market=_run_market,
    )
    built = build_entry_run(
        dataset=dataset,
        run_root=run_root,
        intent=intent,
        bars=acquisition["bars"],
        provider_id=str(getattr(source, "source_id", "")),
        requirements_path=requirements_path,
        market=_run_market,
        requirement_id=requirement_id,
        closed_candle_policy=CLOSED_CANDLE_POLICY_VERSION,
    )
    return {**built, "acquisition": acquisition}
