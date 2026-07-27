"""Risk → Safety action mapping (Phase 3C-3).

This is the **only** module allowed to translate a RiskDecision into a Safety
action. It keeps the non-bypass boundary auditable: Risk *requests* Safety; it
never writes ``TradingContext.kill_switch`` directly, never clears Kill, and
never auto-resumes.

RCAS §5.2 action mapping:
  HALT      -> KillSwitch.trigger(source="auto:risk")
  EMERGENCY -> Kill + EmergencyFlatten.request(source="auto:risk_unrecoverable")
  ALLOW/WARN-> no Safety call

Depends only on duck-typed kill_switch / emergency_flatten (``.trigger`` /
``.request``) so it stays unit-testable without the contract stack.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from sigforge.layer5_execution.risk.risk_rules import RiskDecision, RiskVerdict

if TYPE_CHECKING:
    pass

_RISK_KILL_SOURCE = "auto:risk"
_RISK_EMERGENCY_SOURCE = "auto:risk_unrecoverable"


class _KillLike(Protocol):
    def trigger(self, *, reason: str, source: str, **kwargs: Any) -> Any: ...


class _FlattenLike(Protocol):
    def request(self, *, reason: str, source: str, **kwargs: Any) -> Any: ...


@dataclass(frozen=True)
class RiskActionResult:
    verdict: str
    rule_id: str
    kill_triggered: bool = False
    flatten_requested: bool = False


def apply_risk_action(
    decision: RiskDecision,
    *,
    kill_switch: _KillLike,
    emergency_flatten: _FlattenLike | None = None,
) -> RiskActionResult:
    """Enact the Safety side-effect for a RiskDecision (idempotent per Kill)."""
    if decision.verdict is RiskVerdict.EMERGENCY:
        kill_switch.trigger(reason=decision.rule_id, source=_RISK_EMERGENCY_SOURCE)
        flatten_requested = False
        if emergency_flatten is not None:
            emergency_flatten.request(
                reason=decision.rule_id, source=_RISK_EMERGENCY_SOURCE
            )
            flatten_requested = True
        return RiskActionResult(
            verdict=decision.verdict.value,
            rule_id=decision.rule_id,
            kill_triggered=True,
            flatten_requested=flatten_requested,
        )

    if decision.verdict is RiskVerdict.HALT:
        kill_switch.trigger(reason=decision.rule_id, source=_RISK_KILL_SOURCE)
        return RiskActionResult(
            verdict=decision.verdict.value,
            rule_id=decision.rule_id,
            kill_triggered=True,
        )

    # ALLOW / WARN: no Safety action (WARN is audit/ops only).
    return RiskActionResult(
        verdict=decision.verdict.value,
        rule_id=decision.rule_id,
    )
