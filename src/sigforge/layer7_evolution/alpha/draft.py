"""M4 Draft Pipeline (A2 v0.1 · blueprint M4 + W2 author-of-record).

Thin human-in-the-loop drafting layer:

    Memory 注入 + 数据注入 -> 结构化草稿 -> V1 契约校验 -> 人工批准 CLI

- DraftHypothesis is the pre-registration contract carrier (V1 five elements
  plus authorship and provenance). It is NOT an AlphaHypothesis until approved.
- validate_draft_contract is the single point of V1 contract validation.
- check_draft_against_memory enforces exit-criterion A: a (source, regime)
  collision with a killed hypothesis is only allowed via extends_prior
  (EXTENDS_PRIOR) or a human_override (HUMAN_OVERRIDE).
- approve_draft registers the hypothesis through the Lifecycle Ledger and puts
  author-of-record + provenance into the creation event evidence.
- reject_draft returns a decision object only; nothing touches the Ledger.
- generate_factor_hypothesis (layer3_research) is NOT deleted; it is marked
  deprecated and surfaced here through the Legacy Adapter (draft_from_legacy)
  for regression / output alignment / gray migration until A2 exit.
- ReviewState + DraftGateVerdict are draft-layer artifacts (ADR-0501 AD-1 / AD-7):
  REJECTED / ELIMINATED drafts keep a terminal state + reason in the store;
  APPROVED drafts are removed (the Lifecycle Ledger owns the truth).
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from sigforge.layer7_evolution.alpha.lineage import (
    LineageBasis,
    ProvenanceRef,
    ResearchLineage,
)

if TYPE_CHECKING:
    from sigforge.layer3_research.hypothesis import FactorHypothesis
    from sigforge.layer7_evolution.alpha.hypothesis_registry import (
        AlphaHypothesis,
        HypothesisRegistry,
    )
    from sigforge.layer7_evolution.alpha.memory import HypothesisMemory

from sigforge.layer7_evolution.alpha.canonical import VALID_DIRECTIONS, regimes_overlap

DEFAULT_DRAFT_STORE = "data/alpha_drafts.json"

_VALID_REGIMES = frozenset({"trending", "ranging", "high_volatility", "event_risk", "all"})
_V1_ELEMENTS = (
    "source",
    "expected_direction",
    "effective_regime",
    "falsifiable_ic_range",
    "invalidation_condition",
)

LEGACY_GENERATOR = "sigforge.layer3_research.hypothesis.generate_factor_hypothesis"

MEMORY_COLLISION_GATE = "memory_collision"
MEMORY_COLLISION_GATE_VERSION = "memory_collision_gate_v1"
DEATH_COLLISION_UNEXPLAINED = "DEATH_COLLISION_UNEXPLAINED"


class ReviewState(str, Enum):
    """Draft-layer review state (ADR-0501 AD-1); NOT a Hypothesis status.

    Draft objects are pre-lifecycle research artifacts; only APPROVED drafts
    become Hypothesis lifecycle entities. REJECTED / ELIMINATED keep a
    terminal state + reason for the audit trail (ADR-0501 AD-9).
    """

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    ELIMINATED = "eliminated"


@dataclass(frozen=True)
class DraftGateVerdict:
    """Machine-gate judgment on a draft (draft layer; ADR-0501 AD-6 / AD-7).

    gate_version + created_at are mandatory so historical verdicts stay
    replayable and auditable as gates evolve (falsifiability_gate_v1 -> v2).
    memory_snapshot_ref pins the Memory state a collision verdict was judged
    against: a cycle-level reference (reference_cycle), never a point-in-time
    snapshot (B1 introduces no snapshot subsystem).
    """

    gate: str
    gate_version: str
    passed: bool
    reason_code: str
    created_at: str
    detail: str = ""
    memory_snapshot_ref: str | None = None

    def to_dict(self) -> dict:
        payload = {
            "gate": self.gate,
            "gate_version": self.gate_version,
            "passed": self.passed,
            "reason_code": self.reason_code,
            "created_at": self.created_at,
        }
        if self.detail:
            payload["detail"] = self.detail
        if self.memory_snapshot_ref is not None:
            payload["memory_snapshot_ref"] = self.memory_snapshot_ref
        return payload

    @classmethod
    def from_dict(cls, payload: dict) -> "DraftGateVerdict":
        return cls(
            gate=str(payload.get("gate", "")),
            gate_version=str(payload.get("gate_version", "")),
            passed=bool(payload.get("passed", False)),
            reason_code=str(payload.get("reason_code", "")),
            detail=str(payload.get("detail", "")),
            memory_snapshot_ref=payload.get("memory_snapshot_ref"),
            created_at=str(payload.get("created_at", "")),
        )


def memory_collision_verdict(
    *,
    reference_cycle: str,
    passed: bool = False,
    reason_code: str = DEATH_COLLISION_UNEXPLAINED,
    detail: str = "",
    gate_version: str = MEMORY_COLLISION_GATE_VERSION,
    created_at: str | None = None,
) -> DraftGateVerdict:
    """G4 memory-collision verdict pinned to a cycle-level Memory reference.

    memory_snapshot_ref is fixed to reference_cycle: the collision judgment is
    replayable against that cycle's death ledger. No point-in-time snapshot
    subsystem is created; the ref is the cycle id only.
    """
    return DraftGateVerdict(
        gate=MEMORY_COLLISION_GATE,
        gate_version=gate_version,
        passed=passed,
        reason_code=reason_code,
        detail=detail,
        memory_snapshot_ref=reference_cycle,
        created_at=created_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


@dataclass(frozen=True)
class DraftHypothesis:
    """Structured hypothesis draft (V1 contract carrier, pre-registration).

    Five required elements mirror AlphaHypothesis; everything else is
    authorship / provenance / data grounding used by approval and Memory.
    """

    draft_id: str
    source: str
    expected_direction: Literal["long", "short", "neutral"] | str
    effective_regime: str
    falsifiable_ic_range: tuple[float, float] | None
    invalidation_condition: str
    description: str = ""
    name: str = ""
    rationale: str = ""
    author_of_record: str = ""
    symbol: str = ""
    source_type: str = ""
    provenance: tuple[str, ...] = ()
    machine_generated_provenance: tuple["ProvenanceRef", ...] = ()
    human_approved_provenance: tuple["ProvenanceRef", ...] = ()
    extends_prior: str | None = None
    human_override: str | None = None
    lineage: ResearchLineage | None = None
    context: str = ""
    review_state: ReviewState = ReviewState.PENDING
    review_reason: str = ""
    gate_verdicts: tuple[DraftGateVerdict, ...] = ()
    batch_id: str = ""
    school: str | None = None  # optional B5 arm-school attribution

    def to_dict(self) -> dict:
        rng = self.falsifiable_ic_range
        payload = {
            "draft_id": self.draft_id,
            "source": self.source,
            "source_type": self.source_type,
            "expected_direction": self.expected_direction,
            "effective_regime": self.effective_regime,
            "falsifiable_ic_range": list(rng) if rng else None,
            "invalidation_condition": self.invalidation_condition,
            "description": self.description,
            "name": self.name,
            "rationale": self.rationale,
            "author_of_record": self.author_of_record,
            "symbol": self.symbol,
            "provenance": list(self.provenance),
            "machine_generated_provenance": [r.to_dict() for r in self.machine_generated_provenance],
            "human_approved_provenance": [r.to_dict() for r in self.human_approved_provenance],
            "extends_prior": self.extends_prior,
            "human_override": self.human_override,
        }
        if self.lineage is not None:
            payload["lineage"] = self.lineage.to_dict()
        if self.context:
            payload["context"] = self.context
        if self.review_state is not ReviewState.PENDING:
            payload["review_state"] = self.review_state.value
        if self.review_reason:
            payload["review_reason"] = self.review_reason
        if self.gate_verdicts:
            payload["gate_verdicts"] = [v.to_dict() for v in self.gate_verdicts]
        if self.batch_id:
            payload["batch_id"] = self.batch_id
        if self.school is not None:
            payload["school"] = self.school
        return payload

    @classmethod
    def from_dict(cls, payload: dict) -> "DraftHypothesis":
        rng = payload.get("falsifiable_ic_range")
        return cls(
            draft_id=str(payload.get("draft_id", "")),
            source=str(payload.get("source", "")),
            source_type=str(payload.get("source_type", "")),
            expected_direction=str(payload.get("expected_direction", "")),
            effective_regime=str(payload.get("effective_regime", "")),
            falsifiable_ic_range=tuple(rng) if isinstance(rng, list) and len(rng) == 2 else None,
            invalidation_condition=str(payload.get("invalidation_condition", "")),
            description=str(payload.get("description", "")),
            name=str(payload.get("name", "")),
            rationale=str(payload.get("rationale", "")),
            author_of_record=str(payload.get("author_of_record", "")),
            symbol=str(payload.get("symbol", "")),
            provenance=tuple(str(x) for x in payload.get("provenance", [])),
            machine_generated_provenance=tuple(
                ProvenanceRef.from_dict(x) for x in payload.get("machine_generated_provenance", [])
                if isinstance(x, dict)
            ),
            human_approved_provenance=tuple(
                ProvenanceRef.from_dict(x) for x in payload.get("human_approved_provenance", [])
                if isinstance(x, dict)
            ),
            extends_prior=payload.get("extends_prior"),
            human_override=payload.get("human_override"),
            lineage=(
                ResearchLineage.from_dict(payload["lineage"])
                if payload.get("lineage") is not None
                else None
            ),
            context=str(payload.get("context", "")),
            review_state=ReviewState(str(payload.get("review_state", ReviewState.PENDING.value))),
            review_reason=str(payload.get("review_reason", "")),
            gate_verdicts=tuple(
                DraftGateVerdict.from_dict(v) for v in payload.get("gate_verdicts", [])
            ),
            batch_id=str(payload.get("batch_id", "")),
            school=payload.get("school"),
        )


@dataclass(frozen=True)
class DraftContractVerdict:
    """Result of V1 contract validation (single point of definition)."""

    ok: bool
    failed: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {"ok": self.ok, "failed": list(self.failed)}


def validate_draft_contract(draft: DraftHypothesis) -> DraftContractVerdict:
    """Validate the five V1 contract elements on a draft.

    Only the five AlphaHypothesis elements are judged here; authorship and
    provenance are free-form metadata. A draft with any failed element cannot
    be approved.
    """
    failed: list[str] = []
    if not draft.source.strip():
        failed.append("source")
    if draft.source_type not in ("", "factor", "signal", "model"):
        failed.append("source_type")
    elif draft.source_type == "factor" and draft.source.startswith("signal:"):
        # explicit factor + legacy signal prefix = contract conflict (C1), never silent
        failed.append("source_type")
    if draft.expected_direction not in VALID_DIRECTIONS:
        failed.append("expected_direction")
    if draft.effective_regime not in _VALID_REGIMES:
        failed.append("effective_regime")
    rng = draft.falsifiable_ic_range
    if (
        not isinstance(rng, tuple)
        or len(rng) != 2
        or not all(isinstance(v, (int, float)) for v in rng)
        or rng[0] > rng[1]
    ):
        failed.append("falsifiable_ic_range")
    if not draft.invalidation_condition.strip():
        failed.append("invalidation_condition")
    return DraftContractVerdict(ok=not failed, failed=tuple(failed))


@dataclass(frozen=True)
class MemoryCheck:
    """Death-cause avoidance result (exit-criterion A enforcement)."""

    collides: bool
    killed_hypothesis_ids: tuple[str, ...] = ()
    allowed: bool = True
    reason_primary: str | None = None
    message: str = ""

    def to_dict(self) -> dict:
        return {
            "collides": self.collides,
            "killed_hypothesis_ids": list(self.killed_hypothesis_ids),
            "allowed": self.allowed,
            "reason_primary": self.reason_primary,
            "message": self.message,
        }


def check_draft_against_memory(
    draft: DraftHypothesis,
    memories: list["HypothesisMemory"],
) -> MemoryCheck:
    """Inject Memory into the draft: block repeats of dead (source, regime).

    A draft whose (source, regime) collides with any killed hypothesis is a
    repeat unless it (a) extends that killed hypothesis (extends_prior), or
    (b) declares a lineage exemption (EXTENDS_PRIOR / COUNTER_HYPOTHESIS /
    OVERRIDE_PRIOR), or (c) carries a legacy human override with evidence.
    Regimes overlap when equal or when either side is "all".
    """
    killed = [m for m in memories if m.current_status == "killed"]
    collisions = [
        m.hypothesis_id
        for m in killed
        if m.hypothesis.source == draft.source
        and regimes_overlap(m.hypothesis.effective_regime, draft.effective_regime)
    ]
    if not collisions:
        return MemoryCheck(collides=False, killed_hypothesis_ids=(), allowed=True)

    killed_ids = tuple(sorted(collisions))
    if draft.extends_prior in killed_ids:
        return MemoryCheck(
            collides=True,
            killed_hypothesis_ids=killed_ids,
            allowed=True,
            reason_primary="EXTENDS_PRIOR",
            message=f"extends prior hypothesis {draft.extends_prior}",
        )
    if draft.lineage is not None:
        exempt = _lineage_death_exemption(draft.lineage, killed_ids)
        if exempt is not None:
            return MemoryCheck(
                collides=True,
                killed_hypothesis_ids=killed_ids,
                allowed=True,
                reason_primary=exempt,
                message="lineage exemption: " + exempt,
            )
    if draft.human_override:
        return MemoryCheck(
            collides=True,
            killed_hypothesis_ids=killed_ids,
            allowed=True,
            reason_primary="HUMAN_OVERRIDE",
            message="human override with evidence",
        )
    return MemoryCheck(
        collides=True,
        killed_hypothesis_ids=killed_ids,
        allowed=False,
        message=(
            "death-cause collision with killed hypothesis(es) "
            + ", ".join(killed_ids)
            + "; requires extends_prior or human_override"
        ),
    )


def _lineage_death_exemption(
    lineage: ResearchLineage,
    killed_ids: tuple[str, ...],
) -> str | None:
    """Lineage-based exemption from a killed (source, regime) collision.

    EXTENDS_PRIOR -> improvement over a killed verdict; COUNTER_HYPOTHESIS ->
    challenges a killed verdict (exempt by design); OVERRIDE_PRIOR -> human
    veto backed by evidence. Returns the exemption code, or None.
    """
    if lineage.basis is LineageBasis.EXTENDS_PRIOR:
        return "EXTENDS_PRIOR" if lineage.ref_hypothesis_id in killed_ids else None
    if lineage.basis is LineageBasis.COUNTER_HYPOTHESIS:
        return "COUNTER_HYPOTHESIS" if lineage.ref_hypothesis_id in killed_ids else None
    if lineage.basis is LineageBasis.OVERRIDE_PRIOR:
        return "OVERRIDE_PRIOR" if lineage.evidence.strip() else None
    return None


@dataclass(frozen=True)
class DraftDecision:
    """Outcome of approve/reject. Only 'approved' writes to the Ledger."""

    draft_id: str
    action: Literal["approved", "rejected", "blocked"]
    hypothesis_id: str | None = None
    reason: str = ""
    failed: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "draft_id": self.draft_id,
            "action": self.action,
            "hypothesis_id": self.hypothesis_id,
            "reason": self.reason,
            "failed": list(self.failed),
        }


def _next_hypothesis_id(registry: "HypothesisRegistry") -> str:
    """Next stable id after existing H### ids (H01..H05 builtins -> H06)."""
    max_num = 0
    for hypothesis in registry.all():
        suffix = hypothesis.hypothesis_id[1:] if hypothesis.hypothesis_id.startswith("H") else ""
        if suffix.isdigit():
            max_num = max(max_num, int(suffix))
    return f"H{max_num + 1:02d}"


