from sigforge.layer5_execution.bridge.paper_exec import execute_paper_intent
from sigforge.layer5_execution.bridge.schema import EngineTarget, FillEngine, IntentStatus
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _intent_payload() -> dict:
    return {
        "trace_id": "tr-paper",
        "symbol": "BTC/USDT",
        "intent_type": "open_long",
        "side": "long",
        "size_pct_equity": 0.05,
        "confidence": 0.7,
        "regime": "trending",
        "expected_edge_bps": 10.0,
        "metadata": {"expected_price": 50_000.0},
    }


def test_execute_paper_writes_fill(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")

    result = execute_paper_intent(
        bridge,
        intent_payload=_intent_payload(),
        fill_price=50_010.0,
        amount=0.01,
        auto_confirm=True,
        fee_usdt=0.5,
    )

    assert result["intent_id"] >= 1
    assert result["fill_id"] >= 1
    assert result["status"] == "filled"

    intent = bridge.get_intent(result["intent_id"])
    assert intent is not None
    assert intent["engine_target"] == EngineTarget.PAPER
    assert intent["status"] == IntentStatus.CONSUMED

    fills = bridge.list_fills(trace_id="tr-paper")
    assert len(fills) == 1
    assert fills[0]["engine"] == FillEngine.PAPER
    assert fills[0]["fill_price"] == 50_010.0
    assert fills[0]["amount"] == 0.01
    assert fills[0]["fee_usdt"] == 0.5
    assert fills[0]["success"] is True


def test_execute_paper_auto_confirm_false_no_fill(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")

    result = execute_paper_intent(
        bridge,
        intent_payload=_intent_payload(),
        fill_price=50_010.0,
        amount=0.01,
        auto_confirm=False,
    )

    assert result["intent_id"] >= 1
    assert "fill_id" not in result
    assert result["status"] == IntentStatus.PENDING

    intent = bridge.get_intent(result["intent_id"])
    assert intent is not None
    assert intent["engine_target"] == EngineTarget.PAPER
    assert intent["status"] == IntentStatus.PENDING

    assert bridge.list_fills() == []


def test_execute_paper_auto_ingests_when_ledger_provided(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    ledger = EvaluationLedger(tmp_path / "ledger.db")

    result = execute_paper_intent(
        bridge,
        intent_payload=_intent_payload(),
        fill_price=50_010.0,
        amount=0.01,
        auto_confirm=True,
        evaluation_ledger=ledger,
    )

    assert result["status"] == "filled"
    assert bridge.list_fills(uningested=True) == []
    kinds = [row["kind"] for row in ledger.by_trace("tr-paper")]
    assert "paper_alpha" in kinds
    assert "execution_gap" in kinds
