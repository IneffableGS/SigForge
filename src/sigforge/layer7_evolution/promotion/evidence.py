"""Sprint 8: evidence binding validation + envelope emitters (additive).

The validator is fail-closed: an evidence envelope must bind to
(model_id, manifest_fingerprint, evidence_name, stage, scope) exactly as the
promotion requires. research_only evidence can never be used for small_live.
scope="system" evidence (risk / TCA / live_preflight) is explicitly NOT
model-bound and is only accepted for evidence names declared system-level.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sigforge.contracts.evidence_envelope import (
    SCOPE_MODEL,
    SCOPE_SYSTEM,
    EvidenceEnvelope,
    make_envelope,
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


def _as_dict(obj: Any) -> dict[str, Any]:
    """Read-only projection of a producer object (never mutates the source)."""
    if isinstance(obj, dict):
        return dict(obj)
    to_dict = getattr(obj, "to_dict", None)
    if callable(to_dict):
        return dict(to_dict())
    model_dump = getattr(obj, "model_dump", None)
    if callable(model_dump):
        return dict(model_dump(mode="json"))
    if hasattr(obj, "__dict__"):
        return dict(vars(obj))
    return {"value": obj}


def backtest_disclosure_envelope(
    disclosure: Any,
    *,
    model_id: str,
    manifest_fingerprint: str,
    stage: str,
    produced_at: str | None = None,
) -> EvidenceEnvelope:
    """Stamp a BacktestDisclosure into a model-bound envelope (additive)."""
    data = _as_dict(disclosure)
    trust_label = getattr(disclosure, "trust_label", None)
    if callable(trust_label):
        data["trust_label"] = trust_label()
    return make_envelope(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        evidence_name="backtest_disclosure",
        stage=stage,
        scope=SCOPE_MODEL,
        data=data,
        produced_at=produced_at,
    )


def factor_ic_envelope(
    result: Any,
    *,
    model_id: str,
    manifest_fingerprint: str,
    stage: str,
    produced_at: str | None = None,
) -> EvidenceEnvelope:
    """Stamp a FactorICResult as oos_ic evidence (additive)."""
    return make_envelope(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        evidence_name="oos_ic",
        stage=stage,
        scope=SCOPE_MODEL,
        data=_as_dict(result),
        produced_at=produced_at,
    )


def governance_envelope(
    verdict: Any,
    card: Any,
    *,
    model_id: str,
    manifest_fingerprint: str,
    stage: str,
    produced_at: str | None = None,
) -> EvidenceEnvelope:
    """Stamp a governance GateVerdict + scorecard as governance_pass evidence."""
    verdict_data = _as_dict(verdict)
    card_data = _as_dict(card)
    data = {
        "status": verdict_data.get("status"),
        "judgment": verdict_data.get("judgment"),
        "failed_checks": list(verdict_data.get("failed_checks") or []),
        "hypothesis_id": card_data.get("hypothesis_id"),
        "is_oos": card_data.get("is_oos"),
        "sample_n": card_data.get("sample_n"),
        "ic_mean": card_data.get("ic_mean"),
        "ic_ir": card_data.get("ic_ir"),
        "sharpe": card_data.get("sharpe"),
        "max_dd": card_data.get("max_dd"),
        "calmar": card_data.get("calmar"),
    }
    return make_envelope(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        evidence_name="governance_pass",
        stage=stage,
        scope=SCOPE_MODEL,
        data=data,
        produced_at=produced_at,
    )


def risk_evidence_envelope(
    risk: dict[str, Any],
    *,
    stage: str,
    produced_at: str | None = None,
) -> EvidenceEnvelope:
    """System-level risk evidence (Monte Carlo / stress) - explicitly NOT model-bound."""
    return make_envelope(
        model_id="",
        manifest_fingerprint="",
        evidence_name="risk_evidence",
        stage=stage,
        scope=SCOPE_SYSTEM,
        data=dict(risk),
        produced_at=produced_at,
    )


def tca_envelope(
    tca: dict[str, Any],
    *,
    stage: str,
    produced_at: str | None = None,
) -> EvidenceEnvelope:
    """System-level TCA evidence (aggregated across fills) - explicitly NOT model-bound."""
    return make_envelope(
        model_id="",
        manifest_fingerprint="",
        evidence_name="tca",
        stage=stage,
        scope=SCOPE_SYSTEM,
        data=dict(tca),
        produced_at=produced_at,
    )


def orderbook_evidence_envelope(
    report: Any,
    *,
    model_id: str,
    manifest_fingerprint: str,
    stage: str,
    produced_at: str | None = None,
) -> EvidenceEnvelope:
    """Stamp orderbook IC/OOS replay as oos_ic evidence, always research_only."""
    data = _as_dict(report)
    return make_envelope(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        evidence_name="oos_ic",
        stage=stage,
        scope=SCOPE_MODEL,
        data=data,
        research_only=True,
        produced_at=produced_at,
    )


def write_evidence_envelope(
    envelope: EvidenceEnvelope,
    evidence_dir: str | Path,
) -> Path:
    """Write one envelope to ``<evidence_dir>/<evidence_name>.json`` (additive)."""
    directory = Path(evidence_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{envelope.evidence_name}.json"
    path.write_text(
        json.dumps(envelope.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path
