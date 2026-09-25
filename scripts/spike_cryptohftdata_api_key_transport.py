"""CryptoHFTData API-Key Transport Spike (standalone, read-only).

Scope (per mainline spike instruction):
- Use the pinned SDK 0.7.0 through the repo adapter
  (sigforge.research_data.cryptohftdata.CryptoHFTDataSource).
- Prove that with an API key, transport="auto" resolves to
  API-key authenticated API -> POST /s3-credentials -> S3-compatible
  transport, with authenticated=true, transport=s3, fallback=false.
- A/B benchmark a tiny closed historical window: no-key API vs API-key/S3.
- The API key is read from the process environment or the Windows User-scope
  environment, held in memory only, redacted from every log and output file,
  and never persisted, printed, or committed.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sigforge.research_data.cryptohftdata import (  # noqa: E402
    CryptoHFTDataSource,
    FUNDING_HOURS_DEFAULT,
)

EXCHANGE = "binance_futures"
SYMBOLS = ("BTCUSDT", "SOLUSDT", "XRPUSDT")
DAY = date(2026, 8, 22)  # post native-ZSTD cutover (2026-08-19): S3 stores bare .parquet
BOUNDARY_HOURS = FUNDING_HOURS_DEFAULT  # (0, 8, 16)
MAX_WORKERS = 8
EVIDENCE_DIR = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "spikes"
    / "2026-08-28-cryptohftdata-api-key-transport-spike"
)


def resolve_api_key() -> str | None:
    """Return the API key from the environment, in memory only."""
    key = os.environ.get("CRYPTOHFTDATA_API_KEY")
    if key and key.strip():
        return key.strip()
    # The current process may predate a User-scope set; read it without
    # spawning a new process (so it never appears in a command line).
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
    """Strip the API key from every log record before it is emitted."""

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


def sanitize_text(text: str, secret: str) -> str:
    if secret:
        return text.replace(secret, "<redacted>")
    return text


def sanitize_obj(obj, secret: str):
    if isinstance(obj, str):
        return sanitize_text(obj, secret)
    if isinstance(obj, dict):
        return {k: sanitize_obj(v, secret) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_obj(v, secret) for v in obj]
    return obj


def boundary_ms(day: date, hour: int) -> int:
    return int(datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc).timestamp() * 1000)


def main() -> int:
    secret = resolve_api_key()
    print("api_key_present:", bool(secret))
    if not secret:
        print("FAIL-CLOSED: CRYPTOHFTDATA_API_KEY is not available in the environment; stopping.")
        return 3
    os.environ["CRYPTOHFTDATA_API_KEY"] = secret  # in-memory only for SDK consumers

    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    for name in ("", "cryptohftdata", "requests", "urllib3"):
        logger = logging.getLogger(name)
        logger.setLevel(logging.WARNING if name in ("requests", "urllib3") else logging.INFO)
        for handler in logger.handlers:
            handler.addFilter(RedactFilter(secret))
    for handler in logging.root.handlers:
        handler.addFilter(RedactFilter(secret))

    evidence: dict = {
        "harness": str(Path(__file__).resolve()),
        "sdk_version": None,
        "python": sys.version.split()[0],
        "exchange": EXCHANGE,
        "window": {
            "start": f"{DAY.isoformat()}T00:00:00Z",
            "end": f"{DAY.isoformat()}T16:00:00Z",
            "symbols": list(SYMBOLS),
            "boundary_hours_utc": list(BOUNDARY_HOURS),
            "objects": len(SYMBOLS) * len(BOUNDARY_HOURS),
        },
        "phases": {},
        "verdict": "FAIL",
    }

    try:
        import cryptohftdata as chd

        evidence["sdk_version"] = chd.__version__
        if chd.__version__ != "0.7.0":
            raise RuntimeError(f"unexpected SDK version {chd.__version__!r}; pinned is 0.7.0")

        # ---------------------------------------------------------------- A: no-key API
        src_nokey = CryptoHFTDataSource(transport="api")
        assert not src_nokey.has_api_key, "no-key source must not carry a key"
        assert src_nokey.transport == "api", src_nokey.transport

        no_key_http = src_nokey._client._http_client
        auth_obs_nokey: list[dict] = []
        orig_auth_nokey = no_key_http._get_auth_headers

        def wrap_auth_nokey():
            headers = orig_auth_nokey()
            auth_obs_nokey.append({name: bool(value) for name, value in headers.items()})
            return headers

        no_key_http._get_auth_headers = wrap_auth_nokey

        http_calls_nokey: list[dict] = []
        orig_http_req = no_key_http.session.request

        def wrap_http_req_nokey(method, url, **kwargs):
            t0 = time.monotonic()
            response = orig_http_req(method, url, **kwargs)
            http_calls_nokey.append(
                {
                    "method": method,
                    "url_path": urlparse(url).path,
                    "status": response.status_code,
                    "elapsed_s": round(time.monotonic() - t0, 4),
                }
            )
            return response

        no_key_http.session.request = wrap_http_req_nokey

        dl_calls_nokey: list[dict] = []
        orig_dl_nokey = src_nokey._client._download_session.get

        def wrap_dl_nokey(url, **kwargs):
            t0 = time.monotonic()
            response = orig_dl_nokey(url, **kwargs)
            params = kwargs.get("params") or {}
            headers = kwargs.get("headers") or {}
            remaining = response.headers.get("ratelimit-remaining")
            dl_calls_nokey.append(
                {
                    "url_path": urlparse(url).path,
                    "has_api_key_param": "api_key" in params,
                    "auth_header_names": [k for k in headers if k.lower() == "x-api-key"],
                    "status": response.status_code,
                    "bytes": len(response.content) if response.status_code == 200 else 0,
                    "start_s": t0,
                    "elapsed_s": round(time.monotonic() - t0, 4),
                    "ratelimit_remaining": int(remaining) if remaining else None,
                }
            )
            return response

        src_nokey._client._download_session.get = wrap_dl_nokey

        phase_a: dict = {"label": "no-key API", "transport": "api", "authenticated": False}

        t0 = time.monotonic()
        syms = src_nokey.list_symbols(EXCHANGE, data_type="mark_price")
        phase_a["listing"] = {
            "kind": "metadata list_symbols (no bucket listing on no-key API)",
            "symbol_count": len(syms),
            "elapsed_s": round(time.monotonic() - t0, 4),
        }

        single_ms = boundary_ms(DAY, 0)
        t0 = time.monotonic()
        key, ts, rate = src_nokey.fetch_funding_boundary(SYMBOLS[0], boundary_ms=single_ms, exchange=EXCHANGE)
        phase_a["single_object"] = {
            "object_key": key,
            "timestamp_ms": ts,
            "rate": rate,
            "elapsed_s": round(time.monotonic() - t0, 4),
        }
        src_nokey._client.clear_cache()  # keep the batch a real 9-request benchmark

        batch_a: list[dict] = []
        batch_dl_start = len(dl_calls_nokey)
        t0 = time.monotonic()
        for symbol in SYMBOLS:
            for hour in BOUNDARY_HOURS:
                obj_key, obj_ts, obj_rate = src_nokey.fetch_funding_boundary(
                    symbol, boundary_ms=boundary_ms(DAY, hour), exchange=EXCHANGE
                )
                batch_a.append({"object_key": obj_key, "timestamp_ms": obj_ts, "rate": obj_rate})
        batch_elapsed_a = time.monotonic() - t0

        batch_dl = dl_calls_nokey[batch_dl_start:]
        dl_ok_a = [c for c in batch_dl if c["status"] == 200]
        dl_fail_a = [c for c in batch_dl if c["status"] != 200]
        bytes_a = sum(c["bytes"] for c in batch_dl)
        gaps = [
            round(b - a, 3)
            for a, b in zip([c["start_s"] for c in batch_dl], [c["start_s"] for c in batch_dl][1:])
        ]
        for call in dl_calls_nokey:
            call.pop("start_s", None)
        phase_a["batch"] = {
            "object_count": len(batch_a),
            "elapsed_s": round(batch_elapsed_a, 4),
            "bytes_transferred": bytes_a,
            "throughput_mib_s": round(bytes_a / 1024**2 / batch_elapsed_a, 4) if batch_elapsed_a > 0 else 0.0,
            "ok_requests": len(dl_ok_a),
            "failed_requests": len(dl_fail_a),
            "http_429_count": sum(1 for c in batch_dl if c["status"] == 429),
            "concurrency": "serial (SDK forces max_workers=1 on keyless path)",
            "request_gap_s_mean": round(sum(gaps) / len(gaps), 3) if gaps else None,
        }
        phase_a["auth_header_observations"] = auth_obs_nokey
        phase_a["http_calls"] = http_calls_nokey
        phase_a["download_calls"] = dl_calls_nokey
        evidence["phases"]["no_key_api"] = phase_a

        # ------------------------------------------------- B: API-key auto -> S3-compatible
        src_key = CryptoHFTDataSource(api_key=secret, transport="auto")
        assert src_key.has_api_key, "keyed source must carry the key"
        assert src_key.transport == "s3", src_key.transport

        keyed_http = src_key._client._http_client
        auth_obs_keyed: list[dict] = []
        orig_auth_keyed = keyed_http._get_auth_headers

        def wrap_auth_keyed():
            headers = orig_auth_keyed()
            auth_obs_keyed.append({name: bool(value) for name, value in headers.items()})
            return headers

        keyed_http._get_auth_headers = wrap_auth_keyed

        http_calls_keyed: list[dict] = []
        orig_http_req_keyed = keyed_http.session.request

        def wrap_http_req_keyed(method, url, **kwargs):
            t0 = time.monotonic()
            response = orig_http_req_keyed(method, url, **kwargs)
            req_headers = kwargs.get("headers") or {}
            http_calls_keyed.append(
                {
                    "method": method,
                    "url_path": urlparse(url).path,
                    "has_x_api_key_header": any(k.lower() == "x-api-key" for k in req_headers),
                    "status": response.status_code,
                    "elapsed_s": round(time.monotonic() - t0, 4),
                }
            )
            return response

        keyed_http.session.request = wrap_http_req_keyed

        fallback_attempts: list[str] = []

        def assert_no_fallback(*_args, **_kwargs):
            fallback_attempts.append("_download_object_via_api")
            raise AssertionError("S3 phase must not fall back to the Worker download endpoint")

        src_key._client._download_object_via_api = assert_no_fallback  # type: ignore[method-assign]

        phase_b: dict = {"label": "API-key authenticated -> S3-compatible", "transport": "s3", "authenticated": True}

        t0 = time.monotonic()
        syms_keyed = src_key.list_symbols(EXCHANGE, data_type="mark_price")
        phase_b["authenticated_metadata"] = {
            "endpoint": "GET /v1/symbols",
            "symbol_count": len(syms_keyed),
            "elapsed_s": round(time.monotonic() - t0, 4),
        }

        from cryptohftdata.bulk import BulkObject, download_object

        provider = src_key._client._bulk_credential_provider(max_workers=MAX_WORKERS)
        t0 = time.monotonic()
        s3 = provider.client()
        cred_elapsed = time.monotonic() - t0
        phase_b["s3_credentials"] = {
            "endpoint": "POST /s3-credentials",
            "success": s3 is not None,
            "bucket": provider.bucket,
            "elapsed_s": round(cred_elapsed, 4),
            "ttl_seconds": max(int(provider._expires_at.timestamp() - time.time()), 0) if provider._expires_at else None,
        }

        s3_list_calls: list[dict] = []
        orig_list = s3.list_objects_v2

        def wrap_list(*args, **kwargs):
            t0 = time.monotonic()
            page = orig_list(*args, **kwargs)
            contents = page.get("Contents", []) or []
            s3_list_calls.append(
                {
                    "prefix": kwargs.get("Prefix"),
                    "page_keys": len(contents),
                    "elapsed_s": round(time.monotonic() - t0, 4),
                }
            )
            return page

        s3.list_objects_v2 = wrap_list  # type: ignore[method-assign]

        s3_get_calls: list[dict] = []
        orig_get = s3.get_object

        def wrap_s3_get(*args, **kwargs):
            t0 = time.monotonic()
            result = orig_get(*args, **kwargs)
            s3_get_calls.append(
                {
                    "key": kwargs.get("Key"),
                    "content_length": int(result.get("ContentLength") or 0),
                    "elapsed_s": round(time.monotonic() - t0, 4),
                }
            )
            return result

        s3.get_object = wrap_s3_get  # type: ignore[method-assign]

        wanted = {
            f"{EXCHANGE}/{DAY.isoformat()}/{hour:02d}/{symbol}_mark_price.parquet"
            for symbol in SYMBOLS
            for hour in BOUNDARY_HOURS
        }
        t0 = time.monotonic()
        listed: dict[str, int] = {}
        for hour in BOUNDARY_HOURS:
            prefix = f"{EXCHANGE}/{DAY.isoformat()}/{hour:02d}/"
            paginator = s3.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=provider.bucket, Prefix=prefix):
                for item in page.get("Contents", []) or []:
                    k = str(item.get("Key", ""))
                    if k in wanted:
                        listed[k] = int(item.get("Size", 0))
        listing_elapsed = time.monotonic() - t0
        missing = sorted(wanted - set(listed))
        spelling = "parquet" if listed and all(k.endswith(".parquet") for k in listed) else (
            "parquet.zst" if listed and all(k.endswith(".parquet.zst") for k in listed) else "mixed/unknown"
        )
        phase_b["listing"] = {
            "kind": "S3 ListObjectsV2 exact-prefix listing (API-key credentials)",
            "wanted_objects": len(wanted),
            "listed_objects": len(listed),
            "elapsed_s": round(listing_elapsed, 4),
            "stored_spelling": spelling,
            "found": sorted(listed.items()),
            "missing": missing,
        }
        if missing:
            raise RuntimeError(
                "S3 listing found only {}/{} wanted objects (stored spelling={}); missing={}".format(
                    len(listed), len(wanted), spelling, missing
                )
            )

        single_key = f"{EXCHANGE}/{DAY.isoformat()}/00/{SYMBOLS[0]}_mark_price.parquet"
        with tempfile.TemporaryDirectory(prefix="chd-spike-s3-single-") as tmp:
            obj = BulkObject(
                key=single_key,
                size=listed.get(single_key, 0),
                exchange=EXCHANGE,
                symbol=SYMBOLS[0],
                data_type="mark_price",
                date=DAY.isoformat(),
                hour="00",
                dest_path=Path(tmp) / f"{SYMBOLS[0]}-{DAY:%Y%m%d}-00.parquet",
            )
            t0 = time.monotonic()
            transferred = download_object(provider, obj, decompress=True)
            single_elapsed = time.monotonic() - t0
        phase_b["single_object"] = {
            "object_key": single_key,
            "bytes": transferred,
            "elapsed_s": round(single_elapsed, 4),
        }

        # Download-only S3 benchmark (no listing): 9 objects, parallel GETs.
        with tempfile.TemporaryDirectory(prefix="chd-spike-s3-batch-") as tmp:
            objs = [
                BulkObject(
                    key=f"{EXCHANGE}/{DAY.isoformat()}/{hour:02d}/{symbol}_mark_price.parquet",
                    size=listed[f"{EXCHANGE}/{DAY.isoformat()}/{hour:02d}/{symbol}_mark_price.parquet"],
                    exchange=EXCHANGE,
                    symbol=symbol,
                    data_type="mark_price",
                    date=DAY.isoformat(),
                    hour=f"{hour:02d}",
                    dest_path=Path(tmp) / f"{symbol}-{hour:02d}.parquet",
                )
                for symbol in SYMBOLS
                for hour in BOUNDARY_HOURS
            ]
            t0 = time.monotonic()
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
                dl_bytes_b = list(pool.map(lambda obj: download_object(provider, obj, True), objs))
            batch_dl_elapsed_b = time.monotonic() - t0
        phase_b["batch_download_only"] = {
            "object_count": len(objs),
            "elapsed_s": round(batch_dl_elapsed_b, 4),
            "bytes_transferred": sum(b or 0 for b in dl_bytes_b),
            "throughput_mib_s": round(sum(b or 0 for b in dl_bytes_b) / 1024**2 / batch_dl_elapsed_b, 4)
            if batch_dl_elapsed_b > 0
            else 0.0,
            "ok_objects": sum(1 for b in dl_bytes_b if b),
            "failed_objects": sum(1 for b in dl_bytes_b if not b),
            "concurrency": f"parallel, max_workers={MAX_WORKERS}",
            "listing_included": False,
        }

        boundaries = [(DAY, hour, boundary_ms(DAY, hour)) for hour in BOUNDARY_HOURS]
        t0 = time.monotonic()
        proofs = src_key.prove_funding_objects_s3(
            boundaries=boundaries,
            symbols=list(SYMBOLS),
            exchange=EXCHANGE,
            data_type="mark_price",
            max_workers=MAX_WORKERS,
        )
        batch_elapsed_b = time.monotonic() - t0
        bytes_b = sum(p.downloaded_size_bytes for p in proofs)
        phase_b["batch"] = {
            "object_count": len(proofs),
            "elapsed_s": round(batch_elapsed_b, 4),
            "bytes_transferred": bytes_b,
            "listed_bytes": sum(p.listed_size_bytes for p in proofs),
            "throughput_mib_s": round(bytes_b / 1024**2 / batch_elapsed_b, 4) if batch_elapsed_b > 0 else 0.0,
            "ok_objects": len(proofs),
            "failed_objects": 0,
            "http_429_count": sum(1 for c in http_calls_keyed if c.get("status") == 429),
            "concurrency": f"parallel, max_workers={MAX_WORKERS}",
            "fallback_attempted": bool(fallback_attempts),
            "listing_included": True,
            "proofs": [
                {
                    "object_key": p.object_key,
                    "listed_size_bytes": p.listed_size_bytes,
                    "downloaded_size_bytes": p.downloaded_size_bytes,
                    "sha256": p.sha256,
                    "source_rows": p.source_rows,
                }
                for p in proofs
            ],
        }
        phase_b["auth_header_observations"] = auth_obs_keyed
        phase_b["http_calls"] = http_calls_keyed
        phase_b["s3_list_calls"] = s3_list_calls
        phase_b["s3_get_calls"] = s3_get_calls
        evidence["phases"]["api_key_s3"] = phase_b

        # ------------------------------------------------------------- verdict
        a = phase_a["batch"]
        b = phase_b["batch"]
        b_dl = phase_b["batch_download_only"]
        s3_ok = (
            src_key.transport == "s3"
            and phase_b["s3_credentials"]["success"]
            and len(proofs) == len(wanted)
            and not fallback_attempts
            and b["failed_objects"] == 0
            and any("X-API-Key" in obs for obs in auth_obs_keyed)
        )
        faster = (
            a["elapsed_s"] > 0
            and b_dl["elapsed_s"] < a["elapsed_s"]
            and b_dl["throughput_mib_s"] > a["throughput_mib_s"]
        )
        evidence["verdict"] = "PASS" if s3_ok else "FAIL"
        evidence["comparison"] = {
            "listing": {
                "no_key_api": phase_a["listing"]["kind"],
                "api_key_s3": phase_b["listing"]["kind"],
            },
            "single_object_elapsed_s": {
                "no_key_api": phase_a["single_object"]["elapsed_s"],
                "api_key_s3": phase_b["single_object"]["elapsed_s"],
            },
            "batch_elapsed_s": {
                "no_key_api_serial_downloads": a["elapsed_s"],
                "api_key_s3_parallel_downloads": b_dl["elapsed_s"],
                "api_key_s3_incl_listing": b["elapsed_s"],
            },
            "batch_throughput_mib_s": {
                "no_key_api": a["throughput_mib_s"],
                "api_key_s3_download_only": b_dl["throughput_mib_s"],
            },
            "batch_error_rate": {
                "no_key_api": round(a["failed_requests"] / max(a["object_count"], 1), 4),
                "api_key_s3": 0.0,
            },
            "authenticated": True,
            "transport": "s3",
            "fallback": False,
            "s3_clearly_faster": faster,
        }
    except Exception as exc:  # noqa: BLE001 - fail-closed with redaction
        evidence["error"] = sanitize_text(str(exc), secret)
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        (EVIDENCE_DIR / "evidence.json").write_text(
            json.dumps(sanitize_obj(evidence, secret), indent=2, sort_keys=True), encoding="utf-8"
        )
        print("FAIL-CLOSED:", sanitize_text(str(exc), secret), file=sys.stderr)
        return 2

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    (EVIDENCE_DIR / "evidence.json").write_text(
        json.dumps(sanitize_obj(evidence, secret), indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(sanitize_obj(evidence, secret), indent=2, sort_keys=True))
    return 0 if evidence["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
