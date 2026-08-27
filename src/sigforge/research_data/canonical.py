"""Canonical research dataset construction and validation (r3-compatible).

Produces the layout consumed by the existing H-XSEC research loader contract:
    {SYM}USDT-klines-4h.csv          (timestamp,open,high,low,close,volume)
    funding/{SYM}USDT.csv            (funding_time_ms,timestamp_utc,funding_rate)
    manifest.json + fingerprint.txt  (SHA-256 of sort-keys manifest JSON)

`data/r3_window` is never written; the dest guard rejects it.
"""

from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from sigforge.layer1_data.models import OHLCVBar

from .errors import CryptoHFTDataError, MissingDataError

SYMBOLS_19 = [
    "ADA", "APT", "ARB", "ATOM", "AVAX", "BCH", "BNB", "BTC", "DOGE", "DOT",
    "ETH", "LINK", "LTC", "NEAR", "OP", "SOL", "SUI", "UNI", "XRP",
]

CANONICAL_INTERVAL_MS = 14_400_000  # 4h
FUNDING_INTERVAL_MS = 28_800_000  # 8h
FUNDING_BAR_HOURS = (0, 8, 16)
FROZEN_R3_FINGERPRINT = "1a2d41e47d4a3a3233aa0b282093cd5d89f3ebf3605219c1d29e3d811cfb1822"
R3_ROOT = Path("data/r3_window")

_UTC = _dt.timezone.utc


def extract_funding_rows(
    frame: pd.DataFrame,
    boundary_ms: int,
    funding_interval_ms: int = FUNDING_INTERVAL_MS,
) -> tuple[int, float]:
    """Extract one (boundary_ms, funding_rate) row from a mark_price hour frame.

    The rate in effect after ``boundary_ms`` is carried by rows whose
    ``next_funding_time == boundary_ms + 8h``; the last such row is kept.
    Fail-closed when absent or non-finite.
    """
    if frame is None or frame.empty:
        raise MissingDataError(f"empty mark_price frame for boundary {boundary_ms}")
    if "next_funding_time" not in frame.columns or "funding_rate" not in frame.columns:
        raise CryptoHFTDataError(
            f"mark_price frame missing funding columns for boundary {boundary_ms}"
        )
    target = boundary_ms + funding_interval_ms
    matched = frame[frame["next_funding_time"].astype("int64") == target]
    if matched.empty:
        raise MissingDataError(
            f"no funding row with next_funding_time={target} for boundary {boundary_ms}"
        )
    rate = float(pd.to_numeric(matched["funding_rate"], errors="coerce").iloc[-1])
    if not np.isfinite(rate):
        raise MissingDataError(f"non-finite funding rate at boundary {boundary_ms}")
    return boundary_ms, rate


def build_common_grid(
    bars_by_symbol: Mapping[str, Sequence[OHLCVBar]],
    symbols: Sequence[str] = SYMBOLS_19,
) -> tuple[list[int], dict[str, list[OHLCVBar]]]:
    """Intersection grid across symbols (same semantics as r3)."""
    grid: Optional[set[int]] = None
    for symbol in symbols:
        ts = {b.timestamp for b in bars_by_symbol[symbol]}
        grid = ts if grid is None else (grid & ts)
    assert grid is not None
    ordered = sorted(grid)
    grid_set = set(ordered)
    aligned: dict[str, list[OHLCVBar]] = {}
    for symbol in symbols:
        aligned[symbol] = [b for b in bars_by_symbol[symbol] if b.timestamp in grid_set]
    return ordered, aligned


def align_funding(
    bars: Sequence[OHLCVBar],
    funding_rows: Sequence[tuple[int, float]],
) -> list[float | None]:
    """Latest funding rate with ts <= bar timestamp (r3 semantics)."""
    out: list[float | None] = []
    idx = 0
    rows = sorted(funding_rows, key=lambda r: r[0])
    for bar in bars:
        while idx + 1 < len(rows) and rows[idx + 1][0] <= bar.timestamp:
            idx += 1
        if rows and rows[idx][0] <= bar.timestamp:
            out.append(rows[idx][1])
        else:
            out.append(None)
    return out


