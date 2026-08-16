from __future__ import annotations

from pathlib import Path

from sigforge.application.trade_gate_ledger import record_gate_ledger
from sigforge.persistence.decision_ledger import DecisionLedger


def test_record_gate_ledger_appends_stage(tmp_path: Path):
    ledger = DecisionLedger(tmp_path / "ledger.db")
    record_gate_ledger(
        ledger,
        correlation_id="trace-1",
        gate="ALPHA_GATE",
        verdict={
            "allowed": False,
            "reason": "expected_edge_bps below min",
            "expected_edge_bps": 0.0,
        },
    )
    chain = ledger.get_chain("trace-1")
    assert chain[0]["stage"] == "ALPHA_GATE"
    assert chain[0]["payload"]["allowed"] is False


def test_record_gate_ledger_is_noop_without_ledger():
    assert (
        record_gate_ledger(
            None,
            correlation_id="trace-1",
            gate="ALPHA_GATE",
            verdict={},
        )
        is None
    )