def _approval_evidence(
    draft: DraftHypothesis,
    *,
    author_of_record: str,
    reason_primary: str | None,
    final_provenance: tuple[ProvenanceRef, ...] = (),
) -> str:
    return json.dumps(
        {
            "event": "draft_approved",
            "author_of_record": author_of_record,
            "symbol": draft.symbol,
            "rationale": draft.rationale,
            "provenance": [r.to_dict() for r in final_provenance] + list(draft.provenance),
            "extends_prior": draft.extends_prior,
            "human_override": draft.human_override,
            "lineage": draft.lineage.to_dict() if draft.lineage is not None else None,
            "context": draft.context,
            "school": draft.school,
            "reason_primary": reason_primary,
            "contract": {
                "source": draft.source,
                "source_type": (
                    "signal"
                    if (not draft.source_type and draft.source.startswith("signal:"))
                    else (draft.source_type or "factor")
                ),
                "symbol": draft.symbol,
                "expected_direction": draft.expected_direction,
                "effective_regime": draft.effective_regime,
                "falsifiable_ic_range": (
                    list(draft.falsifiable_ic_range) if draft.falsifiable_ic_range else None
                ),
                "invalidation_condition": draft.invalidation_condition,
                "name": draft.name,
                "description": draft.description,
            },
        },
        ensure_ascii=False,
        sort_keys=True,
    )


