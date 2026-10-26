"""R2-L1: Binance official archive bookTicker provider adapter.

The data.binance.vision ``futures/um/{daily,monthly}/bookTicker`` CSV schema
differs from Tardis: no symbol column, ``best_bid_price``/``best_ask_price``
etc., and millisecond ``event_time``/``transaction_time`` timestamps, packed
one CSV per zip. The adapter normalizes to the shared L1QuoteRow contract so
the certification chain (MicrostructureStore -> StoreSpreadProvider ->
venue_cost_verified_from_provider) is unchanged.
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime, timezone

from sigforge.layer1_data.sources.bookticker.heartbeat import heartbeat_path  # noqa: F401
from sigforge.layer7_evolution.research.book_ticker_providers import (
    BinanceOfficialBookTickerProvider,
)
from sigforge.layer7_evolution.research.book_ticker_acquisition import (
    ingest_book_ticker_file,
)
from sigforge.layer7_evolution.research.microstructure import (
    MicrostructureStore,
    StoreSpreadProvider,
)


OFFICIAL_HEADER = (
    "update_id,best_bid_price,best_bid_qty,best_ask_price,best_ask_qty,"
    "transaction_time,event_time\n"
)


def _official_csv(rows: list[str]) -> str:
    return OFFICIAL_HEADER + "".join(rows)


def _row(
    u: int,
    *,
    bid: str = "5.09000000",
    bid_qty: str = "945.00000000",
    ask: str = "5.09100000",
    ask_qty: str = "2414.00000000",
    event_ms: int = 1684237789614,
) -> str:
    return (
        f"{u},{bid},{bid_qty},{ask},{ask_qty},"
        f"{event_ms},{event_ms}\n"
    )


def _zip_bytes(csv_text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("BTCUSDT-bookTicker-2023-05-16.csv", csv_text)
    return buf.getvalue()


def test_official_provider_construction_and_source_tag() -> None:
    """The official provider is per-symbol (not a static registry entry)."""
    p = BinanceOfficialBookTickerProvider(symbol="BTCUSDT")
    assert p.source_tag() == (
        "binance-official:binance-usds-m-futures:book_ticker"
    )
    assert p.symbol == "BTCUSDT"


def test_official_provider_parses_zip_and_injects_symbol(tmp_path) -> None:
    csv_text = _official_csv(
        [
            _row(2849995441492, event_ms=1684237789614),
            _row(2849995443445, event_ms=1684237789681),
            _row(2849995458226, event_ms=1684237790280),
        ]
    )
    zpath = tmp_path / "BTCUSDT-bookTicker-2023-05-16.zip"
    zpath.write_bytes(_zip_bytes(csv_text))
    provider = BinanceOfficialBookTickerProvider(symbol="BTCUSDT")
    rows = list(provider.iter_rows(zpath))
    assert len(rows) == 3
    assert rows[0]["symbol"] == "BTC/USDT"  # injected from provider symbol
    assert rows[0]["ts_ms"] == 1684237789614  # ms stays ms (scale=1)
    assert rows[0]["best_bid"] == 5.09
    assert rows[0]["best_ask"] == 5.091
    assert rows[0]["bid_qty"] == 945.0
    assert rows[0]["ask_qty"] == 2414.0
    assert rows[0]["source"] == "binance-official:binance-usds-m-futures:book_ticker"


def test_official_provider_ingest_into_store_and_spread_lookup(tmp_path) -> None:
    csv_text = _official_csv(
        [
            _row(1, event_ms=1684237789614),
            _row(2, event_ms=1684237789681),
        ]
    )
    zpath = tmp_path / "BTCUSDT-bookTicker-2023-05-16.zip"
    zpath.write_bytes(_zip_bytes(csv_text))
    store = MicrostructureStore(tmp_path / "l1.db")
    provider = BinanceOfficialBookTickerProvider(symbol="BTCUSDT")
    n, rej = store.ingest(provider.iter_rows(zpath))
    assert n == 2
    assert rej == []
    sp = StoreSpreadProvider(store).spread_bps(
        symbol="BTC/USDT", ts_ms=1684237789614
    )
    assert sp is not None
    assert sp > 0
    row = store.latest_l1_row(symbol="BTC/USDT", ts_ms=1684237789615)
    assert row is not None
    assert row["source"] == "binance-official:binance-usds-m-futures:book_ticker"


def test_official_provider_enters_acquisition_pipeline(tmp_path) -> None:
    """ingest_book_ticker_file accepts a provider instance (registry-neutral)."""
    csv_text = _official_csv(
        [
            _row(1, event_ms=1684237789614),
            _row(2, event_ms=1684237789681),
        ]
    )
    zpath = tmp_path / "BTCUSDT-bookTicker-2023-05-16.zip"
    zpath.write_bytes(_zip_bytes(csv_text))
    store = MicrostructureStore(tmp_path / "l1.db")
    result = ingest_book_ticker_file(
        store,
        zpath,
        provider=BinanceOfficialBookTickerProvider(symbol="BTCUSDT"),
    )
    assert result["inserted"] == 2
    assert result["rejected_count"] == 0
    row = store.latest_l1_row(symbol="BTC/USDT", ts_ms=1684237789681)
    assert row is not None and row["source"].startswith("binance-official:")


def test_official_provider_expected_daily_files_layout(tmp_path) -> None:
    day_dir = tmp_path / "BTCUSDT"
    day_dir.mkdir(parents=True)
    (day_dir / "BTCUSDT-bookTicker-2023-05-17.zip").write_bytes(b"x")
    provider = BinanceOfficialBookTickerProvider(symbol="BTCUSDT")
    start_ms = int(
        datetime(2023, 5, 16, tzinfo=timezone.utc).timestamp() * 1000
    )
    end_ms = int(datetime(2023, 5, 17, tzinfo=timezone.utc).timestamp() * 1000)
    present, missing = provider.expected_daily_files(
        "BTCUSDT",
        window_start_ms=start_ms,
        window_end_ms=end_ms,
        root=tmp_path,
    )
    assert [p.name for p in present] == ["BTCUSDT-bookTicker-2023-05-17.zip"]
    assert missing == ["BTCUSDT-bookTicker-2023-05-16.zip"]
