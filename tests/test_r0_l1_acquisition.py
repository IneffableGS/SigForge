"""R2-L1: Tardis book_ticker acquisition, provenance, coverage, probe protocol."""

from __future__ import annotations

import json
import pytest

from sigforge.layer7_evolution.research.book_ticker_acquisition import (
    L1AcquisitionError,
    build_acquisition_manifest,
    coverage_audit,
    download_tardis_book_ticker,
    expected_daily_files,
    generate_probe_manifest,
    ingest_book_ticker_file,
    iter_book_ticker_rows,
    scan_book_ticker_file,
    tardis_book_ticker_url,
    venue_verified_for_protocol,
)
from sigforge.layer7_evolution.research.microstructure import (
    MicrostructureStore,
    StoreSpreadProvider,
)


HEADER = (
    "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
)


def _row(
    ts_us: int,
    *,
    bid: str = "42283.58",
    ask: str = "42283.59",
    bid_amt: str = "9.07348",
    ask_amt: str = "2.79269",
) -> str:
    return (
        f"BTCUSDT,{ts_us},{ts_us},{ask_amt},{ask},{bid},{bid_amt}\n"
    )


def _write_tardis_csv(path, rows: list[str], header: str = HEADER) -> None:
    path.write_text(header + "".join(rows), encoding="utf-8")


def test_tardis_book_ticker_url_format() -> None:
    url = tardis_book_ticker_url("BTCUSDT", 1735689600000)  # 2025-01-01T00:00:00Z
    assert url.endswith("/binance-futures/book_ticker/2025/1/1/BTCUSDT.csv.gz")
    assert url.startswith("https://datasets.tardis.dev/v1")


def test_download_fails_closed_without_api_key(tmp_path) -> None:
    with pytest.raises(L1AcquisitionError, match="TARDIS_API_KEY"):
        download_tardis_book_ticker(
            symbol="BTCUSDT",
            ts_ms=1735689600000,
            out_path=tmp_path / "x.csv.gz",
            api_key=None,
        )
    assert not (tmp_path / "x.csv.gz").exists()


def test_parse_and_scan_stats(tmp_path) -> None:
    path = tmp_path / "btc.csv"
    _write_tardis_csv(
        path,
        [
            _row(1735689600123456),
            _row(1735689600123456),  # duplicate ts
            "BTCUSDT,1735689600130000,1735689600130000,2.0,,,9.0\n",  # empty bid
            "BTCUSDT,1735689600140000,1735689600140000,1.0,100.0,101.0,1.0\n",  # crossed
            "BTCUSDT,not_a_ts,1735689600150000,1.0,100.0,99.0,1.0\n",  # malformed
            _row(1735689600160000, bid="42283.55", ask="42283.57"),
            _row(1735689600150000),  # monotonicity violation
        ],
    )
    rows = list(iter_book_ticker_rows(path))
    assert len(rows) == 4  # valid quotes: 2 dup-ts rows + 2 later rows
    assert all(r["best_bid"] < r["best_ask"] for r in rows)
    assert rows[0]["ts_ms"] == 1735689600123
    stats = scan_book_ticker_file(path)
    assert stats["raw_rows"] == 7
    assert stats["valid_spread_rows"] == 4
    assert stats["no_quote_rows"] == 1
    assert stats["crossed_rows"] == 1
    assert stats["malformed_rows"] == 1
    assert stats["duplicate_ts_us"] == 1
    assert stats["monotonic_violations"] == 1


def test_ingest_into_store_and_provider_lookup(tmp_path) -> None:
    csv_path = tmp_path / "btc.csv"
    _write_tardis_csv(
        csv_path,
        [
            _row(1735689600123456, bid="42283.58", ask="42283.59"),
            _row(1735689600133456, bid="42283.55", ask="42283.57"),
            _row(1735689600143456, bid="42283.60", ask="42283.61"),
        ],
    )
    store = MicrostructureStore(tmp_path / "l1.db")
    result = ingest_book_ticker_file(store, csv_path)
    assert result["valid_spread_rows"] == 3
    assert result["inserted"] == 3
    assert result["rejected_count"] == 0
    provider = StoreSpreadProvider(store)
    assert provider.spread_bps(symbol="BTC/USDT", ts_ms=1735689600130000) is not None
    # latest <= ts lookup (no future leak)
    assert provider.spread_bps(symbol="BTC/USDT", ts_ms=1735689600122) is None


def test_ingest_rejects_crossed_and_invalid(tmp_path) -> None:
    csv_path = tmp_path / "bad.csv"
    _write_tardis_csv(
        csv_path,
        [
            _row(1735689600123456, bid="100.0", ask="99.0"),  # crossed
            _row(1735689600133456, bid="0.0", ask="99.0"),  # invalid bid
            _row(1735689600143456),  # valid
        ],
    )
    store = MicrostructureStore(tmp_path / "l1.db")
    result = ingest_book_ticker_file(store, csv_path)
    assert result["valid_spread_rows"] == 1
    assert result["inserted"] == 1


def test_acquisition_manifest_has_hashes_and_no_secrets(tmp_path) -> None:
    csv_path = tmp_path / "btc.csv"
    _write_tardis_csv(csv_path, [_row(1735689600123456)])
    manifest = build_acquisition_manifest(
        provider="tardis.dev",
        venue="binance-usds-m",
        market_type="perpetual",
        data_type="book_ticker",
        entitlement_id="sub-opaque-id-123",
        acquired_at="2026-08-21T00:00:00+00:00",
        requested_window_ms=(1735689600000, 1735776000000),
        symbols=["BTC/USDT"],
        files=[csv_path],
    )
    blob = json.dumps(manifest, sort_keys=True)
    assert manifest["files"][str(csv_path)]["sha256"]
    assert manifest["secret_material_present"] is False
    for token in ("api_key", "Api-Key", "X-API-Key", "sk-", "Bearer "):
        assert token not in blob