def approve_draft(
    draft: DraftHypothesis,
    registry: "HypothesisRegistry",
    *,
    memories: list["HypothesisMemory"] | None = None,
    author_of_record: str = "",
) -> DraftDecision:
    """Approve a draft: register it as AlphaHypothesis via the Lifecycle Ledger.

    W2: the human is the author of record — their name and the draft's
    provenance go into the creation event evidence. Approval is blocked when
    the V1 contract is incomplete or the draft repeats a killed (source,
    regime) without extends_prior / human_override.
    """
    contract = validate_draft_contract(draft)
    if not contract.ok:
        return DraftDecision(
            draft_id=draft.draft_id,
            action="blocked",
            reason="V1 contract incomplete",
            failed=contract.failed,
        )

    from sigforge.layer7_evolution.alpha.memory import build_memory_view

    memory_check = check_draft_against_memory(
        draft, memories if memories is not None else build_memory_view(registry)
    )
    if not memory_check.allowed:
        return DraftDecision(
            draft_id=draft.draft_id,
            action="blocked",
            reason=memory_check.message,
        )

    # ADR-0512 H3 / ?? 3: NEW_SOURCE drafts need a research-motivation
    # reference (human first, machine fallback). Missing -> BLOCK - an
    # approval-action failure: the draft stays a draft, never enters backlog,
    # never reaches the validation stage (BLOCK != KILLED).
    # AD-2 boundary: the cycle-1 first round has NO verdicts to reference
    # (machine provenance is empty by design) -> exempt; once any terminal
    # verdict exists (cycle-2+), a NEW_SOURCE with both empty is BLOCKED.
    if draft.lineage is not None and draft.lineage.basis == LineageBasis.NEW_SOURCE:
        if draft.human_approved_provenance:
            final_provenance = draft.human_approved_provenance
        elif draft.machine_generated_provenance:
            final_provenance = draft.machine_generated_provenance
        else:
            has_verdicts = any(
                h.status in ("passed", "killed") for h in registry.all()
            )
            if has_verdicts:
                return DraftDecision(
                    draft_id=draft.draft_id,
                    action="blocked",
                    reason="provenance_missing",
                    failed=("provenance",),
                )
            final_provenance = ()
    else:
        final_provenance = ()

    # ?? 1: provenance must be parseable AND locatable - every ref's
    # decision_reference must resolve to a real terminal event in the ledger.
    if final_provenance:
        decision_references = {
            f"terminal:{h.hypothesis_id}:{registry.ledger.events(h.hypothesis_id)[-1].timestamp}"
            for h in registry.all()
            if h.status in ("passed", "killed")
            and registry.ledger.events(h.hypothesis_id)
        }
        for ref in final_provenance:
            if not ref.is_resolvable(decision_references=decision_references):
                return DraftDecision(
                    draft_id=draft.draft_id,
                    action="blocked",
                    reason="provenance_unresolvable",
                    failed=("provenance",),
                )

    from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis

    hypothesis = AlphaHypothesis(
        hypothesis_id=_next_hypothesis_id(registry),
        name=draft.name or draft.description or draft.source,
        source=draft.source,
        source_type=(
            "signal"
            if (not draft.source_type and draft.source.startswith("signal:"))
            else (draft.source_type or "factor")
        ),
        symbol=draft.symbol,
        expected_direction=draft.expected_direction,  # type: ignore[arg-type]
        effective_regime=draft.effective_regime,  # type: ignore[arg-type]
        falsifiable_ic_range=draft.falsifiable_ic_range or (0.0, 0.0),
        invalidation_condition=draft.invalidation_condition,
        status="backlog",
        description=draft.description,
    )
    author = author_of_record or draft.author_of_record or "human"
    registry.register(
        hypothesis,
        creation_evidence=_approval_evidence(
            draft, author_of_record=author, reason_primary=memory_check.reason_primary,
            final_provenance=final_provenance,
        ),
    )
    return DraftDecision(
        draft_id=draft.draft_id,
        action="approved",
        hypothesis_id=hypothesis.hypothesis_id,
        reason=memory_check.message or "approved",
    )


