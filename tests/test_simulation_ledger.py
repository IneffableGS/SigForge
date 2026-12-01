"""Paper ledger projected from a Phase 2 result. It copies published cash and detects source-file changes."""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from sigforge.layer7_evolution.research.simulation_ledger import (
    LEDGER_NAME,
    project_simulation_ledger,
    read_simulation_ledger,
)


def _summary(**over: object) -> dict:
    body = {
        "initial_equity": 100000.0,
        "ending_equity": 100001.25,
        "total_net_pnl": 1.25,
        "trades": 1,
        "total_commission": 0.1,
        "total_slippage": 0.02,
        "total_funding": 0.0,
        "position_status": "FLAT",
        "unrealized_pnl": 0.0,
    }
    body.update(over)
    return body


def _trade(**over: object) -> dict:
    body = {
        "trade_id": 1,
        "net_pnl": 1.25,
        "commission_paid": 0.1,
        "slippage_paid": 0.02,
        "funding_paid": 0.0,
        "metadata": {"partial_fills": [{"kind": "PARTIAL_CLOSE", "gross_pnl": 0.4, "economic_status": "REALIZED_ON_OPEN_POSITION"}]},
    }
    body.update(over)
    return body


def _write(directory: Path, *, trades: list[dict] | None = None, summary: dict | None = None, position: dict | None = None) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    rows = trades if trades is not None else [_trade()]
    result = {
        "record_id": "IS-LEDGER",
        "spec_sha256": "a" * 64,
        "authorizes_orders": False,
        "stat_kind": "EXPLORATORY",
        "spec": {"research_clock": "phase2_single_contract"},
        "trades_count": len(rows),
        "summary": summary or _summary(trades=len(rows)),
        "diagnostics": {
            "sample_end_position": position or {"status": "FLAT", "unrealized_pnl": 0.0},
            "unfilled_orders": [{"order_id": "entry-1", "reason": "SAMPLE_END_NO_NEXT_BAR"}],
        },
    }
    (directory / "result.json").write_text(json.dumps(result), encoding="utf-8")
    (directory / "trades.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_balanced_lines_pass_and_repeat_is_byte_stable(tmp_path: Path) -> None:
    directory = tmp_path / "run"
    _write(directory)
    first = project_simulation_ledger(directory)
    raw = (directory / LEDGER_NAME).read_bytes()
    second = project_simulation_ledger(directory)
    assert first is not None and first["reconciliation_status"] == "PASS"
    assert first["authorizes_orders"] is False
    assert first["provenance"] == "PAPER_SIMULATION"
    assert first["cash"]["initial"] == 100000.0
    assert first["cash"]["ending"] == 100001.25
    assert first["cash"]["realized_net"] == 1.25
    assert first["cash"]["open_partial_included_in_realized_cash"] is False
    assert first["accounting"]["buy_sell"] == "NOT_RECOMPUTED_FROM_PRICES"
    assert first["accounting"]["fees"] == "INCLUDED_IN_RECORDED_NET_PNL"
    assert second == first
    assert (directory / LEDGER_NAME).read_bytes() == raw
    assert (directory / "result.json").read_bytes()


def test_trades_change_does_not_return_the_old_pass(tmp_path: Path) -> None:
    directory = tmp_path / "run"
    _write(directory)
    original = project_simulation_ledger(directory)
    assert original is not None and original["reconciliation_status"] == "PASS"
    result_bytes = (directory / "result.json").read_bytes()
    trades = directory / "trades.jsonl"
    row = json.loads(trades.read_text(encoding="utf-8"))
    row["net_pnl"] = 50.0
    trades.write_text(json.dumps(row) + "\n", encoding="utf-8")
    revised = project_simulation_ledger(directory)
    assert revised is not None
    assert revised["reconciliation_status"] == "FAIL"
    assert "LINE_NET_DIFFERS" in revised["reasons"]
    assert revised["source_files"]["result_sha256"] == original["source_files"]["result_sha256"]
    assert revised["source_files"]["trades_sha256"] != original["source_files"]["trades_sha256"]
    assert revised["cash"]["realized_net"] == 1.25
    assert (directory / "result.json").read_bytes() == result_bytes


def test_open_partial_stays_out_of_realized_cash(tmp_path: Path) -> None:
    directory = tmp_path / "run"
    _write(
        directory,
        trades=[],
        summary=_summary(ending_equity=100000.0, total_net_pnl=0.0, trades=0, total_commission=0.0, total_slippage=0.0, position_status="OPEN_AT_SAMPLE_END"),
        position={
            "status": "OPEN_AT_SAMPLE_END",
            "side": "long",
            "qty": 0.2,
            "partial_realized_net": 3.5,
            "partial_realized_net_excludes_entry_commission": True,
            "unrealized_pnl": 1.0,
            "partial_fills": [{"kind": "PARTIAL_CLOSE"}],
            "total_net_pnl_scope": "CLOSED_TRADES_ONLY",
        },
    )
    ledger = project_simulation_ledger(directory)
    assert ledger is not None and ledger["reconciliation_status"] == "PASS"
    assert ledger["cash"]["realized_net"] == 0.0
    assert ledger["cash"]["open_partial_realized_net"] == 3.5
    assert ledger["cash"]["unrealized_included_in_realized_cash"] is False
    assert ledger["position"]["qty"] == 0.2


def test_failed_replace_preserves_the_existing_ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    directory = tmp_path / "run"
    _write(directory)
    project_simulation_ledger(directory)
    raw = (directory / LEDGER_NAME).read_bytes()
    row = json.loads((directory / "trades.jsonl").read_text(encoding="utf-8"))
    row["tag"] = "changed"
    (directory / "trades.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    def _boom(src, dst):
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", _boom)
    with pytest.raises(OSError, match="replace failed"):
        project_simulation_ledger(directory)
    assert (directory / LEDGER_NAME).read_bytes() == raw
    assert not (directory / f"{LEDGER_NAME}.tmp").exists()


def test_concurrent_projection_agrees(tmp_path: Path) -> None:
    directory = tmp_path / "run"
    _write(directory)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(lambda _: project_simulation_ledger(directory), (1, 2))
    assert first == second
    assert first is not None and first["reconciliation_status"] == "PASS"
    seen = read_simulation_ledger(directory)
    assert seen is not None and seen["source_current"] is True
    assert {key: value for key, value in seen.items() if key != "source_current"} == first


def test_engine_result_copies_published_cash(tmp_path: Path) -> None:
    from tests.test_phase2_manifest_accounting import _params, _series, _spec
    from tests.test_phase2_manifest_accounting import _entry_rows
    from sigforge.layer7_evolution.research.intraday_backtest_job import run_spec

    series = _series(_entry_rows())
    spec = _spec(_params())
    result, _, trades = run_spec(tmp_path, "IS-ENGINE", "engine", spec, "e" * 64, series_override=series)
    directory = tmp_path / "run"
    directory.mkdir()
    (directory / "result.json").write_text(json.dumps(result), encoding="utf-8")
    (directory / "trades.jsonl").write_text("".join(json.dumps(row) + "\n" for row in trades), encoding="utf-8")
    result_bytes = (directory / "result.json").read_bytes()
    ledger = project_simulation_ledger(directory)
    assert ledger is not None and ledger["reconciliation_status"] == "PASS", ledger["reasons"]
    assert ledger["cash"]["initial"] == result["summary"]["initial_equity"]
    assert ledger["cash"]["ending"] == result["summary"]["ending_equity"]
    assert ledger["cash"]["realized_net"] == result["summary"]["total_net_pnl"]
    assert ledger["authorizes_orders"] is False
    assert (directory / "result.json").read_bytes() == result_bytes


def _current_pass(ledger: dict | None) -> bool:
    return bool(ledger) and ledger.get("reconciliation_status") == "PASS" and ledger.get("source_current") is True


def _files(directory: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in directory.iterdir() if path.is_file()}


def test_read_returns_the_current_pass(tmp_path: Path) -> None:
    directory = tmp_path / "run"
    _write(directory)
    project_simulation_ledger(directory)
    seen = read_simulation_ledger(directory)
    assert _current_pass(seen)
    stored = json.loads((directory / LEDGER_NAME).read_text(encoding="utf-8"))
    assert "source_current" not in stored
    assert stored["reconciliation_status"] == "PASS"


def test_trades_change_makes_the_stored_pass_not_current(tmp_path: Path) -> None:
    directory = tmp_path / "run"
    _write(directory)
    project_simulation_ledger(directory)
    row = json.loads((directory / "trades.jsonl").read_text(encoding="utf-8"))
    row["net_pnl"] = 50.0
    (directory / "trades.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    seen = read_simulation_ledger(directory)
    assert seen is not None
    assert seen["reconciliation_status"] == "PASS"
    assert seen["source_current"] is False
    assert not _current_pass(seen)


def test_result_change_makes_the_stored_pass_not_current(tmp_path: Path) -> None:
    directory = tmp_path / "run"
    _write(directory)
    project_simulation_ledger(directory)
    result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
    result["note"] = "source changed"
    (directory / "result.json").write_text(json.dumps(result), encoding="utf-8")
    seen = read_simulation_ledger(directory)
    assert seen is not None
    assert seen["reconciliation_status"] == "PASS"
    assert seen["source_current"] is False
    assert not _current_pass(seen)


def test_missing_or_unreadable_source_is_not_a_current_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    directory = tmp_path / "run"
    _write(directory)
    project_simulation_ledger(directory)
    trades = (directory / "trades.jsonl").read_bytes()
    (directory / "trades.jsonl").unlink()
    missing = read_simulation_ledger(directory)
    assert missing is not None
    assert missing["reconciliation_status"] == "PASS"
    assert missing["source_current"] is False
    (directory / "trades.jsonl").write_bytes(trades)

    def _unreadable(path: Path) -> str:
        raise OSError("unreadable")

    monkeypatch.setattr("sigforge.layer7_evolution.research.simulation_ledger._sha256", _unreadable)
    failed = read_simulation_ledger(directory)
    assert failed is not None
    assert failed["reconciliation_status"] == "PASS"
    assert failed["source_current"] is False
    assert not _current_pass(failed)


def test_failed_reprojection_is_not_a_current_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    directory = tmp_path / "run"
    _write(directory)
    project_simulation_ledger(directory)
    row = json.loads((directory / "trades.jsonl").read_text(encoding="utf-8"))
    row["tag"] = "changed"
    (directory / "trades.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    def _boom(src, dst):
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", _boom)
    with pytest.raises(OSError, match="replace failed"):
        project_simulation_ledger(directory)
    seen = read_simulation_ledger(directory)
    assert seen is not None
    assert seen["reconciliation_status"] == "PASS"
    assert seen["source_current"] is False
    assert not _current_pass(seen)
    assert not (directory / f"{LEDGER_NAME}.tmp").exists()


def test_read_does_not_modify_any_file(tmp_path: Path) -> None:
    directory = tmp_path / "run"
    _write(directory)
    project_simulation_ledger(directory)
    before = _files(directory)
    assert _current_pass(read_simulation_ledger(directory))
    row = json.loads((directory / "trades.jsonl").read_text(encoding="utf-8"))
    row["net_pnl"] = 50.0
    (directory / "trades.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    changed = _files(directory)
    assert not _current_pass(read_simulation_ledger(directory))
    assert _files(directory) == changed
    assert set(before) == set(changed)


def test_legacy_result_is_not_projected(tmp_path: Path) -> None:
    directory = tmp_path / "run"
    directory.mkdir()
    (directory / "result.json").write_text(json.dumps({"spec": {}, "summary": {}}), encoding="utf-8")
    assert project_simulation_ledger(directory) is None
    assert not (directory / LEDGER_NAME).exists()