def canonical_manifest(
    *,
    dataset_name: str,
    timeframe: str,
    bars_by_symbol: Mapping[str, Sequence[OHLCVBar]],
    funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]],
    kline_paths: Mapping[str, Path],
    funding_paths: Mapping[str, Path],
    source: Mapping[str, Any],
    symbols: Sequence[str] = SYMBOLS_19,
    integrity: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """Build the canonical manifest (frozen shape + source metadata)."""
    manifest: dict[str, Any] = {
        "dataset": dataset_name,
        "timeframe": timeframe,
        "symbols": {},
        "funding": {},
        "source": dict(source),
    }
    if integrity is not None:
        manifest["integrity"] = json.loads(json.dumps(dict(integrity)))
    for symbol in symbols:
        exchange = f"{symbol}USDT"
        bars = bars_by_symbol[symbol]
        manifest["symbols"][exchange] = {
            "rows": len(bars),
            "first_ts_ms": bars[0].timestamp if bars else None,
            "last_ts_ms": bars[-1].timestamp if bars else None,
            "sha256": hashlib.sha256(kline_paths[symbol].read_bytes()).hexdigest(),
        }
        manifest["funding"][exchange] = {
            "rows": len(funding_by_symbol[symbol]),
            "sha256": hashlib.sha256(funding_paths[symbol].read_bytes()).hexdigest(),
        }
    return manifest


def fingerprint_of(manifest: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(manifest, sort_keys=True).encode("utf-8")
    ).hexdigest()