def reject_draft(draft: DraftHypothesis, *, reason: str = "") -> DraftDecision:
    """Reject a draft. Returns a decision only; the Ledger is untouched."""
    return DraftDecision(
        draft_id=draft.draft_id,
        action="rejected",
        reason=reason or "rejected by author",
    )


def mark_reviewed(
    draft: DraftHypothesis,
    *,
    state: ReviewState,
    reason: str = "",
) -> DraftHypothesis:
    """Return a copy of the draft carrying a review state + reason.

    Terminal states (REJECTED / ELIMINATED) are persisted by the store for the
    audit trail (ADR-0501 AD-9); PENDING is the default and is serialized as
    omitted, keeping the P0 draft-serialization shape stable. The original
    draft is unchanged (frozen).
    """
    return replace(draft, review_state=state, review_reason=reason)


def apply_gate_verdicts(
    draft: DraftHypothesis,
    verdicts: tuple[DraftGateVerdict, ...],
) -> DraftHypothesis:
    """Return a copy of the draft with machine-gate verdicts appended.

    Every batch item persists its gate verdicts for the audit trail
    (ADR-0501 AD-9); the original draft is unchanged (frozen).
    """
    return replace(draft, gate_verdicts=draft.gate_verdicts + tuple(verdicts))


def assign_batch(draft: DraftHypothesis, batch_id: str) -> DraftHypothesis:
    """Return a copy of the draft tagged with its DraftBatch id (AD-5).

    Batch grouping lives on the draft item; the batch itself is a derived,
    immutable grouping artifact with no status field.
    """
    return replace(draft, batch_id=batch_id)


