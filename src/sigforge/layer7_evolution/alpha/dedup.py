"""Batch-internal dedup gate G5 (ADR-0501 AD-8).

Data layer = claim-key hash (source + expected_direction + regime|context). The
falsifiable envelope (ic_range / invalidation_condition) is deliberately NOT
in the claim key: envelope differences are CONDITIONING / EXTENDS_PRIOR
material, not new claims.

Forecast layer = lineage collision: EXTENDS_PRIOR / COUNTER_HYPOTHESIS drafts against the
same parent with the same modification are duplicates.

Within a batch, the first occurrence is kept; later duplicates are ELIMINATED
(DEDUP_STRUCTURAL / DEDUP_LINEAGE). No embedding / semantic similarity is used
(semantic dedup is B2 Knowledge Graph scope).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sigforge.layer7_evolution.alpha.canonical import content_hash
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, DraftGateVerdict
from sigforge.layer7_evolution.alpha.lineage import LineageBasis

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective

G5_GATE = "dedup"
G5_VERSION = "dedup_gate_v1"
REASON_DEDUP_STRUCTURAL = "DEDUP_STRUCTURAL"
REASON_DEDUP_LINEAGE = "DEDUP_LINEAGE"


def claim_key(draft: DraftHypothesis) -> str:
    """Data layer claim key: source + direction + (context | regime). Envelope excluded."""
    payload = {
        "source": draft.source,
        "expected_direction": draft.expected_direction,
        "regime_or_context": draft.context or draft.effective_regime,
    }
    return content_hash(payload)


def lineage_collision_key(draft: DraftHypothesis) -> str | None:
    """Forecast layer key: same parent + same modification for EXTENDS / COUNTER.

    Returns None for lineages that do not carry a parent reference or when the
    reference is missing (the G3 gate would have rejected it already).
    """
    lineage = draft.lineage
    if lineage is None:
        return None
    if lineage.basis not in (LineageBasis.EXTENDS_PRIOR, LineageBasis.COUNTER_HYPOTHESIS):
        return None
    if not lineage.ref_hypothesis_id:
        return None
    payload = {
        "basis": lineage.basis.value,
        "parent": lineage.ref_hypothesis_id,
        "modification": draft.context,
    }
    return content_hash(payload)


def dedup_verdict(
    draft: DraftHypothesis,
    *,
    reason_code: str,
    detail: str = "",
    created_at: str | None = None,
) -> DraftGateVerdict:
    """G5 elimination verdict for one duplicate draft (ADR-0501 AD-7)."""
    return DraftGateVerdict(
        gate=G5_GATE,
        gate_version=G5_VERSION,
        passed=False,
        reason_code=reason_code,
        detail=detail,
        created_at=created_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


def dedup_eliminations(
    drafts: list[DraftHypothesis],
    *,
    created_at: str | None = None,
) -> dict[str, DraftGateVerdict]:
    """Batch-internal G5: map duplicate draft_id -> DEDUP verdict (keep first).

    data layer structural dedup takes precedence over forecast layer lineage dedup.
    """
    seen_l1: dict[str, str] = {}
    seen_l2: dict[str, str] = {}
    eliminations: dict[str, DraftGateVerdict] = {}
    for draft in drafts:
        key1 = claim_key(draft)
        if key1 in seen_l1:
            eliminations[draft.draft_id] = dedup_verdict(
                draft,
                reason_code=REASON_DEDUP_STRUCTURAL,
                detail="duplicate of " + seen_l1[key1],
                created_at=created_at,
            )
            continue
        seen_l1[key1] = draft.draft_id
        key2 = lineage_collision_key(draft)
        if key2 is not None and key2 in seen_l2:
            eliminations[draft.draft_id] = dedup_verdict(
                draft,
                reason_code=REASON_DEDUP_LINEAGE,
                detail="lineage duplicate of " + seen_l2[key2],
                created_at=created_at,
            )
            continue
        if key2 is not None:
            seen_l2[key2] = draft.draft_id
    return eliminations
