from __future__ import annotations

from sigforge.contracts.execution import RiskCheckResult
from sigforge.contracts.policy import RiskVerdict


def to_risk_verdict(risk_check_result: RiskCheckResult) -> RiskVerdict:
    """Map an execution risk check into a policy risk verdict."""
    return RiskVerdict(
        stage=risk_check_result.phase.upper(),
        passed=risk_check_result.passed,
        reason_codes=risk_check_result.reasons.copy(),
    )