@dataclass(frozen=True)
class LegacyAdapterResult:
    """Lifted output of the deprecated generator + what it cannot fill."""

    draft: DraftHypothesis
    mapped_fields: tuple[str, ...]
    missing_fields: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "draft": self.draft.to_dict(),
            "mapped_fields": list(self.mapped_fields),
            "missing_fields": list(self.missing_fields),
        }


def draft_from_legacy(
    hypothesis: "FactorHypothesis",
    *,
    author_of_record: str = "",
    symbol: str = "",
) -> LegacyAdapterResult:
    """Legacy Adapter: lift FactorHypothesis output into a DraftHypothesis.

    Only fields the legacy generator actually produces are mapped (source /
    description / rationale). The four V1 contract elements it never filled
    (direction / regime / falsifiable range / invalidation) are explicitly
    listed as missing — a human author must complete them before approval.
    """
    mapped = ("source", "description", "rationale")
    missing = (
        "expected_direction",
        "effective_regime",
        "falsifiable_ic_range",
        "invalidation_condition",
    )
    draft = DraftHypothesis(
        draft_id=new_draft_id(),
        source=hypothesis.factor_id,
        expected_direction="",
        effective_regime="",
        falsifiable_ic_range=None,
        invalidation_condition="",
        description=hypothesis.description,
        name=hypothesis.description,
        rationale=hypothesis.rationale,
        author_of_record=author_of_record,
        symbol=symbol or hypothesis.symbol,
    )
    return LegacyAdapterResult(draft=draft, mapped_fields=mapped, missing_fields=missing)


