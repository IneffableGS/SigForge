"""Wave G5: production alpha readiness assessment (READY != ENABLED)."""

from __future__ import annotations

from sigforge.layer7_evolution.alpha.production_readiness import (
    ProductionAlphaReadiness,
    assess_production_alpha_readiness,
    assess_readiness_from_components,
)


def test_ready_when_all_components_ok() -> None:
    readiness = assess_production_alpha_readiness(
        bridge_available=True,
        trace_resolver_available=True,
        attribution_resolvable=True,
        eligibility_ok=True,
    )
    assert readiness.ready is True
    assert readiness.enabled is False  # READY != ENABLED
    assert readiness.reasons == ()


def test_blocked_when_any_component_missing() -> None:
    readiness = assess_production_alpha_readiness(
        bridge_available=True,
        trace_resolver_available=False,
        attribution_resolvable=True,
        eligibility_ok=True,
    )
    assert readiness.ready is False
    assert any("trace resolver" in r for r in readiness.reasons)


def test_probe_based_assessment_fail_closed() -> None:
    def bridge_ok() -> bool:
        return True

    def resolver_ok() -> bool:
        raise RuntimeError("ledger down")

    def attribution_ok() -> bool:
        return True

    def eligibility_ok() -> bool:
        return True

    readiness = assess_readiness_from_components(
        bridge_probe=bridge_ok,
        trace_resolver_probe=resolver_ok,
        attribution_probe=attribution_ok,
        eligibility_probe=eligibility_ok,
    )
    assert readiness.ready is False
    assert readiness.checks["trace_resolver_available"] is False
    assert any("trace resolver" in r for r in readiness.reasons)


def test_to_dict_marks_enabled_false() -> None:
    readiness = ProductionAlphaReadiness(
        ready=True,
        enabled=False,
        checks={"bridge_available": True},
        reasons=(),
    )
    payload = readiness.to_dict()
    assert payload["ready"] is True
    assert payload["enabled"] is False
