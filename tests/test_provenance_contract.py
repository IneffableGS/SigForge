"""P0-E Step A: provenance contract + TradeIntent carrier (TDD)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.provenance import (
    DecisionProvenance,
    ProvenanceVerdict,
    UniverseRef,
)


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="it-p0e",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        correlation_id="trace-1",
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="test",
    )


def test_decision_provenance_roundtrip() -> None:
    block = DecisionProvenance(
        decision_id="d1",
        strategy_id="s1",
        alpha_ref="ar1",
        expected_edge_bps=12.5,
        regime="trending",
        candidate_rank=1,
        selection_reason="rank_top_k",
        universe_provenance=UniverseRef(
            universe_version="binance_spot_v1",
            fingerprint="fp",
            exchange="binance",
            market_type="spot",
            fresh=True,
        ),
        data_provenance={"universe": {"version": "binance_spot_v1"}},
        model_version="m1",
    )
    dumped = block.model_dump(mode="json")
    restored = DecisionProvenance.model_validate(dumped)
    assert restored == block
    assert restored.version == "1"


def test_trade_intent_carrier_default_and_roundtrip() -> None:
    intent = _intent()
    assert intent.decision_provenance is None
    block = DecisionProvenance(regime="ranging")
    intent2 = intent.model_copy(update={"decision_provenance": block})
    dumped = intent2.model_dump(mode="json")
    restored = TradeIntent.model_validate(dumped)
    assert restored.decision_provenance is not None
    assert restored.decision_provenance.regime == "ranging"
    # backward compat: strategy_source stays None
    assert restored.strategy_source is None


def test_verdict_contract() -> None:
    ok = ProvenanceVerdict(passed=True, mode="structural")
    bad = ProvenanceVerdict(passed=False, mode="structural", reasons=["x"])
    assert ok.passed is True and bad.reasons == ["x"]
