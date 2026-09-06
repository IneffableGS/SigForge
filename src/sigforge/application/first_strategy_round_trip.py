"""M5: machine validator for FirstStrategyRoundTripEvidence.

The bundle itself proves content integrity (fingerprint). The verdict only
becomes PASS when the references are verified against the actual append-only
DecisionLedger and EvaluationLedger rows. Missing ledger handles are reported
as NOT_RUN, never as PASS.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from sigforge.contracts.first_strategy_round_trip_evidence import (
    FirstStrategyRoundTripEvidence,
    RoundTripEvidenceVerdict,
)

_CERT_REF_RE = re.compile(r"^[0-9a-f]{64}:[0-9a-f]{64}$")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_round_trip_evidence(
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
) -> FirstStrategyRoundTripEvidence:
    canonical = FirstStrategyRoundTripEvidence.ref_canonical(
        trace_id=trace_id,
        intent_id=intent_id,
        order_id=order_id,
        fill_id=fill_id,
        candidate_id=candidate_id,
        strategy_id=strategy_id,
        certification_decision_ref=certification_decision_ref,
        strategy_decision_ref=strategy_decision_ref,
        outcome_id=outcome_id,
        evaluation_entry_id=evaluation_entry_id,
    )
    return FirstStrategyRoundTripEvidence(
        trace_id=trace_id,
        intent_id=intent_id,
        order_id=order_id,
        fill_id=fill_id,
        candidate_id=candidate_id,
        strategy_id=strategy_id,
        certification_decision_ref=certification_decision_ref,
        strategy_decision_ref=strategy_decision_ref,
        outcome_id=outcome_id,
        evaluation_entry_id=evaluation_entry_id,
        evidence_fingerprint=_sha256(canonical),
    )


def _missing(refs: FirstStrategyRoundTripEvidence) -> list[str]:
    return [name for name, value in refs.model_dump().items() if not value]


def _str_rows(chain: list[dict], stage: str) -> list[dict]:
    return [row for row in chain if row.get("stage") == stage]


def _verify_against_ledgers(
    refs: FirstStrategyRoundTripEvidence,
    *,
    decision_ledger: Any,
    evaluation_ledger: Any,
    criteria: dict[str, str],
) -> None:
    chain = decision_ledger.get_chain(refs.trace_id)

    strategy_rows = _str_rows(chain, "STRATEGY_DECISION")
    matches = [
        row
        for row in strategy_rows
        if str(row.get("id")) == refs.strategy_decision_ref
    ]
    if not matches:
        criteria["strategy_decision_traceable"] = "FAIL"
        return
    payload = matches[0].get("payload") or {}
    ok = (
        payload.get("intent_id") == refs.intent_id
        and payload.get("candidate_id") == refs.candidate_id
        and payload.get("trace_id") == refs.trace_id
        and payload.get("certification_decision_ref") == refs.certification_decision_ref
    )
    criteria["strategy_decision_traceable"] = "PASS" if ok else "FAIL"

    intent_rows = [
        row
        for row in _str_rows(chain, "TRADE_INTENT")
        if (row.get("payload") or {}).get("intent_id") == refs.intent_id
        or row.get("ref_id") == refs.intent_id
    ]
    criteria["trade_intent_traceable"] = "PASS" if intent_rows else "FAIL"

    outcome_rows = [
        row
        for row in _str_rows(chain, "OUTCOME")
        if str(row.get("id")) == refs.outcome_id
    ]
    outcome_ok = bool(outcome_rows)
    if outcome_ok:
        oref = outcome_rows[0].get("ref_id")
        opayload = outcome_rows[0].get("payload") or {}
        outcome_ok = (
            oref == refs.order_id
            or opayload.get("order_id") == refs.order_id
            or opayload.get("outcome_id") == refs.outcome_id
        )
    criteria["outcome_traceable"] = "PASS" if outcome_ok else "FAIL"

    reconciliation_rows = _str_rows(chain, "RECONCILIATION")
    rec_ok = False
    for row in reconciliation_rows:
        payload = row.get("payload") or {}
        if (
            payload.get("trace_id") == refs.trace_id
            and payload.get("intent_id") == refs.intent_id
            and payload.get("order_id") == refs.order_id
            and payload.get("fill_id") == refs.fill_id
        ):
            rec_ok = True
            break
    criteria["reconciliation_traceable"] = "PASS" if rec_ok else "FAIL"

    eval_rows = [
        row
        for row in evaluation_ledger.by_kind("strategy_outcome")
        if str(row.get("id")) == refs.evaluation_entry_id
        and (row.get("trace_id") or (row.get("payload") or {}).get("trace_id"))
        == refs.trace_id
    ]
    if not eval_rows:
        criteria["evaluation_traceable"] = "FAIL"
        return
    epayload = eval_rows[0].get("payload") or {}
    eval_ok = (
        epayload.get("intent_id") == refs.intent_id
        and epayload.get("candidate_id") == refs.candidate_id
        and epayload.get("strategy_id") == refs.strategy_id
        and epayload.get("order_id") == refs.order_id
        and epayload.get("fill_id") == refs.fill_id
    )
    criteria["evaluation_traceable"] = "PASS" if eval_ok else "FAIL"


def validate_first_strategy_round_trip(
    evidence: FirstStrategyRoundTripEvidence | dict,
    *,
    decision_ledger: Any = None,
    evaluation_ledger: Any = None,
) -> RoundTripEvidenceVerdict:
    """Machine verdict PASS / FAIL / NOT_RUN / INVALID."""
    if not isinstance(evidence, FirstStrategyRoundTripEvidence):
        try:
            refs = FirstStrategyRoundTripEvidence.model_validate(evidence)
        except Exception as exc:  # noqa: BLE001 - malformed bundle is INVALID
            return RoundTripEvidenceVerdict(
                verdict="INVALID",
                criteria_results={"bundle_shape": "INVALID"},
                reasons=[f"bundle invalid: {exc}"],
            )
    else:
        refs = evidence

    criteria: dict[str, str] = {}
    missing = _missing(refs)
    criteria["references_present"] = (
        "PASS" if not missing else ("NOT_RUN" if {"outcome_id", "evaluation_entry_id"} & set(missing) else "FAIL")
    )
    if criteria["references_present"] != "PASS":
        reasons = [f"missing references: {', '.join(missing)}"]
        verdict = "NOT_RUN" if criteria["references_present"] == "NOT_RUN" else "FAIL"
        return RoundTripEvidenceVerdict(
            verdict=verdict,
            criteria_results=criteria,
            reasons=reasons,
        )

    if _CERT_REF_RE.fullmatch(refs.certification_decision_ref) is None:
        criteria["certification_ref_well_formed"] = "INVALID"
        return RoundTripEvidenceVerdict(
            verdict="INVALID",
            criteria_results=criteria,
            reasons=[
                "certification_decision_ref must be <64-hex decision_id>:"
                "<64-hex decision_fingerprint>"
            ],
        )
    criteria["certification_ref_well_formed"] = "PASS"

    canonical = FirstStrategyRoundTripEvidence.ref_canonical(
        trace_id=refs.trace_id,
        intent_id=refs.intent_id,
        order_id=refs.order_id,
        fill_id=refs.fill_id,
        candidate_id=refs.candidate_id,
        strategy_id=refs.strategy_id,
        certification_decision_ref=refs.certification_decision_ref,
        strategy_decision_ref=refs.strategy_decision_ref,
        outcome_id=refs.outcome_id,
        evaluation_entry_id=refs.evaluation_entry_id,
    )
    fp_ok = _sha256(canonical) == refs.evidence_fingerprint
    criteria["evidence_fingerprint_valid"] = "PASS" if fp_ok else "INVALID"
    if not fp_ok:
        return RoundTripEvidenceVerdict(
            verdict="INVALID",
            criteria_results=criteria,
            reasons=["evidence_fingerprint does not match canonical references"],
        )

    if decision_ledger is None or evaluation_ledger is None:
        criteria["strategy_decision_traceable"] = "NOT_RUN"
        criteria["trade_intent_traceable"] = "NOT_RUN"
        criteria["outcome_traceable"] = "NOT_RUN"
        criteria["reconciliation_traceable"] = "NOT_RUN"
        criteria["evaluation_traceable"] = "NOT_RUN"
        return RoundTripEvidenceVerdict(
            verdict="NOT_RUN",
            criteria_results=criteria,
            reasons=["ledger verification not performed: missing ledger handles"],
        )

    _verify_against_ledgers(
        refs,
        decision_ledger=decision_ledger,
        evaluation_ledger=evaluation_ledger,
        criteria=criteria,
    )
    reasons: list[str] = []
    for name, value in criteria.items():
        if value != "PASS":
            reasons.append(f"{name}={value}")
    verdict = "PASS" if not reasons else "FAIL"
    return RoundTripEvidenceVerdict(
        verdict=verdict,
        criteria_results=criteria,
        reasons=reasons,
    )
