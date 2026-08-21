"""R0: immutable dataset snapshot manifest + fingerprint."""

from __future__ import annotations

import sqlite3

import pytest

from sigforge.layer7_evolution.research.snapshot import (
    create_snapshot,
    ensure_snapshot_required,
    load_snapshot_manifest,
    resolve_research_paths,
)


def _seed(tmp_path):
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
        ('2026-04-10T16:00:00+00:00','binance','BTC/USDT','4h',1,2,0.5,1.5,1,'x','f','u','now'),
        ('2026-04-10T16:00:00+00:00','binance','ETH/USDT','4h',1,2,0.5,1.5,1,'x','f','u','now');
        """
    )
    conn.commit()
    conn.close()
    return sol / "klines_1h.csv", sol / "funding.csv", db


def test_snapshot_manifest_roundtrip_and_fingerprint(tmp_path) -> None:
    klines, funding, db = _seed(tmp_path)
    manifest = create_snapshot(
        snapshot_dir=tmp_path / "snap",
        sol_klines=klines,
        sol_funding=funding,
        panel_db=db,
        label="r0-test",
    )
    loaded = load_snapshot_manifest(tmp_path / "snap")
    assert loaded["fingerprint"] == manifest["fingerprint"]
    klines_path, funding_path, panel_path = resolve_research_paths(tmp_path / "snap")
    assert klines_path.exists() and funding_path.exists() and panel_path.exists()


def test_snapshot_detects_tampering(tmp_path) -> None:
    klines, funding, db = _seed(tmp_path)
    create_snapshot(
        snapshot_dir=tmp_path / "snap",
        sol_klines=klines,
        sol_funding=funding,
        panel_db=db,
        label="r0-test",
    )
    (tmp_path / "snap" / "sol_1h" / "klines_1h.csv").write_text(
        "timestamp_utc,open,high,low,close,volume\n2020-09-14T07:00:00+00:00,9,9,9,9,9\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        load_snapshot_manifest(tmp_path / "snap")


def test_certification_grade_research_requires_snapshot(tmp_path) -> None:
    with pytest.raises(SystemExit):
        ensure_snapshot_required(None)
    klines, funding, db = _seed(tmp_path)
    create_snapshot(
        snapshot_dir=tmp_path / "snap",
        sol_klines=klines,
        sol_funding=funding,
        panel_db=db,
        label="r1-b",
    )
    assert ensure_snapshot_required(tmp_path / "snap").exists()
