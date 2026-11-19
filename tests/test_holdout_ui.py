"""Tests for UI-initiated one-shot holdout verification (``holdout_test_job`` & authoring routes)."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application import research_authoring as ra
from sigforge.application import research_runs as runs
from sigforge.application.factory import build_paper_app
from sigforge.application.research_records import INTRADAY_SPECS
from sigforge.layer1_data.sources.vision_minute_klines import SCHEMA as MINUTE_SCHEMA
from sigforge.layer7_evolution.research import holdout_test_job as htj

KEY = {"X-API-Key": "k"}
NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _seed_minute_db(data_dir: Path, symbol: str = "SOLUSDT", days: int = 20, start_day: date = date(2026, 10, 1)) -> None:
    db_path = data_dir / "research" / "studies" / "minute_klines.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    con.executescript(MINUTE_SCHEMA)
    base_ms = int(datetime(start_day.year, start_day.month, start_day.day, tzinfo=timezone.utc).timestamp() * 1000)
    n_bars = days * 1440
    t = np.arange(n_bars, dtype=np.int64)
    ts = base_ms + t * 60_000
    closes = 100.0 + 3.0 * np.sin(t / 120.0) + 0.0005 * t
    opens = closes - 0.05
    highs = np.maximum(opens, closes) + 0.25
    lows = np.minimum(opens, closes) - 0.25
    vols = np.full(n_bars, 200.0)
    rows = [
        (symbol, int(ts[i]), float(opens[i]), float(highs[i]), float(lows[i]), float(closes[i]), float(vols[i]), float(vols[i] * closes[i]))
        for i in range(n_bars)
    ]
    con.executemany(
        "INSERT OR REPLACE INTO klines_1m (symbol, ts, open, high, low, close, volume, quote_volume) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    con.commit()
    con.close()


def _seed_exploratory_intraday(data_dir: Path, *, record_id: str = "IS-20261115-01", symbol: str = "SOLUSDT") -> dict:
    spec = {
        "engine": "intraday_backtest/1",
        "symbol": symbol,
        "strategy_id": "ma_crossover_intraday",
        "exec_timeframe_minutes": 15,
        "start": "2026-10-01",
        "end": "2026-10-10",
        "params": {"ma_type": "ema", "fast_length": 10, "slow_length": 25, "rsi_period": 14, "stop_atr_mult": 2.0},
        "instrument": {
            "symbol": symbol,
            "tick_size": 0.01,
            "point_value": 1.0,
            "qty_step": 0.001,
            "min_qty": 0.001,
            "commission_per_unit": 0.0,
            "commission_bps": 4.0,
            "slippage_ticks": 1.0,
            "session_open_utc_minutes": None,
            "session_close_utc_minutes": None,
            "opening_avoidance_minutes": 0,
        },
        "risk": {
            "initial_equity": 100_000.0,
            "risk_per_trade": 500.0,
            "risk_is_fraction": False,
            "max_daily_loss": 1_500.0,
            "daily_profit_target": None,
            "max_trades_per_day": 5,
            "max_total_position": 25.0,
            "slippage_limit_ticks": 8.0,
        },
    }
    sha = ra.spec_sha256(spec)
    rec = {
        "record_id": record_id,
        "kind": "intraday_spec",
        "status": ra.APPROVED,
        "name": "SOL EMA Holdout Candidate",
        "spec": spec,
        "spec_sha256": sha,
        "submitted_by": "owner",
        "submitted_at": NOW.isoformat(),
    }
    INTRADAY_SPECS.write(data_dir, {INTRADAY_SPECS.key: [rec]}, NOW)
    rdir = runs.run_dir(data_dir, record_id)
    rdir.mkdir(parents=True, exist_ok=True)
    runs.write_status(rdir, state=runs.DONE, finished_at=NOW.isoformat())
    (rdir / "result.json").write_text(json.dumps({"record_id": record_id, "summary": {"trades": 12, "total_net_pnl": 350.0}}), encoding="utf-8")
    return rec


def test_holdout_rejects_overlap_and_allows_clean_post_window(tmp_path):
    data_dir = tmp_path / "data"
    _seed_minute_db(data_dir, symbol="SOLUSDT", days=49, start_day=date(2026, 10, 1))
    _seed_exploratory_intraday(data_dir, symbol="SOLUSDT")
    root = Path(__file__).resolve().parents[1]

    # Overlaps exploratory 2026-10-01..2026-10-10 -> refused fail-closed
    with pytest.raises(htj.HoldoutSpecError) as exc_info:
        htj.check_spec(
            data_dir,
            {"target_kind": "intraday_spec", "target_record_id": "IS-20261115-01", "start": "2026-10-05", "end": "2026-10-20"},
            root=root,
            today=date(2026, 11, 19),
        )
    assert exc_info.value.code == "HOLDOUT_OVERLAPS_EXPLORATION"

    # Non-overlapping unseen post-cutoff window after DISCOVERY-B4-PRICE (2026-11-03) -> passes cleanly
    spec, report = htj.check_spec(
        data_dir,
        {"target_kind": "intraday_spec", "target_record_id": "IS-20261115-01", "start": "2026-11-04", "end": "2026-11-18"},
        root=root,
        today=date(2026, 11, 19),
    )
    assert spec["engine"] == htj.ENGINE
    assert report["cleanliness"]["clean"] is True

    # Execute holdout one-shot -> writes confirmatory & data_usage JSONL logs, then refuses a rerun
    sha = ra.spec_sha256(spec)
    res, ledger_recs = htj.run_spec(data_dir, "HO-20261119-01", "SOL post-window OOS", spec, sha, root=root, now=NOW)
    assert ledger_recs == []
    assert res["registered_confirmatory"] is True
    assert res["registered_data_usage"] is True
    assert res["verdict"] in ("PASS", "FAIL", "INSUFFICIENT_SAMPLE")

    ui_conf = htj.load_ui_confirmatory_tests(data_dir)
    ui_usage = htj.load_ui_data_usage(data_dir)
    assert len(ui_conf) == 1 and ui_conf[0]["unit_id"] == "HO-20261119-01"
    assert len(ui_usage) == 1 and ui_usage[0]["id"] == "HOLDOUT-HO-20261119-01"

    # Re-proposing same window is blocked as already consumed
    with pytest.raises(htj.HoldoutSpecError) as rerun_exc:
        htj.check_spec(
            data_dir,
            {"target_kind": "intraday_spec", "target_record_id": "IS-20261115-01", "start": "2026-11-04", "end": "2026-11-18"},
            root=root,
            today=date(2026, 11, 19),
        )
    assert rerun_exc.value.code == "HOLDOUT_ALREADY_CONSUMED"


def test_holdout_bridge_routes_dry_run_propose_and_decline(tmp_path):
    data_dir = tmp_path / "data"
    _seed_minute_db(data_dir, symbol="SOLUSDT", days=49, start_day=date(2026, 10, 1))
    _seed_exploratory_intraday(data_dir, symbol="SOLUSDT")
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    client = TestClient(create_app(sf, api_key="k"))

    view = client.get("/api/research/holdout-tests")
    assert view.status_code == 200
    assert len(view.json()["form"]["targets"]) == 1

    dry = client.post(
        "/api/research/holdout-tests",
        headers=KEY,
        json={
            "name": "SOL OOS check",
            "target_kind": "intraday_spec",
            "target_record_id": "IS-20261115-01",
            "start": "2026-11-04",
            "end": "2026-11-18",
            "submitted_by": "owner",
            "dry_run": True,
        },
    )
    assert dry.status_code == 200 and dry.json()["dry_run"] is True

    bad = client.post(
        "/api/research/holdout-tests",
        headers=KEY,
        json={
            "name": "Contaminated",
            "target_kind": "intraday_spec",
            "target_record_id": "IS-20261115-01",
            "start": "2026-10-02",
            "end": "2026-10-12",
            "submitted_by": "owner",
            "dry_run": True,
        },
    )
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "HOLDOUT_OVERLAPS_EXPLORATION"
