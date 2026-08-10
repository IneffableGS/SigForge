"""Wave G5: Production Alpha Readiness assessment (READY != ENABLED).

READY means the production alpha loop (bridge -> trace resolver -> attribution
-> eligibility) is wired and resolvable. It NEVER enables anything: `enabled`
is always False here, and no trading/weighting change is implied. Fail-closed:
any missing component -> not ready with itemized reasons.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class ProductionAlphaReadiness:
    ready: bool
    enabled: bool
    checks: dict[str, bool]
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "ready": self.ready,
            "enabled": self.enabled,
            "checks": dict(self.checks),
            "reasons": list(self.reasons),
        }


def assess_production_alpha_readiness(
    *,
    bridge_available: bool,
    trace_resolver_available: bool,
    attribution_resolvable: bool,
    eligibility_ok: bool,
) -> ProductionAlphaReadiness:
    checks = {
        "bridge_available": bool(bridge_available),
        "trace_resolver_available": bool(trace_resolver_available),
        "attribution_resolvable": bool(attribution_resolvable),
        "eligibility_ok": bool(eligibility_ok),
    }
    reasons: list[str] = []
    if not checks["bridge_available"]:
        reasons.append("alpha runtime bridge unavailable")
    if not checks["trace_resolver_available"]:
        reasons.append("alpha trace resolver unavailable")
    if not checks["attribution_resolvable"]:
        reasons.append("attribution not resolvable")
    if not checks["eligibility_ok"]:
        reasons.append("online-learning eligibility not satisfied")
    return ProductionAlphaReadiness(
        ready=not reasons,
        enabled=False,  # READY != ENABLED
        checks=checks,
        reasons=tuple(reasons),
    )


def assess_readiness_from_components(
    *,
    bridge_probe: Callable[[], bool],
    trace_resolver_probe: Callable[[], bool],
    attribution_probe: Callable[[], bool],
    eligibility_probe: Callable[[], bool],
) -> ProductionAlphaReadiness:
    def safe(probe: Callable[[], bool]) -> bool:
        try:
            return bool(probe())
        except Exception:  # noqa: BLE001 - fail closed on probe errors
            return False

    return assess_production_alpha_readiness(
        bridge_available=safe(bridge_probe),
        trace_resolver_available=safe(trace_resolver_probe),
        attribution_resolvable=safe(attribution_probe),
        eligibility_ok=safe(eligibility_probe),
    )
