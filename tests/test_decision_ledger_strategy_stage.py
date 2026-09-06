"""M2: DecisionLedger STRATEGY_DECISION projection."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.trade_service import _record_analysis_decisions
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.persistence.decision_ledger import DecisionLedger


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="intent-1",
        symbol="BTCUSDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.HUMAN,
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="synthetic strategy intent",
        strategy_source={"candidate_id": "cand-1", "evidence_id": "ev-1"},
    )


def test_strategy_decision_stage_recorded(tmp_path):
    ledger = DecisionLedger(tmp_path / "decision.db")
    intent = _record_analysis_decisions(
        ledger,
        correlation_id="trace-1",
        forecast=None,
        intent=_intent(),
        certification_ref="cert-ref-1",
    )
    assert intent is not None
    assert ledger.has_stage("trace-1", "TRADE_INTENT") is True
    assert ledger.has_stage("trace-1", "STRATEGY_DECISION") is True
    assert ledger.has_stage("trace-1", "PREDICTION") is False


def test_strategy_decision_payload_has_refs(tmp_path):
    ledger = DecisionLedger(tmp_path / "decision.db")
    _record_analysis_decisions(
        ledger,
        correlation_id="trace-2",
        forecast=None,
        intent=_intent(),
        certification_ref="cert-ref-2",
    )
    rows = [
        row
        for row in ledger.get_chain("trace-2")
        if row["stage"] == "STRATEGY_DECISION"
    ]
    assert len(rows) == 1
    payload = rows[0]["payload"]
    assert payload["candidate_id"] == "cand-1"
    assert payload["evidence_id"] == "ev-1"
    assert payload["certification_decision_ref"] == "cert-ref-2"
    assert payload["intent_id"] == "intent-1"
