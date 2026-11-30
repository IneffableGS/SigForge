"""Tests for cross-timeframe klines, IS-* soft archiving, and PyTorch deep sequence workbench."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application import research_authoring as ra
from sigforge.application import research_runs as runs
from sigforge.application.factory import build_paper_app
from sigforge.application.research_records import DEEP_SEQUENCE_MODELS, INTRADAY_SPECS
from sigforge.layer1_data.sources.vision_timeframe_klines import (
    hydrate_symbol_timeframe_klines,
    load_timeframe_klines_db,
    symbol_timeframe_coverage,
    timeframe_klines_symbols,
)
from sigforge.layer7_evolution.research import deep_sequence_job as dsj
from sigforge.layer7_evolution.research import intraday_backtest_job as ibj

API_KEY = "test-ds-key"
KEY_HEADER = {"X-API-Key": API_KEY}
AS_OF = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)


def _zip_csv_bytes(rows: list[str]) -> tuple[bytes, bytes]:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("SOLUSDT-15m.csv", "\n".join(rows))
    data = buf.getvalue()
    return data, hashlib.sha256(data).hexdigest().encode("utf-8")


def _seed_tf_bars(data_dir: Path, symbol: str, tf_minutes: int, n_bars: int, *, start_day: date = date(2026, 9, 1)) -> None:
    import sqlite3
    from sigforge.layer1_data.sources.vision_timeframe_klines import INSERT_SQL, SCHEMA, timeframe_klines_db_path

    db_path = timeframe_klines_db_path(data_dir)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    step_ms = tf_minutes * 60_000
    t0 = int(datetime(start_day.year, start_day.month, start_day.day, tzinfo=timezone.utc).timestamp() * 1000)
    rng = np.random.default_rng(7)
    rows: list[tuple[Any, ...]] = []
    px = 100.0
    for i in range(n_bars):
        ts = t0 + i * step_ms
        # Cyclical predictable component + noise so indicators & TCN/GRU train smoothly
        ret = 0.002 * np.sin(i / 8.0) + float(rng.normal(0.0, 0.003))
        nxt = max(1.0, px * (1.0 + ret))
        hi = max(px, nxt) * 1.003
        lo = min(px, nxt) * 0.997
        vol = 5000.0 * (1.0 + 0.5 * abs(np.sin(i / 5.0)))
        # Tenth column is taker_buy_volume. NULL leaves it absent; the loader
        # then keeps taker_buy_volume off the series instead of inventing flow.
        rows.append((symbol, tf_minutes, ts, px, hi, lo, nxt, vol, vol * nxt, None))
        px = nxt

    with sqlite3.connect(str(db_path)) as db:
        db.executescript(SCHEMA)
        db.executemany(INSERT_SQL, rows)
        db.commit()


def test_timeframe_hydration_and_native_15m_backtest_without_minute_db(tmp_path):
    data_dir = tmp_path / "data"
    ref_now = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)
    # Build 2 days of 15m bars via daily archive (2026-11-15 valid, 2026-11-16 tampered checksum, rest day Nov 17)
    d15_ms = int(datetime(2026, 11, 15, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    step = 15 * 60_000
    csv_rows = [
        f"{d15_ms + i * step},20.0,20.2,19.8,20.1,1000,{d15_ms + i * step + step - 1},20100,10,500,10050,0"
        for i in range(96)
    ]
    z_bytes, ck_bytes = _zip_csv_bytes(csv_rows)

    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "exchangeInfo" in url:
            onb = int(datetime(2026, 11, 15, tzinfo=timezone.utc).timestamp() * 1000)
            return httpx.Response(200, json={"symbols": [{"symbol": "SOLUSDT", "onboardDate": onb}]})
        if "2026-11-16.zip.CHECKSUM" in url:
            return httpx.Response(200, content=b"badbeef" * 8)
        if ".zip.CHECKSUM" in url:
            return httpx.Response(200, content=ck_bytes)
        if "2026-11-15.zip" in url or "2026-11-16.zip" in url:
            return httpx.Response(200, content=z_bytes)
        if "fapi/v1/klines" in url:
            d17_ms = int(datetime(2026, 11, 17, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
            return httpx.Response(
                200,
                json=[[d17_ms + i * step, "20.1", "20.4", "19.9", "20.2", "1200", d17_ms + i * step + step - 1, "24240"] for i in range(96)],
            )
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as hc:
        res = hydrate_symbol_timeframe_klines(
            "SOLUSDT",
            15,
            data_dir=data_dir,
            lookback_days=14,
            now=ref_now,
            http_client=hc,
        )

    assert res["hydrated"] is True
    assert res["downloaded"]["daily_vision"] == 1
    assert any("sha256 mismatch" in e["error"] for e in res["errors"])
    cov = symbol_timeframe_coverage("SOLUSDT", 15, data_dir, now=ref_now)
    assert cov["rows"] == 192  # 96 from Vision + 96 from REST
    assert not (data_dir / "research" / "studies" / "minute_klines.db").exists()

    # Now seed 45 days of 15m native bars and run 15m AND 1h resampled generic strategy with ZERO minute_klines.db!
    _seed_tf_bars(data_dir, "SUIUSDT", 15, 45 * 96, start_day=date(2026, 10, 1))
    covs = ibj.available_symbol_coverages(data_dir)
    assert "SUIUSDT" in covs and "15m" in covs["SUIUSDT"]["sources"]

    spec = ibj.check_spec(
        {
            "symbol": "SUIUSDT",
            "strategy_id": "generic_strategy",
            "exec_timeframe_minutes": 60,  # executes 1h resampled cleanly from 15m native store!
            "start": "2026-10-02",
            "end": "2026-11-12",
            "params": {"trigger_mode": "close"},
        },
        symbols_meta=covs,
        today=date(2026, 11, 18),
    )
    assert spec["bar_source"] == "15m"
    c_rep = ibj.coverage_check(data_dir, spec)
    assert c_rep["bar_source"] == "15m" and c_rep["exec_bars_est"] > 500
    run_res, ledger_recs, _ = ibj.run_spec(data_dir, "IS-20261120-01", "Native 15m->1h test", spec, "deadbeef", now=AS_OF)
    assert run_res["timeframe_minutes"] == 60
    assert len(ledger_recs) == 1


def test_deep_sequence_walk_forward_and_ml_signal_integration(tmp_path):
    data_dir = tmp_path / "data"
    # 40 days of 1h native bars = 960 bars (fast CPU PyTorch test for GRU & Causal TCN)
    _seed_tf_bars(data_dir, "ETHUSDT", 60, 40 * 24, start_day=date(2026, 10, 1))
    covs = ibj.available_symbol_coverages(data_dir)

    for arch in ("gru", "tcn"):
        spec = dsj.check_spec(
            {
                "symbol": "ETHUSDT",
                "timeframe_minutes": 60,
                "start": "2026-10-01",
                "end": "2026-11-08",
                "architecture": arch,
                "seq_len": 16,
                "horizon_bars": 3,
                "hidden_dim": 32,
                "num_layers": 1,
                "n_folds": 3,
                "epochs": 8,
                "dropout": 0.1,
                "lr": 0.001,
                "seed": 42,
            },
            symbols_meta=covs,
            today=date(2026, 11, 18),
        )
        assert spec["engine"] == dsj.ENGINE
        result, recs, sig_payload = dsj.run_spec(
            data_dir,
            "DS-20261120-01",
            f"ETH {arch}",
            spec,
            "sha-seq-test",
            now=AS_OF,
        )
        assert result["research_only"] is True
        assert result["authorizes_orders"] is False
        assert len(result["per_fold"]) == 3
        assert result["summary"]["oos_bars"] > 100
        assert len(sig_payload["signals"]) == result["summary"]["oos_bars"]
        assert len(recs) == 1 and recs[0].parameters["kind"] == "deep_sequence"

    # Persist DS-20261120-01 signals and verify GenericDeclarativeStrategy consumes `ml_signal` cleanly
    sig_dir = runs.run_dir(data_dir, "DS-20261120-01")
    sig_dir.mkdir(parents=True, exist_ok=True)
    (sig_dir / "signals.json").write_text(json.dumps(sig_payload), encoding="utf-8")

    bt_spec = ibj.check_spec(
        {
            "symbol": "ETHUSDT",
            "strategy_id": "generic_strategy",
            "exec_timeframe_minutes": 60,
            "start": "2026-10-02",
            "end": "2026-11-08",
            "params": {
                "sequence_model_id": "DS-20261120-01",
                "indicators": [],
                "long_entry_rules": [{"left": "ml_signal", "op": ">", "right": 0.0}],
                "short_entry_rules": [{"left": "ml_signal", "op": "<", "right": 0.0}],
                "trigger_mode": "close",
            },
        },
        symbols_meta=covs,
        today=date(2026, 11, 18),
    )
    bt_res, _, _ = ibj.run_spec(data_dir, "IS-20261120-02", "ML Signal Strategy", bt_spec, "sha-bt", now=AS_OF)
    assert bt_res["bars"] > 500


def test_fastapi_deep_sequence_and_intraday_soft_archive(tmp_path):
    data_dir = tmp_path / "data"
    _seed_tf_bars(data_dir, "BTCUSDT", 60, 45 * 24, start_day=date(2026, 9, 20))
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    client = TestClient(create_app(sf, api_key=API_KEY))

    # 1. Public GET /api/research/deep-sequences works offline
    r0 = client.get("/api/research/deep-sequences")
    assert r0.status_code == 200
    b0 = r0.json()
    assert b0["records"] == []
    assert b0["form"]["architectures"] == ["gru", "lstm", "tcn"]
    assert 240 in b0["form"]["timeframes"]

    # 2. Unauthorized write blocked
    assert client.post("/api/research/deep-sequences", json={}).status_code == 401

    # 3. Check & propose DS-* record
    ds_body = {
        "name": "BTC 1h GRU Sequence Test",
        "symbol": "BTCUSDT",
        "timeframe_minutes": 60,
        "start": "2026-09-25",
        "end": "2026-11-01",
        "architecture": "gru",
        "seq_len": 24,
        "horizon_bars": 3,
        "hidden_dim": 32,
        "num_layers": 1,
        "n_folds": 3,
        "epochs": 8,
        "dropout": 0.1,
        "lr": 0.001,
        "seed": 1,
        "submitted_by": "tester",
    }
    chk = client.post("/api/research/deep-sequences", json={**ds_body, "dry_run": True}, headers=KEY_HEADER)
    assert chk.status_code == 200 and chk.json()["report"]["coverage"]["bar_source"] == "60m"
    prop = client.post("/api/research/deep-sequences", json=ds_body, headers=KEY_HEADER)
    assert prop.status_code == 200
    assert prop.json()["record"]["record_id"].startswith("DS-")

    # 4. Propose intraday spec and test soft archive toggle (keeps record & ledger integrity)
    is_body = {
        "name": "BTC 1h TA",
        "symbol": "BTCUSDT",
        "strategy_id": "generic_strategy",
        "exec_timeframe_minutes": 60,
        "start": "2026-09-25",
        "end": "2026-11-01",
        "params": {"trigger_mode": "close"},
        "submitted_by": "tester",
    }
    is_res = client.post("/api/research/intraday-specs", json=is_body, headers=KEY_HEADER)
    assert is_res.status_code == 200
    is_id = is_res.json()["record"]["record_id"]

    arch = client.post(
        f"/api/research/intraday-specs/{is_id}/archive",
        json={"archived": True, "by": "owner", "note": "hide noisy test"},
        headers=KEY_HEADER,
    )
    assert arch.status_code == 200 and arch.json()["archived"] is True

    # Record still present in backend store with archived=True and identical status/hash
    list_res = client.get("/api/research/intraday-specs").json()
    matched = next(r for r in list_res["records"] if r["record_id"] == is_id)
    assert matched["archived"] is True
    assert matched["spec_sha256"] == is_res.json()["record"]["spec_sha256"]

    # Unarchive works cleanly too
    unarch = client.post(
        f"/api/research/intraday-specs/{is_id}/archive",
        json={"archived": False, "by": "owner"},
        headers=KEY_HEADER,
    )
    assert unarch.status_code == 200 and unarch.json()["archived"] is False
