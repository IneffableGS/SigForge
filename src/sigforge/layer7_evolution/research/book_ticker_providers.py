"""Provider-neutral historical level-1 book (book_ticker) acquisition adapters.

Pluggable route for historical data layer: a registry of providers whose files all
normalize to the shared quote-row contract consumed by
``MicrostructureStore -> StoreSpreadProvider ->
venue_cost_verified_from_provider``. The certification gate never changes when
the data source changes; only the acquisition front-end is provider-specific.

Adapters currently shipped:

- ``tardis.dev`` — Tardis ``binance-futures`` ``book_ticker`` CSV datasets
  (venue-native Binance USDS-M BBO; download fails closed without a key).
- ``binance-ws`` — forward self-collection: the collector's WORM files are
  already Tardis-compatible normalized CSVs (``worm.py``), so this adapter
  reuses the same layout/schema but tags rows with the venue-native source.

Any future vendor (e.g. a Binance-official or Kaiko file with a different
column layout) only needs a new ``QuoteSchema`` + provider class registered
here; nothing downstream changes. No data layer data is fabricated and unknown
providers fail closed.
"""

from __future__ import annotations

import csv
import gzip
import io
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Protocol, TypedDict, runtime_checkable


class L1AcquisitionError(RuntimeError):
    """Fail-closed error for any missing/invalid data layer acquisition input."""


TARDIS_DATASETS_BASE = "https://datasets.tardis.dev/v1"
TARDIS_EXCHANGE = "binance-futures"
TARDIS_BOOK_TICKER = "book_ticker"
TARDIS_API_KEY_ENV = "TARDIS_API_KEY"

# Tardis CSV ``book_ticker`` column order/schema (docs.tardis.dev, CSV
# datasets); timestamps are microseconds since epoch (UTC). The collector's
# normalized WORM CSVs (``rows.py``/``worm.py``) use the identical columns.
BOOK_TICKER_FIELDS = (
    "symbol",
    "timestamp",
    "local_timestamp",
    "ask_amount",
    "ask_price",
    "bid_price",
    "bid_amount",
)


class L1QuoteRow(TypedDict):
    """Shared quote-row contract consumed by ``MicrostructureStore.ingest``."""

    symbol: str
    ts_ms: int
    best_bid: float
    best_ask: float
    bid_qty: float
    ask_qty: float
    source: str


@dataclass(frozen=True)
class QuoteSchema:
    """Per-source CSV column mapping to the shared quote-row contract.

    ``ts_scale_to_ms`` is the divisor that converts the provider's raw
    timestamp field to milliseconds (1000 for microseconds, 1 for
    milliseconds).
    """

    symbol_field: str = "symbol"
    ts_field: str = "timestamp"
    ts_scale_to_ms: int = 1000
    bid_field: str = "bid_price"
    ask_field: str = "ask_price"
    bid_qty_field: str = "bid_amount"
    ask_qty_field: str = "ask_amount"


TARDIS_SCHEMA = QuoteSchema(ts_scale_to_ms=1000)  # µs timestamps -> ms
# The collector's WORM files are written with the Tardis-compatible columns
# (``rows.CSV_HEADER``), so the self-collected adapter shares the schema while
# overriding only the source tag and provider identity.
BINANCE_WS_NORMALIZED_SCHEMA = QuoteSchema()


def open_text(path: str | Path):
    """Open a CSV file as text, transparently decompressing gzip members.

    Additive compatibility: plain-text files (including fixtures named
    ``*.csv.gz`` containing uncompressed text) are opened unchanged; real gzip
    files are decompressed on read.
    """
    with open(path, "rb") as f:
        magic = f.read(2)
    if magic == b"\x1f\x8b":
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return open(path, newline="", encoding="utf-8")


def exchange_symbol_to_store(symbol: str) -> str:
    """Map an exchange symbol (``BTCUSDT``) to store symbol (``BTC/USDT``)."""
    if symbol.endswith("USDT") and len(symbol) > 4:
        return f"{symbol[:-4]}/USDT"
    return symbol


def _iter_utc_days(start_ms: int, end_ms: int) -> Iterator[datetime]:
    day = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end_day = datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    while day <= end_day:
        yield day
        day += timedelta(days=1)


