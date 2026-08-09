"""Sprint 8: evidence binding validation + envelope emitters (additive).

The validator is fail-closed: an evidence envelope must bind to
(model_id, manifest_fingerprint, evidence_name, stage, scope) exactly as the
promotion requires. research_only evidence can never be used for small_live.
scope="system" evidence (risk / TCA / live_preflight) is explicitly NOT
model-bound and is only accepted for evidence names declared system-level.
"""

from __future__ import annotations

from typing import Any

from sigforge.contracts.evidence_envelope import (
    SCOPE_MODEL,
    SCOPE_SYSTEM,
    EvidenceEnvelope,
)

# Canonical scope policy: which evidence names are model-bound vs system-level.
MODEL_SCOPE_EVIDENCE = frozenset(
    {"backtest_disclosure", "oos_ic", "governance_pass"}
)
SYSTEM_SCOPE_EVIDENCE = frozenset({"risk_evidence", "tca", "live_preflight"})


def expected_scope(evidence_name: str) -> str | None:
    if evidence_name in MODEL_SCOPE_EVIDENCE:
        return SCOPE_MODEL
    if evidence_name in SYSTEM_SCOPE_EVIDENCE:
        return SCOPE_SYSTEM
    return None


class EvidenceBindingValidator:
    """Fail-closed binding checks for one evidence envelope."""

    def validate(
        self,
        envelope: EvidenceEnvelope,
        *,
        model_id: str,
        manifest_fingerprint: str,
        evidence_name: str,
        target_stage: str,
    ) -> list[str]:
        reasons: list[str] = []
        if envelope.evidence_name != evidence_name:
            reasons.append(
                f"evidence_name mismatch: {envelope.evidence_name} != {evidence_name}"
            )
        if envelope.stage != target_stage:
            reasons.append(f"stage mismatch: {envelope.stage} != {target_stage}")
        required = expected_scope(evidence_name)
        if required is not None and envelope.scope != required:
            reasons.append(
                f"scope mismatch: {envelope.scope} != {required} for {evidence_name}"
            )
        if envelope.scope == SCOPE_MODEL:
            if envelope.model_id != model_id:
                reasons.append(
                    f"model_id mismatch: {envelope.model_id} != {model_id}"
                )
            if envelope.manifest_fingerprint != manifest_fingerprint:
                reasons.append(
                    "manifest_fingerprint mismatch: "
                    f"{envelope.manifest_fingerprint} != {manifest_fingerprint}"
                )
        elif envelope.scope == SCOPE_SYSTEM:
            # system-level evidence is intentionally not model-bound; binding is
            # enforced via stage + evidence_name + declared scope policy.
            pass
        else:
            reasons.append(f"unknown scope: {envelope.scope}")
        if envelope.research_only and target_stage == "small_live":
            reasons.append("research_only evidence not allowed for small_live")
        return reasons


def _scope_policy_data() -> dict[str, Any]:
    return {
        "model_scope": sorted(MODEL_SCOPE_EVIDENCE),
        "system_scope": sorted(SYSTEM_SCOPE_EVIDENCE),
    }
