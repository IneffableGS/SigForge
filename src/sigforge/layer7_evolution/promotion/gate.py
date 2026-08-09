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

from sigforge.layer7_evolution.promotion.registry import (
    PromotionRecord,
    PromotionRegistry,
)
from sigforge.layer7_evolution.promotion.stages import (
    STAGE_INDEX,
    required_evidence,
    stage_requires_human,
)


class FileEvidenceProvider:
    """Read-only evidence provider over an evidence directory.

    - manifest: the ``run_manifest-*.json`` whose ``model_id`` matches.
    - evidence(name): ``<name>.json`` or ``<name>`` exists in the directory.
    """

    def __init__(self, evidence_dir: str | Path) -> None:
        self._dir = Path(evidence_dir)

    def manifest(self, model_id: str) -> dict[str, Any] | None:
        if not self._dir.is_dir():
            return None
        for path in self._dir.glob("run_manifest-*.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if payload.get("model_id") == model_id:
                return payload
        return None

    def evidence(self, model_id: str, name: str) -> bool:
        del model_id
        return (self._dir / f"{name}.json").exists() or (self._dir / name).exists()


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


def validate_promotion(
    model_id: str,
    to_stage: str,
    *,
    registry: PromotionRegistry,
    evidence_provider: Any,
    human_approved: bool = False,
) -> PromotionVerdict:
    """Fail-closed promotion validation (never advances without approval)."""
    reasons: list[str] = []
    if to_stage not in STAGE_INDEX:
        reasons.append(f"unknown stage: {to_stage}")
    current = registry.current_stage(model_id)
    from_stage = None
    if current is None:
        if to_stage != "research":
            reasons.append("first promotion must be research")
    else:
        from_stage = current
        if to_stage not in STAGE_INDEX or STAGE_INDEX[to_stage] != STAGE_INDEX[current] + 1:
            reasons.append(f"skip not allowed: {current} -> {to_stage}")

    manifest = evidence_provider.manifest(model_id) if evidence_provider else None
    if manifest is None:
        reasons.append("manifest missing or model_id mismatch")

    if to_stage in STAGE_INDEX:
        for name in required_evidence(to_stage):
            if name in ("manifest", "human_approval"):
                continue
            if evidence_provider is None or not evidence_provider.evidence(model_id, name):
                reasons.append(f"missing evidence: {name}")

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
) -> tuple[PromotionVerdict, PromotionRecord | None]:
    """Promote after validation; writes an append-only receipt only on PASS."""
    verdict = validate_promotion(
        model_id,
        to_stage,
        registry=registry,
        evidence_provider=evidence_provider,
        human_approved=human_approved,
    )
    if not verdict.allowed:
        return verdict, None
    manifest = evidence_provider.manifest(model_id) or {}
    evidence_refs = {
        name: f"{name}.json"
        for name in required_evidence(to_stage)
        if name not in ("manifest", "human_approval")
    }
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
