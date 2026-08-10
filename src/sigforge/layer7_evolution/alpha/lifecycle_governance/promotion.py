"""Wave H4: alpha promotion governance (state machine + fail-closed gates).

Human-driven transitions: research -> shadow -> live -> suspended, with
retirement as a terminal state. shadow->live requires healthy alpha health and
no decay breach; live->suspended requires breach or unhealthy health.
Append-only events written to the shared AlphaLifecycleRegistry.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "research": frozenset({"shadow", "retired"}),
    "shadow": frozenset({"live", "retired"}),
    "live": frozenset({"suspended", "retired"}),
    "suspended": frozenset({"shadow", "retired"}),
    "retired": frozenset(),
}


def allowed_transition(from_state: str, to_state: str) -> bool:
    return to_state in ALLOWED_TRANSITIONS.get(from_state, frozenset())


@dataclass(frozen=True)
class PromotionVerdict:
    allowed: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"allowed": self.allowed, "reasons": list(self.reasons)}


class AlphaPromotionGovernance:
    def __init__(self, registry: Any) -> None:
        self._registry = registry

    def transition(
        self,
        alpha_ref: str,
        to_state: str,
        *,
        reason: str,
        operator: str,
        human_approved: bool,
        health: Any = None,
        decay_assessment: Any = None,
        evidence_refs: dict[str, str] | None = None,
    ) -> Any:
        current = self._registry.effective_state(alpha_ref)
        if current == "retired":
            raise ValueError("alpha retired (terminal); no transitions allowed")
        if not allowed_transition(current, to_state):
            raise ValueError(
                f"transition not allowed: {current} -> {to_state}"
            )
        if not human_approved:
            raise ValueError("alpha promotion requires human approval (fail-closed)")
        if to_state == "live":
            healthy = health is not None and getattr(health, "state", "") == "healthy"
            no_breach = (
                decay_assessment is None
                or not getattr(decay_assessment, "breach", False)
            )
            if not healthy:
                raise ValueError("shadow->live requires healthy alpha health")
            if not no_breach:
                raise ValueError("shadow->live requires no decay breach")
        if to_state == "suspended":
            breach = decay_assessment is not None and getattr(
                decay_assessment, "breach", False
            )
            health_state = getattr(health, "state", "") if health is not None else ""
            if not breach and health_state not in ("marginal", "unhealthy"):
                raise ValueError(
                    "live->suspended requires decay breach or unhealthy health"
                )
        return self._registry.append_event(
            alpha_ref=alpha_ref,
            from_state=current,
            to_state=to_state,
            reason=reason,
            operator=operator,
            human_approved=True,
            evidence_refs=evidence_refs,
        )
