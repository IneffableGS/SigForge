"""B1-I8: Machine pre-screen pipeline G1-G4 (ADR-0501 AD-2 / AD-6 / AD-7).

Deterministic, low-value screening only: machines eliminate obviously invalid
drafts; research-value judgment stays with the human (AD-2). Every gate writes
a versioned DraftGateVerdict (AD-7); the queue invariant is "only GateStatus=PASS"
(AD-6). G4 pins its collision judgment to a cycle-level memory reference.

Machines never write to the Lifecycle Ledger ? this module is pure; the only
side effect is the verdict objects a caller persists on the draft item.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sigforge.layer7_evolution.alpha.canonical import VALID_DIRECTIONS
from sigforge.layer7_evolution.alpha.draft import (
    DEATH_COLLISION_UNEXPLAINED,
    MEMORY_COLLISION_GATE_VERSION,
    DraftGateVerdict,
    DraftHypothesis,
    check_draft_against_memory,
    memory_collision_verdict,
    validate_draft_contract,
)
from sigforge.layer7_evolution.alpha.lineage import lineage_required, validate_lineage
from sigforge.layer7_evolution.alpha.memory import (
    HypothesisMemory,
    known_contexts,
    known_sources,
)

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective

G1_GATE = "v1_contract"
G2_GATE = "falsifiability"
G3_GATE = "lineage"
G4_GATE = "memory_collision"

G1_VERSION = "v1_contract_gate_v1"
G2_VERSION = "falsifiability_gate_v1"
G3_VERSION = "lineage_gate_v1"
G4_VERSION = MEMORY_COLLISION_GATE_VERSION

REASON_CONTRACT_INVALID = "CONTRACT_INVALID"
REASON_NOT_FALSIFIABLE = "NOT_FALSIFIABLE"
REASON_LINEAGE_INVALID = "LINEAGE_INVALID"
REASON_DEATH_COLLISION = DEATH_COLLISION_UNEXPLAINED

# G2 hard-rule 1: a falsifiable envelope must be wide enough to be measurable.
MIN_IC_RANGE_WIDTH = 0.01
# G2 hard-rule 2: the invalidation condition must reference a measurable term.
_MEASURABLE_TERMS = ("ic", "sample", "oos", "range", "kill ratio")


@dataclass(frozen=True)
class GateResult:
    """Outcome of running the G1-G4 chain on one draft."""

    draft_id: str
    verdicts: tuple[DraftGateVerdict, ...]
    passed: bool
    eliminated_reason: str | None = None

    def to_dict(self) -> dict:
        return {
            "draft_id": self.draft_id,
            "passed": self.passed,
            "eliminated_reason": self.eliminated_reason,
            "verdicts": [v.to_dict() for v in self.verdicts],
        }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _verdict(
    gate: str,
    gate_version: str,
    passed: bool,
    reason_code: str,
    detail: str = "",
    memory_snapshot_ref: str | None = None,
    created_at: str | None = None,
) -> DraftGateVerdict:
    return DraftGateVerdict(
        gate=gate,
        gate_version=gate_version,
        passed=passed,
        reason_code=reason_code,
        detail=detail,
        memory_snapshot_ref=memory_snapshot_ref,
        created_at=created_at or _now(),
    )


def _g1(draft: DraftHypothesis, created_at: str | None) -> DraftGateVerdict:
    contract = validate_draft_contract(draft)
    return _verdict(
        G1_GATE, G1_VERSION, contract.ok, REASON_CONTRACT_INVALID,
        detail="; ".join(contract.failed) if contract.failed else "",
        created_at=created_at,
    )


def falsifiability_failed(draft: DraftHypothesis) -> tuple[str, ...]:
    failed: list[str] = []
    rng = draft.falsifiable_ic_range
    if (
        not isinstance(rng, tuple)
        or len(rng) != 2
        or not all(isinstance(v, (int, float)) for v in rng)
        or rng[1] - rng[0] < MIN_IC_RANGE_WIDTH
    ):
        failed.append("IC_RANGE_WIDTH")
    text = draft.invalidation_condition.lower()
    if not any(term in text for term in _MEASURABLE_TERMS):
        failed.append("INVALIDATION_NOT_MEASURABLE")
    if draft.expected_direction not in VALID_DIRECTIONS:
        failed.append("INVALID_DIRECTION")
    if not lineage_required(draft.lineage).ok:
        failed.append("LINEAGE_MISSING")
    return tuple(failed)


def _g2(draft: DraftHypothesis, created_at: str | None) -> DraftGateVerdict:
    failed = falsifiability_failed(draft)
    return _verdict(
        G2_GATE, G2_VERSION, not failed, REASON_NOT_FALSIFIABLE,
        detail="; ".join(failed) if failed else "",
        created_at=created_at,
    )


def _g3(
    draft: DraftHypothesis,
    memories: list[HypothesisMemory],
    created_at: str | None,
) -> DraftGateVerdict:
    verdict = validate_lineage(
        draft.lineage,
        source=draft.source,
        context=draft.context,
        known_sources=known_sources(memories),
        known_contexts=known_contexts(memories),
    )
    return _verdict(
        G3_GATE, G3_VERSION, verdict.ok, REASON_LINEAGE_INVALID,
        detail=verdict.message if not verdict.ok else "",
        created_at=created_at,
    )


def _g4(
    draft: DraftHypothesis,
    memories: list[HypothesisMemory],
    reference_cycle: str | None,
    created_at: str | None,
) -> DraftGateVerdict:
    memory_check = check_draft_against_memory(draft, memories)
    if memory_check.allowed:
        return _verdict(
            G4_GATE, G4_VERSION, True, "",
            detail="", memory_snapshot_ref=reference_cycle, created_at=created_at,
        )
    if reference_cycle:
        return memory_collision_verdict(
            reference_cycle=reference_cycle,
            detail=memory_check.message,
            created_at=created_at,
        )
    return _verdict(
        G4_GATE, G4_VERSION, False, REASON_DEATH_COLLISION,
        detail=memory_check.message, created_at=created_at,
    )


def run_machine_gates(
    draft: DraftHypothesis,
    *,
    directive: "ResearchDirective",
    memories: list[HypothesisMemory],
    reference_cycle: str | None = None,
    created_at: str | None = None,
) -> GateResult:
    """Run G1 -> G2 -> G3 -> G4 on one draft (short-circuit on first failure).

    reference_cycle defaults to the directive's anchor; G4 collision verdicts
    pin memory_snapshot_ref to it (cycle-level, no snapshot subsystem).
    """
    cycle = reference_cycle if reference_cycle is not None else directive.reference_cycle
    verdicts: list[DraftGateVerdict] = []
    verdicts.append(_g1(draft, created_at))
    if not verdicts[-1].passed:
        return GateResult(draft.draft_id, tuple(verdicts), False, REASON_CONTRACT_INVALID)
    verdicts.append(_g2(draft, created_at))
    if not verdicts[-1].passed:
        return GateResult(draft.draft_id, tuple(verdicts), False, REASON_NOT_FALSIFIABLE)
    verdicts.append(_g3(draft, memories, created_at))
    if not verdicts[-1].passed:
        return GateResult(draft.draft_id, tuple(verdicts), False, REASON_LINEAGE_INVALID)
    verdicts.append(_g4(draft, memories, cycle, created_at))
    if not verdicts[-1].passed:
        return GateResult(draft.draft_id, tuple(verdicts), False, REASON_DEATH_COLLISION)
    return GateResult(draft.draft_id, tuple(verdicts), True)
