"""Canonical OHLCV fingerprint for one single-contract research run.

``source_slice_sha256`` hashes the loaded rows. ``research_series_sha256`` hashes
the series that actually reaches the research clock after strict resampling.
Indicator timeframes consumed by the strategy are hashed separately in ``series``.
These hashes are research inputs. Trades, partial fills, and PnL stay linked by
``identity`` and are not folded into the OHLCV digest.
"""
from __future__ import annotations

import hashlib
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.indicators.bar_integrity import AVAILABILITY_ASSUMED_AT_THEORETICAL_CLOSE

OHLCV_CANONICAL_V1 = "OHLCV_CANONICAL_V1"
PHASE2_RESEARCH_CLOCK = "phase2_single_contract"
PHASE2_ADMITTED_INDICATORS = frozenset({"price", "sma", "ema", "atr"})


def ohlcv_canonical_sha256(
    ts: np.ndarray,
    open_: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    volume: np.ndarray,
) -> str:
    """SHA256 of ``OHLCV_CANONICAL_V1``: time-sorted, little-endian, fixed field order."""
    stamps = np.asarray(ts, dtype=np.int64)
    columns = [
        np.asarray(open_, dtype=np.float64),
        np.asarray(high, dtype=np.float64),
        np.asarray(low, dtype=np.float64),
        np.asarray(close, dtype=np.float64),
        np.asarray(volume, dtype=np.float64),
    ]
    width = int(stamps.shape[0])
    if stamps.ndim != 1 or any(col.ndim != 1 or col.shape[0] != width for col in columns):
        raise ValueError("OHLCV columns must be one-dimensional and the same length")
    if any(not np.all(np.isfinite(col)) for col in columns):
        raise ValueError("NON_FINITE OHLCV value")
    order = np.argsort(stamps, kind="mergesort")
    stamps = np.asarray(stamps[order], dtype="<i8")
    if stamps.shape[0] > 1 and np.any(np.diff(stamps) == 0):
        raise ValueError("DUPLICATE open time")
    payload = bytearray(stamps.tobytes())
    for col in columns:
        payload.extend(np.asarray(col[order], dtype="<f8").tobytes())
    return hashlib.sha256(payload).hexdigest()


def git_head() -> str | None:
    try:
        raw = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = raw.decode().strip()
    return text or None


def file_sha256(path: Path | None) -> str | None:
    if path is None or not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _series_row(
    *,
    role: str,
    timeframe_minutes: int,
    ts: np.ndarray,
    open_: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    volume: np.ndarray,
    aliases: Sequence[str] = (),
) -> dict[str, Any]:
    return {
        "role": role,
        "timeframe_minutes": int(timeframe_minutes),
        "rows": int(len(ts)),
        "aliases": [str(alias) for alias in aliases],
        "sha256": ohlcv_canonical_sha256(ts, open_, high, low, close, volume),
    }


def replay_identity(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Data and config identity. Derived trades and PnL are intentionally absent."""
    identity = dict(manifest.get("identity") or {})
    origin = dict(manifest.get("origin") or {})
    return {
        "fingerprint_algorithm": manifest.get("fingerprint_algorithm"),
        "source_slice_sha256": manifest.get("source_slice_sha256"),
        "research_series_sha256": manifest.get("research_series_sha256"),
        "series": [
            (row.get("role"), row.get("timeframe_minutes"), row.get("sha256"))
            for row in manifest.get("series") or []
        ],
        "spec_sha256": identity.get("spec_sha256"),
        "research_clock": identity.get("research_clock"),
        "store_sha256": origin.get("store_sha256"),
    }


def build_input_manifest(
    *,
    source_ts: np.ndarray,
    source_open: np.ndarray,
    source_high: np.ndarray,
    source_low: np.ndarray,
    source_close: np.ndarray,
    source_volume: np.ndarray,
    research_ts: np.ndarray,
    research_open: np.ndarray,
    research_high: np.ndarray,
    research_low: np.ndarray,
    research_close: np.ndarray,
    research_volume: np.ndarray,
    symbol: str,
    source_timeframe_minutes: int,
    exec_timeframe_minutes: int,
    start: str,
    end: str,
    buckets: dict[str, int],
    dropped_incomplete: int,
    commission_bps: float,
    slippage_ticks: float,
    store_path: str | None = None,
    store_sha256: str | None = None,
    record_id: str | None = None,
    spec_sha256: str | None = None,
    research_clock: str | None = None,
    bar_source: str | None = None,
    series_override: bool = False,
    indicator_series: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    source_row = _series_row(
        role="source",
        timeframe_minutes=source_timeframe_minutes,
        ts=source_ts,
        open_=source_open,
        high=source_high,
        low=source_low,
        close=source_close,
        volume=source_volume,
    )
    execution_row = _series_row(
        role="execution",
        timeframe_minutes=exec_timeframe_minutes,
        ts=research_ts,
        open_=research_open,
        high=research_high,
        low=research_low,
        close=research_close,
        volume=research_volume,
    )
    series = [source_row, execution_row]
    seen = {int(source_timeframe_minutes), int(exec_timeframe_minutes)}
    for item in indicator_series:
        tf = int(item["timeframe_minutes"])
        if tf in seen:
            continue
        seen.add(tf)
        series.append(
            _series_row(
                role="indicator",
                timeframe_minutes=tf,
                ts=item["ts"],
                open_=item["open"],
                high=item["high"],
                low=item["low"],
                close=item["close"],
                volume=item["volume"],
                aliases=tuple(item.get("aliases") or ()),
            )
        )
    return {
        "fingerprint_algorithm": OHLCV_CANONICAL_V1,
        "fact_class": "RESEARCH_INPUT",
        "git_head": git_head(),
        "store_path": store_path,
        "store_sha256": store_sha256,
        "source_slice_sha256": source_row["sha256"],
        "research_series_sha256": execution_row["sha256"],
        "series": series,
        "rows_read": int(len(source_ts)),
        "research_rows": int(len(research_ts)),
        "symbol": symbol,
        "source_timeframe_minutes": int(source_timeframe_minutes),
        "exec_timeframe_minutes": int(exec_timeframe_minutes),
        "start": start,
        "end": end,
        "universe_id": f"single_contract:{symbol}",
        "availability": AVAILABILITY_ASSUMED_AT_THEORETICAL_CLOSE,
        "bar_integrity": {**dict(buckets), "dropped_incomplete": int(dropped_incomplete)},
        "identity": {
            "record_id": record_id,
            "spec_sha256": spec_sha256,
            "research_clock": research_clock,
        },
        "origin": {
            "bar_source": bar_source,
            "source_timeframe_minutes": int(source_timeframe_minutes),
            "store_path": store_path,
            "store_sha256": store_sha256,
            "series_override": bool(series_override),
        },
        "facts": {
            "hashed_research_inputs": ["source_ohlcv", "execution_ohlcv", "consumed_indicator_ohlcv"],
            "linked_not_hashed": ["record_id", "spec_sha256", "research_clock", "store_sha256", "git_head"],
            "derived_not_hashed": ["trades", "partial_fills", "total_net_pnl", "equity_curve", "unrealized_pnl"],
        },
        "costs": {
            "commission": "MODELED_AS_SPECIFIED",
            "slippage_ticks": "MODELED_AS_SPECIFIED",
            "commission_bps": float(commission_bps),
            "slippage_ticks_value": float(slippage_ticks),
            "funding": "NOT_MODELED",
            "spread": "NOT_MODELED",
            "impact": "NOT_MODELED",
            "venue_partial_fills": "NOT_MODELED",
        },
    }
