"""R2-L1: venue gate wiring into certification runner, snapshot data layer, evidence."""

from __future__ import annotations

import sqlite3

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.governance import (
    evidence_identity,
    governance_meta,
)
from sigforge.layer7_evolution.research.book_ticker_acquisition import (
    coverage_audit,
    generate_probe_manifest,
    ingest_book_ticker_file,
    verify_probe_alignment,
)
from sigforge.layer7_evolution.research.microstructure import (
    MicrostructureStore,
    StoreSpreadProvider,
)
from sigforge.layer7_evolution.research.snapshot import (
    create_snapshot,
    load_snapshot_manifest,
    resolve_l1_snapshot,
)
from sigforge.layer7_evolution.research.regime_mean_reversion import build_regime_mr_hypotheses
from sigforge.layer7_evolution.research.regime_threshold_calibration import run_threshold_calibration_cell


HEADER = (
    "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
)


def _row(
    ts_us: int,
    *,
    bid: str = "42283.58",
    ask: str = "42283.59",
) -> str:
    return f"BTCUSDT,{ts_us},{ts_us},2.79269,{ask},{bid},9.07348\n"


def _write_tardis_csv(path, rows: list[str]) -> None:
    path.write_text(HEADER + "".join(rows), encoding="utf-8")


def test_latest_l1_row_alignment_lookup(tmp_path) -> None:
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
    row = store.latest_l1_row(symbol="BTC/USDT", ts_ms=1735689600125)
    assert row is not None
    assert row["ts_ms"] == 1735689600123
    assert row["best_bid"] < row["best_ask"]
    assert store.latest_l1_row(symbol="BTC/USDT", ts_ms=1735689600122) is None


def test_probe_alignment_evidence(tmp_path) -> None:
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
    alignment = verify_probe_alignment(store, manifest, max_staleness_ms=10_000)
    assert alignment["total"] == 1
    assert alignment["aligned"] == 1
    assert alignment["probes"][0]["staleness_ms"] == 0


def _bars(n: int) -> list[OHLCVBar]:
    bars = []
    price = 100.0
    for i in range(n):
        bars.append(
            OHLCVBar(
                timestamp=1780000000000 + i * 3600_000,
                open=price,
                high=price * 1.001,
                low=price * 0.999,
                close=price,
                volume=1000.0,
            )
        )
    return bars


