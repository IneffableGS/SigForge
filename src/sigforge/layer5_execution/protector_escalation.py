"""Protector -> Safety escalation mapping (Phase 3F).

The ONLY module allowed to translate a protective-stop failure into a Safety
action. Keeps the non-bypass boundary auditable: Protector *requests* Safety;
it never writes TradingContext.kill_switch, never clears Kill, never invents an
exit. Mirrors Phase 3E risk/actions.py. Duck-typed Safety deps -> unit-testable
without the contract stack.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

_ORPHAN_SOURCE = "auto:protector"
_LIQUIDATION_SOURCE = "auto:protector_unrecoverable"

ProtectorFailureKind = Literal["orphan_protection", "liquidation_unrecoverable"]


class _KillLike(Protocol):
    def trigger(self, *, reason: str, source: str, **kwargs: Any) -> Any: ...


class _FlattenLike(Protocol):
    def request(self, *, reason: str, source: str, **kwargs: Any) -> Any: ...


@dataclass(frozen=True)
class ProtectorFailure:
    position_id: str
    kind: ProtectorFailureKind
    reason: str


@dataclass(frozen=True)
class ProtectorEscalationAction:
    position_id: str
    kind: str
    source: str
    safety_action: str
    ok: bool


@dataclass(frozen=True)
class ProtectorEscalationResult:
    actions: list[ProtectorEscalationAction] = field(default_factory=list)

    def to_report(self) -> list[dict[str, Any]]:
        return [
            {
                "position_id": a.position_id,
                "kind": a.kind,
                "source": a.source,
                "safety_action": a.safety_action,
                "ok": a.ok,
            }
            for a in self.actions
        ]


def escalate_protector_failures(
    failures: list[ProtectorFailure],
    *,
    kill_switch: _KillLike,
    emergency_flatten: _FlattenLike | None = None,
) -> ProtectorEscalationResult:
    """Map protective-stop failures to Safety actions (idempotent per Safety)."""
    actions: list[ProtectorEscalationAction] = []
    for failure in failures:
        reason = f"{failure.kind}:{failure.position_id}"
        if failure.kind == "liquidation_unrecoverable":
            safety_action = "kill"
            ok = True
            try:
                kill_switch.trigger(reason=reason, source=_LIQUIDATION_SOURCE)
            except Exception:
                ok = False
            else:
                if emergency_flatten is not None:
                    safety_action = "kill+flatten"
                    try:
                        emergency_flatten.request(reason=reason, source=_LIQUIDATION_SOURCE)
                    except Exception:
                        ok = False
            actions.append(
                ProtectorEscalationAction(
                    position_id=failure.position_id,
                    kind=failure.kind,
                    source=_LIQUIDATION_SOURCE,
                    safety_action=safety_action,
                    ok=ok,
                )
            )
        elif failure.kind == "orphan_protection":
            ok = True
            try:
                kill_switch.trigger(reason=reason, source=_ORPHAN_SOURCE)
            except Exception:
                ok = False
            actions.append(
                ProtectorEscalationAction(
                    position_id=failure.position_id,
                    kind=failure.kind,
                    source=_ORPHAN_SOURCE,
                    safety_action="kill",
                    ok=ok,
                )
            )
        else:
            raise ValueError(f"unknown protector failure kind: {failure.kind!r}")
    return ProtectorEscalationResult(actions=actions)
