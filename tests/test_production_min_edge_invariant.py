from __future__ import annotations

from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityState,
    evaluate_alpha_authority,
)
from sigforge.layer7_evolution.alpha.readiness_authority import evaluate_authority_readiness
from sigforge.layer7_evolution.alpha.measured_edge import resolve_measured_edge
from sigforge.core.config.settings import load_sigforge_settings


def _green_edge(edge_bps):
    return {
        "integration_mode": "enhance",
        "eligible_signals": [object()],
        "alpha_ref": "alpha_1",
        "expected_edge_bps": edge_bps,
        "registry_state": "live",
        "health_ok": True,
        "decay_ok": True,
        "evidence_ok": True,
        "symbol_ok": True,
        "regime_ok": True,
        "sample_count": 60,
        "human_approved": True,
        "min_edge_bps": PRODUCTION_MIN_EDGE_BPS,
    }


def test_canonical_constant_is_22():
    assert PRODUCTION_MIN_EDGE_BPS == 22.0


def test_small_live_profile_uses_canonical_min_edge():
    settings = load_sigforge_settings("config/small_live")
    assert settings.alpha.min_edge_bps == 22.0


def test_authority_rejects_edge_between_8_and_22():
    result = evaluate_alpha_authority(**_green_edge(12.0))
    assert result.state is AlphaAuthorityState.BLOCKED
    assert result.allowed is False


def test_readiness_rejects_edge_between_8_and_22():
    report = evaluate_authority_readiness(
        state_machine_complete=True,
        resolver_gating_ok=True,
        gate_consumer_ok=True,
        audit_binding_ok=True,
        comparison_ok=True,
        fail_closed_ok=True,
        default_path_zero_change=True,
        frozen_zone_zero_diff=True,
        canonical_hygiene_ok=True,
        expected_edge_bps=12.0,
        edge_provenance="real_validated",
        human_approved=True,
        integration_mode="enhance",
        min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
    )
    assert report.evidence_ready is False
    assert report.production_enablement_ready is False


def test_measured_edge_resolver_rejects_legacy_edge_with_production_threshold():
    record = {
        "hypothesis_id": "h1",
        "measurement_source": "measured",
        "sample_n": 20,
        "window_returns": [0.00125] * 20,
        "window_returns_source": "source",
        "timestamp": "2026-08-10T00:00:00+00:00",
    }
    assert (
        resolve_measured_edge(
            record,
            hypothesis_id="h1",
            min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
        )
        is None
    )

