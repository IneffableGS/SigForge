"""D031 P0-B Stage 2 - CLI approval -> registry -> authority E2E smoke.

Covers the full, verifiable activation loop:
  CLI human approval (cmd_alpha_lifecycle / cmd_alpha_registry)
  -> persisted AlphaLifecycleRegistry events
  -> evaluate_authority_from_resolved()
  -> ENHANCE_ACTIVE only when every hard condition + persisted approval
     is present and integration_mode=enhance.

Fail-closed invariants verified here:
  - missing human approval      -> promotion rejected, no ENHANCE_ACTIVE
  - revoked persisted approval  -> ENHANCE_PENDING_APPROVAL
  - missing registry            -> SHADOW advisory, approval_source=absent
  - corrupt registry            -> SHADOW advisory (never raises)
  - explicit override           -> approval_source=explicit_override
  - persisted approval (None)   -> approval_source=persisted_registry
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from sigforge.cli.admin_alpha_commands import (
    cmd_alpha_lifecycle,
    cmd_alpha_registry,
)
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
    AlphaLifecycleRegistry,
)
from sigforge.layer7_evolution.alpha.runtime_factory import (
    evaluate_authority_from_resolved,
)
from sigforge.layer7_evolution.alpha.signal_production import (
    ProductionAlphaSignal,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger


ALPHA_REF = "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
HYPOTHESIS_ID = "ob_alpha_v1"


def _signal(*, edge_bps: float | None = 12.5) -> ProductionAlphaSignal:
    return ProductionAlphaSignal(
        alpha_ref=ALPHA_REF,
        symbol="BTC/USDT",
        horizon=12,
        bias="long",
        confidence=0.7,
        composite_score=2.0,
        expected_edge_bps=edge_bps,
        factors={"ob_imbalance": 0.5},
        factor_ids=("ob_imbalance",),
        config_fingerprint="cfp",
        hypothesis_id=HYPOTHESIS_ID,
        model_id="",
        data_provenance={"exchange": "binance_futures"},
        evidence_fingerprints={"ic_envelope": "fp_abc"},
        produced_at="2026-08-10T00:00:00Z",
    )


def _resolved_dict(*, edge_bps: float | None = 12.5) -> dict:
    return {
        "eligible": ({"alpha_ref": ALPHA_REF, "signal": _signal(edge_bps=edge_bps)},),
        "rejected": (),
        "symbol": "BTC/USDT",
        "regime": "trending",
        "mode": "shadow",
    }


def _app(data_dir: Path) -> SimpleNamespace:
    return SimpleNamespace(data_dir=data_dir)


def _registry_args(data_dir: Path, action: str, **overrides) -> SimpleNamespace:
    base = dict(
        action=action,
        alpha_ref=ALPHA_REF,
        hypothesis_id=HYPOTHESIS_ID,
        model_id="",
        source="alpha-produce",
        evidence=json.dumps({"ic_envelope": "fp_abc"}),
        generation_run_id="gen_x",
        closure_receipt="fc_y",
        data_dir=str(data_dir),
        json=False,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _lifecycle_args(data_dir: Path, action: str, **overrides) -> SimpleNamespace:
    base = dict(
        action=action,
        alpha_ref=ALPHA_REF,
        to="",
        reason="P0-B activation smoke",
        operator="ops",
        human_approve=False,
        health_json=None,
        decay_json=None,
        confirm="",
        data_dir=str(data_dir),
        json=False,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _healthy_health_json() -> str:
    return json.dumps(
        {
            "validation": {
                "ic_mean": 0.08,
                "ic_ir": 0.9,
                "stability": 0.8,
                "walk_forward_passed": True,
            }
        }
    )


def _seed_validation(data_dir: Path) -> None:
    EvaluationLedger(data_dir / "sigforge_evaluation.db").append(
        trace_id="v1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={
            "measurement_source": "measured",
            "hypothesis_id": HYPOTHESIS_ID,
            "ic_mean": 0.08,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
            "decay": 0.1,
            "sample_n": 60,
            "timestamp": "2026-08-10T00:00:00Z",
        },
    )


def _evaluate(data_dir: Path, *, integration_mode: str, human_approved=None):
    return evaluate_authority_from_resolved(
        _app(data_dir),
        _resolved_dict(),
        symbol="BTC/USDT",
        regime="trending",
        integration_mode=integration_mode,
        human_approved=human_approved,
    )


def _register_and_promote_to_live(
    data_dir: Path, *, human_approve: bool = True
) -> int:
    assert cmd_alpha_registry(_registry_args(data_dir, "register")) == 0
    rc_shadow = cmd_alpha_lifecycle(
        _lifecycle_args(
            data_dir,
            "promote",
            to="shadow",
            human_approve=True,
        )
    )
    rc_live = cmd_alpha_lifecycle(
        _lifecycle_args(
            data_dir,
            "promote",
            to="live",
            human_approve=human_approve,
            health_json=_healthy_health_json(),
        )
    )
    return rc_live if rc_shadow == 0 else rc_shadow


def test_cli_approval_to_enhance_active_e2e(tmp_path) -> None:
    """CLI --human-approve -> persisted registry -> ENHANCE_ACTIVE."""
    data_dir = tmp_path / "data"
    assert _register_and_promote_to_live(data_dir) == 0
    _seed_validation(data_dir)

    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    status = registry.status(ALPHA_REF)
    assert status["state"] == "live"
    assert status["events"][-1]["human_approved"] is True

    result: AlphaAuthorityDecision = _evaluate(
        data_dir, integration_mode="enhance", human_approved=None
    )
    assert result.state is AlphaAuthorityState.ENHANCE_ACTIVE
    assert result.allowed is True
    assert result.edge_bps == 12.5
    assert result.human_approved is True
    assert result.approval_source == "persisted_registry"


def test_cli_unapproved_promotion_fails_closed(tmp_path) -> None:
    """Without --human-approve the promotion is rejected and stays advisory."""
    data_dir = tmp_path / "data"
    assert cmd_alpha_registry(_registry_args(data_dir, "register")) == 0
    assert (
        cmd_alpha_lifecycle(
            _lifecycle_args(
                data_dir,
                "promote",
                to="live",
                human_approve=False,
                health_json=_healthy_health_json(),
            )
        )
        == 1
    )
    _seed_validation(data_dir)
    result = _evaluate(data_dir, integration_mode="enhance", human_approved=None)
    assert result.state is not AlphaAuthorityState.ENHANCE_ACTIVE
    assert result.allowed is False


def test_revoked_approval_fails_closed(tmp_path) -> None:
    """A later human_approved=False event revokes persisted approval."""
    data_dir = tmp_path / "data"
    assert _register_and_promote_to_live(data_dir) == 0
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    registry.append_event(
        alpha_ref=ALPHA_REF,
        from_state="live",
        to_state="live",
        reason="P0-B revocation smoke",
        operator="ops",
        human_approved=False,
    )
    _seed_validation(data_dir)
    result = _evaluate(data_dir, integration_mode="enhance", human_approved=None)
    assert result.state is AlphaAuthorityState.ENHANCE_PENDING_APPROVAL
    assert result.allowed is False
    assert result.human_approved is False
    assert result.approval_source == "persisted_registry"


def test_registry_missing_fails_closed(tmp_path) -> None:
    data_dir = tmp_path / "data"
    result = _evaluate(data_dir, integration_mode="enhance", human_approved=None)
    assert result.state is AlphaAuthorityState.SHADOW
    assert result.allowed is False
    assert result.human_approved is None
    assert result.approval_source == "absent"


def test_registry_corrupt_fails_closed(tmp_path) -> None:
    """A corrupt registry DB must degrade to advisory, never raise."""
    data_dir = tmp_path / "data"
    registry_db = data_dir / "model_governance" / "alpha_registry.db"
    registry_db.parent.mkdir(parents=True, exist_ok=True)
    registry_db.write_bytes(b"this is not a sqlite database")
    _seed_validation(data_dir)
    result = _evaluate(data_dir, integration_mode="enhance", human_approved=None)
    assert result.state is AlphaAuthorityState.SHADOW
    assert result.allowed is False
    assert result.approval_source == "absent"


def test_explicit_override_source_true(tmp_path) -> None:
    data_dir = tmp_path / "data"
    assert _register_and_promote_to_live(data_dir) == 0
    _seed_validation(data_dir)
    result = _evaluate(data_dir, integration_mode="enhance", human_approved=True)
    assert result.state is AlphaAuthorityState.ENHANCE_ACTIVE
    assert result.approval_source == "explicit_override"


def test_explicit_override_source_false(tmp_path) -> None:
    data_dir = tmp_path / "data"
    assert _register_and_promote_to_live(data_dir) == 0
    _seed_validation(data_dir)
    result = _evaluate(data_dir, integration_mode="enhance", human_approved=False)
    assert result.state is AlphaAuthorityState.ENHANCE_PENDING_APPROVAL
    assert result.approval_source == "explicit_override"
