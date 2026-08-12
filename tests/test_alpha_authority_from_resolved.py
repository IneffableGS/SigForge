"""Wave K Phase 3 - evaluate_authority_from_resolved seam tests.

Direct coverage of the runtime_factory authority seam: the production wiring
path that turns a resolver output (object or the ``attach_resolved_alpha``
dict projection) into an ``AlphaAuthorityDecision``.

Complements (does not duplicate):
  - test_alpha_authority.py           pure evaluate_alpha_authority matrix
  - test_alpha_gate_authority.py      gate consumer of the decision
  - test_alpha_authority_binding.py   end-to-end binding via AnalyzeService

Fail-closed invariant at this seam: missing registry / missing evidence /
missing measured edge / unhealthy health / decay breach / symbol-regime
mismatch / insufficient samples / missing approval all stay advisory or
BLOCK. Only registry=live + measured edge + healthy + evidence + samples +
explicit human approval may reach ENHANCE_ACTIVE.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
    AlphaLifecycleRegistry,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.runtime_resolver import (
    ResolvedAlphaSignals,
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


def _resolved_object(*, edge_bps: float | None = 12.5) -> ResolvedAlphaSignals:
    return ResolvedAlphaSignals(
        symbol="BTC/USDT",
        regime="trending",
        mode="shadow",
        eligible=({"alpha_ref": ALPHA_REF, "signal": _signal(edge_bps=edge_bps)},),
        rejected=(),
    )


def _resolved_dict(*, edge_bps: float | None = 12.5) -> dict:
    """Same shape ``attach_resolved_alpha`` writes into the decision state."""
    return _resolved_object(edge_bps=edge_bps).to_dict()


def _app(data_dir: Path) -> SimpleNamespace:
    return SimpleNamespace(data_dir=data_dir)


def _seed_registry(
    data_dir: Path,
    *,
    fingerprints: dict[str, str] | None = None,
    human_approved: bool = True,
) -> AlphaLifecycleRegistry:
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    record = registry.register(
        alpha_ref=ALPHA_REF,
        hypothesis_id=HYPOTHESIS_ID,
        model_id="",
        source="alpha-produce",
        evidence_fingerprints=fingerprints or {"ic_envelope": "fp_abc"},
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
            human_approved=human_approved,
            evidence_refs={"ic_envelope": "fp_abc"},
        )
    return registry


def _seed_validation(
    data_dir: Path,
    *,
    sample_n: int = 60,
    decay: float = 0.1,
) -> None:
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
            "decay": decay,
            "sample_n": sample_n,
            "timestamp": "2026-08-10T00:00:00Z",
        },
    )


def _seed_live_without_evidence(data_dir: Path) -> None:
    """Registry state=live but record carries no evidence fingerprints."""
    db = data_dir / "model_governance" / "alpha_registry.db"
    registry = AlphaLifecycleRegistry(db)
    with sqlite3.connect(db) as conn:
        conn.execute(
            """
            INSERT INTO alpha_records
                (alpha_ref, hypothesis_id, model_id, source,
                 evidence_fingerprints, generation_run_id, closure_receipt,
                 initial_state, created_at, receipt_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ALPHA_REF,
                HYPOTHESIS_ID,
                "",
                "test",
                "{}",
                "",
                "",
                "research",
                "2026-08-10T00:00:00Z",
                "raw_sql_fixture",
            ),
        )
    registry.append_event(
        alpha_ref=ALPHA_REF,
        from_state="research",
        to_state="live",
        reason="test fixture without evidence",
        operator="test",
        human_approved=True,
    )


def _green_app(data_dir: Path) -> SimpleNamespace:
    _seed_registry(data_dir)
    _seed_validation(data_dir)
    return _app(data_dir)


def _state(result: AlphaAuthorityDecision) -> AlphaAuthorityState:
    return result.state


# --- no signals / mode off -------------------------------------------


def test_no_alpha_when_no_eligible_dict() -> None:
    resolved = {"eligible": [], "rejected": []}
    result = evaluate_authority_from_resolved(
        _app(Path(".")),
        resolved,
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="enhance",
    )
    assert _state(result) is AlphaAuthorityState.NO_ALPHA
    assert result.allowed is False


def test_no_alpha_when_no_eligible_object() -> None:
    resolved = ResolvedAlphaSignals(
        symbol="BTC/USDT",
        regime="trending",
        mode="shadow",
        eligible=(),
        rejected=(),
    )
    result = evaluate_authority_from_resolved(
        _app(Path(".")),
        resolved,
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="enhance",
    )
    assert _state(result) is AlphaAuthorityState.NO_ALPHA
    assert result.allowed is False


def test_no_alpha_when_mode_off(tmp_path) -> None:
    app = _green_app(tmp_path)
    result = evaluate_authority_from_resolved(
        app,
        _resolved_dict(),
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="off",
    )
    assert _state(result) is AlphaAuthorityState.NO_ALPHA


def test_no_alpha_when_entry_has_no_signal() -> None:
    resolved = {"eligible": [{"alpha_ref": ALPHA_REF}], "rejected": []}
    result = evaluate_authority_from_resolved(
        _app(Path(".")),
        resolved,
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="enhance",
    )
    assert _state(result) is AlphaAuthorityState.NO_ALPHA


