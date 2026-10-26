"""The layer7 alpha runtime behind ``layer4_decision.alpha_hooks`` (OI-13).

Imports stay lazy, as they were inside the orchestrator.
"""
from __future__ import annotations

from typing import Any


class Layer7AlphaHooks:
    def propagate_alpha_ref(self, intent: Any, *, symbol: str, alpha_signals: Any, resolved: Any) -> Any:
        from sigforge.layer7_evolution.alpha.runtime_factory import propagate_alpha_ref

        return propagate_alpha_ref(intent, symbol=symbol, alpha_signals=alpha_signals, resolved=resolved)

    def attach_alpha_shadow(self, state: dict, alpha_signals: Any) -> None:
        from sigforge.layer7_evolution.alpha.shadow_comparison import attach_alpha_shadow

        attach_alpha_shadow(state, alpha_signals)

    def attach_resolved_alpha(self, state: dict, resolved: Any) -> None:
        from sigforge.layer7_evolution.alpha.lifecycle_governance.runtime_resolver import attach_resolved_alpha

        attach_resolved_alpha(state, resolved)

    def attach_routed_combination_to_state(self, state: dict, *, regime: str) -> None:
        from sigforge.layer7_evolution.alpha.combination import attach_routed_combination_to_state

        attach_routed_combination_to_state(state, regime=regime)


def load_offline_sizing_multiplier(path: str) -> float:
    from sigforge.layer7_evolution.rl.offline_sizing import load_offline_sizing_multiplier as _load

    return _load(path)
