"""Task 5: ResearchAdvisoryBridge + only-bridge guard."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import sigforge.research_advisory.bridge as bridge_mod
from sigforge.application.strategy_engine.contract import ExitPlan
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.research_signal_proposal import (
    ResearchSignalProposal,
    proposal_fingerprint,
)
from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.intent import build_pilot_intent
from sigforge.research_advisory.bridge import (
    ResearchAdvisoryBridge,
    guard_research_advisory_intent,
)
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


def _foreign_research_advisory_intent():
    return TradeIntent(
        intent_id="spoof-1",
        symbol="BTCUSDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.RESEARCH_ADVISORY,
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.05")
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="spoof",
    )


def test_bridge_returns_none_when_not_eligible():
    bridge = ResearchAdvisoryBridge(_defaults())
    p = _sample_proposal()
    approval = {"proposal_fingerprint": proposal_fingerprint(p), "version": 1}
    assert (
        bridge.build_intent(
            p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan()
        )
        is None
    )


def test_bridge_returns_none_without_approval(monkeypatch):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    bridge = ResearchAdvisoryBridge(_defaults())
    assert (
        bridge.build_intent(
            _sample_proposal(),
            None,
            equity_usdt=Decimal("100"),
            exit_plan=_exit_plan(),
        )
        is None
    )


def test_bridge_returns_none_on_expired(monkeypatch):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    bridge = ResearchAdvisoryBridge(_defaults())
    p = _sample_proposal(expires_at_utc=datetime(2020, 1, 1, tzinfo=timezone.utc))
    approval = {"proposal_fingerprint": proposal_fingerprint(p), "version": 1}
    assert (
        bridge.build_intent(
            p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan()
        )
        is None
    )


def test_bridge_returns_none_on_fingerprint_mismatch(monkeypatch):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    bridge = ResearchAdvisoryBridge(_defaults())
    p = _sample_proposal()
    approval = {"proposal_fingerprint": "f" * 64, "version": 1}
    assert (
        bridge.build_intent(
            p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan()
        )
        is None
    )


def test_version_mismatch_breaks_approval_binding(monkeypatch):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    bridge = ResearchAdvisoryBridge(_defaults())
    p = _sample_proposal(version=1)
    approval_wrong_version = {
        "proposal_fingerprint": proposal_fingerprint(p),
        "version": 2,
    }
    assert (
        bridge.build_intent(
            p,
            approval_wrong_version,
            equity_usdt=Decimal("100"),
            exit_plan=_exit_plan(),
        )
        is None
    )


def test_bridge_intent_is_guarded_and_valid_when_eligible(monkeypatch, tmp_path):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    bridge = ResearchAdvisoryBridge(_defaults())
    intent = bridge.build_intent(
        p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan()
    )
    assert intent is not None
    assert intent.intent_source is IntentSource.RESEARCH_ADVISORY
    assert intent.alpha_ref is None and intent.signal_ref is None
    assert guard_research_advisory_intent(intent, approval) == []


def test_bridge_carries_provenance_and_reference_price(monkeypatch, tmp_path):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    bridge = ResearchAdvisoryBridge(_defaults())
    intent = bridge.build_intent(
        p,
        approval,
        equity_usdt=Decimal("100"),
        exit_plan=_exit_plan(),
        reference_price=Decimal("100000"),
    )
    assert intent is not None
    prov = intent.decision_provenance
    assert prov is not None
    assert prov.decision_id == p.proposal_id
    assert prov.data_provenance["advisory"] is True
    assert prov.data_provenance["advisory_artifact_fingerprint"] == (
        p.artifact_fingerprint
    )
    assert intent.entry is not None
    assert intent.entry.price == Decimal("100000")


def test_foreign_builder_intent_spoof_fails_guard():
    intent = _foreign_research_advisory_intent()
    assert guard_research_advisory_intent(intent, None) != []


def test_pilot_human_intent_fails_advisory_guard():
    config = PilotConfig.for_phase(PilotPhase.P1_PAPER)
    symbol = next(iter(config.allowed_symbols))
    intent = build_pilot_intent(
        config, symbol=symbol, side="long", equity_usdt=Decimal("100")
    )
    assert guard_research_advisory_intent(intent, None) != []


def test_raw_constructor_without_persisted_approval_rejected():
    intent = _foreign_research_advisory_intent()
    assert guard_research_advisory_intent(intent, None) != []
