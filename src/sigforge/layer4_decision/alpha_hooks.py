"""What the decision orchestrator needs from the alpha runtime (layer7_evolution).

Injected by the composition root (``application.alpha_hooks``) so the decision
layer does not import the evolution layer (OI-13). Missing hooks are a
configuration error: a run that receives alpha signals or an alpha resolver
without hooks fails instead of silently dropping the alpha context.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol


class AlphaStateHooks(Protocol):
    def propagate_alpha_ref(self, intent: Any, *, symbol: str, alpha_signals: Any, resolved: Any) -> Any: ...

    def attach_alpha_shadow(self, state: dict, alpha_signals: Any) -> None: ...

    def attach_resolved_alpha(self, state: dict, resolved: Any) -> None: ...

    def attach_routed_combination_to_state(self, state: dict, *, regime: str) -> None: ...


# path -> size multiplier (layer7_evolution.rl.offline_sizing.load_offline_sizing_multiplier)
OfflineSizingLoader = Callable[[str], float]


class AlphaHooksMissing(RuntimeError):
    """Alpha context was supplied but no hooks are configured (fail-closed)."""


def require_alpha_hooks(hooks: AlphaStateHooks | None) -> AlphaStateHooks:
    if hooks is None:
        raise AlphaHooksMissing("alpha signals or an alpha resolver were given but the orchestrator has no "
                                "alpha hooks (build it through application.factory_cognitive)")
    return hooks