def build_dataset_integrity(
    *,
    requested_start_ms: int,
    requested_end_ms: int,
    grid: Sequence[int],
    bars_by_symbol: Mapping[str, Sequence[OHLCVBar]],
    funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]],
    funding_object_keys: Optional[Mapping[str, Sequence[str]]] = None,
    symbols: Sequence[str] = SYMBOLS_19,
) -> dict[str, Any]:
    """Build deterministic integrity metadata (no wall-clock fields)."""
    grid_list = sorted(grid)
    required_ts = list(
        range(requested_start_ms, requested_end_ms + 1, FUNDING_INTERVAL_MS)
    )
    symbol_meta: dict[str, Any] = {}
    funding_meta: dict[str, Any] = {}
    for symbol in symbols:
        exchange = f"{symbol}USDT"
        bars = bars_by_symbol[symbol]
        ts = [b.timestamp for b in bars]
        rows = sorted(funding_by_symbol[symbol], key=lambda r: r[0])
        fts = [r[0] for r in rows]
        candle_gaps = sum(a + CANONICAL_INTERVAL_MS != b for a, b in zip(ts, ts[1:]))
        candles = {
            "rows": len(ts),
            "duplicates": len(ts) - len(set(ts)),
            "gaps": candle_gaps,
            "missing_common_grid_bars": len(set(grid_list) - set(ts)),
        }
        objects = (
            list(dict.fromkeys(funding_object_keys.get(exchange, [])))
            if funding_object_keys is not None
            else None
        )
        missing_source_objects = None if objects is None else len(set(required_ts)) - len(objects)
        funding = {
            "rows": len(rows),
            "duplicates": len(fts) - len(set(fts)),
            "boundary_grid_violations": sum(
                t % FUNDING_INTERVAL_MS != 0
                or ((t // 3_600_000) % 24) not in FUNDING_BAR_HOURS
                for t in fts
            ),
            "missing_boundary_count": len(set(required_ts) - set(fts)),
            "missing_source_object_count": missing_source_objects,
            "source_objects": objects,
        }
        symbol_meta[exchange] = candles
        funding_meta[exchange] = funding
    return {
        "requested_window_start_ms": requested_start_ms,
        "requested_window_end_ms": requested_end_ms,
        "actual_grid_first_ms": grid_list[0] if grid_list else None,
        "actual_grid_last_ms": grid_list[-1] if grid_list else None,
        "common_grid_bars": len(grid_list),
        "symbols": symbol_meta,
        "funding": funding_meta,
    }


def validate_canonical(
    *,
    grid: Sequence[int],
    bars_by_symbol: Mapping[str, Sequence[OHLCVBar]],
    funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]],
    symbols: Sequence[str] = SYMBOLS_19,
    expected_start_ms: Optional[int] = None,
    expected_end_ms: Optional[int] = None,
) -> list[str]:
    """Return all validation errors; empty list means valid (fail-closed)."""
    errors: list[str] = []
    grid_set = set(grid)
    if not grid:
        return ["common grid is empty"]
    if any(g % CANONICAL_INTERVAL_MS != 0 for g in grid):
        errors.append("grid contains non-4h-aligned timestamps")
    first_grid, last_grid = grid[0], grid[-1]
    if expected_start_ms is not None and first_grid != expected_start_ms:
        errors.append(f"actual grid start {first_grid} != requested {expected_start_ms}")
    if expected_end_ms is not None and last_grid != expected_end_ms:
        errors.append(f"actual grid end {last_grid} != requested {expected_end_ms}")
    if len(grid) > 1 and any(
        b - a != CANONICAL_INTERVAL_MS for a, b in zip(grid, grid[1:])
    ):
        errors.append("common grid spacing != 4h")
    for symbol in symbols:
        bars = bars_by_symbol[symbol]
        ts = [b.timestamp for b in bars]
        if ts != sorted(ts) or len(set(ts)) != len(ts):
            errors.append(f"{symbol}: bars not strictly increasing/unique")
        missing = sorted(grid_set - set(ts))
        if missing:
            errors.append(f"{symbol}: missing {len(missing)} grid bars, e.g. {missing[:3]}")
        for b in bars:
            if not (b.open > 0 and b.high > 0 and b.low > 0 and b.close > 0):
                errors.append(f"{symbol}: nonpositive OHLCV at {b.timestamp}")
                break
            if not (b.high >= max(b.open, b.close) and b.low <= min(b.open, b.close)):
                errors.append(f"{symbol}: OHLC inconsistency at {b.timestamp}")
                break
            if b.volume < 0:
                errors.append(f"{symbol}: negative volume at {b.timestamp}")
                break
        funding = sorted(funding_by_symbol[symbol], key=lambda r: r[0])
        fts = [r[0] for r in funding]
        if fts != sorted(fts) or len(set(fts)) != len(fts):
            errors.append(f"{symbol}: funding boundaries not strictly increasing/unique")
        for ft in fts:
            if ft % FUNDING_INTERVAL_MS != 0 or ((ft // 3_600_000) % 24) not in FUNDING_BAR_HOURS:
                errors.append(f"{symbol}: funding boundary not on 8h UTC grid: {ft}")
        if any(not math.isfinite(rate) for _, rate in funding):
            errors.append(f"{symbol}: non-finite funding rate")
        start_funding = expected_start_ms if expected_start_ms is not None else grid[0]
        end_funding = expected_end_ms if expected_end_ms is not None else last_grid
        required_ts = set(range(start_funding, end_funding + 1, FUNDING_INTERVAL_MS))
        missing_boundaries = len(required_ts - {t for t in fts})
        if missing_boundaries:
            errors.append(
                f"{symbol}: missing {missing_boundaries} required 8h funding boundaries"
            )
        if funding and funding[0][0] > grid[0]:
            errors.append(f"{symbol}: first funding row after first bar")
        if any(r is None for r in align_funding(bars, funding)):
            errors.append(f"{symbol}: funding alignment missing for >=1 bar (fail-closed)")
    return errors


def r3_fingerprint_check(
    root: Path = R3_ROOT, symbols: Sequence[str] = SYMBOLS_19
) -> str:
    """Recompute the frozen r3 panel manifest fingerprint (regression guard)."""
    manifest: dict[str, Any] = {
        "dataset": "panel-19x4h-r3-window",
        "timeframe": "4h",
        "symbols": {},
        "funding": {},
    }
    for symbol in symbols:
        exchange = f"{symbol}USDT"
        path = root / f"{exchange}-klines-4h.csv"
        with path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        manifest["symbols"][exchange] = {
            "rows": len(rows),
            "first_ts_ms": int(rows[0]["timestamp"]),
            "last_ts_ms": int(rows[-1]["timestamp"]),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        fpath = root / "funding" / f"{exchange}.csv"
        with fpath.open(newline="", encoding="utf-8") as f:
            n = sum(1 for _ in f) - 1
        manifest["funding"][exchange] = {
            "rows": n,
            "sha256": hashlib.sha256(fpath.read_bytes()).hexdigest(),
        }
    return fingerprint_of(manifest)


def bars_from_frame(frame: pd.DataFrame) -> list[OHLCVBar]:
    """Convert a source candle frame to canonical OHLCVBar rows."""
    bars: list[OHLCVBar] = []
    for _, row in frame.iterrows():
        bars.append(
            OHLCVBar(
                timestamp=int(row["open_time"]),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row["base_volume"]),
            )
        )
    return bars


def write_canonical_dataset(
    dest: Path,
    *,
    grid: Sequence[int],
    bars_by_symbol: Mapping[str, Sequence[OHLCVBar]],
    funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]],
    source: Mapping[str, Any],
    dataset_name: str = "panel-19x4h-cryptohftdata-window",
    timeframe: str = "4h",
    symbols: Sequence[str] = SYMBOLS_19,
    expected_start_ms: Optional[int] = None,
    expected_end_ms: Optional[int] = None,
    integrity: Optional[Mapping[str, Any]] = None,
    runtime_metadata: Optional[Mapping[str, Any]] = None,
    force: bool = False,
) -> str:
    """Write canonical CSVs + manifest.json + fingerprint.txt; return fingerprint.

    Fail-closed: any validation error prevents writing manifest/fingerprint.
    The destination must not be inside data/r3_window.
    """
    dest = dest.resolve()
    r3 = R3_ROOT.resolve()
    if dest == r3 or r3 in dest.parents:
        raise CryptoHFTDataError(f"refusing to write canonical dataset into r3 root: {dest}")
    if (dest / "manifest.json").exists() and not force:
        raise CryptoHFTDataError(
            f"destination already contains a canonical dataset "
            f"(use --force-rebuild to overwrite): {dest}"
        )

    errors = validate_canonical(
        grid=grid,
        bars_by_symbol=bars_by_symbol,
        funding_by_symbol=funding_by_symbol,
        symbols=symbols,
        expected_start_ms=expected_start_ms,
        expected_end_ms=expected_end_ms,
    )
    if errors:
        raise CryptoHFTDataError("canonical validation failed:\n" + "\n".join(errors[:20]))

    funding_dir = dest / "funding"
    funding_dir.mkdir(parents=True, exist_ok=True)
    kline_paths: dict[str, Path] = {}
    funding_paths: dict[str, Path] = {}
    for symbol in symbols:
        exchange = f"{symbol}USDT"
        kpath = dest / f"{exchange}-klines-4h.csv"
        with kpath.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
            for b in bars_by_symbol[symbol]:
                writer.writerow([b.timestamp, b.open, b.high, b.low, b.close, b.volume])
        kline_paths[symbol] = kpath
        fpath = funding_dir / f"{exchange}.csv"
        with fpath.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["funding_time_ms", "timestamp_utc", "funding_rate"])
            for ts_ms, rate in sorted(funding_by_symbol[symbol], key=lambda r: r[0]):
                iso = _dt.datetime.fromtimestamp(ts_ms / 1000, tz=_UTC).isoformat()
                writer.writerow([ts_ms, iso, rate])
        funding_paths[symbol] = fpath

    manifest = canonical_manifest(
        dataset_name=dataset_name,
        timeframe=timeframe,
        bars_by_symbol=bars_by_symbol,
        funding_by_symbol=funding_by_symbol,
        kline_paths=kline_paths,
        funding_paths=funding_paths,
        source=source,
        symbols=symbols,
        integrity=integrity,
    )
    manifest["source"]["common_grid_bars"] = len(grid)
    # Wall-clock/runtime metadata is audit-only and must never change the
    # deterministic dataset fingerprint across rebuilds from identical data.
    runtime = dict(runtime_metadata) if runtime_metadata else None
    stable_manifest = dict(manifest)
    fingerprint = fingerprint_of(stable_manifest)
    if runtime:
        if "runtime" in manifest:
            raise CryptoHFTDataError("manifest already contains runtime metadata")
        manifest["runtime"] = json.loads(json.dumps(runtime))
    (dest / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    (dest / "fingerprint.txt").write_text(fingerprint + "\n", encoding="utf-8")
    return fingerprint