# --- registry missing / advisory -------------------------------------


@pytest.mark.parametrize("resolved_factory", [_resolved_dict, _resolved_object])
def test_registry_missing_enhance_stays_shadow(tmp_path, resolved_factory) -> None:
    """No alpha_registry.db => advisory only, never enhance (fail-closed)."""
    result = evaluate_authority_from_resolved(
        _app(tmp_path),
        resolved_factory(),
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="enhance",
        human_approved=True,
    )
    assert _state(result) is AlphaAuthorityState.SHADOW
    assert result.allowed is False
    assert any("not live" in r for r in result.reasons)


def test_audit_only_all_green_stays_shadow(tmp_path) -> None:
    app = _green_app(tmp_path)
    result = evaluate_authority_from_resolved(
        app,
        _resolved_dict(),
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="audit_only",
        human_approved=True,
    )
    assert _state(result) is AlphaAuthorityState.SHADOW
    assert result.allowed is False


# --- approved enhance path -------------------------------------------


@pytest.mark.parametrize("resolved_factory", [_resolved_dict, _resolved_object])
def test_enhance_active_when_all_green_and_approved(tmp_path, resolved_factory) -> None:
    app = _green_app(tmp_path)
    result = evaluate_authority_from_resolved(
        app,
        resolved_factory(),
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="enhance",
        human_approved=True,
    )
    assert _state(result) is AlphaAuthorityState.ENHANCE_ACTIVE
    assert result.allowed is True
    assert result.edge_bps == 12.5
    assert result.alpha_ref == ALPHA_REF


def test_pending_approval_when_all_green_not_approved(tmp_path) -> None:
    app = _green_app(tmp_path)
    result = evaluate_authority_from_resolved(
        app,
        _resolved_dict(),
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="enhance",
        human_approved=False,
    )
    assert _state(result) is AlphaAuthorityState.ENHANCE_PENDING_APPROVAL
    assert result.allowed is False


def test_enhance_active_via_persisted_approval_when_param_none(tmp_path) -> None:
    """Default (None) consults the persisted H1 registry approval (P0-B)."""
    app = _green_app(tmp_path)
    result = evaluate_authority_from_resolved(
        app,
        _resolved_dict(),
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="enhance",
        human_approved=None,
    )
    assert _state(result) is AlphaAuthorityState.ENHANCE_ACTIVE
    assert result.allowed is True
    assert result.edge_bps == 12.5


def test_pending_when_param_none_and_registry_unapproved(tmp_path) -> None:
    """Default (None) with a live-but-unapproved registry stays fail-closed."""
    data_dir = tmp_path / "data"
    _seed_registry(data_dir, human_approved=False)
    _seed_validation(data_dir)
    result = evaluate_authority_from_resolved(
        _app(data_dir),
        _resolved_dict(),
        symbol="BTC/USDT",
        regime="trending",
        integration_mode="enhance",
        human_approved=None,
    )
    assert _state(result) is AlphaAuthorityState.ENHANCE_PENDING_APPROVAL
    assert result.allowed is False


# --- fail-closed matrix (registry live, one condition broken each) ----


@pytest.mark.parametrize(
    ("setup", "expected_fragment"),
    [
        ("edge_missing", "expected_edge_bps"),
        ("health_missing", "health"),
        ("decay_breach", "decay"),
        ("evidence_missing", "evidence"),
        ("symbol_mismatch", "symbol"),
        ("regime_mismatch", "regime"),
        ("samples_low", "sample"),
    ],
)
def test_blocked_when_any_hard_condition_fails(
    tmp_path, setup: str, expected_fragment: str
) -> None:
    data_dir = tmp_path / "data"
    _seed_registry(data_dir)
    symbol = "BTC/USDT"
    regime = "trending"
    signal = _signal()

    if setup == "edge_missing":
        signal = _signal(edge_bps=None)
    elif setup == "health_missing":
        # registry live but no measured alpha_validation -> not_scored
        pass
    elif setup == "decay_breach":
        _seed_validation(data_dir, decay=0.9)
    elif setup == "evidence_missing":
        _seed_live_without_evidence(data_dir)
    elif setup == "symbol_mismatch":
        _seed_validation(data_dir)
        symbol = "ETH/USDT"
    elif setup == "regime_mismatch":
        _seed_validation(data_dir)
        signal = {
            "alpha_ref": ALPHA_REF,
            "symbol": "BTC/USDT",
            "regime": "ranging",
            "expected_edge_bps": 12.5,
        }
    elif setup == "samples_low":
        _seed_validation(data_dir, sample_n=3)
    else:
        _seed_validation(data_dir)

    resolved = {"eligible": [{"alpha_ref": ALPHA_REF, "signal": signal}]}
    result = evaluate_authority_from_resolved(
        _app(data_dir),
        resolved,
        symbol=symbol,
        regime=regime,
        integration_mode="enhance",
        human_approved=True,
    )
    assert _state(result) is AlphaAuthorityState.BLOCKED
    assert any(expected_fragment in r for r in result.reasons), result.reasons
