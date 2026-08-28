"""Build the 124-day modern long-window canonical dataset via authenticated hybrid transport.

Data-engineering / Reality-Audit scope only (no OOS, Discovery, Alpha, or
parameter research).

Transport policy (fail-closed):
- API key is read from the environment / Windows User scope, held in memory
  only, and redacted from every log and output file.
- candles_transport = keyed_worker: SDK get_candles through the API-key
  authenticated Worker download endpoint (api_key query param, no free-tier
  pacing, no no-key fallback).
- funding_transport = keyed_s3: SDK S3-compatible transport
  (download_object with probe_alternate=True), so both `.parquet` and
  `.parquet.zst` spellings are resolved by the SDK; /s3-credentials must
  succeed.
- Both transports are instrumented: any 401/429/fallback/unexpected
  transport aborts the build immediately. The no-key paths are patched to
  raise if called.

Publication is atomic: manifest.json, fingerprint.txt, and the canonical CSVs
are written only after every object, grid, gap, duplicate, causal, and hash
check passes. The destination defaults to data/cryptohftdata_long_window_s3
and must not overlap data/cryptohftdata_long_window or data/r3_window.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import logging
import os
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from cryptohftdata.bulk import BulkObject, download_object  # noqa: E402
from cryptohftdata.candles import (  # noqa: E402
    select_candle_partitions,
)
from sigforge.research_data.canonical import (  # noqa: E402
    SYMBOLS_19,
    bars_from_frame,
    build_common_grid,
    build_dataset_integrity,
    extract_funding_rows,
    write_canonical_dataset,
)
from sigforge.research_data.cryptohftdata import (  # noqa: E402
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
NATIVE_ZSTD_CUTOVER = "2026-08-19"


def resolve_api_key() -> str | None:
    key = os.environ.get("CRYPTOHFTDATA_API_KEY")
    if key and key.strip():
        return key.strip()
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as reg:
            value, _ = winreg.QueryValueEx(reg, "CRYPTOHFTDATA_API_KEY")
            if isinstance(value, str) and value.strip():
                return value.strip()
    except OSError:
        pass
    return None


class RedactFilter(logging.Filter):
    def __init__(self, secret: str) -> None:
        super().__init__()
        self._secret = secret

    def filter(self, record: logging.LogRecord) -> bool:
        if not self._secret:
            return True
        try:
            msg = record.getMessage()
        except Exception:
            return True
        if self._secret in msg:
            record.msg = msg.replace(self._secret, "<redacted>")
            record.args = ()
        return True


def sanitize(obj, secret: str):
    if isinstance(obj, str):
        return obj.replace(secret, "<redacted>") if secret else obj
    if isinstance(obj, dict):
        return {k: sanitize(v, secret) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize(v, secret) for v in obj]
    return obj


def _iso(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, tz=dt.timezone.utc).isoformat()


def _required_boundaries() -> list[tuple[dt.date, int, int]]:
    out: list[tuple[dt.date, int, int]] = []
    day = START_DT.date()
    last_day = END_DT.date()
    while day <= last_day:
        for hour in FUNDING_HOURS:
            boundary_dt = dt.datetime(day.year, day.month, day.day, hour, tzinfo=dt.timezone.utc)
            boundary_ms = int(boundary_dt.timestamp() * 1000)
            if START_MS <= boundary_ms <= END_MS:
                out.append((day, hour, boundary_ms))
        day += dt.timedelta(days=1)
    return out


def expected_funding_key(exchange: str, day: dt.date, hour: int, resolved: bool = False) -> str:
    key = f"binance_futures/{day.isoformat()}/{hour:02d}/{exchange}_mark_price.parquet"
    if resolved and day.isoformat() < NATIVE_ZSTD_CUTOVER:
        return key + ".zst"
    return key


def _validate_funding_row(ts_ms: int, rate: float, boundary_ms: int, exchange: str) -> None:
    if ts_ms != boundary_ms:
        raise RuntimeError(f"{exchange}: funding timestamp drift {ts_ms} != {boundary_ms}")
    if not isinstance(rate, float) or not (rate == rate and abs(rate) != float("inf")):
        raise RuntimeError(f"{exchange}: non-finite funding rate at {boundary_ms}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", default="data/cryptohftdata_long_window_s3")
    parser.add_argument("--max-workers", type=int, default=16)
    args = parser.parse_args()

    secret = resolve_api_key()
    print("api_key_present:", bool(secret), flush=True)
    if not secret:
        print("FAIL-CLOSED: CRYPTOHFTDATA_API_KEY is not available; refusing S3 build.", file=sys.stderr)
        return 3
    os.environ["CRYPTOHFTDATA_API_KEY"] = secret

    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    for name in ("cryptohftdata", "requests", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)
    for handler in logging.root.handlers:
        handler.addFilter(RedactFilter(secret))

    root = Path(args.dest).resolve()
    prev_root = Path("data/cryptohftdata_long_window").resolve()
    protected = Path("data/r3_window").resolve()
    for guard in (protected, prev_root):
        if root == guard or guard in root.parents:
            raise SystemExit(f"refusing to write into protected/previous dataset root: {root}")
    if (root / "manifest.json").exists():
        raise SystemExit(f"destination already published: {root}; refusing overwrite")

    boundaries = _required_boundaries()
    if len(boundaries) != 373:
        raise SystemExit(f"required boundary count changed: {len(boundaries)}")

    overall_started = time.monotonic()
    source = CryptoHFTDataSource(api_key=secret, transport="auto")
    if not source.has_api_key or source.transport != "s3":
        raise SystemExit(f"FAIL-CLOSED: transport resolved to {source.transport!r}; expected s3")

    # Instrument: prove no no-key fallback and no free-tier pacing anywhere.
    bulk_worker_calls: list[str] = []
    free_tier_pacing_calls: list[str] = []
    single_file_calls: list[str] = []

    def assert_no_bulk_worker(*_args, **_kwargs):
        bulk_worker_calls.append("_download_object_via_api called")
        raise AssertionError("FAIL-CLOSED: _download_object_via_api must not be used in hybrid build")

    def assert_no_free_tier_pacing(*_args, **_kwargs):
        free_tier_pacing_calls.append("_wait_for_free_tier_slot called")
        raise AssertionError("FAIL-CLOSED: free-tier pacing used (keyless path)")

    def assert_no_single_file(*_args, **_kwargs):
        single_file_calls.append("_download_single_file called")
        raise AssertionError("FAIL-CLOSED: _download_single_file used during funding phase")

    source._client._download_object_via_api = assert_no_bulk_worker  # type: ignore[method-assign]
    source._client._wait_for_free_tier_slot = assert_no_free_tier_pacing  # type: ignore[method-assign]

    download_observations: list[dict] = []
    orig_dl_get = source._client._download_session.get

    def wrap_dl_get(url, **kwargs):
        t0 = time.monotonic()
        response = orig_dl_get(url, **kwargs)
        params = kwargs.get("params") or {}
        headers = kwargs.get("headers") or {}
        remaining = response.headers.get("ratelimit-remaining")
        download_observations.append(
            {
                "url_path": urlparse(url).path,
                "has_api_key_param": "api_key" in params,
                "auth_header_names": [k for k in headers if k.lower() == "x-api-key"],
                "status": response.status_code,
                "bytes": len(response.content) if response.status_code == 200 else 0,
                "elapsed_s": round(time.monotonic() - t0, 4),
                "ratelimit_remaining": int(remaining) if remaining else None,
            }
        )
        return response

    source._client._download_session.get = wrap_dl_get  # type: ignore[method-assign]

    http_calls: list[dict] = []
    http = source._client._http_client
    orig_request = http.session.request

    def wrap_http(method, url, **kwargs):
        t0 = time.monotonic()
        response = orig_request(method, url, **kwargs)
        req_headers = kwargs.get("headers") or {}
        http_calls.append(
            {
                "method": method,
                "url_path": urlparse(url).path,
                "has_x_api_key_header": any(k.lower() == "x-api-key" for k in req_headers),
                "status": response.status_code,
                "elapsed_s": round(time.monotonic() - t0, 4),
            }
        )
        return response

    http.session.request = wrap_http

    auth_observations: list[dict] = []
    orig_auth = http._get_auth_headers

    def wrap_auth():
        headers = orig_auth()
        auth_observations.append({name: bool(value) for name, value in headers.items()})
        return headers

    http._get_auth_headers = wrap_auth

    # Authenticated S3 credential acquisition (fail-closed on failure).
    provider = source._client._bulk_credential_provider(max_workers=args.max_workers)
    t0 = time.monotonic()
    s3 = provider.client()
    cred_elapsed = time.monotonic() - t0
    if s3 is None:
        raise SystemExit("FAIL-CLOSED: S3 credentials did not resolve")
    cred_calls = [c for c in http_calls if c.get("url_path") == "/s3-credentials"]
    if not cred_calls or any(c.get("status") != 200 for c in cred_calls):
        raise SystemExit(f"FAIL-CLOSED: /s3-credentials did not return 200: {cred_calls}")
    print(
        json.dumps(
            {
                "s3_credentials_success": True,
                "bucket": provider.bucket,
                "elapsed_s": round(cred_elapsed, 3),
                "x_api_key_observed": any(obs.get("X-API-Key") for obs in auth_observations),
            },
            sort_keys=True,
        ),
        flush=True,
    )

    work_root = Path(tempfile.mkdtemp(prefix="sigforge-chd-s3-build-"))
    try:
        # ------------------------------------------------------------- candles
        # candles_transport = keyed_worker: API-key authenticated Worker
        # (SDK get_candles; api_key query param; no free-tier pacing).
        raw_candles = root / "raw" / "candles"
        candle_proof_dir = raw_candles / "keyed_worker_proofs"
        raw_candles.mkdir(parents=True, exist_ok=True)
        candle_proof_dir.mkdir(parents=True, exist_ok=True)
        candle_started = time.monotonic()
        bars_by_symbol: dict[str, list] = {}
        candle_audit: dict[str, dict] = {}
        candle_proofs_meta: dict[str, dict] = {}
        candle_objects = 0
        candle_dl_start = len(download_observations)
        for symbol in SYMBOLS_19:
            exchange = f"{symbol}USDT"
            cache = raw_candles / f"{exchange}-4h-{START_DT:%Y%m%d}-{END_DT:%Y%m%d}.parquet"
            sidecar = Path(str(cache) + ".audit.json")
            coverage = source.candle_coverage(exchange)
            if coverage.gap_count != 0:
                raise SystemExit(f"{exchange}: source manifest has {coverage.gap_count} gaps")
            manifest = source.candle_manifest(exchange, exchange="binance_futures")
            partitions = select_candle_partitions(
                manifest, "binance_futures", exchange, "4h", START_MS, END_MS
            )
            if not partitions:
                raise SystemExit(f"{exchange}: no candle partitions for window")
            partition_meta = [
                {
                    "month": p.month,
                    "key": p.key,
                    "bytes": p.byte_size,
                    "rows": p.row_count,
                    "sha256": p.sha256,
                }
                for p in partitions
            ]
            cache_hit = cache.exists() and sidecar.exists()
            if cache_hit:
                audit = json.loads(sidecar.read_text(encoding="utf-8"))
                if audit.get("parquet_sha256") != hashlib.sha256(cache.read_bytes()).hexdigest():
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
                if frame.empty:
                    raise SystemExit(f"{exchange}: fetch_candles returned empty frame")
                ts = [int(v) for v in frame["open_time"].astype("int64")]
                if (
                    ts[0] != START_MS
                    or ts[-1] != END_MS
                    or len(ts) != EXPECTED_BARS
                    or any(b - a != CANDLE_INTERVAL_MS for a, b in zip(ts, ts[1:]))
                ):
                    raise SystemExit(
                        f"{exchange}: candle bounds/continuity invalid n={len(ts)} "
                        f"{_iso(ts[0])}..{_iso(ts[-1])}"
                    )
                frame.to_parquet(cache, index=False)
                audit = {
                    "symbol": exchange,
                    "source_method": "CryptoHFTDataClient.get_candles_keyed_worker",
                    "candles_transport": "keyed_worker",
                    "authentication": "authenticated",
                    "allow_partial": False,
                    "manifest_partitions": coverage.partitions,
                    "manifest_gap_count": coverage.gap_count,
                    "first": START_DT.isoformat(),
                    "last": END_DT.isoformat(),
                    "row_count": int(len(frame)),
                    "parquet_sha256": hashlib.sha256(cache.read_bytes()).hexdigest(),
                    "manifest_partition_meta": partition_meta,
                }
                sidecar.write_text(json.dumps(audit, indent=2, sort_keys=True), encoding="utf-8")
            bars_by_symbol[symbol] = bars_from_frame(frame)
            candle_audit[exchange] = audit
            candle_proofs_meta[exchange] = {
                "transport": "keyed_worker",
                "partitions": len(partitions),
                "rows": len(bars_by_symbol[symbol]),
                "manifest_partition_meta": audit["manifest_partition_meta"],
            }
            candle_objects += len(partitions)
            (candle_proof_dir / f"{exchange}.json").write_text(
                json.dumps(
                    {
                        "symbol": exchange,
                        "candles_transport": "keyed_worker",
                        "authentication": "authenticated",
                        "rows": audit["manifest_partition_meta"],
                    },
                    indent=2,
                    sort_keys=True,
                ),
                encoding="utf-8",
            )
            print(f"{exchange}: candles={len(bars_by_symbol[symbol])} partitions={len(partitions)}", flush=True)
        candle_dl = download_observations[candle_dl_start:]
        if any(obs.get("status") != 200 for obs in candle_dl):
            raise SystemExit(f"FAIL-CLOSED: candle Worker download non-200 observed: {candle_dl}")
        if any(not obs.get("has_api_key_param") for obs in candle_dl):
            raise SystemExit("FAIL-CLOSED: candle Worker download lacked api_key param")
        if free_tier_pacing_calls:
            raise SystemExit("FAIL-CLOSED: free-tier pacing used on candle path")
        candle_bytes = sum(int(obs.get("bytes", 0)) for obs in candle_dl)
        candle_elapsed = time.monotonic() - candle_started

        # Candles are done; funding must never use the Worker download path.
        source._client._download_single_file = assert_no_single_file  # type: ignore[method-assign]

        # ------------------------------------------------------------- funding
        raw_funding = root / "raw" / "funding"
        funding_proof_dir = raw_funding / "s3_content_proofs"
        funding_proof_dir.mkdir(parents=True, exist_ok=True)
        funding_started = time.monotonic()
        funding_by_symbol: dict[str, list[tuple[int, float]]] = {}
        funding_keys: dict[str, list[str]] = {}
        funding_proofs_meta: dict[str, dict] = {}
        funding_bytes = 0
        funding_objects = 0

        def prove_funding_one(task: tuple[str, dt.date, int, int]) -> tuple[str, dict]:
            exchange, day, hour, ms = task
            key = expected_funding_key(exchange, day, hour, resolved=False)
            dest = work_root / "funding" / exchange / f"{day.isoformat()}-{hour:02d}.parquet"
            dest.parent.mkdir(parents=True, exist_ok=True)
            obj = BulkObject(
                key=key,
                size=0,
                exchange="binance_futures",
                symbol=exchange,
                data_type="mark_price",
                date=day.isoformat(),
                hour=f"{hour:02d}",
                dest_path=dest,
                probe_alternate=True,
            )
            t0 = time.monotonic()
            transferred = None
            last_error: Exception | None = None
            provider_for_attempt = provider
            for attempt in range(5):
                try:
                    transferred = download_object(provider_for_attempt, obj, decompress=True)
                    break
                except Exception as exc:  # noqa: BLE001 - transient-only outer retry
                    message = str(exc)
                    transient = any(
                        token in message
                        for token in (
                            "ConnectionError",
                            "RemoteDisconnected",
                            "Connection aborted",
                            "ProtocolError",
                            "Connection broken",
                            "IncompleteRead",
                            "ChunkedEncodingError",
                            "ReadTimeout",
                            "ConnectTimeout",
                        )
                    )
                    if not transient or attempt == 4:
                        raise RuntimeError(
                            f"{exchange}: funding S3 download failed for {obj.key}: {exc}"
                        ) from exc
                    last_error = exc
                    time.sleep(min(2.0 * (attempt + 1), 10.0))
                    try:
                        # A fresh provider uses a new session + fresh credentials,
                        # avoiding any poisoned keep-alive connection.
                        provider_for_attempt = source._client._bulk_credential_provider(
                            max_workers=args.max_workers
                        )
                        provider_for_attempt.client()
                    except Exception as refresh_exc:  # noqa: BLE001 - fail-closed
                        raise RuntimeError(
                            f"{exchange}: funding S3 credential refresh failed: {refresh_exc}"
                        ) from refresh_exc
            if last_error is not None:
                raise RuntimeError(f"{exchange}: funding S3 download transient retries exhausted: {last_error}")
            elapsed = time.monotonic() - t0
            if transferred is None or not obj.dest_path.exists():
                raise RuntimeError(f"{exchange}: funding object download failed: {key}")
            payload = obj.dest_path.read_bytes()
            frame = pd.read_parquet(obj.dest_path)
            ts_ms, rate = extract_funding_rows(frame, ms)
            _validate_funding_row(ts_ms, rate, ms, exchange)
            spelling = "parquet.zst" if obj.key.endswith(".parquet.zst") else "parquet"
            proof = {
                "object_key": obj.key,
                "boundary_ms": ms,
                "symbol": exchange,
                "listed_size_bytes": 0,
                "downloaded_size_bytes": transferred,
                "parsed_size_bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "source_rows": int(len(frame)),
                "funding_time_ms": ts_ms,
                "funding_rate": rate,
                "resolved_spelling": spelling,
                "elapsed_s": round(elapsed, 4),
            }
            obj.dest_path.unlink(missing_ok=True)
            return exchange, proof

        tasks = [
            (f"{s}USDT", day, hour, ms)
            for s in SYMBOLS_19
            for (day, hour, ms) in boundaries
        ]
        all_proofs: dict[str, list[dict]] = {f"{s}USDT": [] for s in SYMBOLS_19}
        completed_count = 0
        with ThreadPoolExecutor(max_workers=args.max_workers) as pool:
            futures = {pool.submit(prove_funding_one, task): task for task in tasks}
            try:
                for future in as_completed(futures):
                    exchange, proof = future.result()
                    all_proofs[exchange].append(proof)
                    completed_count += 1
                    if completed_count % 1000 == 0:
                        print(f"funding progress: {completed_count}/{len(tasks)}", flush=True)
            except BaseException:
                for queued in futures:
                    queued.cancel()
                raise
        for exchange, proofs in all_proofs.items():
            if len(proofs) != len(boundaries):
                raise SystemExit(f"{exchange}: funding proof count mismatch {len(proofs)}")
            proofs.sort(key=lambda p: p["boundary_ms"])
            (funding_proof_dir / f"{exchange}.json").write_text(
                json.dumps({"symbol": exchange, "rows": proofs}, indent=2, sort_keys=True),
                encoding="utf-8",
            )
            funding_by_symbol[exchange[:-4]] = [(p["funding_time_ms"], p["funding_rate"]) for p in proofs]
            funding_keys[exchange] = [p["object_key"] for p in proofs]
            funding_proofs_meta[exchange] = {
                "required": len(boundaries),
                "validated": len(proofs),
                "parquet_spelling": sum(1 for p in proofs if p["resolved_spelling"] == "parquet"),
                "zst_spelling": sum(1 for p in proofs if p["resolved_spelling"] == "parquet.zst"),
                "bytes": sum(int(p["downloaded_size_bytes"]) for p in proofs),
                "sha256_hex_ok": all(len(p["sha256"]) == 64 for p in proofs),
                "boundary_aligned": all(p["funding_time_ms"] == p["boundary_ms"] for p in proofs),
            }
            funding_bytes += funding_proofs_meta[exchange]["bytes"]
            funding_objects += len(proofs)
            print(f"{exchange}: funding_proofs={len(proofs)}", flush=True)
        funding_elapsed = time.monotonic() - funding_started

        if bulk_worker_calls or single_file_calls:
            raise SystemExit(
                f"FAIL-CLOSED: unexpected Worker path used during funding: "
                f"{bulk_worker_calls or single_file_calls}"
            )
        if free_tier_pacing_calls:
            raise SystemExit("FAIL-CLOSED: free-tier pacing used on funding path")

        # ------------------------------------------------- canonical publication
        grid, aligned = build_common_grid(bars_by_symbol, symbols=SYMBOLS_19)
        if grid[0] != START_MS or grid[-1] != END_MS or len(grid) != EXPECTED_BARS:
            raise SystemExit(f"unexpected common grid n={len(grid)} {_iso(grid[0])}..{_iso(grid[-1])}")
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
                "proof_file": f"raw/funding/s3_content_proofs/{exchange}.json",
            }
            for exchange in [f"{s}USDT" for s in SYMBOLS_19]
        }
        integrity["candle_object_content_validation"] = {
            exchange: {
                "transport": "keyed_worker",
                "partitions": candle_proofs_meta[exchange]["partitions"],
                "rows": candle_proofs_meta[exchange]["rows"],
                "proof_file": f"raw/candles/keyed_worker_proofs/{exchange}.json",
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
            "transport": "hybrid",
            "candles_transport": "keyed_worker",
            "funding_transport": "keyed_s3",
            "authentication": "authenticated",
            "no_key_fallback": False,
            "keyed_worker_used": True,
            "no_key_worker_used": False,
            "api_key_used": True,
            "api_key_authenticated": True,
            "s3_credentials_success": True,
            "funding_object_listing_available": False,
            "funding_object_key_generation": "explicit_19_symbol_keys_probe_alternate",
            "fallback_to_nokey_api": False,
            "fallback_reason": None,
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
                "total_elapsed_seconds": round(time.monotonic() - overall_started, 3),
                "s3_credential_elapsed_seconds": round(cred_elapsed, 3),
                "funding_bytes": funding_bytes,
                "funding_objects": funding_objects,
                "funding_objects_per_second": round(funding_objects / funding_elapsed, 4) if funding_elapsed else 0.0,
                "funding_mib_s": round(funding_bytes / 1024**2 / funding_elapsed, 4) if funding_elapsed else 0.0,
                "candle_bytes": candle_bytes,
                "candle_objects": candle_objects,
                "candle_objects_per_second": round(candle_objects / candle_elapsed, 4) if candle_elapsed else 0.0,
            },
        )
        report = {
            "root": str(root),
            "fingerprint": fingerprint,
            "window": {"start": START_DT.isoformat(), "end": END_DT.isoformat(), "bars": len(grid)},
            "symbols": len(SYMBOLS_19),
            "required_funding_boundaries_per_symbol": len(boundaries),
            "required_funding_objects": len(boundaries) * len(SYMBOLS_19),
            "validated_funding_objects": funding_objects,
            "funding_errors": 0,
            "transport": {
                "mode": "authenticated hybrid",
                "authentication": "authenticated",
                "no_key_fallback": False,
                "candles": {"transport": "keyed_worker", "authentication": "authenticated", "no_key_fallback": False},
                "funding": {"transport": "keyed_s3", "authentication": "authenticated", "no_key_fallback": False},
                "s3_credentials_success": True,
                "bucket": provider.bucket,
                "x_api_key_header_observed": any(obs.get("X-API-Key") for obs in auth_observations),
                "note": "not fully S3; candles use the API-key authenticated Worker endpoint",
            },
            "object_spelling": {
                "funding": {
                    "parquet": sum(m["parquet_spelling"] for m in funding_proofs_meta.values()),
                    "parquet_zst": sum(m["zst_spelling"] for m in funding_proofs_meta.values()),
                    "per_symbol": {
                        e: {"parquet": m["parquet_spelling"], "parquet_zst": m["zst_spelling"]}
                        for e, m in funding_proofs_meta.items()
                    },
                },
                "candles": {
                    "transport": "keyed_worker",
                    "spelling_resolution": "not applicable (Worker resolves both spellings)",
                },
            },
            "performance": {
                "candle_elapsed_seconds": round(candle_elapsed, 3),
                "funding_elapsed_seconds": round(funding_elapsed, 3),
                "total_elapsed_seconds": round(time.monotonic() - overall_started, 3),
                "funding_objects_per_second": round(funding_objects / funding_elapsed, 4) if funding_elapsed else 0.0,
                "funding_mib_s": round(funding_bytes / 1024**2 / funding_elapsed, 4) if funding_elapsed else 0.0,
                "candle_objects_per_second": round(candle_objects / candle_elapsed, 4) if candle_elapsed else 0.0,
            },
            "per_symbol": {
                f"{s}USDT": {
                    "candles": len(aligned[s]),
                    "funding_rows": len(funding_by_symbol[s]),
                    "funding_objects": len(funding_keys[f"{s}USDT"]),
                }
                for s in SYMBOLS_19
            },
            "verdict": "PASS",
            "built_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        (root / "build_report.json").write_text(
            json.dumps(sanitize(report, secret), indent=2, sort_keys=True), encoding="utf-8"
        )
        print("fingerprint:", fingerprint, flush=True)
        print(json.dumps(sanitize(report, secret), indent=2, sort_keys=True), flush=True)
        return 0
    finally:
        shutil.rmtree(work_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
