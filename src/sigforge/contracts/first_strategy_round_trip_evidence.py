"""FirstStrategyRoundTripEvidence - thin provenance bundle.

Not a framework and not a certification authority. It is the terminal,
machine-verifiable evidence object proving that one strategy-driven round
trip closed across CertificationDecision -> Candidate -> StrategyDecision ->
TradeIntent -> Order -> Fill -> Reconciliation -> Outcome ->
EvaluationLedger. Cross-reference integrity is verified against the actual
DecisionLedger / EvaluationLedger by the validator, never by self-report.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, field_validator


class FirstStrategyRoundTripEvidence(BaseModel):
    trace_id: str
    intent_id: str
    order_id: str
    fill_id: str
    candidate_id: str
    strategy_id: str
    certification_decision_ref: str
    strategy_decision_ref: str
    outcome_id: str
    evaluation_entry_id: str
    evidence_fingerprint: str

    @field_validator("evidence_fingerprint")
    @classmethod
    def _hex64(cls, value: str) -> str:
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("evidence_fingerprint must be a 64-char lowercase hex sha256")
        return value

    @staticmethod
    def ref_canonical(
        *,
        trace_id: str,
        intent_id: str,
        order_id: str,
        fill_id: str,
        candidate_id: str,
        strategy_id: str,
        certification_decision_ref: str,
        strategy_decision_ref: str,
        outcome_id: str,
        evaluation_entry_id: str,
    ) -> str:
        """Deterministic canonical text over the ten provenance references."""
        return "|".join(
            [
                trace_id,
                intent_id,
                order_id,
                fill_id,
                candidate_id,
                strategy_id,
                certification_decision_ref,
                strategy_decision_ref,
                outcome_id,
                evaluation_entry_id,
            ]
        )


RoundTripVerdictValue = Literal["PASS", "FAIL", "NOT_RUN", "INVALID"]


class RoundTripEvidenceVerdict(BaseModel):
    verdict: RoundTripVerdictValue
    criteria_results: dict[str, RoundTripVerdictValue]
    reasons: list[str]
