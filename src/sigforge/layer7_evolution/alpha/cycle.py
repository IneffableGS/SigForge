"""M5 Cycle Validation (A2 v0.1 · blueprint M5 + exit standards A-D).

Structured cycle review for the human author plus tooled exit-gate
assertions (exit standard A/B/C/D, see docs/A2_Alpha_Research_Infrastructure.md #7):

- A (correlation): no unexplained repeat. A cycle-2 (source, regime) collision
  with a cycle-1 killed hypothesis must carry extends_prior (EXTENDS_PRIOR) or
  a human_override with evidence (HUMAN_OVERRIDE). Cycle 2 must demonstrably
  respond to cycle-1 Memory.
- B (reference): every cycle-2 draft's provenance (plus extends_prior) must
  reference >= 1 cycle-1 verdict (killed or passed).
- C (evidence chain): every hypothesis in both cycles has status + IC + reason.
- D (allocation): Passed Hypothesis -> Research Strategy Candidate -> Bandit
  eligible pool is queryable (layering guard: never arms).

Cycle membership is decided by the terminal lifecycle event timestamp relative
to cycle_start (mirrors cycle_digest semantics). With no cycle_start, all
hypotheses are treated as cycle 2 (degenerate single-cycle mode).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from sigforge.layer7_evolution.alpha.canonical import regimes_overlap
from sigforge.layer7_evolution.alpha.lineage import resolve_provenance_refs
from sigforge.layer7_evolution.alpha.cycle_ledger import (
    CYCLE_STATUS_ADVANCED,
    CYCLE_STATUS_BLOCKED,
    CycleEvent,
    CycleLedger,
)
from sigforge.layer7_evolution.alpha.memory import (
    HypothesisMemory,
    build_memory_view,
    cycle_digest,
    cycle_start_from_memories,
)

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
    from sigforge.layer7_evolution.alpha.loop import (
        BanditEligiblePool,
        ResearchStrategyCandidate,
    )
    from sigforge.layer7_evolution.alpha.pruning import PruningConfig
    from sigforge.layer7_evolution.ledger import EvaluationLedger

_TERMINAL_VERDICT_STATUSES = frozenset({"killed", "passed"})


@dataclass(frozen=True)
class ExitCheck:
    """One exit-gate assertion result."""

    name: str
    ok: bool
    detail: dict = field(default_factory=dict)
    violations: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "ok": self.ok,
            "detail": self.detail,
            "violations": list(self.violations),
        }


@dataclass(frozen=True)
class CycleValidationReport:
    """Aggregated cycle review + exit assertions for the human author."""

    cycle_start: str | None
    cycle1: dict
    cycle2: dict
    checks: tuple[ExitCheck, ...]
    passed: bool

    def check(self, name: str) -> ExitCheck | None:
        for check in self.checks:
            if check.name == name:
                return check
        return None

    def to_dict(self) -> dict:
        return {
            "cycle_start": self.cycle_start,
            "cycle1": self.cycle1,
            "cycle2": self.cycle2,
            "checks": [check.to_dict() for check in self.checks],
            "passed": self.passed,
        }


def split_cycles(
    memories: list[HypothesisMemory],
    cycle_start: str | None,
) -> tuple[list[HypothesisMemory], list[HypothesisMemory]]:
    """Split memories into cycle 1 / cycle 2 by terminal event timestamp.

    Cycle 2 = terminal event at/after cycle_start; cycle 1 = before. Without a
    boundary everything is cycle 2 (single-cycle degenerate mode).
    """
    if cycle_start is None:
        return [], list(memories)
    cycle1: list[HypothesisMemory] = []
    cycle2: list[HypothesisMemory] = []
    for memory in memories:
        terminal = memory.lifecycle[-1].timestamp if memory.lifecycle else None
        if terminal is not None and terminal < cycle_start:
            cycle1.append(memory)
        else:
            cycle2.append(memory)
    return cycle1, cycle2


def _approval_evidence(memory: HypothesisMemory) -> dict:
    """Creation-event evidence dict (draft_approved JSON), or {} when absent."""
    if not memory.lifecycle:
        return {}
    raw = memory.lifecycle[0].reason.evidence
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _lineage_from_evidence(evidence: dict) -> tuple[str | None, str | None, str]:
    """Structured lineage in approval evidence, or (None, None, "") when absent.

    B1 approval evidence carries lineage as a ResearchLineage dict. A2-era
    evidence has no lineage field; callers fall back to the flat
    extends_prior / human_override fields (I5: old-evidence semantics kept).
    """
    lineage = evidence.get("lineage")
    if not isinstance(lineage, dict):
        return None, None, ""
    return (
        str(lineage.get("basis") or ""),
        lineage.get("ref_hypothesis_id"),
        str(lineage.get("evidence") or ""),
    )


def check_exit_a(
    cycle1: list[HypothesisMemory],
    cycle2: list[HypothesisMemory],
) -> ExitCheck:
    """A: cycle-2 (source, regime) collisions with cycle-1 killed are justified.

    Justification is read from the research lineage (I5): EXTENDS_PRIOR /
    COUNTER_HYPOTHESIS pointing at a killed hypothesis, or OVERRIDE_PRIOR with
    a human-approval basis. A2-era evidence (no lineage) falls back to the
    flat extends_prior / human_override fields with unchanged semantics.
    An unexplained collision is a repeat -> violation.
    """
    killed = [m for m in cycle1 if m.current_status == "killed"]
    collisions: list[dict] = []
    violations: list[str] = []
    for memory in cycle2:
        hypothesis = memory.hypothesis
        dead_ids = sorted(
            {
                k.hypothesis_id
                for k in killed
                if k.hypothesis.source == hypothesis.source
                and regimes_overlap(k.hypothesis.effective_regime, hypothesis.effective_regime)
            }
        )
        if not dead_ids:
            continue
        evidence = _approval_evidence(memory)
        basis, ref_id, lineage_evidence = _lineage_from_evidence(evidence)
        if basis is not None:
            if basis == "EXTENDS_PRIOR" and ref_id in dead_ids:
                justification = "extends_prior"
            elif basis == "COUNTER_HYPOTHESIS" and ref_id in dead_ids:
                justification = "counter_hypothesis"
            elif basis == "OVERRIDE_PRIOR" and lineage_evidence.strip():
                justification = "human_override"
            else:
                justification = None
                violations.append(memory.hypothesis_id)
        else:
            extends = evidence.get("extends_prior")
            override = evidence.get("human_override")
            if extends in dead_ids:
                justification = "extends_prior"
            elif override:
                justification = "human_override"
            else:
                justification = None
                violations.append(memory.hypothesis_id)
        collisions.append(
            {
                "hypothesis_id": memory.hypothesis_id,
                "source": hypothesis.source,
                "effective_regime": hypothesis.effective_regime,
                "killed_hypothesis_ids": dead_ids,
                "justification": justification,
            }
        )
    return ExitCheck(
        name="a_collision_justification",
        ok=not violations,
        detail={"collisions": collisions},
        violations=tuple(violations),
    )


def check_exit_b(
    cycle1: list[HypothesisMemory],
    cycle2: list[HypothesisMemory],
) -> ExitCheck:
    """B: every cycle-2 draft references >= 1 cycle-1 verdict via provenance.

    Vacuous pass when cycle 1 has no verdicts (B4 BC-6): an empty verdict set
    imposes no reference obligation — otherwise the first cycle advance
    (boundary=None) would flag every cycle-2 hypothesis as a violation.
    """
    verdict_ids = {
        m.hypothesis_id
        for m in cycle1
        if m.current_status in _TERMINAL_VERDICT_STATUSES
    }
    if not verdict_ids:
        return ExitCheck(
            name="b_provenance_reference",
            ok=True,
            detail={"cycle1_verdict_ids": []},
        )
    violations: list[str] = []
    for memory in cycle2:
        evidence = _approval_evidence(memory)
        if not evidence:
            # Builtin scaffolding / non-draft members (e.g. creation-only rows
            # with evidence 'initial registration') carry no cycle-2 draft
            # reference obligation - M5's duty subject is 'cycle-2 drafts'
            # (draft-approved hypotheses), not every hypothesis whose creation
            # timestamp lands after cycle_start (A2 exit audit finding).
            continue
        # ADR-0512 AD-4: read the FINAL approved provenance (structured
        # ProvenanceRef dicts; legacy hypothesis-id strings fall back).
        referenced = {
            r.hypothesis_id for r in resolve_provenance_refs(evidence)
        }
        extends = evidence.get("extends_prior")
        if extends:
            referenced.add(extends)
        # B1 lineage references (EXTENDS / COUNTER parent ids) count as
        # cycle-1 verdict references; A2-era flat fields above stay the
        # fallback for old evidence.
        _, ref_id, _ = _lineage_from_evidence(evidence)
        if ref_id:
            referenced.add(ref_id)
        if not (referenced & verdict_ids):
            violations.append(memory.hypothesis_id)
    return ExitCheck(
        name="b_provenance_reference",
        ok=not violations,
        detail={"cycle1_verdict_ids": sorted(verdict_ids)},
        violations=tuple(violations),
    )


def _participated(memory: HypothesisMemory) -> bool:
    """Hypothesis the research loop actually touched (validated or transitioned)."""
    return bool(memory.validation) or len(memory.lifecycle) > 1


def check_exit_c(
    cycle1: list[HypothesisMemory],
    cycle2: list[HypothesisMemory],
) -> ExitCheck:
    """C: complete evidence chain (status + IC + reason) for every hypothesis.

    Participants are hypotheses the loop touched (validation evidence or a
    transition beyond creation). Creation-only scaffolding is excluded so the
    gate does not fail on untouched builtins.
    """
    participants = [m for m in cycle1 + cycle2 if _participated(m)]
    violations: list[dict] = []
    for memory in participants:
        missing: list[str] = []
        terminal = memory.lifecycle[-1] if memory.lifecycle else None
        if terminal is None or not memory.current_status:
            missing.append("status")
        last = memory.validation[-1] if memory.validation else None
        if last is None or last.ic_mean is None:
            missing.append("ic")
        has_reason = bool(last and last.judgment) or bool(
            terminal and terminal.reason.primary
        )
        if not has_reason:
            missing.append("reason")
        if missing:
            violations.append({"hypothesis_id": memory.hypothesis_id, "missing": missing})
    return ExitCheck(
        name="c_evidence_chain",
        ok=not violations,
        detail={"participants": sorted(m.hypothesis_id for m in participants)},
        violations=tuple(json.dumps(v, ensure_ascii=False, sort_keys=True) for v in violations),
    )


def check_exit_d(
    candidates: list["ResearchStrategyCandidate"],
    pool: "BanditEligiblePool | None",
) -> ExitCheck:
    """D: allocation chain is queryable (never arms)."""
    from sigforge.layer7_evolution.bandit.arms import ARM_IDS

    violations: list[str] = []
    if pool is None:
        violations.append("eligible_pool_missing")
    else:
        if pool.to_dict().get("is_arms") is not False:
            violations.append("is_arms_not_false")
        if set(pool.candidate_ids) & set(ARM_IDS):
            violations.append("arm_id_collision")
        for candidate in candidates:
            if (
                candidate.verdict_status == "passed"
                and candidate.judgment == "validated"
                and pool.by_hypothesis(candidate.hypothesis_id) is None
            ):
                violations.append(f"unresolvable:{candidate.hypothesis_id}")
    return ExitCheck(
        name="d_allocation_queryable",
        ok=not violations,
        detail={
            "candidate_count": len(candidates or []),
            "pool_count": len(pool.candidate_ids) if pool else 0,
        },
        violations=tuple(violations),
    )


def run_cycle_validation(
    registry: "HypothesisRegistry",
    *,
    lifecycle_ledger: "LifecycleLedger | None" = None,
    evaluation_ledger: "EvaluationLedger | None" = None,
    pruning_config: "PruningConfig | None" = None,
    decay_provider=None,
    cycle_start: str | None = None,
) -> CycleValidationReport:
    """End-to-end cycle review + exit assertions for the human author.

    Builds the memory view, splits cycles at cycle_start, produces both cycle
    digests (passed / killed / backlog / death_reasons) and runs exit checks
    A-D. The allocation chain is queried via the M3 research loop.
    """
    memories = build_memory_view(
        registry,
        lifecycle_ledger=lifecycle_ledger,
        evaluation_ledger=evaluation_ledger,
        pruning_config=pruning_config,
        decay_provider=decay_provider,
    )
    cycle1, cycle2 = split_cycles(memories, cycle_start)

    from sigforge.layer7_evolution.alpha.loop import (
        bandit_eligible_pool,
        build_strategy_candidates,
    )

    candidates = build_strategy_candidates(memories)
    pool = bandit_eligible_pool(candidates)

    checks = (
        check_exit_a(cycle1, cycle2),
        check_exit_b(cycle1, cycle2),
        check_exit_c(cycle1, cycle2),
        check_exit_d(candidates, pool),
    )
    return CycleValidationReport(
        cycle_start=cycle_start,
        cycle1=cycle_digest(cycle1),
        cycle2=cycle_digest(cycle2),
        checks=checks,
        passed=all(check.ok for check in checks),
    )
# --- B4: cycle advance (ADR-0504 BC-1..BC-3 / BC-5 / BC-6) --------------------

CYCLE_STATUS_REJECTED = "REJECTED"


@dataclass(frozen=True)
class AdvanceOutcome:
    """One `sf alpha cycle advance` decision (ADR-0504 BC-2).

    status: ADVANCED (A pass; cursor advances) | BLOCKED (A fail; cursor
        frozen, B-E3 zero tolerance) | REJECTED (format / strict-order gate
        failed before any write).
    cycle_start: input boundary (previous ADVANCED boundary; None on the first
        cycle -> M5 single-cycle degradation, BC-5 persisted priority).
    boundary: output boundary (latest terminal event across the memory view;
        None when BLOCKED or when no terminal events exist).
    assertions: A-D check dicts (B/C/D failures are warn-only, BC-3).
    appended: whether a cycle event was appended (False for REJECTED / dry-run).
    """

    cycle_id: str
    status: str
    cycle_start: str | None
    cursor_before: str | None
    cursor_after: str | None
    report: CycleValidationReport | None
    assertions: dict
    appended: bool
    boundary: str | None = None
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "cycle_id": self.cycle_id,
            "status": self.status,
            "cycle_start": self.cycle_start,
            "boundary": self.boundary,
            "cursor_before": self.cursor_before,
            "cursor_after": self.cursor_after,
            "report": self.report.to_dict() if self.report else None,
            "assertions": self.assertions,
            "appended": self.appended,
            "reason": self.reason,
        }


def advance_cycle(
    registry: "HypothesisRegistry",
    *,
    cycle_ledger: CycleLedger,
    evaluation: "EvaluationLedger | None" = None,
    lifecycle_ledger: "LifecycleLedger | None" = None,
    cycle_id: str,
    dry_run: bool = False,
    boundary_override: str | None = None,
) -> AdvanceOutcome:
    """B4 cycle advance: strict-order gate -> A-D assertions -> append decision.

    ADR-0504 BC-2 / BC-3 / BC-5 / BC-6:
    - format (B3C-<n>) + strict monotonicity (n == cursor+1) are validated
      BEFORE any write (REJECTED); the first cycle must be B3C-1.
    - cycle_start = previous ADVANCED boundary (persisted, BC-5); None for the
      first cycle -> single-cycle degradation.
    - A is the only blocking assertion (B-E3 zero tolerance): A ok -> ADVANCED
      with boundary = cycle_start_from_memories (empty cycle -> unchanged);
      A fail -> BLOCKED (cursor never moves).
    - B/C/D failures are recorded in assertions (warn-only, never block).
    - dry_run computes the full decision with zero appends (lazy store: no
      alpha_cycle.db file is created).
    - BLOCKED reruns are unlimited (n == cursor+1 still holds); every rerun
      leaves an append-only trace. The write path is cycle_ledger.append only.
    """
    from sigforge.layer7_evolution.alpha.experiment import validate_cycle_id

    latest = cycle_ledger.latest_by_status(CYCLE_STATUS_ADVANCED)
    cursor_before = latest.cycle_id if latest else None
    try:
        n = validate_cycle_id(cycle_id)
    except ValueError as exc:
        return AdvanceOutcome(
            cycle_id=cycle_id,
            status=CYCLE_STATUS_REJECTED,
            cycle_start=None,
            cursor_before=cursor_before,
            cursor_after=cursor_before,
            report=None,
            assertions={},
            appended=False,
            reason=str(exc),
        )

    cursor_n = validate_cycle_id(cursor_before) if cursor_before else None
    if cursor_n is None:
        if n != 1:
            return AdvanceOutcome(
                cycle_id=cycle_id,
                status=CYCLE_STATUS_REJECTED,
                cycle_start=None,
                cursor_before=cursor_before,
                cursor_after=cursor_before,
                report=None,
                assertions={},
                appended=False,
                reason="first cycle must be B3C-1 (no ADVANCED event on record)",
            )
    elif n != cursor_n + 1:
        return AdvanceOutcome(
            cycle_id=cycle_id,
            status=CYCLE_STATUS_REJECTED,
            cycle_start=None,
            cursor_before=cursor_before,
            cursor_after=cursor_before,
            report=None,
            assertions={},
            appended=False,
            reason=(
                f"strict order: cursor is {cursor_before}, "
                f"expected next cycle B3C-{cursor_n + 1}"
            ),
        )

    cycle_start = latest.boundary if latest else None
    report = run_cycle_validation(
        registry,
        lifecycle_ledger=lifecycle_ledger,
        evaluation_ledger=evaluation,
        cycle_start=cycle_start,
    )
    a_check = report.check("a_collision_justification")
    status = (
        CYCLE_STATUS_ADVANCED if (a_check is not None and a_check.ok) else CYCLE_STATUS_BLOCKED
    )
    boundary: str | None = None
    if status == CYCLE_STATUS_ADVANCED:
        if boundary_override:
            # H07 OOS campaign: an explicit per-window boundary (the window's
            # last post-cutoff timestamp) becomes the ADVANCED event boundary
            # so resolve_cycle_boundaries can consume it (PERSIST-3). Default
            # (None) keeps the terminal-event derivation unchanged.
            boundary = boundary_override
        else:
            memories = build_memory_view(
                registry,
                lifecycle_ledger=lifecycle_ledger,
                evaluation_ledger=evaluation,
            )
            boundary = cycle_start_from_memories(memories)
    assertions = {check.name: check.to_dict() for check in report.checks}

    if dry_run:
        return AdvanceOutcome(
            cycle_id=cycle_id,
            status=status,
            cycle_start=cycle_start,
            boundary=boundary,
            cursor_before=cursor_before,
            cursor_after=cursor_before,
            report=report,
            assertions=assertions,
            appended=False,
        )

    cycle_ledger.append(
        CycleEvent(
            cycle_id=cycle_id,
            status=status,
            cycle_start=cycle_start,
            boundary=boundary,
            assertions=assertions,
        )
    )
    return AdvanceOutcome(
        cycle_id=cycle_id,
        status=status,
        cycle_start=cycle_start,
        boundary=boundary,
        cursor_before=cursor_before,
        cursor_after=cycle_ledger.cursor(),
        report=report,
        assertions=assertions,
        appended=True,
    )
