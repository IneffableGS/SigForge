"""B1-I10: DraftBatch + DraftQueue projection (ADR-0501 AD-5 / AD-6).

DraftBatch is an immutable grouping artifact: lifecycle state belongs to the
DraftItem, never the batch (no batch.status field is ever persisted). Batch
state is derived (OPEN if any item is still PENDING, else CLOSED). DraftQueue
is a query projection over the draft store (review_state=PENDING and all gate
verdicts passed), grouped by batch ? not new storage.

process_batch() wires G1-G4 (per draft) then G5 (batch dedup) and returns the
survivors (PENDING, all-pass verdicts) plus the eliminated items (ELIMINATED,
with the failing verdict). Machines never write to the Lifecycle Ledger.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Literal

from sigforge.layer7_evolution.alpha.dedup import dedup_eliminations
from sigforge.layer7_evolution.alpha.draft import (
    DraftHypothesis,
    ReviewState,
    apply_gate_verdicts,
    assign_batch,
    mark_reviewed,
)
from sigforge.layer7_evolution.alpha.gates import run_machine_gates

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.memory import HypothesisMemory
    from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective


@dataclass(frozen=True)
class DraftBatch:
    """Immutable grouping artifact (ADR-0501 AD-5). No status field."""

    batch_id: str
    directive_hash: str
    generated_at: str
    items: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "batch_id": self.batch_id,
            "directive_hash": self.directive_hash,
            "generated_at": self.generated_at,
            "items": list(self.items),
        }


def batch_state(
    batch: DraftBatch,
    drafts: list[DraftHypothesis],
) -> Literal["OPEN", "CLOSED"]:
    """Derived batch state: OPEN if any item is still PENDING, else CLOSED."""
    by_id = {d.draft_id: d for d in drafts}
    for draft_id in batch.items:
        draft = by_id.get(draft_id)
        if draft is not None and draft.review_state is ReviewState.PENDING:
            return "OPEN"
    return "CLOSED"


def _all_gates_passed(draft: DraftHypothesis) -> bool:
    return bool(draft.gate_verdicts) and all(v.passed for v in draft.gate_verdicts)


def queue_projection(drafts: list[DraftHypothesis]) -> list[DraftHypothesis]:
    """Human Review Queue projection (ADR-0501 AD-6): only GateStatus=PASS.

    A PENDING draft whose machine gates all passed. Ungated drafts (no
    verdicts) are not queue items ? they are legacy single-shot drafts.
    """
    return [
        d
        for d in drafts
        if d.review_state is ReviewState.PENDING and _all_gates_passed(d)
    ]


def queue_by_batch(drafts: list[DraftHypothesis]) -> dict[str, list[DraftHypothesis]]:
    """Queue items grouped by batch_id (projection, not new storage)."""
    grouped: dict[str, list[DraftHypothesis]] = {}
    for draft in queue_projection(drafts):
        grouped.setdefault(draft.batch_id, []).append(draft)
    return grouped


@dataclass(frozen=True)
class BatchProcessingResult:
    """Outcome of one batch pre-screen round (G1-G5)."""

    batch_id: str
    directive_hash: str
    survivors: tuple[DraftHypothesis, ...]
    eliminated: tuple[DraftHypothesis, ...]

    def to_dict(self) -> dict:
        return {
            "batch_id": self.batch_id,
            "directive_hash": self.directive_hash,
            "survivors": [d.to_dict() for d in self.survivors],
            "eliminated": [d.to_dict() for d in self.eliminated],
        }


def process_batch(
    drafts: list[DraftHypothesis],
    *,
    directive: "ResearchDirective",
    memories: list["HypothesisMemory"],
    batch_id: str,
    generated_at: str | None = None,
    created_at: str | None = None,
) -> BatchProcessingResult:
    """Run G1-G4 on every draft, then G5 dedup within the batch.

    Survivors keep review_state=PENDING with all-pass verdicts; eliminated
    drafts become ELIMINATED with the failing verdict + reason. All batch
    items are tagged with the batch_id (grouping lives on the item). The
    Ledger is never touched by this path.
    """
    generated_at = generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    survivors: list[DraftHypothesis] = []
    eliminated: list[DraftHypothesis] = []
    for draft in drafts:
        tagged = assign_batch(draft, batch_id)
        result = run_machine_gates(
            tagged,
            directive=directive,
            memories=memories,
            created_at=created_at,
        )
        with_verdicts = apply_gate_verdicts(tagged, result.verdicts)
        if result.passed:
            survivors.append(with_verdicts)
        else:
            eliminated.append(
                mark_reviewed(
                    with_verdicts,
                    state=ReviewState.ELIMINATED,
                    reason=result.eliminated_reason or "machine gate failed",
                )
            )

    dedup_map = dedup_eliminations(survivors, created_at=created_at)
    if dedup_map:
        kept: list[DraftHypothesis] = []
        for draft in survivors:
            verdict = dedup_map.get(draft.draft_id)
            if verdict is None:
                kept.append(draft)
            else:
                eliminated.append(
                    mark_reviewed(
                        apply_gate_verdicts(draft, (verdict,)),
                        state=ReviewState.ELIMINATED,
                        reason=verdict.reason_code,
                    )
                )
        survivors = kept

    return BatchProcessingResult(
        batch_id=batch_id,
        directive_hash=directive.directive_hash(),
        survivors=tuple(survivors),
        eliminated=tuple(eliminated),
    )
