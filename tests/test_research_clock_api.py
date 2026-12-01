"""HTTP contract for the optional intraday ``research_clock`` field.

The field is absent unless the client sets it. A present value is validated by the
existing ``check_spec`` clock gate. These tests use a synthetic minute store only.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application import research_authoring as ra
from sigforge.application.factory import build_paper_app
from sigforge.indicators.series import MINUTE_MS
from sigforge.layer1_data.sources.vision_minute_klines import SCHEMA as MINUTE_SCHEMA
from sigforge.layer7_evolution.research import intraday_backtest_job as ibj
from sigforge.layer7_evolution.research.research_input_manifest import PHASE2_RESEARCH_CLOCK
from sigforge.layer7_evolution.research.simulation_ledger import project_simulation_ledger
from tests.conftest import REPO_ROOT

KEY = {"X-API-Key": "k"}
LEGACY_SPEC_FIELDS = (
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
)
LEDGER = Path("research") / "discovery" / "exploration_ledger.jsonl"
SPECS = Path("research") / "intraday_specs.json"


def _seed(data_dir: Path) -> None:
    db_file = data_dir / "research" / "studies" / "minute_klines.db"
    db_file.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_file)) as con, con:
        con.executescript(MINUTE_SCHEMA)
        base_ts = 1_704_067_200_000
        rows = []
        for k in range(2400):
            px = 100.0 + 0.01 * k
            rows.append((
                "SYNTHUSDT", base_ts + k * MINUTE_MS, px - 0.1, px + 0.25, px - 0.25, px, 150.0, px * 150.0,
            ))
        con.executemany("INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)


def _client(tmp_path: Path) -> tuple[TestClient, Path]:
    data_dir = tmp_path / "data"
    _seed(data_dir)
    app = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    return TestClient(create_app(app, api_key="k")), data_dir


def _body(**over: object) -> dict:
    body = {
        "name": "phase2 clock probe",
        "symbol": "SYNTHUSDT",
        "strategy_id": "generic_strategy",
        "exec_timeframe_minutes": 5,
        "start": "2024-01-01",
        "end": "2024-01-02",
        "submitted_by": "research session",
        "params": {
            "trade_direction": "long_only",
            "indicators": [{"alias": "px", "tf": 5, "name": "price", "params": {}, "output": "close"}],
            "long_entry_rules": [{"left": "px", "op": ">", "right": 1e18}],
            "short_entry_rules": [],
            "entry_order_mode": "market",
            "exit_on_opposite_signal": False,
            "tp_mode": "none",
            "stop_mode": "pct",
        },
    }
    body.update(over)
    return body


def _direct_spec(data_dir: Path, payload: dict) -> dict:
    meta = ibj.available_symbol_coverages(data_dir)
    today = datetime.now(timezone.utc).date()
    return ibj.check_spec(payload, symbols_meta=meta, today=today)


def _records(client: TestClient) -> list[dict]:
    response = client.get("/api/research/intraday-specs")
    assert response.status_code == 200
    return response.json()["records"]


def _script():
    spec = importlib.util.spec_from_file_location(
        "research_run_clock_api", REPO_ROOT / "scripts/research/research_run.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_omitted_clock_keeps_the_twelve_field_spec_and_its_hash(tmp_path, monkeypatch) -> None:
    client, data_dir = _client(tmp_path)
    seen: list[dict] = []
    real = ra.ibj.check_spec

    def _capture(payload, **kwargs):
        seen.append(dict(payload))
        return real(payload, **kwargs)

    monkeypatch.setattr(ra.ibj, "check_spec", _capture)
    response = client.post("/api/research/intraday-specs", json=_body(), headers=KEY)
    assert response.status_code == 200, response.text
    spec = response.json()["record"]["spec"]
    historical = _direct_spec(data_dir, _body())
    assert seen and "research_clock" not in seen[0]
    assert tuple(sorted(spec)) == tuple(sorted(LEGACY_SPEC_FIELDS))
    assert "research_clock" not in spec
    assert ra.spec_sha256(spec) == ra.spec_sha256(historical)
    assert response.json()["record"]["spec_sha256"] == ra.spec_sha256(historical)


def test_explicit_null_is_not_serialized_as_an_omitted_field() -> None:
    from sigforge.api.bridge_research_authoring import IntradaySpecBody, _authoring_payload

    kwargs = _body()
    kwargs.pop("submitted_by")
    omitted = _authoring_payload(IntradaySpecBody(**kwargs))
    explicit = _authoring_payload(IntradaySpecBody(**kwargs, research_clock=None))
    assert "research_clock" not in omitted
    assert "dry_run" not in omitted
    assert omitted["exec_timeframe_minutes"] == 5
    assert "research_clock" in explicit
    assert explicit["research_clock"] is None


def test_legal_clock_is_stored_and_changes_the_spec_hash(tmp_path) -> None:
    client, data_dir = _client(tmp_path)
    legacy = _direct_spec(data_dir, _body())
    response = client.post(
        "/api/research/intraday-specs",
        json=_body(research_clock=PHASE2_RESEARCH_CLOCK),
        headers=KEY,
    )
    assert response.status_code == 200, response.text
    spec = response.json()["record"]["spec"]
    assert spec["research_clock"] == PHASE2_RESEARCH_CLOCK
    assert set(spec) == set(LEGACY_SPEC_FIELDS) | {"research_clock"}
    assert ra.spec_sha256(spec) != ra.spec_sha256(legacy)
    assert response.json()["record"]["spec_sha256"] == ra.spec_sha256(spec)


def test_illegal_clocks_are_422_and_write_nothing(tmp_path) -> None:
    client, data_dir = _client(tmp_path)
    assert _records(client) == []
    for value in (None, "", "unknown"):
        response = client.post(
            "/api/research/intraday-specs",
            json=_body(research_clock=value),
            headers=KEY,
        )
        assert response.status_code == 422, response.text
        assert response.json()["detail"]["code"] == "CLOCK"
    assert _records(client) == []
    assert not (data_dir / SPECS).exists()
    assert not (data_dir / LEDGER).exists()
    assert not (data_dir / "research" / "runs").exists()


def test_approved_clock_runs_once_and_the_detail_reads_the_stored_result(tmp_path, monkeypatch) -> None:
    client, data_dir = _client(tmp_path)
    spawned: list[list[str]] = []

    def _no_spawn(command, root, log_path):
        spawned.append(list(command))
        return 12345

    monkeypatch.setattr("sigforge.application.research_runs._spawn", _no_spawn)
    proposed = client.post(
        "/api/research/intraday-specs",
        json=_body(research_clock=PHASE2_RESEARCH_CLOCK),
        headers=KEY,
    )
    assert proposed.status_code == 200, proposed.text
    record_id = proposed.json()["record"]["record_id"]
    spec_hash = proposed.json()["record"]["spec_sha256"]
    approved = client.post(
        f"/api/research/intraday-specs/{record_id}/approve",
        json={"confirm": record_id, "approved_by": "IneffableGS"},
        headers=KEY,
    )
    assert approved.status_code == 200, approved.text
    assert spawned and spawned[0][1].endswith("research_run.py")
    assert spawned[0][2] == "intraday_spec"
    assert record_id in spawned[0]

    runner = _script()
    assert runner.main(["intraday_spec", "--record-id", record_id, "--data-dir", str(data_dir)]) == 0
    run_dir = data_dir / "research" / "runs" / record_id
    result_path = run_dir / "result.json"
    trades_path = run_dir / "trades.jsonl"
    ledger_path = run_dir / "simulation_ledger.json"
    stored = json.loads(result_path.read_text(encoding="utf-8"))
    raw = result_path.read_bytes()
    assert ledger_path.is_file()
    ledger_raw = ledger_path.read_bytes()
    manifest = stored["config_snapshot"]["input_manifest"]
    assert stored["stat_kind"] == "EXPLORATORY"
    assert stored["authorizes_orders"] is False
    assert stored["spec"]["research_clock"] == PHASE2_RESEARCH_CLOCK
    assert stored["spec_sha256"] == spec_hash
    assert manifest["fact_class"] == "RESEARCH_INPUT"
    assert manifest["identity"]["spec_sha256"] == spec_hash
    assert manifest["identity"]["research_clock"] == PHASE2_RESEARCH_CLOCK
    assert trades_path.is_file()

    detail = client.get(f"/api/research/intraday-specs/{record_id}")
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["result"] == stored
    ledger = body["simulation_ledger"]
    assert ledger["reconciliation_status"] == "PASS" and ledger["source_current"] is True
    assert ledger["authorizes_orders"] is False
    assert ledger["cash"]["initial"] == stored["summary"]["initial_equity"]
    assert ledger["cash"]["ending"] == stored["summary"]["ending_equity"]
    assert ledger["cash"]["realized_net"] == stored["summary"]["total_net_pnl"]
    assert ledger["source_files"]["result_sha256"] == hashlib.sha256(raw).hexdigest()
    assert ledger["source_files"]["trades_sha256"] == hashlib.sha256(trades_path.read_bytes()).hexdigest()
    assert result_path.read_bytes() == raw
    assert ledger_path.read_bytes() == ledger_raw
    assert "source_current" not in json.loads(ledger_raw)

    assert runner.main(["intraday_spec", "--record-id", record_id, "--data-dir", str(data_dir)]) == 1
    assert result_path.read_bytes() == raw
    again = client.get(f"/api/research/intraday-specs/{record_id}")
    assert again.json()["result"] == stored
    assert again.json()["simulation_ledger"]["source_current"] is True
    assert ledger_path.read_bytes() == ledger_raw
    assert project_simulation_ledger(run_dir)["reconciliation_status"] == "PASS"
    assert ledger_path.read_bytes() == ledger_raw
    trades_path.write_bytes(trades_path.read_bytes() + b" \n")
    tampered = client.get(f"/api/research/intraday-specs/{record_id}")
    stale = tampered.json()["simulation_ledger"]
    assert stale["reconciliation_status"] == "PASS"
    assert stale["source_current"] is False
    assert result_path.read_bytes() == raw
    assert ledger_path.read_bytes() == ledger_raw


def test_projection_failure_keeps_the_result(tmp_path, monkeypatch) -> None:
    client, data_dir = _client(tmp_path)
    monkeypatch.setattr("sigforge.application.research_runs._spawn", lambda command, root, log_path: 12345)

    def _boom(directory):
        raise RuntimeError("projection failed")

    monkeypatch.setattr(
        "sigforge.layer7_evolution.research.simulation_ledger.project_simulation_ledger",
        _boom,
    )
    proposed = client.post(
        "/api/research/intraday-specs",
        json=_body(research_clock=PHASE2_RESEARCH_CLOCK),
        headers=KEY,
    )
    record_id = proposed.json()["record"]["record_id"]
    client.post(
        f"/api/research/intraday-specs/{record_id}/approve",
        json={"confirm": record_id, "approved_by": "IneffableGS"},
        headers=KEY,
    )
    runner = _script()
    assert runner.main(["intraday_spec", "--record-id", record_id, "--data-dir", str(data_dir)]) == 0
    run_dir = data_dir / "research" / "runs" / record_id
    result_path = run_dir / "result.json"
    raw = result_path.read_bytes()
    stored = json.loads(raw)
    assert stored["authorizes_orders"] is False
    assert stored["stat_kind"] == "EXPLORATORY"
    assert not (run_dir / "simulation_ledger.json").exists()
    detail = client.get(f"/api/research/intraday-specs/{record_id}")
    assert detail.status_code == 200
    assert detail.json()["result"] == stored
    assert "simulation_ledger" not in detail.json()
    assert result_path.read_bytes() == raw
