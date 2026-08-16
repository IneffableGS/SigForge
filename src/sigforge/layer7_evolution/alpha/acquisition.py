"""Production Alpha raw data acquisition (Binance official API, read-only).

Downloads SOL/USDT historical series from Binance FAPI into a deterministic,
idempotent, provenance-tracked raw artifact directory. This module never
touches trading state, never uses BTC substitution, and never fabricates
data. Raw -> normalized -> feature -> label reconstruction happens in
``dataset.py``.

Raw artifact layout (``data/production_alpha/sol_usdt/``)::

    raw/klines_1h.csv
    raw/funding.csv
    raw/open_interest_1h.csv
    manifest.json
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

BINANCE_FAPI = "https://fapi.binance.com"
DEFAULT_LIMIT = 1000
OI_LIMIT = 500

HttpGetter = Callable[[dict[str, Any]], Any]


def _utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).isoformat()


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def _request(
    http_get: HttpGetter | None,
    url: str,
    params: dict[str, Any],
    *,
    retries: int = 4,
) -> Any:
    """Perform one API call; ``http_get`` is injectable for tests/offline."""
    if http_get is not None:
        return http_get({"url": url, **params})
    import requests
    import time

    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            response = requests.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        except Exception as exc:  # noqa: BLE001 - retry transient network errors
            last_error = exc
            if attempt < retries - 1:
                time.sleep(min(2 ** attempt, 8))
    assert last_error is not None
    raise last_error


def fetch_binance_klines(
    symbol: str,
    interval: str,
    *,
    start_ms: int,
    end_ms: int | None = None,
    http_get: HttpGetter | None = None,
    now_ms: int | None = None,
) -> list[dict[str, Any]]:
    """Paginate ``fapi/v1/klines`` for one symbol/interval into dict rows.

    Rows carry ISO-UTC timestamps plus the raw millisecond fields. Unclosed
    candles (close_time in the future) are dropped so the artifact only
    contains completed bars.
    """

    now = now_ms if now_ms is not None else _now_ms()
    end = end_ms if end_ms is not None else now
    rows: list[dict[str, Any]] = []
    cursor = start_ms
    seen: set[int] = set()
    while cursor <= end:
        page = _request(
            http_get,
            f"{BINANCE_FAPI}/fapi/v1/klines",
            {"symbol": symbol, "interval": interval, "startTime": cursor, "limit": DEFAULT_LIMIT},
        )
        if not isinstance(page, list) or not page:
            break
        page_rows: list[dict[str, Any]] = []
        for raw in page:
            open_time = int(raw[0])
            close_time = int(raw[6])
            if open_time in seen:
                continue
            if close_time > now:
                continue  # candle not closed yet
            seen.add(open_time)
            page_rows.append(
                {
                    "open_time_ms": open_time,
                    "close_time_ms": close_time,
                    "timestamp_utc": _utc(open_time),
                    "open": float(raw[1]),
                    "high": float(raw[2]),
                    "low": float(raw[3]),
                    "close": float(raw[4]),
                    "volume": float(raw[5]),
                    "quote_volume": float(raw[7]),
                    "trade_count": int(raw[8]),
                }
            )
        if not page_rows:
            break
        rows.extend(page_rows)
        next_cursor = page_rows[-1]["close_time_ms"] + 1
        if next_cursor <= cursor:
            break  # no progress guard (defensive; API pages are ordered)
        cursor = next_cursor
        if cursor > end:
            break
    rows.sort(key=lambda row: row["open_time_ms"])
    return rows


def fetch_binance_funding(
    symbol: str,
    *,
    start_ms: int,
    end_ms: int | None = None,
    http_get: HttpGetter | None = None,
) -> list[dict[str, Any]]:
    """Paginate ``fapi/v1/fundingRate`` history into dict rows."""

    now = _now_ms()
    end = end_ms if end_ms is not None else now
    rows: list[dict[str, Any]] = []
    cursor = start_ms
    seen: set[int] = set()
    while cursor <= end:
        page = _request(
            http_get,
            f"{BINANCE_FAPI}/fapi/v1/fundingRate",
            {"symbol": symbol, "startTime": cursor, "limit": DEFAULT_LIMIT},
        )
        if not isinstance(page, list) or not page:
            break
        page_rows: list[dict[str, Any]] = []
        for raw in page:
            funding_time = int(raw["fundingTime"])
            if funding_time in seen:
                continue
            seen.add(funding_time)
            page_rows.append(
                {
                    "funding_time_ms": funding_time,
                    "timestamp_utc": _utc(funding_time),
                    "funding_rate": float(raw["fundingRate"]),
                }
            )
        if not page_rows:
            break
        rows.extend(page_rows)
        next_cursor = page_rows[-1]["funding_time_ms"] + 1
        if next_cursor <= cursor:
            break
        cursor = next_cursor
        if cursor > end:
            break
    rows.sort(key=lambda row: row["funding_time_ms"])
    return rows


def fetch_binance_oi_hist(
    symbol: str,
    *,
    period: str = "1h",
    http_get: HttpGetter | None = None,
) -> list[dict[str, Any]]:
    """Fetch most recent ``futures/data/openInterestHist`` (API keeps ~30d)."""

    page = _request(
        http_get,
        f"{BINANCE_FAPI}/futures/data/openInterestHist",
        {"symbol": symbol, "period": period, "limit": OI_LIMIT},
    )
    if not isinstance(page, list):
        return []
    rows = [
        {
            "timestamp_utc": _utc(int(raw["timestamp"])),
            "sum_open_interest": float(raw["sumOpenInterest"]),
        }
        for raw in page
    ]
    rows.sort(key=lambda row: row["timestamp_utc"])
    return rows


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row[field] for field in fields})


def acquire_sol_raw_dataset(
    out_dir: str | Path,
    *,
    symbol: str = "SOL/USDT",
    start_ms: int | None = None,
    end_ms: int | None = None,
    http_get: HttpGetter | None = None,
    now_ms: int | None = None,
) -> dict[str, Any]:
    """Acquire the full SOL raw series set and write provenance manifest.

    Deterministic and idempotent: re-running with the same window rewrites the
    same CSV rows. Returns the manifest payload (also persisted).
    """

    root = Path(out_dir)
    raw_dir = root / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    exchange_symbol = symbol.replace("/", "")
    start = start_ms if start_ms is not None else 0
    now = now_ms if now_ms is not None else _now_ms()
    end = end_ms if end_ms is not None else now

    klines = fetch_binance_klines(
        exchange_symbol, "1h", start_ms=start, end_ms=end, http_get=http_get, now_ms=now
    )
    # Binance ignores startTime=0 for fundingRate and returns only the most
    # recent page; a positive startTime returns the full contract history.
    funding = fetch_binance_funding(
        exchange_symbol, start_ms=max(start, 1), end_ms=end, http_get=http_get
    )
    oi = fetch_binance_oi_hist(exchange_symbol, http_get=http_get)

    _write_csv(
        raw_dir / "klines_1h.csv",
        klines,
        [
            "timestamp_utc",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "quote_volume",
            "trade_count",
            "open_time_ms",
            "close_time_ms",
        ],
    )
    _write_csv(
        raw_dir / "funding.csv",
        funding,
        ["timestamp_utc", "funding_rate", "funding_time_ms"],
    )
    _write_csv(
        raw_dir / "open_interest_1h.csv",
        oi,
        ["timestamp_utc", "sum_open_interest"],
    )

    def _range(rows: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "rows": len(rows),
            "first": rows[0]["timestamp_utc"] if rows else None,
            "last": rows[-1]["timestamp_utc"] if rows else None,
        }

    manifest = {
        "symbol": symbol,
        "source": "binance_fapi",
        "endpoint": {
            "klines": "fapi/v1/klines",
            "funding": "fapi/v1/fundingRate",
            "open_interest": "futures/data/openInterestHist",
        },
        "acquired_at": _utc(now),
        "window_ms": {"start": start, "end": end},
        "series": {
            "klines_1h": _range(klines),
            "funding": _range(funding),
            "open_interest_1h": _range(oi),
        },
        "deterministic": True,
    }
    (raw_dir.parent / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return manifest
