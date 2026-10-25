"""Sprint 7 Commit 1: fail-closed promotion gate (governance orchestration).

Validates stage order, manifest binding, and per-stage required evidence
through an injected evidence provider. It does NOT re-implement Safety Gate,
live_preflight, or evidence judgment - it only orchestrates their presence.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sigforge.contracts.evidence_envelope import EvidenceEnvelope, parse_envelope
from sigforge.layer7_evolution.promotion.registry import (
    PromotionRecord,
    PromotionRegistry,
)
from sigforge.layer7_evolution.promotion.stages import (
    STAGE_INDEX,
    required_evidence,
    stage_requires_human,
)


@dataclass(frozen=True)
class EvidenceCheck:
    """Result of one evidence file check (present + binding reasons)."""

    present: bool
    reasons: tuple[str, ...] = ()

    @property
    def allowed(self) -> bool:
        return self.present and not self.reasons


class FileEvidenceProvider:
    """Read-only evidence provider over an evidence directory.

    - manifest: the ``run_manifest-*.json`` whose ``model_id`` matches.
    - evidence(name): ``<name>.json`` must be a valid EvidenceEnvelope bound
      to the requested model_id / manifest_fingerprint / evidence_name / stage
      (Sprint 8: file existence alone is never sufficient).
    """

    def __init__(self, evidence_dir: str | Path) -> None:
        self._dir = Path(evidence_dir)

    def manifest(self, model_id: str, manifest_fingerprint: str | None = None) -> dict[str, Any] | None:
        """The run manifest to promote: the one with ``manifest_fingerprint`` when given,
        otherwise the only manifest of ``model_id``. Several manifests without a
        fingerprint is ambiguous (a retrain keeps the model_id) and returns None."""
        if not self._dir.is_dir():
            return None
        matches = []
        for path in sorted(self._dir.glob("run_manifest-*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if payload.get("model_id") == model_id:
                matches.append(payload)
        if manifest_fingerprint is not None:
            return next((m for m in matches if m.get("manifest_fingerprint") == manifest_fingerprint), None)
        return matches[0] if len(matches) == 1 else None

    def _envelope_path(self, name: str) -> Path:
        return self._dir / f"{name}.json"

    def evidence_envelope(self, name: str) -> EvidenceEnvelope | None:
        """Parse the envelope file; None when missing/malformed/mismatched."""
        path = self._envelope_path(name)
        if not path.exists():
            return None
        try:
            return parse_envelope(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - fail-closed on any parse error
            return None

    def evidence(
        self,
        model_id: str,
        name: str,
        *,
        manifest_fingerprint: str = "",
        target_stage: str = "",
    ) -> EvidenceCheck:
        path = self._envelope_path(name)
        if not path.exists():
            return EvidenceCheck(present=False)
        envelope = self.evidence_envelope(name)
        if envelope is None:
            return EvidenceCheck(
                present=True,
                reasons=("unparseable or fingerprint-mismatched envelope",),
            )
        from sigforge.layer7_evolution.promotion.evidence import (
            EvidenceBindingValidator,
        )

        reasons = EvidenceBindingValidator().validate(
            envelope,
            model_id=model_id,
            manifest_fingerprint=manifest_fingerprint,
            evidence_name=name,
            target_stage=target_stage,
        )
        return EvidenceCheck(present=True, reasons=tuple(reasons))


@dataclass(frozen=True)
class PromotionVerdict:
    allowed: bool
    model_id: str
    from_stage: str | None
    target_stage: str
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "model_id": self.model_id,
            "from_stage": self.from_stage,
            "target_stage": self.target_stage,
            "reasons": list(self.reasons),
        }


def _manifest(evidence_provider: Any, model_id: str, manifest_fingerprint: str | None) -> dict[str, Any] | None:
    if evidence_provider is None:
        return None
    if manifest_fingerprint is None:
        return evidence_provider.manifest(model_id)
    return evidence_provider.manifest(model_id, manifest_fingerprint)


def validate_promotion(
    model_id: str,
    to_stage: str,
    *,
    registry: PromotionRegistry,
    evidence_provider: Any,
    human_approved: bool = False,
    manifest_fingerprint: str | None = None,
) -> PromotionVerdict:
    """Fail-closed promotion validation (never advances without approval).

    Stages are tracked per run manifest (HG-AUDIT-1025-01): the stage order is
    checked against the promotions of the selected manifest only, so a retrain
    starts again at research instead of inheriting the earlier run's stage.
    """
    reasons: list[str] = []
    if to_stage not in STAGE_INDEX:
        reasons.append(f"unknown stage: {to_stage}")
    manifest = _manifest(evidence_provider, model_id, manifest_fingerprint)
    if manifest is None:
        reasons.append(
            "manifest missing, model_id mismatch, or ambiguous "
            "(several runs: pass the manifest fingerprint)"
        )
    manifest_fingerprint = str((manifest or {}).get("manifest_fingerprint", ""))
    current = registry.current_stage(model_id, manifest_fingerprint=manifest_fingerprint)
    from_stage = None
    if current is None:
        if to_stage != "research":
            reasons.append("first promotion must be research")
    else:
        from_stage = current
        if to_stage not in STAGE_INDEX or STAGE_INDEX[to_stage] != STAGE_INDEX[current] + 1:
            reasons.append(f"skip not allowed: {current} -> {to_stage}")

    if to_stage in STAGE_INDEX:
        for name in required_evidence(to_stage):
            if name in ("manifest", "human_approval"):
                continue
            if evidence_provider is None:
                reasons.append(f"missing evidence: {name}")
                continue
            check = evidence_provider.evidence(
                model_id,
                name,
                manifest_fingerprint=manifest_fingerprint,
                target_stage=to_stage,
            )
            if not check.present:
                reasons.append(f"missing evidence: {name}")
            elif not check.allowed:
                reasons.append(f"unbound evidence: {name}")
                reasons.extend(f"  {r}" for r in check.reasons)

    if stage_requires_human(to_stage) and not human_approved:
        reasons.append("human approval required")

    return PromotionVerdict(
        allowed=not reasons,
        model_id=model_id,
        from_stage=from_stage,
        target_stage=to_stage,
        reasons=tuple(reasons),
    )


def promote(
    model_id: str,
    to_stage: str,
    *,
    registry: PromotionRegistry,
    evidence_provider: Any,
    human_approved: bool = False,
    promoted_by: str = "system",
    now: str | None = None,
    manifest_fingerprint: str | None = None,
) -> tuple[PromotionVerdict, PromotionRecord | None]:
    """Promote after validation; writes an append-only receipt only on PASS."""
    verdict = validate_promotion(
        model_id,
        to_stage,
        registry=registry,
        evidence_provider=evidence_provider,
        human_approved=human_approved,
        manifest_fingerprint=manifest_fingerprint,
    )
    if not verdict.allowed:
        return verdict, None
    manifest = _manifest(evidence_provider, model_id, manifest_fingerprint) or {}
    evidence_refs: dict[str, str] = {}
    for name in required_evidence(to_stage):
        if name in ("manifest", "human_approval"):
            continue
        envelope = evidence_provider.evidence_envelope(name)
        evidence_refs[name] = (
            envelope.envelope_fingerprint if envelope is not None else f"{name}.json"
        )
    record = registry.record(
        model_id=model_id,
        from_stage=verdict.from_stage,
        to_stage=to_stage,
        evidence_refs=evidence_refs,
        manifest_fingerprint=str(manifest.get("manifest_fingerprint", "")),
        promoted_by=promoted_by,
        human_approved=human_approved,
        now=now,
    )
    return verdict, record
