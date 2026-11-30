"""Formal intraday specs keep an explicit phase2 research clock. Default specs stay unchanged."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application import research_authoring as ra
from sigforge.application.research_records import INTRADAY_SPECS, RecordError
from sigforge.layer1_data.sources.vision_minute_klines import SCHEMA as MINUTE_SCHEMA
from sigforge.layer7_evolution.research import intraday_backtest_job as ibj
from sigforge.layer7_evolution.research.intraday_backtest_job import SpecError, check_spec

PHASE2 = "phase2_single_contract"
NOW = datetime(2024, 1, 5, tzinfo=timezone.utc)
TODAY = date(2024, 1, 5)
SPEC_KEYS = {
    "engine",
    "symbol",
    "strategy_id",
    "strategy_version",
    "exec_timeframe_minutes",
    "bar_source",
    "data_version",
    "start",
    "end",
    "params",
    "instrument",
    "risk",
}


def _minute_db(data_dir: Path) -> None:
    db_file = data_dir / "research" / "studies" / "minute_klines.db"
    db_file.parent.mkdir(parents=True, exist_ok=True)
    base_ts = 1_704_067_200_000
    rows = []
    for k in range(2880):
        px = 100.0 + 0.01 * (k % 50)
        rows.append(("TESTUSDT", base_ts + k * 60_000, px - 0.1, px + 0.2, px - 0.2, px, 100.0, px * 100.0))
    with closing(sqlite3.connect(db_file)) as con, con:
        con.executescript(MINUTE_SCHEMA)
        con.executemany("INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)


def _phase2_params() -> dict:
    return {
        "trade_direction": "long_only",
        "indicators": [{"alias": "px", "tf": 5, "name": "price", "params": {}, "output": "close"}],
        "long_entry_rules": [{"left": "px", "op": ">", "right": 1e18}],
        "short_entry_rules": [],
        "entry_order_mode": "market",
        "exit_on_opposite_signal": False,
        "tp_mode": "none",
        "stop_mode": "pct",
    }


def _payload(**over: object) -> dict:
    body = {
        "name": "phase2 clock",
        "symbol": "TESTUSDT",
        "strategy_id": "generic_strategy",
        "exec_timeframe_minutes": 5,
        "start": "2024-01-01",
        "end": "2024-01-02",
        "submitted_by": "owner",
        "params": _phase2_params(),
    }
    body.update(over)
    return body


def _stored(data_dir: Path) -> list[dict]:
    return json.loads((data_dir / INTRADAY_SPECS.relpath).read_text(encoding="utf-8"))["specs"]


def test_check_spec_keeps_a_legal_clock_and_rejects_any_other(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _minute_db(data_dir)
    meta = ibj.available_symbol_coverages(data_dir)
    kept = check_spec(_payload(research_clock=PHASE2), symbols_meta=meta, today=TODAY)
    assert kept["research_clock"] == PHASE2
    plain = check_spec(_payload(strategy_id="ma_crossover_intraday", params={"fast_length": 8, "slow_length": 20}), symbols_meta=meta, today=TODAY)
    assert set(plain) == SPEC_KEYS
    for illegal in ("legacy", None, ""):
        with pytest.raises(SpecError) as bad:
            check_spec(_payload(research_clock=illegal), symbols_meta=meta, today=TODAY)
        assert bad.value.code == "CLOCK"


def test_an_unadmitted_phase2_spec_is_refused_before_it_is_stored(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _minute_db(data_dir)
    with pytest.raises(RecordError) as refused:
        ra.submit("intraday_spec", data_dir, _payload(research_clock=PHASE2, strategy_id="divergence_reversal", params={}), now=NOW)
    assert refused.value.code == "CLOCK"
    assert not (data_dir / INTRADAY_SPECS.relpath).exists()


def test_submit_and_approve_keep_the_clock_into_the_formal_runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "data"
    _minute_db(data_dir)
    proposed = ra.submit("intraday_spec", data_dir, _payload(research_clock=PHASE2), now=NOW)
    assert _stored(data_dir)[0]["spec"]["research_clock"] == PHASE2
    ra.approve(
        "intraday_spec",
        data_dir,
        proposed["record_id"],
        confirm=proposed["record_id"],
        approved_by="owner",
        now=NOW,
        start=lambda *_args, **_kwargs: {"state": "QUEUED", "pid": 0},
    )
    record = _stored(data_dir)[0]
    assert record["status"] == "APPROVED"
    assert record["spec"]["research_clock"] == PHASE2
    assert ra.spec_sha256(record["spec"]) == record["spec_sha256"]

    seen: dict[str, object] = {}

    def _stop_before_engine(*_args, **kwargs):
        seen["research_clock"] = kwargs.get("research_clock")
        return SimpleNamespace(
            trades=(),
            summary={
                "trades": 0,
                "win_rate": 0,
                "profit_factor": None,
                "mean_r": 0,
                "total_net_pnl": 0,
                "total_return_pct": 0,
                "max_drawdown_pct": 0,
                "daily_sharpe": None,
            },
            symbol="TESTUSDT",
            strategy_id="generic_strategy",
            timeframe_minutes=5,
            bars=1,
            daily_pnl=(),
            equity_curve=(),
            diagnostics={},
        )

    monkeypatch.setattr(ibj, "run_backtest", _stop_before_engine)
    module_path = Path(__file__).resolve().parents[1] / "scripts" / "research" / "research_run.py"
    spec = importlib.util.spec_from_file_location("phase2_research_run", module_path)
    assert spec is not None and spec.loader is not None
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    run_dir = data_dir / "run"
    run_dir.mkdir()
    result, _records = runner._intraday_spec(data_dir, record, run_dir)
    assert seen["research_clock"] == PHASE2
    assert result["spec"]["research_clock"] == PHASE2
    assert result["config_snapshot"]["research_clock"] == PHASE2