def legacy_alignment_report(result: LegacyAdapterResult) -> dict:
    """Output alignment report for the gray migration (test_p2_evolution)."""
    return {
        "legacy_generator": LEGACY_GENERATOR,
        "status": "deprecated",
        "mapped_fields": list(result.mapped_fields),
        "missing_fields": list(result.missing_fields),
        "action_required": "human author must fill missing V1 contract fields before approval",
    }


def new_draft_id() -> str:
    return f"DR-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"


class DraftStore:
    """Thin JSON store for pending drafts (pre-registration only).

    Drafts are authoring artifacts; once approved, the Lifecycle Ledger owns
    the truth and the draft is removed from this store.
    """

    def __init__(self, path: str | Path = DEFAULT_DRAFT_STORE) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def save(self, draft: DraftHypothesis) -> None:
        entries = [d for d in self.all() if d.draft_id != draft.draft_id]
        entries.append(draft)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps([d.to_dict() for d in entries], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def load(self, draft_id: str) -> DraftHypothesis | None:
        for draft in self.all():
            if draft.draft_id == draft_id:
                return draft
        return None

    def all(self) -> list[DraftHypothesis]:
        if not self._path.exists():
            return []
        payload = json.loads(self._path.read_text(encoding="utf-8"))
        return [DraftHypothesis.from_dict(entry) for entry in payload]

    def remove(self, draft_id: str) -> bool:
        remaining = [d for d in self.all() if d.draft_id != draft_id]
        if len(remaining) == len(self.all()):
            return False
        self._path.write_text(
            json.dumps([d.to_dict() for d in remaining], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return True