def test_expected_daily_files_and_coverage_audit(tmp_path) -> None:
    start_ms = 1735689600000  # 2025-01-01
    end_ms = 1735862400000  # 2025-01-03
    sym = "BTCUSDT"
    day_dir = tmp_path / "binance-futures" / "book_ticker" / sym
    day_dir.mkdir(parents=True)
    f1 = day_dir / "BTCUSDT-2025-01-01.csv.gz"
    f2 = day_dir / "BTCUSDT-2025-01-02.csv.gz"
    _write_tardis_csv(f1, [_row(1735689600123456), _row(1735689600133456)])
    _write_tardis_csv(f2, [_row(1735776000123456)])
    present, missing = expected_daily_files(
        sym, window_start_ms=start_ms, window_end_ms=end_ms, root=tmp_path
    )
    assert len(present) == 2
    assert missing == ["BTCUSDT-2025-01-03.csv.gz"]
    report = coverage_audit(
        symbols=["BTC/USDT"],
        window_start_ms=start_ms,
        window_end_ms=end_ms,
        files_by_symbol={"BTC/USDT": present},
        missing_days_by_symbol={"BTC/USDT": missing},
    )
    assert report["overall"]["verdict"] == "FAIL"
    assert "MISSING_DAYS:1" in report["per_symbol"]["BTC/USDT"]["problems"]
    # full set -> PASS
    f3 = day_dir / "BTCUSDT-2025-01-03.csv.gz"
    _write_tardis_csv(f3, [_row(1735862400123456)])
    present2, missing2 = expected_daily_files(
        sym, window_start_ms=start_ms, window_end_ms=end_ms, root=tmp_path
    )
    report2 = coverage_audit(
        symbols=["BTC/USDT"],
        window_start_ms=start_ms,
        window_end_ms=end_ms,
        files_by_symbol={"BTC/USDT": present2},
        missing_days_by_symbol={"BTC/USDT": missing2},
    )
    assert report2["overall"]["verdict"] == "PASS"


def test_probe_protocol_is_deterministic_and_fingerprint_bound() -> None:
    kwargs = dict(
        symbols=["BTC/USDT", "ETH/USDT"],
        window_start_ms=1735689600000,
        window_end_ms=1779926400000,
        oos_start_ms=1767225600000,
    )
    a = generate_probe_manifest(dataset_fingerprint="fp-a", **kwargs)
    b = generate_probe_manifest(dataset_fingerprint="fp-a", **kwargs)
    c = generate_probe_manifest(dataset_fingerprint="fp-b", **kwargs)
    assert a["manifest_id"] == b["manifest_id"]
    assert a["manifest_id"] != c["manifest_id"]
    assert a["probes"] == b["probes"]
    for symbol, ts_list in a["probes"].items():
        for ts in ts_list:
            assert kwargs["window_start_ms"] <= ts <= kwargs["window_end_ms"]
            assert ts % 1000 == 0  # whole-second alignment
        assert any(ts >= kwargs["oos_start_ms"] for ts in ts_list)  # OOS coverage


def test_probe_protocol_total_derived_from_min_samples() -> None:
    symbols = [
        "ADA/USDT", "APT/USDT", "ARB/USDT", "ATOM/USDT", "AVAX/USDT",
        "BCH/USDT", "BNB/USDT", "BTC/USDT", "DOGE/USDT", "DOT/USDT",
        "ETH/USDT", "LINK/USDT", "LTC/USDT", "NEAR/USDT", "OP/USDT",
        "SOL/USDT", "SUI/USDT", "UNI/USDT", "XRP/USDT",
    ]
    manifest = generate_probe_manifest(
        dataset_fingerprint="fp",
        symbols=symbols,
        window_start_ms=1735689600000,
        window_end_ms=1779926400000,
        oos_start_ms=1767225600000,
        min_samples=50,
    )
    assert manifest["probes_per_symbol"] == 3  # ceil(50/19)
    assert manifest["total_probes"] == 57
    assert manifest["total_probes"] >= 50  # >= certification sample gate
    assert manifest["missing_tolerance"] == "none"
    assert manifest["fail_closed"] is True


def test_venue_gate_fails_closed_on_missing_probe(tmp_path) -> None:
    csv_path = tmp_path / "btc.csv"
    _write_tardis_csv(
        csv_path,
        [
            _row(1735689600123456),
            _row(1735689600133456),
            _row(1735689600143456),
        ],
    )
    store = MicrostructureStore(tmp_path / "l1.db")
    ingest_book_ticker_file(store, csv_path)
    manifest = {
        "probes": {"BTC/USDT": [1735689600123456 // 1000]},
        "manifest_id": "m1",
    }
    verified, detail = venue_verified_for_protocol(store, manifest)
    assert verified is True
    assert detail["BTC/USDT"]["venue_verified"] is True
    # missing probe -> gate fails closed
    manifest_missing = {"probes": {"BTC/USDT": [1735689600000000 // 1000]}}
    verified_missing, _ = venue_verified_for_protocol(store, manifest_missing)
    assert verified_missing is False
