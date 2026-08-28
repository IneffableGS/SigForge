"""Build the maximum closed CryptoHFTData long-window research dataset.

The S3/API-key path is preferred when CRYPTOHFTDATA_API_KEY is present. If it
is absent or unavailable, this script falls back only to the previously proved
no-key LIVE API and records that fact. Every required funding object is either
list-proved, downloaded, hashed, parsed, and extracted (S3 path) or directly
downloaded and extracted (API path); partial publication is impossible because
manifest/fingerprint are written only after all validations pass.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from sigforge.research_data.canonical import (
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

START_DT = dt.datetime(2026, 4, 25, tzinfo=dt.timezone.utc)
END_DT = dt.datetime(2026, 8, 27, 4, tzinfo=dt.timezone.utc)
START_MS = int(START_DT.timestamp() * 1000)
END_MS = int(END_DT.timestamp() * 1000)
FUNDING_HOURS = (0, 8, 16)
EXPECTED_BARS = 746


def _iso(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, tz=dt.timezone.utc).isoformat()


def _file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_head() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()


def _required_boundaries() -> list[tuple[dt.date, int, int]]:
    out: list[tuple[dt.date, int, int]] = []
    day = START_DT.date()
    last_day = END_DT.date()
    while day <= last_day:
        for hour in FUNDING_HOURS:
            boundary_dt = dt.datetime(day.year, day.month, day.day, hour, tzinfo=dt.timezone.utc)
            boundary_ms = int(boundary_dt.timestamp() * 1000)
            if START_MS <= boundary_ms <= END_DT.timestamp() * 1000:
                out.append((day, hour, boundary_ms))
        day += dt.timedelta(days=1)
    return out


def _validate_cached_candles(frame, exchange: str) -> None:
    required = {"open_time", "open", "high", "low", "close", "base_volume"}
    if frame.empty or not required.issubset(frame.columns):
        raise SystemExit(f"{exchange}: invalid cached candle frame")
    ts = [int(v) for v in frame["open_time"].astype("int64")]
    if ts[0] != START_MS or ts[-1] != END_MS:
        raise SystemExit(f"{exchange}: cached candle bounds invalid")
    if len(ts) != EXPECTED_BARS or any(
        b - a != CANDLE_INTERVAL_MS for a, b in zip(ts, ts[1:])
    ):
        raise SystemExit(f"{exchange}: cached candle continuity invalid")


def load_or_fetch_candles(source: CryptoHFTDataSource, exchange: str, raw_dir: Path):
    cache = raw_dir / f"{exchange}-4h-{START_DT:%Y%m%d}-{END_DT:%Y%m%d}.parquet"
    sidecar = Path(str(cache) + ".audit.json")
    coverage = source.candle_coverage(exchange)
    if coverage.gap_count != 0:
        raise SystemExit(f"{exchange}: source manifest has {coverage.gap_count} gaps")
    cache_hit = cache.exists() and sidecar.exists()
    if cache_hit:
        audit = json.loads(sidecar.read_text(encoding="utf-8"))
        if audit.get("parquet_sha256") != _file_sha(cache):
            raise SystemExit(f"{exchange}: candle cache checksum mismatch")
        frame = pd.read_parquet(cache)
    else:
        frame = source.fetch_candles(
            exchange,
            start_ms=START_MS,
            end_ms=END_MS,
            exchange="binance_futures",
            interval="4h",
        )
        raw_dir.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(cache, index=False)
    _validate_cached_candles(frame, exchange)
    if not cache_hit:
        audit = {
            "symbol": exchange,
            "source_method": "CryptoHFTDataClient.get_candles",
            "allow_partial": False,
            "manifest_partitions": coverage.partitions,
            "manifest_gap_count": coverage.gap_count,
            "first": START_DT.isoformat(),
            "last": END_DT.isoformat(),
            "row_count": int(len(frame)),
            "parquet_sha256": _file_sha(cache),
        }
        sidecar.write_text(json.dumps(audit, indent=2, sort_keys=True), encoding="utf-8")
    return bars_from_frame(frame), audit


def validate_api_funding(
    source: CryptoHFTDataSource,
    exchange: str,
    boundaries: list[tuple[dt.date, int, int]],
    evidence_path: Path,
    max_workers: int,
) -> tuple[list[tuple[int, float]], list[str], dict]:
    started = time.time()

    def prove_one(boundary: tuple[dt.date, int, int]):
        _day, _hour, boundary_ms = boundary
        return source.fetch_funding_boundary_proof_api(
            symbol=exchange,
            boundary_ms=boundary_ms,
            exchange="binance_futures",
        )

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        proofs = list(pool.map(prove_one, boundaries))
    rows: list[tuple[int, float]] = []
    keys: list[str] = []
    records: list[dict] = []
    for boundary, proof in zip(boundaries, proofs):
        _day, _hour, boundary_ms = boundary
        if proof.boundary_ms != boundary_ms:
            raise SystemExit(f"{exchange}: funding timestamp drift at {proof.object_key}")
        rows.append((proof.funding_time_ms, proof.funding_rate))
        keys.append(proof.object_key)
        records.append(proof.evidence())
        if records[-1]["listed_size_bytes"] != 0:
            raise SystemExit(f"{exchange}: API transport cannot make listing claims")
    evidence = {
        "symbol": exchange,
        "required_count": len(boundaries),
        "listed_count": 0,
        "downloaded_validated_count": len(records),
        "missing_count": 0,
        "content_proof": "full_object_sdk_api_download_hash_parse_extract",
        "elapsed_seconds": round(time.time() - started, 3),
        "rows": records,
    }
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_path.write_text(json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8")
    return rows, keys, evidence


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", default="data/cryptohftdata_long_window")
    parser.add_argument("--transport", default="auto", choices=("auto", "api", "s3"))
    parser.add_argument("--max-workers", type=int, default=8)
    parser.add_argument("--force-rebuild", action="store_true")
    parser.add_argument("--api-key", default=None)
    args = parser.parse_args()

    overall_started = time.time()
    root = Path(args.dest).resolve()
    protected = Path("data/r3_window").resolve()
    if root == protected or protected in root.parents:
        raise SystemExit("refusing to write into protected r3_window")
    if (root / "manifest.json").exists() and not args.force_rebuild:
        raise SystemExit("destination already published; use --force-rebuild")

    api_key = args.api_key if args.api_key is not None else os.environ.get("CRYPTOHFTDATA_API_KEY")
    source = CryptoHFTDataSource(api_key=api_key, transport=args.transport)
    boundaries = _required_boundaries()
    if len(boundaries) != 373:
        raise SystemExit(f"required boundary count changed: {len(boundaries)}")

    transport_status = {
        "api_key_present": bool(api_key),
        "api_key_authenticated": False,
        "sdk_transport_property": source.transport,
        "funding_object_listing_available": False,
        "s3_transport_verified": False,
        "fallback_to_nokey_api": False,
        "fallback_reason": None,
    }
    funding_proofs = None
    if source.has_api_key:
        try:
            boundaries_tuples = boundaries
            funding_proofs = source.prove_funding_objects_s3(
                boundaries=boundaries_tuples,
                symbols=SYMBOLS_19,
                max_workers=args.max_workers,
            )
            transport_status.update(
                api_key_authenticated=True,
                funding_object_listing_available=True,
                s3_transport_verified=True,
            )
        except Exception as exc:
            if args.transport == "s3":
                raise
            transport_status.update(
                fallback_to_nokey_api=True,
                fallback_reason=f"{type(exc).__name__}: {exc}"[:500],
            )
            funding_proofs = None
    else:
        transport_status.update(
            fallback_to_nokey_api=True,
            fallback_reason="CRYPTOHFTDATA_API_KEY is absent",
        )
    if funding_proofs is None:
        transport_status["api_key_authenticated"] = False

    print(json.dumps(transport_status, sort_keys=True), flush=True)
    print(
        f"window={START_DT.isoformat()}..{END_DT.isoformat()} "
        f"symbols={len(SYMBOLS_19)} bars={EXPECTED_BARS} funding_boundaries={len(boundaries)}",
        flush=True,
    )

    raw_candles = root / "raw" / "candles"
    raw_funding = root / "raw" / "funding"
    raw_candles.mkdir(parents=True, exist_ok=True)
    raw_funding.mkdir(parents=True, exist_ok=True)
    candle_started = time.time()
    bars_by_symbol = {}
    candle_audit = {}
    for symbol, exchange in zip(SYMBOLS_19, [f"{s}USDT" for s in SYMBOLS_19]):
        bars, audit = load_or_fetch_candles(source, exchange, raw_candles)
        bars_by_symbol[symbol] = bars
        candle_audit[exchange] = audit
        print(f"{exchange}: candles={len(bars)}", flush=True)
    candle_elapsed = time.time() - candle_started

    funding_started = time.time()
    funding_by_symbol = {}
    funding_keys = {}
    funding_errors = 0
    if funding_proofs is not None:
        funding_dir = raw_funding / "s3_content_proofs"
        funding_dir.mkdir(parents=True, exist_ok=True)
        for symbol in SYMBOLS_19:
            exchange = f"{symbol}USDT"
            proofs = [p for p in funding_proofs if p.symbol == exchange]
            if len(proofs) != len(boundaries):
                raise SystemExit(f"{exchange}: S3 funding proof count mismatch")
            records = [proof.evidence() for proof in proofs]
            (funding_dir / f"{exchange}.json").write_text(
                json.dumps({"symbol": exchange, "rows": records}, indent=2, sort_keys=True),
                encoding="utf-8",
            )
            funding_by_symbol[symbol] = [(p.funding_time_ms, p.funding_rate) for p in proofs]
            funding_keys[exchange] = [p.object_key for p in proofs]
            print(f"{exchange}: funding_proofs={len(proofs)}", flush=True)
    else:
        for symbol in SYMBOLS_19:
            exchange = f"{symbol}USDT"
            try:
                rows, keys, evidence = validate_api_funding(
                    source,
                    exchange,
                    boundaries,
                    raw_funding / "api_content_proofs" / f"{exchange}.json",
                    args.max_workers,
                )
            except Exception:
                funding_errors += 1
                raise
            funding_by_symbol[symbol] = rows
            funding_keys[exchange] = keys
            print(f"{exchange}: funding_validated={len(rows)}", flush=True)
    funding_elapsed = time.time() - funding_started

    grid, aligned = build_common_grid(bars_by_symbol, symbols=SYMBOLS_19)
    if grid[0] != START_MS or grid[-1] != END_MS or len(grid) != EXPECTED_BARS:
        raise SystemExit(
            f"unexpected common grid n={len(grid)} {_iso(grid[0])}..{_iso(grid[-1])}"
        )
    integrity = build_dataset_integrity(
        requested_start_ms=START_MS,
        requested_end_ms=END_MS,
        grid=grid,
        bars_by_symbol=aligned,
        funding_by_symbol=funding_by_symbol,
        funding_object_keys=funding_keys,
        symbols=SYMBOLS_19,
    )
    integrity["funding_object_content_validation"] = {
        exchange: {
            "required_count": len(boundaries),
            "validated_count": len(funding_keys[exchange]),
            "missing_count": 0,
            "proof_file": (
                f"raw/funding/s3_content_proofs/{exchange}.json"
                if funding_proofs is not None
                else f"raw/funding/api_content_proofs/{exchange}.json"
            ),
        }
        for exchange in [f"{s}USDT" for s in SYMBOLS_19]
    }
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
        "api_key_authenticated": transport_status["api_key_authenticated"],
        "funding_object_listing_available": transport_status["funding_object_listing_available"],
        "fallback_to_nokey_api": transport_status["fallback_to_nokey_api"],
        "fallback_reason": transport_status["fallback_reason"],
        "git_head": _git_head(),
        "funding_content_validation": "full_object_per_boundary",
        "candle_provenance": "integrity.symbols.<SYM>USDT.raw_cache",
        "funding_provenance": "integrity.funding.<SYM>USDT.source_objects",
    }
    fingerprint = write_canonical_dataset(
        root,
        grid=grid,
        bars_by_symbol=aligned,
        funding_by_symbol=funding_by_symbol,
        source=source_meta,
        dataset_name="panel-19x4h-cryptohftdata-modern-long-window",
        symbols=SYMBOLS_19,
        expected_start_ms=START_MS,
        expected_end_ms=END_MS,
        integrity=integrity,
        runtime_metadata={
            "built_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "candle_elapsed_seconds": round(candle_elapsed, 3),
            "funding_elapsed_seconds": round(funding_elapsed, 3),
            "total_elapsed_seconds": round(time.time() - overall_started, 3),
        },
    )
    report = {
        "root": str(root),
        "fingerprint": fingerprint,
        "window": {"start": START_DT.isoformat(), "end": END_DT.isoformat(), "bars": len(grid)},
        "required_funding_boundaries_per_symbol": len(boundaries),
        "required_funding_objects": len(boundaries) * len(SYMBOLS_19),
        "listed_required_object_count": 0 if funding_proofs is None else len(funding_proofs),
        "object_existence_proof": "trusted_s3_prefix_listing" if funding_proofs is not None else "successful_full_exact_object_read",
        "validated_funding_objects": len(funding_keys) * len(boundaries),
        "funding_errors": funding_errors,
        "transport_status": transport_status,
        "performance": {
            "candle_elapsed_seconds": round(candle_elapsed, 3),
            "funding_elapsed_seconds": round(funding_elapsed, 3),
            "total_elapsed_seconds": round(time.time() - overall_started, 3),
        },
        "per_symbol": {
            f"{symbol}USDT": {
                "candles": len(aligned[symbol]),
                "funding_rows": len(funding_by_symbol[symbol]),
                "funding_objects": len(funding_keys[f"{symbol}USDT"]),
            }
            for symbol in SYMBOLS_19
        },
        "verdict": "PASS",
        "built_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    (root / "build_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print("fingerprint:", fingerprint, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