def iter_quote_rows(
    path: str | Path,
    *,
    schema: QuoteSchema,
    source: str,
    symbol: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield valid book_ticker rows from a provider CSV file (streaming)."""
    with open_text(path) as f:
        text = f.read()
    yield from iter_quote_rows_text(
        text, schema=schema, source=source, symbol=symbol
    )


def iter_quote_rows_text(
    text: str,
    *,
    schema: QuoteSchema,
    source: str,
    symbol: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield valid book_ticker rows from in-memory CSV text (streaming).

    Only rows with both a best bid and best ask price are yielded (a one-sided
    quote cannot produce a spread). Rows with bid >= ask (crossed) are skipped.
    Timestamps are converted from provider units to milliseconds for the store.
    ``symbol`` injects the store symbol when the provider schema has no symbol
    column (e.g. Binance official per-symbol archive files).
    """
    reader = csv.DictReader(io.StringIO(text))
    for raw in reader:
        try:
            ts_raw = int(float(raw[schema.ts_field]))
            bid = raw.get(schema.bid_field, "").strip()
            ask = raw.get(schema.ask_field, "").strip()
        except (TypeError, ValueError, KeyError):
            continue  # counted by scan_quote_file as malformed
        if not bid or not ask:
            continue  # one-sided quote, no spread
        try:
            bid_px = float(bid)
            ask_px = float(ask)
            bid_qty = float(raw.get(schema.bid_qty_field, "") or 0)
            ask_qty = float(raw.get(schema.ask_qty_field, "") or 0)
        except (TypeError, ValueError):
            continue
        if bid_px <= 0 or ask_px <= 0 or bid_px >= ask_px:
            continue  # crossed / invalid quote, never used as spread
        if symbol is None:
            raw_symbol = raw.get(schema.symbol_field, "")
        else:
            raw_symbol = symbol
        yield {
            "symbol": exchange_symbol_to_store(raw_symbol),
            "ts_ms": ts_raw // schema.ts_scale_to_ms,
            "best_bid": bid_px,
            "best_ask": ask_px,
            "bid_qty": bid_qty,
            "ask_qty": ask_qty,
            "source": source,
        }


def scan_quote_file(path: str | Path, *, schema: QuoteSchema) -> dict[str, Any]:
    """Streaming per-file quality stats for a provider CSV file."""
    with open_text(path) as f:
        text = f.read()
    return scan_quote_text(text, schema=schema, file_label=str(path))


def scan_quote_text(
    text: str, *, schema: QuoteSchema, file_label: str | None = None
) -> dict[str, Any]:
    """Streaming per-file quality stats (rows, monotonicity, duplicates, gaps).

    Raw event count (including one-sided/malformed rows) is reported separately
    from valid spread rows, so coverage evidence never overstates data.
    ``ts_units`` records the raw timestamp unit (``us``/``ms``) so evidence is
    honest even when a future provider uses millisecond timestamps.
    """
    raw_rows = 0
    valid_rows = 0
    no_quote = 0
    malformed = 0
    crossed = 0
    duplicate_ts = 0
    monotonic_violations = 0
    max_gap_ticks = 0
    prev_ts: int | None = None
    seen: set[int] = set()
    first_ts: int | None = None
    last_ts: int | None = None
    reader = csv.DictReader(io.StringIO(text))
    for raw in reader:
        raw_rows += 1
        try:
            ts_raw = int(float(raw[schema.ts_field]))
            bid = raw.get(schema.bid_field, "").strip()
            ask = raw.get(schema.ask_field, "").strip()
        except (TypeError, ValueError, KeyError):
            malformed += 1
            continue
        first_ts = ts_raw if first_ts is None else first_ts
        last_ts = ts_raw
        if ts_raw in seen:
            duplicate_ts += 1
        seen.add(ts_raw)
        if prev_ts is not None and ts_raw < prev_ts:
            monotonic_violations += 1
        if prev_ts is not None:
            max_gap_ticks = max(max_gap_ticks, ts_raw - prev_ts)
        prev_ts = ts_raw
        if not bid or not ask:
            no_quote += 1
            continue
        try:
            bid_px = float(bid)
            ask_px = float(ask)
        except (TypeError, ValueError):
            malformed += 1
            continue
        if bid_px <= 0 or ask_px <= 0:
            malformed += 1
            continue
        if bid_px >= ask_px:
            crossed += 1
            continue
        valid_rows += 1
    scale = schema.ts_scale_to_ms
    ts_units = "us" if scale == 1000 else ("ms" if scale == 1 else "ticks")
    return {
        "file": file_label,
        "raw_rows": raw_rows,
        "valid_spread_rows": valid_rows,
        "no_quote_rows": no_quote,
        "crossed_rows": crossed,
        "malformed_rows": malformed,
        "duplicate_ts_us": duplicate_ts,
        "monotonic_violations": monotonic_violations,
        "max_gap_ms": max_gap_ticks // scale,
        "first_ts_us": first_ts,
        "last_ts_us": last_ts,
        "ts_units": ts_units,
    }


@runtime_checkable
class BookTickerProvider(Protocol):
    """Provider-neutral adapter contract for historical L1 book_ticker files."""

    provider_id: str
    default_source: str
    schema: QuoteSchema

    def source_tag(self) -> str: ...

    def iter_rows(
        self, path: str | Path, *, source: str | None = None
    ) -> Iterator[dict[str, Any]]: ...

    def scan_file(self, path: str | Path) -> dict[str, Any]: ...

    def expected_daily_files(
        self,
        symbol: str,
        *,
        window_start_ms: int,
        window_end_ms: int,
        root: str | Path,
    ) -> tuple[list[Path], list[str]]: ...


class CsvBookTickerProvider:
    """Shared CSV-based adapter implementation (per-source schema + layout)."""

    provider_id: str = ""
    default_source: str = ""
    schema: QuoteSchema = TARDIS_SCHEMA
    data_subdir: tuple[str, ...] = (TARDIS_EXCHANGE, TARDIS_BOOK_TICKER)

    def source_tag(self) -> str:
        return self.default_source

    def iter_rows(
        self, path: str | Path, *, source: str | None = None
    ) -> Iterator[dict[str, Any]]:
        yield from iter_quote_rows(
            path, schema=self.schema, source=source or self.default_source
        )

    def scan_file(self, path: str | Path) -> dict[str, Any]:
        return scan_quote_file(path, schema=self.schema)

    def expected_daily_files(
        self,
        symbol: str,
        *,
        window_start_ms: int,
        window_end_ms: int,
        root: str | Path,
    ) -> tuple[list[Path], list[str]]:
        """Enumerate expected daily provider files for the window.

        Returns (present_files, missing_day_stems). Missing days are explicit,
        never silently filled. The default layout matches both the Tardis
        datasets tree and the collector's WORM tree
        (``{root}/{exchange}/{data_type}/{SYMBOL}/{SYMBOL}-YYYY-MM-DD.csv.gz``).
        """
        root_path = Path(root)
        symbol_dir = root_path.joinpath(*self.data_subdir, symbol)
        present: list[Path] = []
        missing: list[str] = []
        for day in _iter_utc_days(window_start_ms, window_end_ms):
            fname = f"{symbol}-{day.strftime('%Y-%m-%d')}.csv.gz"
            path = symbol_dir / fname
            if path.exists():
                present.append(path)
            else:
                missing.append(fname)
        return present, missing


class TardisBookTickerProvider(CsvBookTickerProvider):
    """Tardis ``binance-futures`` ``book_ticker`` (Binance USDS-M native BBO)."""

    provider_id = "tardis.dev"
    default_source = "tardis:binance-futures:book_ticker"
    schema = TARDIS_SCHEMA

    def book_ticker_url(
        self,
        symbol: str,
        ts_ms: int,
        *,
        base: str = TARDIS_DATASETS_BASE,
    ) -> str:
        """Tardis CSV URL for one symbol/day, e.g.
        .../binance-futures/book_ticker/2025/1/2/BTCUSDT.csv.gz."""
        dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
        return (
            f"{base}/{TARDIS_EXCHANGE}/{TARDIS_BOOK_TICKER}/"
            f"{dt.year}/{dt.month}/{dt.day}/{symbol}.csv.gz"
        )

    def download(
        self,
        *,
        symbol: str,
        ts_ms: int,
        out_path: str | Path,
        api_key: str | None,
        base: str = TARDIS_DATASETS_BASE,
    ) -> Path:
        """Download one day of Tardis book_ticker for a symbol.

        Fail-closed: without an API key no download is attempted. The key is
        sent only as the ``X-API-Key`` header and is never logged or persisted.
        """
        if not api_key:
            raise L1AcquisitionError(
                f"{TARDIS_API_KEY_ENV} required for Tardis dataset downloads; "
                "download refused (fail-closed, no credential present)"
            )
        url = self.book_ticker_url(symbol, ts_ms, base=base)
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(url, headers={"X-API-Key": api_key})
        with urllib.request.urlopen(request) as resp, open(target, "wb") as out:  # noqa: SIM117
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
        return target


class BinanceWsSelfCollectedProvider(CsvBookTickerProvider):
    """Forward self-collection (long-term mainline): the collector's WORM CSVs.

    Files are written by ``layer1_data/sources/bookticker`` with the same
    Tardis-compatible columns and layout, so this adapter reuses the shared
    CSV implementation while tagging rows with the venue-native source. There
    is intentionally no ``download``: self-collected files appear on disk from
    the collector, which is never bypassed or synthesized.
    """

    provider_id = "binance-ws"
    default_source = "binance-ws:binance-usds-m-futures:book_ticker"
    schema = BINANCE_WS_NORMALIZED_SCHEMA


class BinanceOfficialBookTickerProvider(CsvBookTickerProvider):
    """Binance official archive ``bookTicker`` (data.binance.vision).

    Free, venue-native USDS-M Futures BBO covering 2023-05-16 -> 2024-04-01
    (daily zips through 2024-03-30; monthly-only partial 2024-04-01). The CSV
    schema differs from Tardis: no symbol column, ``best_bid_price`` /
    ``best_ask_price`` etc., and millisecond ``event_time`` timestamps, one CSV
    per zip. This adapter normalizes to the shared quote-row contract.

    One provider instance is bound to a symbol (files are per-symbol); the
    store symbol is injected (``BTCUSDT`` -> ``BTC/USDT``).
    """

    provider_id = "binance-official"
    default_source = "binance-official:binance-usds-m-futures:book_ticker"
    schema = QuoteSchema(
        ts_field="event_time",
        ts_scale_to_ms=1,
        bid_field="best_bid_price",
        ask_field="best_ask_price",
        bid_qty_field="best_bid_qty",
        ask_qty_field="best_ask_qty",
    )

    def __init__(self, symbol: str) -> None:
        if not symbol:
            raise L1AcquisitionError(
                "binance-official provider requires an exchange symbol"
            )
        self.symbol = symbol

    def _read_zip_text(self, path: str | Path) -> str:
        with zipfile.ZipFile(path) as z:
            members = [n for n in z.namelist() if n.endswith(".csv")]
            if len(members) != 1:
                raise L1AcquisitionError(
                    f"expected exactly one csv in official zip, got {len(members)}"
                )
            with z.open(members[0]) as f:
                return f.read().decode("utf-8", "replace")

    def iter_rows(
        self, path: str | Path, *, source: str | None = None
    ) -> Iterator[dict[str, Any]]:
        yield from iter_quote_rows_text(
            self._read_zip_text(path),
            schema=self.schema,
            source=source or self.default_source,
            symbol=self.symbol,
        )

    def scan_file(self, path: str | Path) -> dict[str, Any]:
        return scan_quote_text(
            self._read_zip_text(path), schema=self.schema, file_label=str(path)
        )

    def expected_daily_files(
        self,
        symbol: str,
        *,
        window_start_ms: int,
        window_end_ms: int,
        root: str | Path,
    ) -> tuple[list[Path], list[str]]:
        """Official layout: ``{root}/{SYMBOL}/{SYMBOL}-bookTicker-YYYY-MM-DD.zip``."""
        symbol_dir = Path(root) / symbol
        present: list[Path] = []
        missing: list[str] = []
        for day in _iter_utc_days(window_start_ms, window_end_ms):
            fname = f"{symbol}-bookTicker-{day.strftime('%Y-%m-%d')}.zip"
            path = symbol_dir / fname
            if path.exists():
                present.append(path)
            else:
                missing.append(fname)
        return present, missing


_PROVIDERS: dict[str, CsvBookTickerProvider] = {}


def register_provider(provider: CsvBookTickerProvider) -> None:
    """Register a provider adapter (idempotent replace by ``provider_id``)."""
    if not getattr(provider, "provider_id", ""):
        raise L1AcquisitionError("provider requires a non-empty provider_id")
    _PROVIDERS[provider.provider_id] = provider


def get_provider(provider_id: str) -> CsvBookTickerProvider:
    """Resolve a provider by id; unknown providers fail closed."""
    if provider_id not in _PROVIDERS:
        raise L1AcquisitionError(
            f"unknown provider: {provider_id!r} (fail-closed; no data fabricated)"
        )
    return _PROVIDERS[provider_id]


def list_providers() -> list[str]:
    """Sorted provider ids, for CLI/evidence surfaces."""
    return sorted(_PROVIDERS)


register_provider(TardisBookTickerProvider())
register_provider(BinanceWsSelfCollectedProvider())
