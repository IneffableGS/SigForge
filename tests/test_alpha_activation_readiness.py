"""D031 P0-B Stage 3 - activation readiness closure tests.

Covers the authority -> evidence -> shadow -> readiness loop:
  - full green chain is activation-ready (decision authority stays disabled)
  - BLOCKED / PENDING / missing authority -> fail-closed
  - missing or corrupt evidence -> fail-closed
  - revoked approval -> fail-closed
  - profile flag off / integration off / no real outcomes -> fail-closed
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from sigforge.application.factory import (
    _record_authority_evidence,
    _record_shadow_runtime_evidence,
)
from sigforge.layer7_evolution.alpha.runtime_factory import (
    evaluate_authority_from_resolved,
)
from sigforge.layer7_evolution.alpha.runtime_readiness import (
    evaluate_activation_readiness,
)
from sigforge.layer7_evolution.alpha.signal_production import (
    ProductionAlphaSignal,
)
from sigforge.persistence.decision_ledger import DecisionLedger


ALPHA_REF = "ob_ob_alpha_v1_BTC_USDT_12_9352399f"


def _green_inputs(**overrides) -> dict:
    base = dict(
        provider_ok=True,
        shadow_runtime_ok=True,
        outcome_closure_ok=True,
        learning_driver_ok=True,
        evidence_source="real_validated",
        production_outcomes=10,
        min_outcomes=1,
        human_approved=True,
        approval_source="persisted_registry",
        authority_state="enhance_active",
        authority_allowed=True,
        shadow_evidence_present=True,
        shadow_eligible=1,
        shadow_rejected=0,
        integration_mode="enhance",
        profile_enabled=True,
    )
    base.update(overrides)
    return base


def test_full_chain_ready_authority_stays_disabled() -> None:
    report = evaluate_activation_readiness(**_green_inputs())
    assert report.technically_ready is True
    assert report.evidence_ready is True
    assert report.authority_loop_ok is True
    assert report.operationally_ready is True
    assert report.activation_ready is True
    assert report.decision_authority_enabled is False
    assert report.shadow_eligible == 1


def test_audit_only_shadow_chain_ready() -> None:
    report = evaluate_activation_readiness(
        **_green_inputs(
            authority_state="shadow",
            authority_allowed=False,
            integration_mode="audit_only",
        )
    )
    assert report.authority_loop_ok is True
    assert report.activation_ready is True
    assert report.decision_authority_enabled is False


def test_authority_blocked_fails_closed() -> None:
    report = evaluate_activation_readiness(
        **_green_inputs(authority_state="blocked", authority_allowed=False)
    )
    assert report.authority_loop_ok is False
    assert report.activation_ready is False
    assert any("blocked" in r.lower() for r in report.reasons)


def test_authority_pending_fails_closed() -> None:
    report = evaluate_activation_readiness(
        **_green_inputs(
            authority_state="enhance_pending_approval",
            authority_allowed=False,
            human_approved=False,
        )
    )
    assert report.authority_loop_ok is False
    assert report.activation_ready is False


def test_authority_missing_fails_closed() -> None:
    report = evaluate_activation_readiness(**_green_inputs(authority_state=None))
    assert report.authority_loop_ok is False
    assert report.activation_ready is False


def test_shadow_evidence_missing_fails_closed() -> None:
    report = evaluate_activation_readiness(
        **_green_inputs(
            shadow_evidence_present=False,
            shadow_eligible=0,
            shadow_rejected=0,
        )
    )
    assert report.authority_loop_ok is False
    assert report.activation_ready is False
    assert any("shadow runtime evidence missing" in r for r in report.reasons)


def test_approval_source_absent_fails_closed() -> None:
    report = evaluate_activation_readiness(
        **_green_inputs(approval_source="absent")
    )
    assert report.authority_loop_ok is False
    assert report.activation_ready is False


def test_approval_revoked_fails_closed() -> None:
    report = evaluate_activation_readiness(
        **_green_inputs(human_approved=False, authority_state="enhance_pending_approval")
    )
    assert report.authority_loop_ok is False
    assert report.activation_ready is False


def test_profile_flag_off_never_activates() -> None:
    report = evaluate_activation_readiness(**_green_inputs(profile_enabled=False))
    assert report.authority_loop_ok is True
    assert report.operationally_ready is False
    assert report.activation_ready is False
    assert any("profile" in r.lower() for r in report.reasons)


def test_integration_off_fails_closed() -> None:
    report = evaluate_activation_readiness(
        **_green_inputs(integration_mode="off")
    )
    assert report.authority_loop_ok is False
    assert report.activation_ready is False


def test_no_real_outcomes_fails_closed() -> None:
    report = evaluate_activation_readiness(
        **_green_inputs(
            evidence_source="none",
            production_outcomes=0,
        )
    )
    assert report.evidence_ready is False
    assert report.activation_ready is False


def test_default_fail_closed() -> None:
    report = evaluate_activation_readiness()
    assert report.technically_ready is False
    assert report.evidence_ready is False
    assert report.authority_loop_ok is False
    assert report.operationally_ready is False
    assert report.activation_ready is False
    assert report.decision_authority_enabled is False
    assert report.reasons


# --- evidence chain E2E ------------------------------------------------


def _signal() -> ProductionAlphaSignal:
    return ProductionAlphaSignal(
        alpha_ref=ALPHA_REF,
        symbol="BTC/USDT",
        horizon=12,
        bias="long",
        confidence=0.7,
        composite_score=2.0,
        expected_edge_bps=25.0,
        factors={"ob_imbalance": 0.5},
        factor_ids=("ob_imbalance",),
        config_fingerprint="cfp",
        hypothesis_id="ob_alpha_v1",
        model_id="",
        data_provenance={"exchange": "binance_futures"},
        evidence_fingerprints={"ic_envelope": "fp_abc"},
        produced_at="2026-08-10T00:00:00Z",
    )


def _resolved_dict() -> dict:
    return {
        "symbol": "BTC/USDT",
        "regime": "trending",
        "mode": "shadow",
        "eligible": ({"alpha_ref": ALPHA_REF, "signal": _signal()},),
        "rejected": (),
    }


def _app(data_dir: Path) -> SimpleNamespace:
    return SimpleNamespace(
        data_dir=data_dir,
        decision_ledger=DecisionLedger(data_dir / "sigforge_decision_ledger.db"),
    )


def test_evidence_records_correlate_and_drive_readiness(tmp_path) -> None:
    """Authority + shadow evidence share a trace and feed activation readiness."""
    data_dir = tmp_path / "data"
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    record = registry.register(
        alpha_ref=ALPHA_REF,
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
            reason="P0-B activation chain",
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

    app = _app(data_dir)
    authority = evaluate_authority_from_resolved(
        app,
        _resolved_dict(),
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="enhance",
        human_approved=None,
    )
    assert authority.approval_source == "persisted_registry"
    _record_authority_evidence(app, "trace-1", authority)
    _record_shadow_runtime_evidence(app, "trace-1", _resolved_dict())

    chain = app.decision_ledger.get_chain("trace-1")
    stages = {e["stage"] for e in chain}
    assert stages == {"ALPHA_AUTHORITY", "ALPHA_SHADOW_RUNTIME"}
    shadow_record = next(
        e for e in chain if e["stage"] == "ALPHA_SHADOW_RUNTIME"
    )
    assert shadow_record["payload"]["eligible_count"] == 1
    assert shadow_record["payload"]["rejected_count"] == 0
    assert shadow_record["payload"]["eligible_refs"] == [ALPHA_REF]

    ready = evaluate_activation_readiness(
        provider_ok=True,
        shadow_runtime_ok=True,
        outcome_closure_ok=True,
        learning_driver_ok=True,
        evidence_source="real_validated",
        production_outcomes=10,
        human_approved=bool(authority.human_approved),
        approval_source=authority.approval_source,
        authority_state=authority.state.value,
        authority_allowed=authority.allowed,
        shadow_evidence_present=True,
        shadow_eligible=shadow_record["payload"]["eligible_count"],
        shadow_rejected=shadow_record["payload"]["rejected_count"],
        integration_mode="enhance",
        profile_enabled=True,
    )
    assert ready.activation_ready is True
    assert ready.decision_authority_enabled is False

    not_ready = evaluate_activation_readiness(
        provider_ok=True,
        shadow_runtime_ok=True,
        outcome_closure_ok=True,
        learning_driver_ok=True,
        evidence_source="real_validated",
        production_outcomes=10,
        human_approved=bool(authority.human_approved),
        approval_source=authority.approval_source,
        authority_state=authority.state.value,
        authority_allowed=authority.allowed,
        shadow_evidence_present=True,
        shadow_eligible=shadow_record["payload"]["eligible_count"],
        shadow_rejected=shadow_record["payload"]["rejected_count"],
        integration_mode="enhance",
        profile_enabled=False,
    )
    assert not_ready.activation_ready is False
