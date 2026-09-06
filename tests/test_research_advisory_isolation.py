"""Task 7: adversarial isolation — governance/H-BBO/producer boundaries."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

import sigforge.research_advisory.bridge as bridge_mod
from sigforge.application.strategy_engine.contract import ExitPlan
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.research_signal_proposal import (
    ResearchSignalProposal,
)
from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.intent import build_pilot_intent
from sigforge.research_advisory.bridge import (
    ResearchAdvisoryBridge,
    guard_research_advisory_intent,
)
from sigforge.research_advisory.eligibility import is_advisory_eligible
from sigforge.research_advisory.proposal_store import AdvisoryProposalStore


def _sample_proposal(**overrides):
    base = {
        "proposal_id": "adv-abc123",
        "analysis_id": "analysis-1",
        "unit_ref": None,
        "symbol": "BTCUSDT",
        "direction": "long",
        "confidence": 0.6,
        "rationale": "sealed research artifact advisory",
        "artifact_fingerprint": "0" * 64,
        "artifact_type": "sealed_analysis",
        "generated_at_utc": datetime(2026, 9, 6, tzinfo=timezone.utc),
        "expires_at_utc": datetime(2099, 1, 1, tzinfo=timezone.utc),
    }
    base.update(overrides)
    return ResearchSignalProposal(**base)


def _defaults():
    return {
        "mode": "paper",
        "symbol_allowlist": ["BTCUSDT"],
        "notional_cap_usdt": 60,
        "leverage": 1,
        "freshness_window_s": 1800,
    }


def _exit_plan():
    return ExitPlan(
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.05"),
    )


def _raw_spoof(source: IntentSource) -> TradeIntent:
    return TradeIntent(
        intent_id="spoof-raw",
        symbol="BTCUSDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=source,
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.05")
        ),
        valid_until=datetime(2099, 1, 1, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="spoof",
    )


def test_advisory_cannot_create_candidate():
    import sigforge.research_advisory.bridge as b

    assert "candidate" not in str(b.__file__)


def test_advisory_never_sets_real_trading_eligible():
    import sigforge.research_advisory.bridge as b

    src = open(b.__file__, encoding="utf-8").read()
    assert "REAL_TRADING_ELIGIBLE" not in src


def test_hbbo_discovery_unit_rejected_for_advisory():
    assert is_advisory_eligible("H-BBO-CD-BTCUSDT-H6") is False


@pytest.mark.parametrize(
    "source",
    [
        IntentSource.HUMAN,
        IntentSource.SIGNAL,
        IntentSource.AI,
        IntentSource.EXTERNAL,
        IntentSource.RESEARCH_ADVISORY,
    ],
)
def test_foreign_builder_sources_rejected(source):
    assert guard_research_advisory_intent(_raw_spoof(source), None) != []


def test_human_pilot_intent_rejected_by_advisory_guard():
    config = PilotConfig.for_phase(PilotPhase.P1_PAPER)
    symbol = next(iter(config.allowed_symbols))
    intent = build_pilot_intent(
        config, symbol=symbol, side="long", equity_usdt=Decimal("100")
    )
    assert guard_research_advisory_intent(intent, None) != []


def test_bridge_produced_intent_accepted(monkeypatch, tmp_path):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    intent = ResearchAdvisoryBridge(_defaults()).build_intent(
        p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan()
    )
    assert intent is not None
    assert guard_research_advisory_intent(intent, approval) == []


def test_modified_bridge_intent_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    intent = ResearchAdvisoryBridge(_defaults()).build_intent(
        p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan()
    )
    assert intent is not None
    modified = intent.model_copy(update={"decision_provenance": None})
    assert guard_research_advisory_intent(modified, approval) != []


def test_advisory_has_no_import_of_hbbo_modules():
    import sigforge.research_advisory.bridge as b
    import sigforge.research_advisory.eligibility as e

    src = open(b.__file__, encoding="utf-8").read() + open(
        e.__file__, encoding="utf-8"
    ).read()
    assert "bbo_cd" not in src and "discovery-ledger" not in src
