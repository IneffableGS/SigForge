"""API and CLI tests for TradingView technical indicators and exploratory intraday backtests."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.cli.main import main as cli_main
from sigforge.indicators.series import MINUTE_MS
from sigforge.layer1_data.sources.vision_minute_klines import SCHEMA as MINUTE_SCHEMA

KEY = {"X-API-Key": "k"}


def _seed_minute_db(data_dir: Path, symbol: str = "SYNTHUSDT", bars: int = 2400) -> Path:
    db_file = data_dir / "research" / "studies" / "minute_klines.db"
    db_file.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_file)) as con, con:
        con.executescript(MINUTE_SCHEMA)
        base_ts = 1_704_067_200_000
        rows = []
        for k in range(bars):
            px = 100.0 + 6.0 * float(np.sin(k / 80.0)) + 0.002 * k
            rows.append((symbol, base_ts + k * MINUTE_MS, px - 0.1, px + 0.25, px - 0.25, px, 150.0, px * 150.0))
        con.executemany("INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    return db_file


@pytest.fixture
def indicator_api(tmp_path):
    data_dir = tmp_path / "data"
    _seed_minute_db(data_dir)
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    return TestClient(create_app(sf, api_key="k")), data_dir


def test_indicator_catalog_and_compute_bridge(indicator_api):
    client, _ = indicator_api
    cat_resp = client.get("/api/indicators")
    assert cat_resp.status_code == 200
    cat = cat_resp.json()
    assert cat["count"] >= 28
    assert cat["scope"] == "single_asset_time_series"
    assert any(item["id"] == "macd" for item in cat["indicators"])
    assert len(cat["minute_symbols"]) == 1
    assert cat["minute_symbols"][0]["symbol"] == "SYNTHUSDT"

    # Compute requires API key
    payload = {
        "symbol": "SYNTHUSDT",
        "timeframe_minutes": 5,
        "limit": 120,
        "indicators": [
            {"name": "sma", "params": {"length": 20}, "alias": "ma20"},
            {"name": "sma", "params": {"length": 50}, "alias": "ma50"},
            {"name": "macd", "params": {"fast": 12, "slow": 26, "signal": 9}},
            {"name": "rsi", "params": {"length": 14}},
        ],
    }
    assert client.post("/api/indicators/compute", json=payload).status_code == 401
    comp = client.post("/api/indicators/compute", json=payload, headers=KEY)
    assert comp.status_code == 200
    body = comp.json()
    assert body["symbol"] == "SYNTHUSDT" and body["timeframe_minutes"] == 5 and body["bars"] == 120
    aliases = {item["alias"]: item for item in body["indicators"]}
    assert aliases["ma20"]["latest"]["value"] is not None
    assert aliases["ma50"]["latest"]["value"] is not None
    assert aliases["macd"]["latest"]["macd"] is not None
    assert aliases["rsi"]["latest"]["rsi"] is not None

    # Inline OHLCV compute without DB
    base_ts = 1_704_067_200_000
    inline_bars = [
        {"ts": base_ts + i * 60_000, "open": 100 + i * 0.1, "high": 101 + i * 0.1, "low": 99 + i * 0.1, "close": 100.5 + i * 0.1, "volume": 100}
        for i in range(60)
    ]
    inline = client.post(
        "/api/indicators/compute",
        json={"ohlcv": inline_bars, "timeframe_minutes": 1, "indicators": [{"name": "ema", "params": {"length": 20}}]},
        headers=KEY,
    )
    assert inline.status_code == 200
    assert inline.json()["symbol"] == "INLINE" and inline.json()["indicators"][0]["latest"]["value"] is not None

    # Unknown indicator -> 404
    bad = client.post(
        "/api/indicators/compute",
        json={"ohlcv": inline_bars, "indicators": [{"name": "nonexistent_indicator"}]},
        headers=KEY,
    )
    assert bad.status_code == 404


def test_intraday_spec_api_endpoints(indicator_api, monkeypatch):
    from sigforge.application import research_authoring as ra

    client, _ = indicator_api
    started = []
    monkeypatch.setattr(ra.runs, "start", lambda d, kind, rid, *, root=None: started.append((kind, rid)) or {
        "state": "QUEUED", "record_id": rid})

    view = client.get("/api/research/intraday-specs").json()
    assert view["kind"] == "intraday_spec"
    assert len(view["form"]["symbols"]) == 1
    assert any(s["strategy_id"] == "divergence_reversal" for s in view["form"]["strategies"])

    req = {
        "name": "Divergence Reversal SYNTH",
        "symbol": "SYNTHUSDT",
        "strategy_id": "divergence_reversal",
        "exec_timeframe_minutes": 5,
        "start": "2024-01-01",
        "end": "2024-01-02",
        "submitted_by": "research session",
    }
    assert client.post("/api/research/intraday-specs", json=req).status_code == 401
    dry = client.post("/api/research/intraday-specs", json={**req, "dry_run": True}, headers=KEY)
    assert dry.status_code == 200 and dry.json()["report"]["coverage"]["bars_1m"] == 2400

    prop = client.post("/api/research/intraday-specs", json=req, headers=KEY)
    assert prop.status_code == 200
    rid = prop.json()["record"]["record_id"]
    app_resp = client.post(f"/api/research/intraday-specs/{rid}/approve", json={"confirm": rid, "approved_by": "IneffableGS"}, headers=KEY)
    assert app_resp.status_code == 200 and started == [("intraday_spec", rid)]


def test_cli_indicators_and_intraday_backtest(tmp_path, capsys):
    data_dir = tmp_path / "data"
    _seed_minute_db(data_dir, bars=2400)

    assert cli_main(["indicators", "list", "--json"]) == 0
    out_list = json.loads(capsys.readouterr().out)
    assert out_list["count"] >= 28

    assert cli_main(["indicators", "compute", "--name", "macd", "--symbol", "SYNTHUSDT", "--data-dir", str(data_dir), "--json"]) == 0
    out_comp = json.loads(capsys.readouterr().out)
    assert out_comp["id"] == "macd" and out_comp["latest"]["macd"] is not None

    assert cli_main([
        "intraday-backtest",
        "--symbol", "SYNTHUSDT",
        "--strategy", "divergence_reversal",
        "--timeframe", "5",
        "--start", "2024-01-01",
        "--end", "2024-01-02",
        "--data-dir", str(data_dir),
        "--json",
    ]) == 0
    out_bt = json.loads(capsys.readouterr().out)
    assert out_bt["stat_kind"] == "EXPLORATORY"
    assert out_bt["strategy_id"] == "divergence_reversal"
