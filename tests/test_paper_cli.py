from __future__ import annotations

import json

import pytest

from sigforge.cli.main import main
from sigforge.layer5_execution.bridge.schema import EngineTarget, FillEngine, IntentStatus
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _seed_paper_data(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "sigforge.yaml").write_text("{}\n", encoding="utf-8")
    data_dir = tmp_path / "data"
    bridge = SignalBridge(data_dir / "sigforge_signals.db")
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")

    intent_id = bridge.insert_intent(
        trace_id="paper-trace-1",
        symbol="BTC/USDT",
        intent_type="close",
        side="long",
        size_pct_equity=0.1,
        confidence=0.72,
        regime="bull",
        expected_edge_bps=14.0,
        engine_target=EngineTarget.PAPER,
        status=IntentStatus.PENDING,
        metadata={"entry_price": 100.0},
    )
    fill_id = bridge.insert_fill(
        signal_intent_id=intent_id,
        trace_id="paper-trace-1",
        engine=FillEngine.PAPER,
        fill_price=102.0,
        amount=1.0,
        fee_usdt=0.5,
        slippage_bps=3.0,
        success=True,
    )
    ledger.append(
        trace_id="paper-trace-1",
        symbol="BTC/USDT",
        kind="paper_alpha",
        regime="bull",
        payload={"fill_id": fill_id, "pnl_usdt": 1.5, "alpha_bps": 150.0},
    )
    ledger.append(
        trace_id="paper-trace-2",
        symbol="ETH/USDT",
        kind="paper_alpha",
        regime="range",
        payload={"pnl_usdt": -0.5, "alpha_bps": -25.0},
    )
    ledger.append(
        trace_id="live-trace",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"pnl_usdt": 99.0, "alpha_bps": 999.0},
    )
    return data_dir


def test_paper_timeline_json_shows_seeded_trace(tmp_path, monkeypatch, capsys):
    _seed_paper_data(tmp_path)
    monkeypatch.chdir(tmp_path)

    assert main(["paper", "timeline", "--json"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["profile"] == "paper_alpha"
    assert payload["count"] >= 3
    trace_events = [row for row in payload["timeline"] if row["trace_id"] == "paper-trace-1"]
    assert {row["event"] for row in trace_events} >= {"intent", "fill", "paper_alpha"}
    assert any(row["symbol"] == "BTC/USDT" for row in trace_events)


@pytest.mark.parametrize("argv", [["paper", "pnl", "--json"], ["paper", "pnl", "--symbol", "BTC/USDT", "--json"]])
def test_paper_pnl_json_aggregates_paper_alpha(tmp_path, monkeypatch, capsys, argv):
    _seed_paper_data(tmp_path)
    monkeypatch.chdir(tmp_path)

    assert main(argv) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["profile"] == "paper_alpha"
    if "--symbol" in argv:
        assert payload["symbol"] == "BTC/USDT"
        assert payload["trade_count"] == 1
        assert payload["total_pnl_usdt"] == pytest.approx(1.5)
        assert payload["avg_alpha_bps"] == pytest.approx(150.0)
    else:
        assert payload["symbol"] is None
        assert payload["trade_count"] == 2
        assert payload["total_pnl_usdt"] == pytest.approx(1.0)
        assert payload["avg_alpha_bps"] == pytest.approx(62.5)
