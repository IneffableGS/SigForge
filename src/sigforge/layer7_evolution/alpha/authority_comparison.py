"""Wave K Phase 4 - shadow vs enhance decision comparison (read-only).

Compares the SAME gate inputs with and without an ENHANCE_ACTIVE authority,
reusing ShadowComparison for the advisory shadow side. Evidence only: never
changes execution / L5 / OMS / Safety / HITL semantics.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
)


def _gate_dict(gate: Any) -> dict[str, Any]:
    return {
        "allowed": bool(getattr(gate, "allowed", False)),
        "reason": str(getattr(gate, "reason", "")),
        "expected_edge_bps": getattr(gate, "expected_edge_bps", None),
    }


@dataclass(frozen=True)
class AuthorityComparison:
    """Read-only difference between authority-disabled and ENHANCE_ACTIVE gates."""

    available: bool
    alpha_ref: str | None
    authority_state: str | None
    baseline_gate: dict[str, Any]
    enhance_gate: dict[str, Any]
    allowed_changed: bool
    edge_before_bps: float | None
    edge_after_bps: float | None
    changed: bool
    shadow_would_apply: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "alpha_ref": self.alpha_ref,
            "authority_state": self.authority_state,
            "baseline_gate": dict(self.baseline_gate),
            "enhance_gate": dict(self.enhance_gate),
            "allowed_changed": self.allowed_changed,
            "edge_before_bps": self.edge_before_bps,
            "edge_after_bps": self.edge_after_bps,
            "changed": self.changed,
            "shadow_would_apply": list(self.shadow_would_apply),
            "reasons": list(self.reasons),
        }


def compare_authority_decision(
    *,
    authority: AlphaAuthorityDecision | None,
    baseline_gate: Any,
    enhance_gate: Any,
    shadow: Any | None = None,
) -> AuthorityComparison:
    """Compare gate outcomes for the same inputs, with/without authority.

    ``shadow`` is an optional ``ShadowComparison`` whose ``would_apply`` refs
    are reused for the advisory shadow side. Only ENHANCE_ACTIVE authorities
    produce an available comparison (fail-closed otherwise).
    """
    if authority is None:
        return AuthorityComparison(
            available=False,
            alpha_ref=None,
            authority_state=None,
            baseline_gate=_gate_dict(baseline_gate),
            enhance_gate=_gate_dict(enhance_gate),
            allowed_changed=False,
            edge_before_bps=None,
            edge_after_bps=None,
            changed=False,
            reasons=("no authority (fail-closed)",),
        )
    if authority.state is not AlphaAuthorityState.ENHANCE_ACTIVE:
        return AuthorityComparison(
            available=False,
            alpha_ref=authority.alpha_ref,
            authority_state=authority.state.value,
            baseline_gate=_gate_dict(baseline_gate),
            enhance_gate=_gate_dict(enhance_gate),
            allowed_changed=False,
            edge_before_bps=None,
            edge_after_bps=None,
            changed=False,
            reasons=(f"authority state {authority.state.value}: not active",),
        )

    baseline_allowed = bool(getattr(baseline_gate, "allowed", False))
    enhance_allowed = bool(getattr(enhance_gate, "allowed", False))
    edge_before = getattr(baseline_gate, "expected_edge_bps", None)
    edge_after = getattr(enhance_gate, "expected_edge_bps", None)
    allowed_changed = baseline_allowed != enhance_allowed
    edge_changed = edge_before != edge_after
    would_apply = (
        tuple(getattr(shadow, "would_apply", ()) or ())
        if shadow is not None
        else ()
    )
    return AuthorityComparison(
        available=True,
        alpha_ref=authority.alpha_ref,
        authority_state=authority.state.value,
        baseline_gate=_gate_dict(baseline_gate),
        enhance_gate=_gate_dict(enhance_gate),
        allowed_changed=allowed_changed,
        edge_before_bps=edge_before,
        edge_after_bps=edge_after,
        changed=allowed_changed or edge_changed,
        shadow_would_apply=would_apply,
    )
