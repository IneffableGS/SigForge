"""Pinned CryptoHFTData SDK wrapper for research data acquisition.

Design constraints (see docs/superpowers/specs/2026-08-27-cryptohftdata-adapter-design.md):
- SDK is pinned to cryptohftdata==0.7.0.
- SDK 0.7.0 double-prefixes ``/v1/`` when the client default base_url is used;
  this wrapper normalizes base_url to the verified workaround root
  ``https://api.cryptohftdata.com``.
- Default transport is the no-key API path; S3 is only used when an API key
  is present. No key is ever assumed.
- All external data acquisition is fail-closed.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import math
import time
import tempfile
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional, Sequence

import pandas as pd

from .canonical import extract_funding_rows
from .errors import (
    CryptoHFTDataError,
    DataValidationError,
    MissingDataError,
    SdkCompatibilityError,
)

PINNED_SDK_VERSION = "0.7.0"
DEFAULT_API_BASE = "https://api.cryptohftdata.com"
SDK_DEFAULT_BASE = "https://api.cryptohftdata.com/v1"
CANDLE_INTERVAL = "4h"
CANDLE_INTERVAL_MS = 14_400_000
FUNDING_HOURS_DEFAULT = (0, 8, 16)
FUNDING_DATA_TYPE = "mark_price"

_UTC = _dt.timezone.utc


@dataclass(frozen=True)
class CandleCoverage:
    """Aggregated 4h coverage for one symbol from the source manifest."""

    symbol: str
    partitions: int
    first_open_time_ms: Optional[int]
    last_open_time_ms: Optional[int]
    gap_count: int
    interval: str = CANDLE_INTERVAL


@dataclass(frozen=True)
class FundingObjectProof:
    """Evidence from one complete mark-price object (never a secret)."""

    object_key: str
    boundary_ms: int
    symbol: str
    listed_size_bytes: int
    downloaded_size_bytes: int
    parsed_size_bytes: int
    sha256: str
    source_rows: int
    funding_time_ms: int
    funding_rate: float

    def evidence(self) -> dict[str, Any]:
        return {
            "object_key": self.object_key,
            "boundary_ms": self.boundary_ms,
            "symbol": self.symbol,
            "listed_size_bytes": self.listed_size_bytes,
            "downloaded_size_bytes": self.downloaded_size_bytes,
            "parsed_size_bytes": self.parsed_size_bytes,
            "sha256": self.sha256,
            "source_rows": self.source_rows,
            "funding_time_ms": self.funding_time_ms,
            "funding_rate": self.funding_rate,
        }


def _require_sdk_version(chd: Any) -> None:
    version = getattr(chd, "__version__", "unknown")
    if version != PINNED_SDK_VERSION:
        raise SdkCompatibilityError(
            f"cryptohftdata SDK version {version!r} != pinned {PINNED_SDK_VERSION!r}; "
            "refusing to run against an unpinned SDK"
        )


class CryptoHFTDataSource:
    """Thin, pinned wrapper around the cryptohftdata 0.7.0 client.

    Usage (research only):
        source = CryptoHFTDataSource()                      # no-key default
        source = CryptoHFTDataSource(api_key=os.environ.get("CRYPTOHFTDATA_API_KEY"))
    """

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: str = DEFAULT_API_BASE,
        transport: str = "auto",
        max_workers: int = 8,
    ) -> None:
        if transport not in ("auto", "api", "s3"):
            raise CryptoHFTDataError(f"unknown transport {transport!r}; use auto/api/s3")
        try:
            import cryptohftdata as chd
            from cryptohftdata.client import CryptoHFTDataClient
        except ImportError as exc:  # pragma: no cover - env guard
            raise CryptoHFTDataError(
                "cryptohftdata is not installed; install with `pip install -e .[research-data]`"
            ) from exc
        _require_sdk_version(chd)
        # SDK 0.7.0 workaround: strip a trailing /v1 so HTTPClient's urljoin
        # does not produce /v1/v1/... (verified against the live API).
        stripped = base_url.rstrip("/")
        if stripped.endswith("/v1"):
            stripped = stripped.removesuffix("/v1")
        base_url = stripped or DEFAULT_API_BASE
        self._chd = chd
        self._api_key = api_key
        self._transport = transport
        self._max_workers = max_workers
        self._client = CryptoHFTDataClient(
            base_url=base_url, api_key=api_key, use_jwt=False
        )

    # -- discovery ----------------------------------------------------------

    def list_exchanges(self) -> list[str]:
        return [v for v in vars(self._chd.exchanges).values() if isinstance(v, str)]

    def exchange_info(self, exchange: str) -> dict[str, Any]:
        return self._client.get_exchange_info(exchange)

    def list_symbols(self, exchange: str, data_type: str = "candles") -> list[str]:
        # SDK 0.7.0 calls endpoint "symbols"; with the workaround base_url the
        # correct absolute path is /v1/symbols, so prefix v1 ourselves.
        response = self._client._http_client.get(  # noqa: SLF001
            "v1/symbols", params={"exchange": exchange, "data_type": data_type}
        )
        symbols = response.get("symbols", []) if isinstance(response, dict) else []
        if not isinstance(symbols, list):
            raise CryptoHFTDataError("unexpected symbols response shape")
        return [str(s) for s in symbols]

    # -- candles ------------------------------------------------------------

    def candle_manifest(self, symbol: str, exchange: str = "binance_futures") -> dict[str, Any]:
        return self._client._http_client.get(  # noqa: SLF001
            "v1/candles/manifest",
            params={"exchange": exchange, "symbol": symbol},
        )

    def candle_coverage(
        self,
        symbol: str,
        exchange: str = "binance_futures",
        interval: str = CANDLE_INTERVAL,
    ) -> CandleCoverage:
        manifest = self.candle_manifest(symbol, exchange=exchange)
        parts = manifest.get("partitions", [])
        firsts: list[int] = []
        lasts: list[int] = []
        gaps = 0
        for part in parts:
            cov = (part.get("coverage") or {}).get(interval)
            if not cov:
                continue
            if cov.get("first_open_time") is not None:
                firsts.append(int(cov["first_open_time"]))
            if cov.get("last_open_time") is not None:
                lasts.append(int(cov["last_open_time"]))
            gaps += int(cov.get("gap_count") or 0)
        return CandleCoverage(
            symbol=symbol,
            partitions=len(parts),
            first_open_time_ms=min(firsts) if firsts else None,
            last_open_time_ms=max(lasts) if lasts else None,
            gap_count=gaps,
            interval=interval,
        )

    def fetch_candles(
        self,
        symbol: str,
        *,
        start_ms: int,
        end_ms: int,
        exchange: str = "binance_futures",
        interval: str = CANDLE_INTERVAL,
    ) -> pd.DataFrame:
        start_dt = _dt.datetime.fromtimestamp(start_ms / 1000, tz=_UTC)
        end_dt = _dt.datetime.fromtimestamp(end_ms / 1000, tz=_UTC)
        frame = self._client.get_candles(
            exchange, symbol, interval, start_dt, end_dt, allow_partial=False
        )
        _validate_candle_frame(frame, symbol, start_ms, end_ms)
        return frame

    # -- funding (mark_price boundary-hour objects) -------------------------

    def funding_object_key(
        self,
        symbol: str,
        day: _dt.date,
        hour: int,
        *,
        exchange: str = "binance_futures",
        data_type: str = FUNDING_DATA_TYPE,
    ) -> str:
        return f"{exchange}/{day.isoformat()}/{hour:02d}/{symbol}_{data_type}.parquet"

    def funding_boundaries(
        self,
        start_ms: int,
        end_ms: int,
        hours: Sequence[int] = FUNDING_HOURS_DEFAULT,
    ) -> list[tuple[_dt.date, int, int]]:
        """Return (date, hour, boundary_ms) for each required funding settlement."""
        start_dt = _dt.datetime.fromtimestamp(start_ms / 1000, tz=_UTC)
        end_dt = _dt.datetime.fromtimestamp(end_ms / 1000, tz=_UTC)
        out: list[tuple[_dt.date, int, int]] = []
        day = start_dt.date()
        last_day = end_dt.date()
        while day <= last_day:
            for hour in sorted(hours):
                boundary = _dt.datetime(day.year, day.month, day.day, hour, tzinfo=_UTC)
                b_ms = int(boundary.timestamp() * 1000)
                if start_ms <= b_ms <= end_ms:
                    out.append((day, hour, b_ms))
            day += _dt.timedelta(days=1)
        return out

    def fetch_funding_rows(
        self,
        symbol: str,
        *,
        start_ms: int,
        end_ms: int,
        exchange: str = "binance_futures",
        hours: Sequence[int] = FUNDING_HOURS_DEFAULT,
    ) -> list[tuple[int, float]]:
        """Fetch one (boundary_ms, funding_rate) row per 8h settlement.

        Fail-closed: every required boundary-hour object must exist and yield
        a valid funding row; otherwise MissingDataError.
        """
        boundaries = self.funding_boundaries(start_ms, end_ms, hours=hours)
        if not boundaries:
            raise CryptoHFTDataError("funding range contains no boundary hours")
        rows: list[tuple[int, float]] = []
        for day, hour, boundary_ms in boundaries:
            key = self.funding_object_key(symbol, day, hour, exchange=exchange)
            frame = self._client._download_single_file(key)  # noqa: SLF001
            if frame is None or frame.empty:
                raise MissingDataError(
                    f"missing mark_price object for funding boundary: {key}"
                )
            rows.append(extract_funding_rows(frame, boundary_ms))
        _validate_funding_rows(rows, symbol)
        return rows

    def fetch_funding_boundary(
        self,
        symbol: str,
        *,
        boundary_ms: int,
        exchange: str = "binance_futures",
    ) -> tuple[str, int, float]:
        """Fetch and extract one exact boundary; return (object_key, ts, rate).

        This method exists so callers can retain the exact source object
        identifier without retaining the large mark_price payload.
        """
        dt = _dt.datetime.fromtimestamp(boundary_ms / 1000, tz=_UTC)
        if dt.hour not in FUNDING_HOURS_DEFAULT or (dt.minute, dt.second) != (0, 0):
            raise CryptoHFTDataError(f"non-boundary funding timestamp: {dt.isoformat()}")
        key = self.funding_object_key(symbol, dt.date(), dt.hour, exchange=exchange)
        frame = self._client._download_single_file(key)  # noqa: SLF001
        if frame is None or frame.empty:
            raise MissingDataError(f"missing mark_price object for funding boundary: {key}")
        ts_ms, rate = extract_funding_rows(frame, boundary_ms)
        _validate_funding_rows([(ts_ms, rate)], symbol)
        return key, ts_ms, rate

    def fetch_funding_boundary_proof_api(
        self,
        *,
        symbol: str,
        boundary_ms: int,
        exchange: str = "binance_futures",
        data_type: str = FUNDING_DATA_TYPE,
        retry_count: int = 0,
    ) -> FundingObjectProof:
        """Fully download one exact boundary through the SDK's API transport.

        The SDK worker path enforces keyless pacing and retry behavior. The
        complete payload is hashed and parsed, then the temporary object is
        deleted. No listing claim is made on this path.
        """
        from cryptohftdata.bulk import BulkObject

        dt = _dt.datetime.fromtimestamp(boundary_ms / 1000, tz=_UTC)
        if dt.hour not in FUNDING_HOURS_DEFAULT or (dt.minute, dt.second) != (0, 0):
            raise CryptoHFTDataError(f"non-boundary funding timestamp: {dt.isoformat()}")
        key = self.funding_object_key(symbol, dt.date(), dt.hour, exchange=exchange)
        with tempfile.TemporaryDirectory(prefix="sigforge-chd-api-proof-") as temp:
            obj = BulkObject(
                key=key,
                size=0,
                exchange=exchange,
                symbol=symbol,
                data_type=data_type,
                date=dt.date().isoformat(),
                hour=f"{dt.hour:02d}",
                dest_path=Path(temp) / f"{symbol}-{dt.date():%Y%m%d}-{dt.hour:02d}.parquet",
            )
        try:
            transferred = self._client._download_object_via_api(obj, decompress=True)  # noqa: SLF001
            if transferred is None or not obj.dest_path.exists():
                raise MissingDataError(
                    f"missing mark_price object for funding boundary: {key}"
                )
            payload = obj.dest_path.read_bytes()
            if transferred <= 0 or len(payload) <= 0:
                raise CryptoHFTDataError(f"empty downloaded object: {key}")
            frame = pd.read_parquet(obj.dest_path)
        except Exception:
            obj.dest_path.unlink(missing_ok=True)
            if retry_count < 3:
                time.sleep(min(2**retry_count, 8))
                return self.fetch_funding_boundary_proof_api(
                    symbol=symbol,
                    boundary_ms=boundary_ms,
                    exchange=exchange,
                    data_type=data_type,
                    retry_count=retry_count + 1,
                )
            raise
        source_rows = int(len(frame))
        ts_ms, rate = extract_funding_rows(frame, boundary_ms)
        _validate_funding_rows([(ts_ms, rate)], symbol)
        if ts_ms != boundary_ms:
            raise CryptoHFTDataError(f"funding timestamp mismatch for {key}: {ts_ms} != {boundary_ms}")
        return FundingObjectProof(
            object_key=obj.key,
            boundary_ms=boundary_ms,
            symbol=symbol,
            listed_size_bytes=0,
            downloaded_size_bytes=transferred,
            parsed_size_bytes=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
            source_rows=source_rows,
            funding_time_ms=ts_ms,
            funding_rate=rate,
        )

    def prove_funding_objects_s3(
        self,
        *,
        boundaries: Sequence[tuple[_dt.date, int, int]],
        symbols: Sequence[str],
        exchange: str = "binance_futures",
        data_type: str = FUNDING_DATA_TYPE,
        max_workers: int = 8,
    ) -> list[FundingObjectProof]:
        """List, fully download, hash, parse, and extract every required object."""
        if not self.has_api_key:
            raise CryptoHFTDataError("S3 funding proof requires an API key")
        if max_workers <= 0:
            raise CryptoHFTDataError("max_workers must be positive")

        from cryptohftdata.bulk import BulkObject, S3CredentialProvider, download_object

        provider = S3CredentialProvider(
            self._client._request_s3_credentials, max_workers=max_workers  # noqa: SLF001
        )
        provider.client()

        wanted: dict[str, int] = {}
        for day, hour, boundary_ms in boundaries:
            dt = _dt.datetime(day.year, day.month, day.day, hour, tzinfo=_UTC)
            if int(dt.timestamp() * 1000) != boundary_ms:
                raise CryptoHFTDataError(f"boundary/date mismatch at {day} {hour}")
            if dt.hour not in FUNDING_HOURS_DEFAULT or (dt.minute, dt.second) != (0, 0):
                raise CryptoHFTDataError(f"non-boundary funding timestamp: {dt.isoformat()}")
            for symbol in symbols:
                key = self.funding_object_key(
                    symbol, day, hour, exchange=exchange, data_type=data_type
                )
                if key in wanted:
                    raise CryptoHFTDataError(f"duplicate required funding object: {key}")
                wanted[key] = boundary_ms

        # Exact boundary prefix listing gives existence plus authoritative size
        # without listing all 24 hours or downloading full mark_price mirrors.
        listed: dict[str, int] = {}
        seen_prefixes: set[str] = set()
        for boundary_key in wanted:
            prefix = boundary_key.rsplit("/", 1)[0] + "/"
            if prefix in seen_prefixes:
                continue
            seen_prefixes.add(prefix)
            paginator = provider.client().get_paginator("list_objects_v2")
            found = False
            for page in paginator.paginate(Bucket=provider.bucket, Prefix=prefix):
                for item in page.get("Contents", []) or []:
                    key = str(item.get("Key", ""))
                    listed[key] = int(item.get("Size", 0))
                    if key == boundary_key:
                        found = True
            if not found:
                raise MissingDataError(
                    f"required funding object missing from S3 listing: {boundary_key}"
                )

        missing = sorted(key for key in wanted if key not in listed)
        if missing:
            raise MissingDataError(
                f"missing {len(missing)} required funding objects; first={missing[0]}"
            )

        def validate_one(boundary_key: str) -> FundingObjectProof:
            boundary_ms = wanted[boundary_key]
            dt = _dt.datetime.fromtimestamp(boundary_ms / 1000, tz=_UTC)
            filename = boundary_key.rsplit("/", 1)[1]
            symbol = filename[: -(len(data_type) + len(".parquet") + 1)]
            obj = BulkObject(
                key=boundary_key,
                size=listed[boundary_key],
                exchange=exchange,
                symbol=symbol,
                data_type=data_type,
                date=dt.date().isoformat(),
                hour=f"{dt.hour:02d}",
                dest_path=work_root
                / f"{symbol}-{dt.date():%Y%m%d}-{dt.hour:02d}.parquet",
            )
            transferred = download_object(provider, obj, decompress=True)
            if transferred is None or not obj.dest_path.exists():
                raise MissingDataError(f"S3 download returned no object: {boundary_key}")
            payload = obj.dest_path.read_bytes()
            expected = listed[boundary_key]
            if expected and transferred != expected:
                raise CryptoHFTDataError(
                    f"content size mismatch for {boundary_key}: listed={expected} "
                    f"transferred={transferred} parsed={len(payload)}"
                )
            frame = pd.read_parquet(obj.dest_path)
            source_rows = int(len(frame))
            ts_ms, rate = extract_funding_rows(frame, boundary_ms)
            _validate_funding_rows([(ts_ms, rate)], symbol)
            if ts_ms != boundary_ms:
                raise CryptoHFTDataError(
                    f"funding timestamp mismatch for {boundary_key}: "
                    f"{ts_ms} != {boundary_ms}"
                )
            proof = FundingObjectProof(
                object_key=obj.key,
                boundary_ms=boundary_ms,
                symbol=symbol,
                listed_size_bytes=expected,
                downloaded_size_bytes=transferred,
                parsed_size_bytes=len(payload),
                sha256=hashlib.sha256(payload).hexdigest(),
                source_rows=source_rows,
                funding_time_ms=ts_ms,
                funding_rate=rate,
            )
            obj.dest_path.unlink(missing_ok=True)
            return proof

        work_root = Path(tempfile.mkdtemp(prefix="sigforge-chd-funding-proof-"))
        try:
            ordered_keys = sorted(wanted, key=lambda key: (wanted[key], key))
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                proofs = list(pool.map(validate_one, ordered_keys))
        finally:
            for path in work_root.rglob("*"):
                if path.is_file():
                    path.unlink(missing_ok=True)
            work_root.rmdir()

        expected_count = len(symbols) * len(boundaries)
        if len(proofs) != expected_count:
            raise CryptoHFTDataError(
                f"funding proof count mismatch: {len(proofs)} != {expected_count}"
            )
        return sorted(proofs, key=lambda proof: (proof.symbol, proof.boundary_ms))

    # -- metadata -----------------------------------------------------------

    @property
    def has_api_key(self) -> bool:
        return bool(self._api_key)

    @property
    def transport(self) -> str:
        if self._transport != "auto":
            return self._transport
        return "s3" if self.has_api_key else "api"


def _validate_candle_frame(
    frame: pd.DataFrame, symbol: str, start_ms: int, end_ms: int
) -> None:
    required = {"open_time", "open", "high", "low", "close", "base_volume"}
    if frame.empty:
        raise MissingDataError(f"no candles returned for {symbol}")
    missing_cols = required - set(frame.columns)
    if missing_cols:
        raise DataValidationError(f"{symbol}: candle frame missing columns {sorted(missing_cols)}")
    ts = frame["open_time"].astype("int64").tolist()
    if ts != sorted(ts) or len(set(ts)) != len(ts):
        raise DataValidationError(f"{symbol}: candle timestamps not strictly increasing/unique")
    if ts[0] < start_ms or ts[-1] > end_ms:
        raise DataValidationError(f"{symbol}: candle range outside requested window")
    diffs = [b - a for a, b in zip(ts, ts[1:])]
    if any(d != CANDLE_INTERVAL_MS for d in diffs):
        raise DataValidationError(f"{symbol}: candle spacing violation")
    opn = pd.to_numeric(frame["open"], errors="coerce")
    high = pd.to_numeric(frame["high"], errors="coerce")
    low = pd.to_numeric(frame["low"], errors="coerce")
    cls = pd.to_numeric(frame["close"], errors="coerce")
    for name, vals in (("open", opn), ("high", high), ("low", low), ("close", cls)):
        if vals.isna().any() or (vals <= 0).any():
            raise DataValidationError(f"{symbol}: non-positive or NaN {name}")
    extremes = pd.concat([opn, cls], axis=1)
    if (high < extremes.max(axis=1)).any() or (low > extremes.min(axis=1)).any():
        raise DataValidationError(f"{symbol}: OHLC inconsistency")
    vol = pd.to_numeric(frame["base_volume"], errors="coerce")
    if vol.isna().any() or (vol < 0).any():
        raise DataValidationError(f"{symbol}: negative/NaN base_volume")


def _validate_funding_rows(rows: list[tuple[int, float]], symbol: str) -> None:
    ts = [r[0] for r in rows]
    if ts != sorted(ts) or len(set(ts)) != len(ts):
        raise DataValidationError(f"{symbol}: funding boundaries not strictly increasing/unique")
    for _, rate in rows:
        if not isinstance(rate, float) or not math.isfinite(rate):
            raise DataValidationError(f"{symbol}: non-finite funding rate")
