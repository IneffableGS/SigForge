"""B1-I3: Research Lineage v0.1 — controlled vocabulary + linkage validator.

The lineage code is the research-evolution contract (Q3/Q4 freeze): a draft
must declare HOW it relates to known research. Machines validate codes only;
free-text `evidence` is never parsed (except the OVERRIDE_PRIOR requirement
that a human-approval basis exists). The M0 `reason.primary` vocabulary is a
separate concern (lifecycle transitions) and intentionally not reused here.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class LineageBasis(str, Enum):
    """Controlled vocabulary for research evolution (6 codes)."""

    NEW_SOURCE = "NEW_SOURCE"
    NEW_CONTEXT = "NEW_CONTEXT"
    EXTENDS_PRIOR = "EXTENDS_PRIOR"
    COUNTER_HYPOTHESIS = "COUNTER_HYPOTHESIS"
    CONDITIONING = "CONDITIONING"
    OVERRIDE_PRIOR = "OVERRIDE_PRIOR"


@dataclass(frozen=True)
class ResearchLineage:
    """Structured lineage declaration carried by a DraftHypothesis.

    basis: controlled code (machine-validated).
    evidence: optional human-readable explanation; machines never parse it
        (OVERRIDE_PRIOR requires it as the human-approval basis).
    ref_hypothesis_id: required by EXTENDS_PRIOR / COUNTER_HYPOTHESIS.
    """

    basis: LineageBasis
    evidence: str = ""
    ref_hypothesis_id: str | None = None

    def to_dict(self) -> dict:
        payload = {"basis": self.basis.value}
        if self.evidence:
            payload["evidence"] = self.evidence
        if self.ref_hypothesis_id is not None:
            payload["ref_hypothesis_id"] = self.ref_hypothesis_id
        return payload

    @classmethod
    def from_dict(cls, payload: dict) -> "ResearchLineage":
        return cls(
            basis=LineageBasis(str(payload.get("basis", ""))),
            evidence=str(payload.get("evidence", "")),
            ref_hypothesis_id=payload.get("ref_hypothesis_id"),
        )


@dataclass(frozen=True)
class LineageVerdict:
    """Outcome of lineage linkage validation (G3)."""

    ok: bool
    failed: tuple[str, ...] = ()
    message: str = ""

    def to_dict(self) -> dict:
        return {"ok": self.ok, "failed": list(self.failed), "message": self.message}


@dataclass(frozen=True)
class ProvenanceRef:
    """Structured cycle-2 provenance: research motivation referencing a REAL
    cycle-1 decision (ADR-0512 H1 / ?? 1).

    decision_reference MUST resolve to a real trace/event (e.g. an
    EvaluationLedger trace or lifecycle terminal event reference); field
    presence alone does NOT make a ref valid.
    """

    cycle_id: str
    hypothesis_id: str
    verdict: str
    decision_reference: str

    def to_dict(self) -> dict:
        return {
            "cycle_id": self.cycle_id,
            "hypothesis_id": self.hypothesis_id,
            "verdict": self.verdict,
            "decision_reference": self.decision_reference,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "ProvenanceRef":
        return cls(
            cycle_id=str(payload.get("cycle_id", "")),
            hypothesis_id=str(payload.get("hypothesis_id", "")),
            verdict=str(payload.get("verdict", "")),
            decision_reference=str(payload.get("decision_reference", "")),
        )

    def is_resolvable(self, *, decision_references: set[str]) -> bool:
        """Valid = parseable AND locatable (?? 1): all fields present AND
        decision_reference resolves to a real trace/event."""
        return bool(
            self.cycle_id
            and self.hypothesis_id
            and self.verdict
            and self.decision_reference
            and self.decision_reference in decision_references
        )


def resolve_provenance_refs(evidence: dict) -> list[ProvenanceRef]:
    """Parse provenance from approval evidence (ADR-0512).

    New format: list of ProvenanceRef dicts (cycle_id / hypothesis_id /
    verdict / decision_reference). Legacy format: list of hypothesis_id
    strings -> fallback refs (empty decision_reference keeps old evidence
    parseable for exit-B hypothesis_id matching; only NEW provenance must be
    locatable).
    """
    raw = evidence.get("provenance")
    if not isinstance(raw, list):
        return []
    refs: list[ProvenanceRef] = []
    for item in raw:
        if isinstance(item, dict):
            try:
                refs.append(ProvenanceRef.from_dict(item))
            except (TypeError, ValueError):
                continue
        elif isinstance(item, str) and item.strip():
            refs.append(
                ProvenanceRef(
                    cycle_id="", hypothesis_id=item.strip(), verdict="",
                    decision_reference="",
                )
            )
    return refs


def lineage_required(lineage: ResearchLineage | None) -> LineageVerdict:
    """G2 hard rule (4): a draft must declare its lineage."""
    if lineage is None:
        return LineageVerdict(
            ok=False, failed=("LINEAGE_MISSING",), message="lineage must be declared"
        )
    return LineageVerdict(ok=True)


def validate_lineage(
    lineage: ResearchLineage | None,
    *,
    source: str,
    context: str,
    known_sources: set[str],
    known_contexts: set[str],
) -> LineageVerdict:
    """Validate lineage linkage rules (G3) against known research state.

    Machines validate the code only; `evidence` text is never parsed (except
    the OVERRIDE_PRIOR existence requirement).
    """
    if lineage is None:
        return LineageVerdict(
            ok=False, failed=("LINEAGE_MISSING",), message="lineage must be declared"
        )
    failed: list[str] = []
    basis = lineage.basis
    if basis is LineageBasis.EXTENDS_PRIOR:
        if not lineage.ref_hypothesis_id:
            failed.append("EXTENDS_PRIOR_REQUIRES_REF")
    elif basis is LineageBasis.COUNTER_HYPOTHESIS:
        if not lineage.ref_hypothesis_id:
            failed.append("COUNTER_HYPOTHESIS_REQUIRES_REF")
    elif basis is LineageBasis.OVERRIDE_PRIOR:
        if not lineage.evidence.strip():
            failed.append("OVERRIDE_PRIOR_REQUIRES_EVIDENCE")
    elif basis is LineageBasis.NEW_SOURCE:
        if source in known_sources:
            failed.append("SOURCE_ALREADY_KNOWN")
    elif basis is LineageBasis.NEW_CONTEXT:
        if not context.strip() or context in known_contexts:
            failed.append("CONTEXT_NOT_NEW")
    elif basis is LineageBasis.CONDITIONING:
        if not context.strip():
            failed.append("CONDITION_REQUIRED")
    if failed:
        return LineageVerdict(
            ok=False, failed=tuple(failed), message="; ".join(failed)
        )
    return LineageVerdict(ok=True)