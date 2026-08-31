"""Wave K Phase 3 - Decision / TradeIntent audit binding for ENHANCE_ACTIVE.

Covers the pure ``bind_authority_to_intent`` helper and the production path:
an approved ENHANCE_ACTIVE authority is additively bound to TradeIntent and
the TRADE_INTENT ledger payload; every other state / default mode keeps zero
decision impact.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.core.config.settings import (
    AlphaDecisionSettings,
    AlphaSettings,
    EventSettings,
    ExecutionSettings,
    SigForgeSettings,
)
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
    authority_audit_metadata,
    bind_authority_to_intent,
)


def _active_authority() -> AlphaAuthorityDecision:
    return AlphaAuthorityDecision(
        state=AlphaAuthorityState.ENHANCE_ACTIVE,
        allowed=True,
        alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
        mode="enhance",
        edge_bps=12.5,
    )


def _intent():
    from datetime import datetime, timedelta, timezone
    from decimal import Decimal

    from sigforge.contracts.intent import (
        EntrySpec,
        ExitSpec,
        IntentType,
        TradeIntent,
    )

    return TradeIntent(
        intent_id="it_1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        correlation_id="t1",
        confidence=0.6,
        entry=EntrySpec(
            type="market",
            price=Decimal("100.0"),
            size_pct_equity=Decimal("0.05"),
        ),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"),
            take_profit_pct=Decimal("0.04"),
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="test",
        alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
    )


def test_authority_audit_metadata_fields() -> None:
    payload = authority_audit_metadata(_active_authority())
    assert payload["state"] == "enhance_active"
    assert payload["alpha_ref"] == "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    assert payload["edge_bps"] == 12.5
    assert payload["integration_mode"] == "enhance"
    assert payload["approved"] is True
    assert payload["reasons"] == []
    assert payload["human_approved"] is None
    assert payload["approval_source"] == "absent"


def test_bind_authority_active_stamps_strategy_source() -> None:
    intent = _intent()
    bound = bind_authority_to_intent(intent, _active_authority())
    assert bound is not intent
    block = bound.strategy_source["alpha_authority"]
    assert block["state"] == "enhance_active"
    assert block["edge_bps"] == 12.5
    dumped = bound.model_dump(mode="json")
    assert dumped["strategy_source"]["alpha_authority"]["state"] == "enhance_active"


@pytest.mark.parametrize(
    "state",
    [
        AlphaAuthorityState.NO_ALPHA,
        AlphaAuthorityState.SHADOW,
        AlphaAuthorityState.ELIGIBLE,
        AlphaAuthorityState.ENHANCE_PENDING_APPROVAL,
        AlphaAuthorityState.BLOCKED,
    ],
)
def test_bind_authority_non_active_unchanged(state: AlphaAuthorityState) -> None:
    authority = AlphaAuthorityDecision(
        state=state,
        allowed=False,
        alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
        mode="enhance",
        edge_bps=None,
    )
    intent = _intent()
    bound = bind_authority_to_intent(intent, authority)
    assert bound is intent
    assert bound.strategy_source is None or "alpha_authority" not in bound.strategy_source


def test_bind_authority_none_unchanged() -> None:
    intent = _intent()
    assert bind_authority_to_intent(intent, None) is intent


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
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    eval_ledger.append(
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


def _provider(alpha_ref: str, *, edge_bps: float | None = 25.0):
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
                expected_edge_bps=edge_bps,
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
    """integration_mode=enhance + event flags so TRADE_INTENT reaches the
    decision ledger (both flags default OFF in the repo baseline)."""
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


def _audit_settings() -> SigForgeSettings:
    return SigForgeSettings(
        execution=ExecutionSettings(risk_guard_v0=True, policy_spine_v1=True),
        alpha=AlphaSettings(
            decision=AlphaDecisionSettings(integration_mode="audit_only")
        ),
    )


@pytest.mark.asyncio
async def test_production_path_enhance_binds_intent_and_ledger(tmp_path) -> None:
    data_dir = tmp_path / "data"
    alpha_ref = _seed_live_profile(data_dir)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=_enhance_settings(),
    )
    service = AnalyzeService(app)
    result = await service.analyze(
        "BTC/USDT",
        alpha_provider=_provider(alpha_ref),
        alpha_authority_approved=True,
    )
    assert result.intent is not None
    block = result.intent.strategy_source["alpha_authority"]
    assert block["state"] == "enhance_active"
    assert block["alpha_ref"] == alpha_ref
    assert block["edge_bps"] == 25.0
    assert block["integration_mode"] == "enhance"
    assert block["approved"] is True

    from sigforge.persistence.decision_ledger import DecisionLedger

    ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    authority_events = [
        e
        for e in ledger.get_chain(result.trace_id)
        if e.get("stage") == "ALPHA_AUTHORITY"
    ]
    assert authority_events
    assert authority_events[-1]["payload"]["approval_source"] == "explicit_override"
    assert authority_events[-1]["payload"]["state"] == "enhance_active"
    assert authority_events[-1]["payload"]["human_approved"] is True
    shadow_events = [
        e
        for e in ledger.get_chain(result.trace_id)
        if e.get("stage") == "ALPHA_SHADOW_RUNTIME"
    ]
    assert shadow_events
    assert shadow_events[-1]["payload"]["eligible_count"] == 1
    assert shadow_events[-1]["payload"]["eligible_refs"] == [alpha_ref]
    assert shadow_events[-1]["payload"]["rejected_count"] == 0
    intents = [
        e
        for e in ledger.get_chain(result.trace_id)
        if e.get("stage") == "TRADE_INTENT"
    ]
    assert intents
    payload = intents[-1].get("payload") or {}
    assert (payload.get("strategy_source") or {}).get("alpha_authority", {}).get(
        "state"
    ) == "enhance_active"


@pytest.mark.asyncio
async def test_production_path_default_no_binding(tmp_path) -> None:
    """alpha_provider=None: no alpha_authority anywhere."""
    data_dir = tmp_path / "data"
    _seed_live_profile(data_dir)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=_enhance_settings(),
    )
    result = await AnalyzeService(app).analyze("BTC/USDT")
    if result.intent is not None:
        assert not (result.intent.strategy_source or {}).get("alpha_authority")
    assert not (result.state.get("alpha_signals") or [])
    assert result.state.get("alpha_shadow") is None


@pytest.mark.asyncio
async def test_production_path_audit_only_no_binding(tmp_path) -> None:
    """provider present but integration_mode=audit_only: SHADOW, no binding."""
    data_dir = tmp_path / "data"
    alpha_ref = _seed_live_profile(data_dir)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=_audit_settings(),
    )
    result = await AnalyzeService(app).analyze(
        "BTC/USDT",
        alpha_provider=_provider(alpha_ref),
        alpha_authority_approved=True,
    )
    if result.intent is not None:
        assert not (result.intent.strategy_source or {}).get("alpha_authority")


@pytest.mark.asyncio
async def test_production_path_edge_none_blocked_no_binding(tmp_path) -> None:
    """enhance + edge=None: authority BLOCKED, forecast gate path unchanged."""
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
        alpha_provider=_provider(alpha_ref, edge_bps=None),
        alpha_authority_approved=True,
    )
    if result.intent is not None:
        assert not (result.intent.strategy_source or {}).get("alpha_authority")
