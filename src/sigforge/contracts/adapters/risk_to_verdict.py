from __future__ import annotations

import re

from sigforge.contracts.execution import RiskCheckResult
from sigforge.contracts.policy import RiskVerdict

_RULE_ID_PREFIX = re.compile(r"^\[([A-Z0-9_]+)\]\s*(.*)$")


def _parse_reason(reason: str) -> tuple[str | None, str]:
    match = _RULE_ID_PREFIX.match(reason)
    if match:
        return match.group(1), match.group(2) or reason
    return None, reason


def to_risk_verdict(risk_check_result: RiskCheckResult) -> RiskVerdict:
    """Map an execution risk check into a policy risk verdict."""
    rule_ids: list[str] = []
    narratives: list[str] = []
    for reason in risk_check_result.reasons:
        rule_id, narrative = _parse_reason(reason)
        if rule_id is not None:
            rule_ids.append(rule_id)
            narratives.append(narrative)
        else:
            narratives.append(reason)

    # Prefer stable rule_ids in reason_codes when present; else keep legacy narratives.
    reason_codes = rule_ids if rule_ids else list(narratives)
    details: dict = {}
    if rule_ids:
        details["rule_ids"] = rule_ids
        details["narratives"] = narratives

    return RiskVerdict(
        stage=risk_check_result.phase.upper(),
        passed=risk_check_result.passed,
        reason_codes=reason_codes,
        details=details,
    )
