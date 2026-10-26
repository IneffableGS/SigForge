"""R2-L1: provider-neutral book_ticker acquisition adapters.

Covers the pluggable historical-L1 route: a registry of providers whose files
all normalize to the shared quote-row contract consumed by
``MicrostructureStore -> StoreSpreadProvider ->
venue_cost_verified_from_provider``. Unknown providers fail closed; per-source
column schemas are explicit; source tags are never guessed.
"""

from __future__ import annotations

import pytest

from sigforge.layer7_evolution.research.book_ticker_providers import (
    L1AcquisitionError,
    BinanceWsSelfCollectedProvider,
    QuoteSchema,
    TardisBookTickerProvider,
    get_provider,
    list_providers,
    register_provider,
)
from sigforge.layer7_evolution.research.book_ticker_acquisition import (
    build_acquisition_manifest,
    expected_daily_files,
    ingest_book_ticker_file,
    iter_book_ticker_rows,
    scan_book_ticker_file,
    tardis_book_ticker_url,
)
from sigforge.layer7_evolution.research.microstructure import (
    MicrostructureStore,
    StoreSpreadProvider,
)


TARDIS_HEADER = (
    "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
)


def _tardis_row(ts_us: int, *, bid: str = "42283.58", ask: str = "42283.59") -> str:
    return f"BTCUSDT,{ts_us},{ts_us},2.79269,{ask},{bid},9.07348\n"


def _write_tardis_csv(path, rows: list[str]) -> None:
    path.write_text(TARDIS_HEADER + "".join(rows), encoding="utf-8")


def test_registry_has_default_providers_and_fails_closed() -> None:
    ids = list_providers()
    assert "tardis.dev" in ids
    assert "binance-ws" in ids
    assert get_provider("tardis.dev").provider_id == "tardis.dev"
    assert get_provider("binance-ws").provider_id == "binance-ws"
    with pytest.raises(L1AcquisitionError, match="unknown provider"):
        get_provider("no-such-vendor")


def test_provider_source_tags_are_explicit() -> None:
    assert get_provider("tardis.dev").source_tag() == (
        "tardis:binance-futures:book_ticker"
    )
    assert get_provider("binance-ws").source_tag() == (
        "binance-ws:binance-usds-m-futures:book_ticker"
    )


def test_tardis_provider_parses_and_tags_rows(tmp_path) -> None:
    csv_path = tmp_path / "btc.csv"
    _write_tardis_csv(csv_path, [_tardis_row(1735689600123456)])
    rows = list(get_provider("tardis.dev").iter_rows(csv_path))
    assert len(rows) == 1
    assert rows[0]["symbol"] == "BTC/USDT"
    assert rows[0]["ts_ms"] == 1735689600123
    assert rows[0]["source"] == "tardis:binance-futures:book_ticker"
    # cross/provider-one-sided rows are never turned into spreads
    bad = tmp_path / "bad.csv"
    _write_tardis_csv(
        bad,
        [
            _tardis_row(1735689600123456),
            "BTCUSDT,1735689600130000,1735689600130000,2.0,,,9.0\n",
            "BTCUSDT,1735689600140000,1735689600140000,1.0,100.0,101.0,1.0\n",
        ],
    )
    rows_bad = list(get_provider("tardis.dev").iter_rows(bad))
    assert len(rows_bad) == 1
    stats = get_provider("tardis.dev").scan_file(bad)
    assert stats["raw_rows"] == 3
    assert stats["valid_spread_rows"] == 1
    assert stats["no_quote_rows"] == 1
    assert stats["crossed_rows"] == 1


def test_self_collected_provider_uses_worm_layout_and_source(tmp_path) -> None:
    csv_path = tmp_path / "btc.csv"
    _write_tardis_csv(csv_path, [_tardis_row(1735689600123456)])
    rows = list(get_provider("binance-ws").iter_rows(csv_path))
    assert rows[0]["source"] == "binance-ws:binance-usds-m-futures:book_ticker"
    # WORM layout: binance-futures/book_ticker/<SYMBOL>/<SYMBOL>-YYYY-MM-DD.csv.gz
    day_dir = tmp_path / "binance-futures" / "book_ticker" / "BTCUSDT"
    day_dir.mkdir(parents=True)
    f1 = day_dir / "BTCUSDT-2025-01-01.csv.gz"
    _write_tardis_csv(f1, [_tardis_row(1735689600123456)])
    present, missing = expected_daily_files(
        "BTCUSDT",
        window_start_ms=1735689600000,
        window_end_ms=1735862400000,
        root=tmp_path,
        provider="binance-ws",
    )
    assert [p.name for p in present] == ["BTCUSDT-2025-01-01.csv.gz"]
    assert missing == [
        "BTCUSDT-2025-01-02.csv.gz",
        "BTCUSDT-2025-01-03.csv.gz",
    ]


