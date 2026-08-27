"""Build the strictly bounded live CryptoHFTData E2E canonical dataset.

This thin orchestration program deliberately stays separate from the earlier
general builder script so pre-existing local working-tree changes remain
untouched. The window is fixed to the approved August E2E slice and every
funding settlement is downloaded from its exact hourly mark-price object.

Fingerprint inputs are stable; wall-clock evidence lives only in
``build_report.json`` and manifest ``runtime`` (excluded by the writer).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

import pandas as pd

from sigforge.research_data.canonical import (
    CANONICAL_INTERVAL_MS,
    FUNDING_INTERVAL_MS,
    SYMBOLS_19,
    bars_from_frame,
    build_common_grid,
    build_dataset_integrity,
    write_canonical_dataset,
)
from sigforge.research_data.cryptohftdata import (
    CANDLE_INTERVAL_MS,
    PINNED_SDK_VERSION,
    CryptoHFTDataSource,
)

START_DT = dt.datetime(2026, 8, 18, tzinfo=dt.timezone.utc)
END_DT = dt.datetime(2026, 8, 26, 20, tzinfo=dt.timezone.utc)
START_MS = int(START_DT.timestamp() * 1000)
END_MS = int(END_DT.timestamp() * 1000)
FUNDING_HOURS = (0, 8, 16)
EXCHANGES = [f"{s}USDT" for s in SYMBOLS_19]


def _iso(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, tz=dt.timezone.utc).isoformat()


def _file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _expected_boundaries(start_ms: int, end_ms: int) -> list[int]:
    return list(range(start_ms, end_ms + 1, FUNDING_INTERVAL_MS))


def _git_head() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()


def _validate_cached_candles(frame: pd.DataFrame, exchange: str) -> None:
    required = {"open_time", "open", "high", "low", "close", "base_volume"}
    if frame.empty or not required.issubset(frame.columns):
        raise SystemExit(f"{exchange}: invalid cached candle frame")
    ts = [int(v) for v in frame["open_time"].astype("int64")]
    if ts[0] != START_MS or ts[-1] != END_MS or any(
        b - a != CANDLE_INTERVAL_MS for a, b in zip(ts, ts[1:])
    ):
        raise SystemExit(f"{exchange}: cached candle bounds/spacing invalid")


def load_or_fetch_candles(
    source: CryptoHFTDataSource,
    exchange: str,
    *,
    raw_dir: Path,
) -> tuple[list, dict]:
    """Fetch/cache the exact-window candle frame and retain audit metadata."""
    cache = raw_dir / f"{exchange}-4h-{START_DT:%Y%m%d}-{END_DT:%Y%m%d}.parquet"
    sidecar = Path(str(cache) + ".audit.json")
    coverage = source.candle_coverage(exchange)
    if coverage.gap_count != 0:
        raise SystemExit(f"{exchange}: candle source manifest reports {coverage.gap_count} gaps")
    if cache.exists() and sidecar.exists():
        audit = json.loads(sidecar.read_text(encoding="utf-8"))
        if audit.get("parquet_sha256") != _file_sha(cache):
            raise SystemExit(f"{exchange}: cached candle checksum mismatch")
        frame = pd.read_parquet(cache)
        loaded_from_cache = True
    else:
        frame = source.fetch_candles(
            exchange,
            start_ms=START_MS,
            end_ms=END_MS,
            exchange="binance_futures",
            interval="4h",
        )
        cache.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(cache, index=False)
        loaded_from_cache = False
    _validate_cached_candles(frame, exchange)
    if not loaded_from_cache:
        audit = {
            "symbol": exchange,
            "source_method": "CryptoHFTDataClient.get_candles",
            "interval": "4h",
            "allow_partial": False,
            "partitions": coverage.partitions,
            "first": START_DT.isoformat(),
            "last": END_DT.isoformat(),
            "parquet_sha256": _file_sha(cache),
            "row_count": int(len(frame)),
        }
        sidecar.write_text(json.dumps(audit, indent=2, sort_keys=True), encoding="utf-8")
    else:
        audit["partitions"] = coverage.partitions
    bars = bars_from_frame(frame)
    metadata = {
        **audit,
        "raw_cache_name": cache.name,
        "manifest_gap_count": coverage.gap_count,
        "canonical_sha_input": "derived_only",
    }
    return bars, metadata


def load_or_fetch_funding_month(
    source: CryptoHFTDataSource,
    exchange: str,
    *,
    month: str,
    boundaries: list[int],
    raw_dir: Path,
) -> tuple[list[tuple[int, float]], dict[str, str]]:
    """Fetch exact boundary objects for one calendar month or validate cache."""
    cache = raw_dir / f"{exchange}-{month}.parquet"
    sidecar = Path(str(cache) + ".audit.json")
    audit = None
    if cache.exists() and sidecar.exists():
        audit = json.loads(sidecar.read_text(encoding="utf-8"))
        frame = pd.read_parquet(cache)
        cached_rows = [
            (int(row.funding_time_ms), float(row.funding_rate))
            for row in frame.itertuples(index=False)
        ]
        cached_ts = {t for t, _ in cached_rows}
        wanted_ts = {t for t in boundaries}
        known = {int(v["boundary_ms"]) for v in audit.get("rows", [])}
        if (
            audit.get("parquet_sha256") == _file_sha(cache)
            and wanted_ts.issubset(cached_ts)
            and wanted_ts.issubset(known)
        ):
            selected = {t: rate for t, rate in cached_rows if t in wanted_ts}
            objects = {
                int(v["boundary_ms"]): str(v["object_key"])
                for v in audit.get("rows", [])
                if int(v["boundary_ms"]) in wanted_ts
            }
            return [(t, selected[t]) for t in boundaries], objects

    rows: list[tuple[int, float]] = []
    objects_by_boundary: dict[int, str] = {}
    for boundary in boundaries:
        key, ts_ms, rate = source.fetch_funding_boundary(
            exchange, boundary_ms=boundary, exchange="binance_futures"
        )
        if ts_ms != boundary:
            raise SystemExit(f"{exchange}: extraction timestamp drift at {key}")
        rows.append((ts_ms, rate))
        objects_by_boundary[ts_ms] = key
    unique: dict[int, float] = {}
    for t, rate in rows:
        old = unique.setdefault(t, rate)
        if old != rate:
            raise SystemExit(f"{exchange}: conflicting funding rate at {t}")
    ordered = sorted(unique.items())
    frame = pd.DataFrame(ordered, columns=["funding_time_ms", "funding_rate"])
    cache.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(cache, index=False)
    audit = {
        "symbol": exchange,
        "month": month,
        "source_data_type": "mark_price",
        "settlement_hours_utc": list(FUNDING_HOURS),
        "rows": [
            {
                "boundary_ms": t,
                "boundary_utc": _iso(t),
                "object_key": objects_by_boundary[t],
                "funding_rate": rate,
            }
            for t, rate in ordered
        ],
        "parquet_sha256": _file_sha(cache),
    }
    sidecar.write_text(json.dumps(audit, indent=2, sort_keys=True), encoding="utf-8")
    return ordered, {t: objects_by_boundary[t] for t, _ in ordered}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", default="data/cryptohftdata_window")
    parser.add_argument("--transport", default="auto", choices=("auto", "api", "s3"))
    parser.add_argument("--force-rebuild", action="store_true")
    parser.add_argument("--api-key", default=None)
    args = parser.parse_args()

    started = time.time()
    root = Path(args.dest).resolve()
    forbidden = Path("data/r3_window").resolve()
    if root == forbidden or forbidden in root.parents:
        raise SystemExit("refusing to write into protected r3_window")
    if (root / "manifest.json").exists() and not args.force_rebuild:
        raise SystemExit("destination already published; use --force-rebuild")
    api_key = args.api_key if args.api_key is not None else os.environ.get("CRYPTOHFTDATA_API_KEY")
    source = CryptoHFTDataSource(api_key=api_key, transport=args.transport)
    print(f"window={START_DT.isoformat()}..{END_DT.isoformat()} exchanges={len(EXCHANGES)} transport={source.transport}")

    raw_candles = root / "raw" / "candles"
    raw_funding = root / "raw" / "funding"
    raw_candles.mkdir(parents=True, exist_ok=True)
    raw_funding.mkdir(parents=True, exist_ok=True)
    expected_boundaries = _expected_boundaries(START_MS, END_MS)
    by_month: dict[str, list[int]] = {}
    for boundary in expected_boundaries:
        day = dt.datetime.fromtimestamp(boundary / 1000, tz=dt.timezone.utc)
        by_month.setdefault(day.strftime("%Y-%m"), []).append(boundary)

    bars_by_symbol = {}
    funding_by_symbol = {}
    funding_keys_by_symbol = {}
    candle_audit_by_symbol = {}
    for symbol, exchange in zip(SYMBOLS_19, EXCHANGES):
        bars, candle_audit = load_or_fetch_candles(source, exchange, raw_dir=raw_candles)
        merged_funding: dict[int, float] = {}
        merged_keys: dict[str, int] = {}
        for month, boundaries in by_month.items():
            month_rows, month_objects = load_or_fetch_funding_month(
                source,
                exchange,
                month=month,
                boundaries=boundaries,
                raw_dir=raw_funding,
            )
            for boundary_ms, object_key in month_objects.items():
                prior = merged_keys.setdefault(boundary_ms, object_key)
                if prior != object_key:
                    raise SystemExit(f"{exchange}: conflicting source object at {boundary_ms}: {object_key}")
            for t, rate in month_rows:
                prior_rate = merged_funding.setdefault(t, rate)
                if prior_rate != rate:
                    raise SystemExit(f"{exchange}: cross-month funding conflict at {t}")
        funding_rows = sorted(merged_funding.items())
        if [t for t, _ in funding_rows] != expected_boundaries:
            raise SystemExit(f"{exchange}: funding coverage does not equal required boundary set")
        sorted_object_boundaries = sorted(merged_keys)
        if sorted_object_boundaries != expected_boundaries:
            raise SystemExit(
                f"{exchange}: source object coverage invalid; "
                f"expected={len(expected_boundaries)} actual={len(sorted_object_boundaries)} "
                f"missing={sorted(set(expected_boundaries)-set(sorted_object_boundaries))} "
                f"extra={sorted(set(sorted_object_boundaries)-set(expected_boundaries))}"
            )
        bars_by_symbol[symbol] = bars
        funding_by_symbol[symbol] = funding_rows
        funding_keys_by_symbol[exchange] = [
            merged_keys[boundary_ms] for boundary_ms in expected_boundaries
        ]
        candle_audit_by_symbol[exchange] = candle_audit
        print(
            f"{exchange}: bars={len(bars)} funding={len(funding_rows)} "
            f"funding_objects={len(merged_keys)}"
        )

    grid, aligned = build_common_grid(bars_by_symbol, symbols=SYMBOLS_19)
    # 2026-08-18 00:00 through 2026-08-26 20:00 is exactly 53 four-hour
    # intervals, hence 54 inclusive bars.
    if grid[0] != START_MS or grid[-1] != END_MS or len(grid) != 54:
        raise SystemExit(f"unexpected common grid: n={len(grid)}, {_iso(grid[0])}..{_iso(grid[-1])}")
    integrity = build_dataset_integrity(
        requested_start_ms=START_MS,
        requested_end_ms=END_MS,
        grid=grid,
        bars_by_symbol=aligned,
        funding_by_symbol=funding_by_symbol,
        funding_object_keys=funding_keys_by_symbol,
        symbols=SYMBOLS_19,
    )
    for exchange in EXCHANGES:
        item = integrity["symbols"][exchange]
        item["raw_cache"] = candle_audit_by_symbol[exchange]["raw_cache_name"]
        item["raw_cache_sha256"] = candle_audit_by_symbol[exchange]["parquet_sha256"]
        item["source_manifest_partitions"] = candle_audit_by_symbol[exchange]["partitions"]
        funding_meta = integrity["funding"][exchange]
        if funding_meta["missing_boundary_count"] != 0 or funding_meta["missing_source_object_count"] != 0:
            raise SystemExit(f"{exchange}: integrity metadata reports missing coverage")

    source_meta = {
        "provider": "cryptohftdata_live_api",
        "sdk_version": source._chd.__version__,  # noqa: SLF001
        "sdk_pin": PINNED_SDK_VERSION,
        "base_url": source._client.base_url,  # noqa: SLF001
        "use_jwt": False,
        "exchange": "binance_futures",
        "interval": "4h",
        "funding_hours_utc": list(FUNDING_HOURS),
        "requested_window_start_utc": START_DT.isoformat(),
        "requested_window_end_utc": END_DT.isoformat(),
        "transport": source.transport,
        "api_key_used": bool(api_key),
        "git_head": _git_head(),
        "candle_provenance": "integrity.symbols.<SYM>USDT.raw_cache",
        "funding_provenance": "integrity.funding.<SYM>USDT.source_objects",
    }
    fingerprint = write_canonical_dataset(
        root,
        grid=grid,
        bars_by_symbol=aligned,
        funding_by_symbol=funding_by_symbol,
        source=source_meta,
        dataset_name="panel-19x4h-cryptohftdata-bounded-e2e",
        symbols=SYMBOLS_19,
        expected_start_ms=START_MS,
        expected_end_ms=END_MS,
        integrity=integrity,
        runtime_metadata={
            "built_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "elapsed_seconds": round(time.time() - started, 1),
        },
    )
    report = {
        "root": str(root),
        "fingerprint": fingerprint,
        "common_grid_bars": len(grid),
        "per_symbol": {
            exchange: {
                "bars": len(aligned[symbol]),
                "funding_rows": len(funding_by_symbol[symbol]),
                "funding_objects": len(funding_keys_by_symbol[exchange]),
            }
            for symbol, exchange in zip(SYMBOLS_19, EXCHANGES)
        },
        "built_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "elapsed_seconds": round(time.time() - started, 1),
        "verdict": "PASS",
    }
    (root / "build_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print("fingerprint:", fingerprint)
    print("wrote:", root / "manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