def test_wave2d_cell_venue_wiring(tmp_path) -> None:
    csv_path = tmp_path / "btc.csv"
    _write_tardis_csv(
        csv_path,
        [_row(1735689600123456), _row(1735689600133456), _row(1735689600143456)],
    )
    store = MicrostructureStore(tmp_path / "l1.db")
    ingest_book_ticker_file(store, csv_path)
    provider = StoreSpreadProvider(store)
    bars = _bars(300)
    funding = [0.0001] * len(bars)
    hyp = [
        h
        for h in build_regime_mr_hypotheses(
            horizon=6, symbols=("BTC/USDT",), timeframe="1h", research_window="2026/2026"
        )
        if h.hypothesis_id == "W2A-MR-RANG-L"
    ][0]
    probe_manifest = {
        "manifest_id": "probe-m-1",
        "probes": {"BTC/USDT": [1735689600123456 // 1000]},
    }
    cell = run_threshold_calibration_cell(
        hypothesis=hyp,
        bars_by_symbol={"BTC/USDT": bars},
        funding_by_symbol={"BTC/USDT": funding},
        bar_hours=1,
        thresholds=(0.035, 0.02),
        base_cost_bps=18.1,
        block_timestamps=24,
        spread_provider=provider,
        probe_manifest=probe_manifest,
    )
    assert cell["venue_cost_verified"] is True
    assert cell["probe_manifest_id"] == "probe-m-1"
    assert cell["certification_reasons"][0] == "VENUE_COST_VERIFIED"
    assert cell["governance"]["probe_manifest_id"] == "probe-m-1"
    assert cell["governance"]["venue_verified"] is True
    # fail-closed: no provider -> SPREAD_UNKNOWN
    cell_none = run_threshold_calibration_cell(
        hypothesis=hyp,
        bars_by_symbol={"BTC/USDT": bars},
        funding_by_symbol={"BTC/USDT": funding},
        bar_hours=1,
        thresholds=(0.035, 0.02),
        base_cost_bps=18.1,
        block_timestamps=24,
    )
    assert cell_none["venue_cost_verified"] is False
    assert cell_none["certification_reasons"][0] == "SPREAD_UNKNOWN_FAIL_CLOSED"
    # fail-closed: dataset symbol missing from probe manifest
    cell_missing_symbol = run_threshold_calibration_cell(
        hypothesis=hyp,
        bars_by_symbol={"BTC/USDT": bars},
        funding_by_symbol={"BTC/USDT": funding},
        bar_hours=1,
        thresholds=(0.035, 0.02),
        base_cost_bps=18.1,
        block_timestamps=24,
        spread_provider=provider,
        probe_manifest={"probes": {"ETH/USDT": [1735689600123]}},
    )
    assert cell_missing_symbol["venue_cost_verified"] is False


def test_snapshot_with_l1_roundtrip_and_tamper(tmp_path) -> None:
    sol = tmp_path / "sol"
    sol.mkdir()
    (sol / "klines_1h.csv").write_text(
        "timestamp_utc,open,high,low,close,volume\n"
        "2020-09-14T07:00:00+00:00,1,2,0.5,1.5,100\n",
        encoding="utf-8",
    )
    (sol / "funding.csv").write_text(
        "timestamp_utc,funding_rate\n2020-09-13T16:00:00+00:00,0.0001\n",
        encoding="utf-8",
    )
    db = tmp_path / "panel.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE ohlcv_history (
            ts TEXT, exchange TEXT, symbol TEXT, timeframe TEXT,
            open REAL, high REAL, low REAL, close REAL, volume REAL,
            source TEXT, market_type TEXT, universe_version TEXT, created_at TEXT
        );
        INSERT INTO ohlcv_history VALUES
        ('2026-04-10T16:00:00+00:00','binance','BTC/USDT','4h',1,2,0.5,1.5,1,'x','f','u','now');
        """
    )
    conn.commit()
    conn.close()
    csv_path = tmp_path / "btc.csv"
    _write_tardis_csv(csv_path, [_row(1735689600123456)])
    l1_store = MicrostructureStore(tmp_path / "l1_source.db")
    ingest_book_ticker_file(l1_store, csv_path)
    probe_manifest = generate_probe_manifest(
        dataset_fingerprint="fp-snap",
        symbols=["BTC/USDT"],
        window_start_ms=1735689600000,
        window_end_ms=1735776000000,
        oos_start_ms=1735730000000,
    )
    coverage = coverage_audit(
        symbols=["BTC/USDT"],
        window_start_ms=1735689600000,
        window_end_ms=1735776000000,
        files_by_symbol={"BTC/USDT": [csv_path]},
        missing_days_by_symbol={"BTC/USDT": []},
    )
    snap_dir = tmp_path / "snap"
    manifest = create_snapshot(
        snapshot_dir=snap_dir,
        sol_klines=sol / "klines_1h.csv",
        sol_funding=sol / "funding.csv",
        panel_db=db,
        label="r2-l1-test",
        l1_db=tmp_path / "l1_source.db",
        probe_manifest=probe_manifest,
        coverage_audit=coverage,
        acquisition_manifest={
            "provider": "tardis.dev",
            "venue": "binance-usds-m",
            "data_type": "book_ticker",
            "secret_material_present": False,
        },
    )
    loaded = load_snapshot_manifest(snap_dir)
    assert loaded["fingerprint"] == manifest["fingerprint"]
    assert "l1_book_ticker" in loaded["datasets"]
    assert loaded["datasets"]["l1_book_ticker"]["rows"] == 1
    l1_path, probe = resolve_l1_snapshot(snap_dir)
    assert l1_path is not None and l1_path.exists()
    assert probe is not None and probe["manifest_id"] == probe_manifest["manifest_id"]
    # tamper -> fail closed
    l1_dst = snap_dir / "l1" / "l1_snapshots.db"
    conn = sqlite3.connect(l1_dst)
    conn.execute(
        "INSERT INTO l1_snapshots VALUES ('BTC/USDT', 1735689600124, 1, 2, 10000, 'x')"
    )
    conn.commit()
    conn.close()
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        load_snapshot_manifest(snap_dir)
    # snapshot without data layer stays (None, None)
    snap2 = tmp_path / "snap2"
    create_snapshot(
        snapshot_dir=snap2,
        sol_klines=sol / "klines_1h.csv",
        sol_funding=sol / "funding.csv",
        panel_db=db,
        label="no-l1",
    )
    assert resolve_l1_snapshot(snap2) == (None, None)


def test_governance_records_probe_and_l1_ids() -> None:
    gov = governance_meta(
        hypothesis_id="H1",
        dataset="panel-19x4h",
        dataset_manifest={"dataset": "panel-19x4h", "bars": 10},
        horizon=6,
        direction="long",
        model_version="rule-v1",
        feature_version="ohlcv-v1",
        cost_model_version="canonical-v1",
        tests_conducted=1,
        primary_hypothesis_id=None,
        cost_bps=18.1,
        venue_verified=True,
        snapshot_manifest_id="snap-1",
        probe_manifest_id="probe-1",
        l1_snapshot_id="l1-1",
    )
    assert gov["probe_manifest_id"] == "probe-1"
    assert gov["l1_snapshot_id"] == "l1-1"
    assert gov["venue_verified"] is True
    assert gov["cost_complete"] is True
    # evidence identity is fingerprint-bound and stable
    a = evidence_identity(
        hypothesis_id="H1",
        dataset="panel-19x4h",
        horizon=6,
        direction="long",
        dataset_fingerprint="fp",
    )
    b = evidence_identity(
        hypothesis_id="H1",
        dataset="panel-19x4h",
        horizon=6,
        direction="long",
        dataset_fingerprint="fp-other",
    )
    assert a == a
    assert a != b