def test_ingest_with_provider_stores_provider_source(tmp_path) -> None:
    csv_path = tmp_path / "btc.csv"
    _write_tardis_csv(
        csv_path,
        [
            _tardis_row(1735689600123456, bid="42283.58", ask="42283.59"),
            _tardis_row(1735689600133456, bid="42283.55", ask="42283.57"),
        ],
    )
    store = MicrostructureStore(tmp_path / "l1.db")
    result = ingest_book_ticker_file(store, csv_path, provider="binance-ws")
    assert result["inserted"] == 2
    row = store.latest_l1_row(symbol="BTC/USDT", ts_ms=1735689600130000)
    assert row is not None
    assert row["source"] == "binance-ws:binance-usds-m-futures:book_ticker"
    assert StoreSpreadProvider(store).spread_bps(
        symbol="BTC/USDT", ts_ms=1735689600130000
    ) is not None


def test_backward_compatible_function_surface_with_provider_param(tmp_path) -> None:
    csv_path = tmp_path / "btc.csv"
    _write_tardis_csv(csv_path, [_tardis_row(1735689600123456)])
    rows = list(iter_book_ticker_rows(csv_path, provider="binance-ws"))
    assert rows[0]["source"] == "binance-ws:binance-usds-m-futures:book_ticker"
    # default remains Tardis
    rows_default = list(iter_book_ticker_rows(csv_path))
    assert rows_default[0]["source"].startswith("tardis:")
    # explicit source still wins over provider default
    rows_override = list(
        iter_book_ticker_rows(
            csv_path,
            source="custom:custodian:book_ticker",
            provider="binance-ws",
        )
    )
    assert rows_override[0]["source"] == "custom:custodian:book_ticker"
    # scan + url remain available
    assert scan_book_ticker_file(csv_path)["valid_spread_rows"] == 1
    assert tardis_book_ticker_url("BTCUSDT", 1735689600000).endswith(
        "/binance-futures/book_ticker/2025/1/1/BTCUSDT.csv.gz"
    )


def test_custom_schema_provider_is_pluggable(tmp_path) -> None:
    """A future vendor (e.g. Binance-official style columns) maps to the same
    quote-row contract without touching the certification chain."""

    class CustomVendorProvider(TardisBookTickerProvider):
        provider_id = "custom-vendor"
        default_source = "custom:binance-usds-m:book_ticker"
        schema = QuoteSchema(
            symbol_field="instrument",
            ts_field="event_time_ms",
            ts_scale_to_ms=1,
            bid_field="best_bid",
            ask_field="best_ask",
            bid_qty_field="bid_size",
            ask_qty_field="ask_size",
        )

    register_provider(CustomVendorProvider())
    custom = get_provider("custom-vendor")
    assert custom.provider_id == "custom-vendor"
    csv_path = tmp_path / "custom.csv"
    csv_path.write_text(
        "instrument,event_time_ms,best_bid,best_ask,bid_size,ask_size\n"
        "BTCUSDT,1735689600123,42283.58,42283.59,9.07348,2.79269\n",
        encoding="utf-8",
    )
    rows = list(custom.iter_rows(csv_path))
    assert len(rows) == 1
    assert rows[0]["symbol"] == "BTC/USDT"
    assert rows[0]["ts_ms"] == 1735689600123  # ms timestamps stay ms
    assert rows[0]["source"] == "custom:binance-usds-m:book_ticker"
    stats = custom.scan_file(csv_path)
    assert stats["valid_spread_rows"] == 1
    store = MicrostructureStore(tmp_path / "l1.db")
    ingest_book_ticker_file(store, csv_path, provider="custom-vendor")
    assert store.latest_l1_row(symbol="BTC/USDT", ts_ms=1735689600123)["source"] == (
        "custom:binance-usds-m:book_ticker"
    )


def test_manifest_carries_provider_identity_without_secrets(tmp_path) -> None:
    import json

    csv_path = tmp_path / "btc.csv"
    _write_tardis_csv(csv_path, [_tardis_row(1735689600123456)])
    manifest = build_acquisition_manifest(
        provider="tardis.dev",
        provider_adapter="l1_providers.TardisBookTickerProvider",
        source_tag="tardis:binance-futures:book_ticker",
        venue="binance-usds-m",
        market_type="perpetual",
        data_type="book_ticker",
        entitlement_id=None,
        acquired_at="2026-08-21T00:00:00+00:00",
        requested_window_ms=(1735689600000, 1735776000000),
        symbols=["BTC/USDT"],
        files=[csv_path],
    )
    blob = json.dumps(manifest, sort_keys=True)
    assert manifest["provider_adapter"] == "l1_providers.TardisBookTickerProvider"
    assert manifest["source_tag"] == "tardis:binance-futures:book_ticker"
    assert manifest["secret_material_present"] is False
    for token in ("api_key", "Api-Key", "X-API-Key", "sk-", "Bearer "):
        assert token not in blob
