"""Wave G3: alpha shadow decision comparison (read-only advisory).

Compares what alpha signals WOULD contribute (via the runtime bridge) against
the alpha_signals actually present on a decision state. Produces a report
only - never changes the decision. Fail-closed without a symbol.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ShadowComparison:
    alpha_suggestions: list[dict[str, Any]]
    actual_alpha_refs: list[str]
    would_apply: list[str]
    no_effect: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_suggestions": list(self.alpha_suggestions),
            "actual_alpha_refs": list(self.actual_alpha_refs),
            "would_apply": list(self.would_apply),
            "no_effect": self.no_effect,
            "reasons": list(self.reasons),
        }


def compare_shadow(
    state: dict[str, Any],
    alpha_inputs: list[Any],
    bridge: Any,
    *,
    regime: str | None = None,
) -> ShadowComparison:
    symbol = state.get("symbol")
    if not symbol:
        return ShadowComparison(
            alpha_suggestions=[],
            actual_alpha_refs=[],
            would_apply=[],
            no_effect=True,
            reasons=("decision state missing symbol (fail-closed)",),
        )
    active_regime = regime or state.get("regime") or ""
    suggestions = bridge.gate_inputs(
        alpha_inputs, symbol=symbol, regime=active_regime
    )
    suggestion_refs = [s.alpha_ref for s in suggestions]
    actual_refs = list(state.get("alpha_signals") or [])
    would_apply = [ref for ref in suggestion_refs if ref not in actual_refs]
    return ShadowComparison(
        alpha_suggestions=[s.to_dict() for s in suggestions],
        actual_alpha_refs=actual_refs,
        would_apply=would_apply,
        no_effect=not would_apply,
    )


def attach_alpha_shadow(
    state: dict[str, Any],
    alpha_signals: list[Any],
) -> dict[str, Any]:
    """Advisory runtime trigger: attach a shadow comparison to a decision state.

    Only called when alpha_signals are explicitly provided (additive; default
    decision behavior is untouched when alpha_signals is None).
    """
    from sigforge.layer7_evolution.alpha.runtime_bridge import (
        AlphaSignalRuntimeBridge,
    )

    bridge = AlphaSignalRuntimeBridge()
    comparison = compare_shadow(state, alpha_signals, bridge)
    state["alpha_shadow"] = comparison.to_dict()
    return state
