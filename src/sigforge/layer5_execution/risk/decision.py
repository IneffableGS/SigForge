from __future__ import annotations

from sigforge.contracts.execution import RiskCheckResult
from sigforge.layer5_execution.risk.rules import RuleHit


def format_reason(hit: RuleHit) -> str:
    """Encode stable rule_id for risk_to_verdict parsing."""
    narrative = hit.narrative or hit.rule_id
    return f"[{hit.rule_id}] {narrative}"


def to_check_result(hits: list[RuleHit], *, phase: str) -> RiskCheckResult:
    reasons = [format_reason(hit) for hit in hits]
    return RiskCheckResult(
        passed=len(hits) == 0,
        reasons=reasons,
        phase=phase,  # type: ignore[arg-type]
    )
