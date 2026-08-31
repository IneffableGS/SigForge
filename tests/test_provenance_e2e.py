"""P0-E Step C: P0-C -> TradeIntent -> Ledger -> Outcome -> Attribution closure."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.core.config.settings import (
    AlphaDecisionSettings,
    AlphaSettings,
    EventSettings,
    ExecutionSettings,
    SigForgeSettings,
)
from sigforge.layer2_factor.opportunity import CandidateOpportunity, UniverseProvenance
from sigforge.layer4_decision.provenance import build_provenance, validate_provenance
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
)
from sigforge.layer7_evolution.alpha.trace import AlphaTraceResolver
from sigforge.persistence.decision_ledger import DecisionLedger


def _intent(*, alpha_ref: str | None = None) -> TradeIntent:
    return TradeIntent(
        intent_id="it-e2e",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.AI,
        correlation_id="trace-e2e",
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="test",
        alpha_ref=alpha_ref,
    )


def _authority() -> AlphaAuthorityDecision:
    return AlphaAuthorityDecision(
        state=AlphaAuthorityState.ENHANCE_ACTIVE,
        allowed=True,
        alpha_ref="ar-e2e",
        mode="enhance",
        edge_bps=12.5,
    )


def _opportunity() -> CandidateOpportunity:
    return CandidateOpportunity(
        symbol="BTC/USDT",
        candidate_rank=1,
        composite_score=2.0,
        factors={"ret_24h": 0.01},
        factor_coverage=1.0,
        selection_reason="rank_top_k",
    )


def _universe() -> UniverseProvenance:
    return UniverseProvenance(
        universe_version="binance_spot_v1",
        fingerprint="fp-e2e",
        exchange="binance",
        market_type="spot",
        fresh=True,
    )


def test_chain_ledger_outcome_attribution_closure(tmp_path) -> None:
    ledger = DecisionLedger(tmp_path / "decision.db")
    intent = build_provenance(
        _intent(alpha_ref="ar-e2e"),
        decision=None,
        alpha=_authority(),
        decision_id="d-e2e",
        strategy_id="s-e2e",
        opportunity=_opportunity(),
        universe_provenance=_universe(),
        regime="trending",
        model_version="m1",
    )
    assert validate_provenance(intent).passed is True

    ledger.append(
        correlation_id=intent.correlation_id,
        stage="TRADE_INTENT",
        ref_id=intent.intent_id,
        payload=intent.model_dump(mode="json"),
    )
    ledger.append(
        correlation_id=intent.correlation_id,
        stage="OUTCOME",
        ref_id="ord-1",
        payload={
            "alpha_ref": intent.alpha_ref,
            "decision_id": intent.decision_provenance.decision_id,
            "pnl_pct": 0.01,
        },
    )

    resolver = AlphaTraceResolver(
        events_provider=lambda cid: ledger.get_chain(cid)
    )
    assert resolver.resolve(intent.correlation_id) == "ar-e2e"
    chain = ledger.get_chain(intent.correlation_id)
    intent_payload = next(e for e in chain if e["stage"] == "TRADE_INTENT")["payload"]
    assert intent_payload["decision_provenance"]["alpha_ref"] == "ar-e2e"
    assert intent_payload["decision_provenance"]["candidate_rank"] == 1
    outcome_payload = next(e for e in chain if e["stage"] == "OUTCOME")["payload"]
    assert outcome_payload["alpha_ref"] == "ar-e2e"
    assert outcome_payload["decision_id"] == "d-e2e"


def test_trace_resolver_legacy_fallback(tmp_path) -> None:
    ledger = DecisionLedger(tmp_path / "decision.db")
    ledger.append(
        correlation_id="legacy-trace",
        stage="TRADE_INTENT",
        ref_id="it-1",
        payload={"alpha_ref": "ar-legacy", "symbol": "BTC/USDT"},
    )
    resolver = AlphaTraceResolver(events_provider=lambda cid: ledger.get_chain(cid))
    assert resolver.resolve("legacy-trace") == "ar-legacy"


# --- analyze-level wiring (enhance path, mirrors test_alpha_authority_binding) ---


def _seed_live_profile(data_dir: Path) -> str:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    alpha_ref = "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    record = registry.register(
        alpha_ref=alpha_ref,
        hypothesis_id="ob_alpha_v1",
        model_id="",
        source="alpha-produce",
        evidence_fingerprints={"ic_envelope": "fp_abc"},
        generation_run_id="gen_x",
        closure_receipt="fc_y",
    )
    for to_state in ("shadow", "live"):
        registry.append_event(
            alpha_ref=record.alpha_ref,
            from_state="research" if to_state == "shadow" else "shadow",
            to_state=to_state,
            reason="production pipeline promotion",
            operator="test",
            human_approved=True,
            evidence_refs={"ic_envelope": "fp_abc"},
        )
    EvaluationLedger(data_dir / "sigforge_evaluation.db").append(
        trace_id="v1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={
            "measurement_source": "measured",
            "hypothesis_id": "ob_alpha_v1",
            "ic_mean": 0.08,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
            "decay": 0.1,
            "sample_n": 60,
            "timestamp": "2026-08-10T00:00:00Z",
        },
    )
    return alpha_ref


def _provider(alpha_ref: str):
    from sigforge.layer7_evolution.alpha.signal_production import (
        ProductionAlphaSignal,
    )

    def provider(_symbol: str, _horizon: int, _regime: str) -> list:
        return [
            ProductionAlphaSignal(
                alpha_ref=alpha_ref,
                symbol="BTC/USDT",
                horizon=12,
                bias="long",
                confidence=0.7,
                composite_score=2.0,
                expected_edge_bps=12.5,
                factors={"ob_imbalance": 0.5},
                factor_ids=("ob_imbalance",),
                config_fingerprint="cfp",
                hypothesis_id="ob_alpha_v1",
                model_id="",
                data_provenance={"exchange": "binance_futures"},
                evidence_fingerprints={"ic_envelope": "fp_abc"},
                produced_at="2026-08-10T00:00:00Z",
            )
        ]

    return provider


def _enhance_settings() -> SigForgeSettings:
    return SigForgeSettings(
        execution=ExecutionSettings(risk_guard_v0=True, policy_spine_v1=True),
        alpha=AlphaSettings(
            decision=AlphaDecisionSettings(integration_mode="enhance")
        ),
        event=EventSettings(
            ledger_projector_v1=True,
            production_event_wiring_v1=True,
        ),
    )


@pytest.mark.asyncio
async def test_analyze_wires_canonical_provenance(tmp_path) -> None:
    data_dir = tmp_path / "data"
    alpha_ref = _seed_live_profile(data_dir)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=_enhance_settings(),
    )
    result = await AnalyzeService(app).analyze(
        "BTC/USDT",
        alpha_provider=_provider(alpha_ref),
        alpha_authority_approved=True,
    )
    assert result.intent is not None
    block = result.intent.decision_provenance
    assert block is not None
    assert block.alpha_ref == alpha_ref
    assert block.expected_edge_bps == 12.5
    assert block.decision_id is not None
    assert block.strategy_id is not None
    assert validate_provenance(result.intent).passed is True

    ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    intents = [
        e for e in ledger.get_chain(result.trace_id)
        if e.get("stage") == "TRADE_INTENT"
    ]
    assert intents
    payload = intents[-1].get("payload") or {}
    assert (payload.get("decision_provenance") or {}).get("alpha_ref") == alpha_ref
