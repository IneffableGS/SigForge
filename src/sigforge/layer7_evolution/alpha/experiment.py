# src/sigforge/layer7_evolution/alpha/experiment.py
"""B3 Automated Experimentation core (ADR-B3 v0.3).

- BE-1: the experimenter is an orchestrator over existing primitives — it adds
  no new gates and no new validation semantics.
- BE-2 / BE-3 / BE-8: ExperimentConfig is the frozen scheduling contract;
  budget stays a ResearchDirective field (research_directive.py) — no new
  storage, no budget counter persisted; round summaries are derived.
- BE-1 / F2: validate_step wraps the M1-path components (scorecard -> spec ->
  gate -> evidence -> lifecycle transitions) WITHOUT copying the
  scripts/a2_exit_gate.py harness; parity is locked by
  tests/test_experiment_validate_parity.py (B3-E5).
- BE-6 (I4): replay/resume derives state ONLY from the Lifecycle Ledger
  (through the registry projection) + DraftStore; already-processed drafts
  (V1 contract already registered) are skipped, so replays never duplicate
  writes. Rejected drafts may re-enter the queue on replay (Ledger is truth;
  DraftStore is pre-lifecycle material) — the human re-reviews.
- BE-3 / BE-4 (I6): cycle id format is ALWAYS enforced (BF-1 方案 A); cross-run
  monotonicity is advisory (warning, never blocks); frequency / concurrency
  gates are pure and reject BEFORE any write.
- W2 (ADR-0501): this module NEVER calls approve_draft — approval is the
  human's channel (draft.py), injected into run_round via approval_callback.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Callable

from sigforge.layer7_evolution.alpha.batch import process_batch
from sigforge.layer7_evolution.alpha.draft import DraftStore
from sigforge.layer7_evolution.alpha.governance import evaluate_hypothesis_gate
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    build_memory_view,
    cycle_digest,
    cycle_start_from_memories,
    record_validation_evidence,
)
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.alpha.research_agent import generate_drafts
from sigforge.layer7_evolution.alpha.scorecard import build_scorecard
from sigforge.layer7_evolution.alpha.spec import SourceSpec, ValidationSpec
from sigforge.layer7_evolution.alpha.validation_runner import (
    can_auto_validate,
    canonical_source_identity,
    resolve_auto_validation_source,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.draft import DraftDecision, DraftHypothesis
    from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis
    from sigforge.layer7_evolution.alpha.memory import HypothesisMemory
    from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective
    from sigforge.layer7_evolution.alpha.validation_runner import ValidationRun

# Killed-reason mapping (ADR-B3 v0.3 评审点①; orderbook_alpha.py precedent):
# sample-class failures -> SAMPLE_INSUFFICIENT; everything else -> IC_BELOW_RANGE.
_SAMPLE_CLASS_CHECKS = frozenset({"sample_n", "sample_quality"})

# Cycle id format (BE-4): operator-declared B3C-<n>, always enforced.
_CYCLE_RE = re.compile(r"^B3C-(\d+)$")


@dataclass(frozen=True)
class ExperimentConfig:
    """Frozen scheduling contract for the B3 experimenter (ADR-B3 BE-3).

    min_interval_seconds: minimum gap between experiment runs (0 = no gate;
        deployment config overrides the default).
    max_concurrent_cycles: frozen at 1 (serial); >1 requires cycle-isolation
        semantics owned by B4.
    max_rounds: manual round cap per run (default 1 = single round).
    """

    min_interval_seconds: float = 0.0
    max_concurrent_cycles: int = 1
    max_rounds: int = 1

    def __post_init__(self) -> None:
        if self.min_interval_seconds < 0:
            raise ValueError("min_interval_seconds must be >= 0")
        if self.max_concurrent_cycles != 1:
            raise ValueError(
                "max_concurrent_cycles is frozen at 1 (serial); >1 needs B4 cycle isolation"
            )
        if self.max_rounds < 1:
            raise ValueError("max_rounds must be >= 1")


def _killed_reason(failed_checks: list[str]) -> str:
    if any(check in _SAMPLE_CLASS_CHECKS for check in failed_checks):
        return "SAMPLE_INSUFFICIENT"
    return "IC_BELOW_RANGE"


def validate_step(
    registry: HypothesisRegistry,
    evaluation: EvaluationLedger,
    hypothesis_id: str,
    *,
    ics: list[float],
    window_returns: list[float],
    is_oos: str = "OOS",
) -> dict:
    """One M1-path validation step: scorecard -> spec -> gate -> evidence -> lifecycle.

    Transition semantics mirror scripts/a2_exit_gate.validate() for passed /
    killed verdicts (validating start -> passed | killed); a backlog verdict
    records evidence and keeps the hypothesis in validating (no terminal
    event). Parity with the a2 harness is locked by tests
    (test_experiment_validate_parity.py, B3-E5).
    """
    hypothesis = registry.get(hypothesis_id)
    if hypothesis is None:
        raise RuntimeError(f"hypothesis {hypothesis_id} not registered")
    spec = ValidationSpec(
        hypothesis=hypothesis,
        source_spec=SourceSpec.for_factor(hypothesis.source),
        policy=ValidationPolicy(),
    )
    card = build_scorecard(
        hypothesis_id=hypothesis_id, ics=ics, window_returns=window_returns, is_oos=is_oos
    )
    verdict = evaluate_hypothesis_gate(card, spec)
    evidence = ValidationEvidence.from_validation(
        hypothesis=hypothesis, card=card, verdict=verdict, spec=spec
    )
    record_validation_evidence(evaluation, evidence, trace_id=f"val-{hypothesis_id}")

    registry.update_status(
        hypothesis_id,
        "validating",
        reason_primary="SAMPLE_INSUFFICIENT",
        evidence="validation started",
    )
    terminal_reason: str | None = None
    if verdict.status == "passed":
        registry.update_status(
            hypothesis_id,
            "passed",
            reason_primary="GATE_PASSED",
            evidence="gate verdict=passed",
        )
        terminal_reason = "GATE_PASSED"
    elif verdict.status == "killed":
        reason = _killed_reason(verdict.failed_checks)
        registry.update_status(
            hypothesis_id,
            "killed",
            reason_primary=reason,
            evidence="gate verdict=killed",
        )
        terminal_reason = reason

    return {
        "hypothesis_id": hypothesis_id,
        "gate_status": verdict.status,
        "judgment": verdict.judgment,
        "ic_mean": card.ic_mean,
        "normalized_ic_mean": evidence.normalized_ic_mean,
        "sample_n": card.sample_n,
        "status_after": registry.get(hypothesis_id).status,  # type: ignore[union-attr]
        "reason_primary": terminal_reason,
    }


@dataclass(frozen=True)
class RoundResult:
    """One experiment round's derived outcome (BE-2: derived accounting, no persistence)."""

    cycle_id: str
    round_index: int
    batch_id: str
    generated: int
    filtered: int
    skipped: int
    queued: int
    eliminated_reasons: dict[str, int]
    queue_ids: tuple[str, ...]
    approved_ids: tuple[str, ...]
    validated_ids: tuple[str, ...]
    digest: dict
    snapshot_total: int = 0
    auto_validated: int = 0
    deferred: int = 0
    unsupported: int = 0
    guardrail_skipped: int = 0
    hook_errors: tuple[tuple[str, str], ...] = ()
    per_candidate: tuple[dict, ...] = ()

    def to_dict(self) -> dict:
        return {
            "cycle_id": self.cycle_id,
            "round_index": self.round_index,
            "batch_id": self.batch_id,
            "generated": self.generated,
            "filtered": self.filtered,
            "skipped": self.skipped,
            "queued": self.queued,
            "eliminated_reasons": dict(self.eliminated_reasons),
            "queue_ids": list(self.queue_ids),
            "approved_ids": list(self.approved_ids),
            "validated_ids": list(self.validated_ids),
            "digest": dict(self.digest),
            "snapshot_total": self.snapshot_total,
            "auto_validated": self.auto_validated,
            "deferred": self.deferred,
            "unsupported": self.unsupported,
            "guardrail_skipped": self.guardrail_skipped,
            "hook_errors": list(self.hook_errors),
            "per_candidate": [dict(c) for c in self.per_candidate],
        }


def _batch_id(cycle_id: str, round_index: int, directive: "ResearchDirective", seed: int | None) -> str:
    return f"B3-{cycle_id}-R{round_index}-{directive.directive_hash()[:8]}-{seed}"


def _aggregate_reasons(eliminated: tuple["DraftHypothesis", ...]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for draft in eliminated:
        code = draft.review_reason or "ELIMINATED"
        counts[code] = counts.get(code, 0) + 1
    return counts


@dataclass(frozen=True)
class _SnapshotPlan:
    """Round-start frozen candidate snapshot (ADR-0507 AD-3 / B2/B3).

    candidates: eligible backlog hypotheses (guardrail ok + factor source),
    frozen and deterministically sorted by hypothesis_id. counts buckets the
    excluded backlog hypotheses (deferred / unsupported / guardrail_skipped).
    total = candidates + all skip buckets.
    """

    candidates: tuple["AlphaHypothesis", ...]
    counts: dict[str, int]
    total: int = 0

    def __post_init__(self) -> None:
        if self.total == 0:
            object.__setattr__(
                self, "total", len(self.candidates) + sum(self.counts.values())
            )


def _snapshot_plan(registry: HypothesisRegistry) -> _SnapshotPlan:
    """Build the frozen round-start candidate snapshot (pure, zero writes).

    Deterministic ordering (hypothesis_id) keeps candidate order, statistics
    and validation order stable across identical inputs. Skips (guardrail /
    deferred / unsupported) are counted, never written and never kill.
    """
    candidates: list["AlphaHypothesis"] = []
    counts = {"deferred": 0, "unsupported": 0, "guardrail_skipped": 0}
    for hypothesis in registry.all():
        if hypothesis.status != "backlog":
            continue
        ok, _reason = can_auto_validate(
            effective_regime=hypothesis.effective_regime,
            current_status=hypothesis.status,
        )
        if not ok:
            counts["guardrail_skipped"] += 1
            continue
        spec, reason = resolve_auto_validation_source(hypothesis)
        if spec is None:
            if reason == "signal_auto_validation_deferred":
                counts["deferred"] += 1
            else:
                counts["unsupported"] += 1
            continue
        candidates.append(hypothesis)
    candidates.sort(key=lambda h: h.hypothesis_id)
    return _SnapshotPlan(candidates=tuple(candidates), counts=counts)


def _contract_exists(draft: "DraftHypothesis", registry: HypothesisRegistry) -> bool:
    """True when a registered hypothesis already carries the exact V1 contract.

    Ledger-derived (the registry is a projection of the Lifecycle Ledger), so
    replay/resume can skip already-processed drafts with zero new storage.
    Mirrors approve_draft's contract fields; falsifiable_ic_range None maps to
    the same default approve_draft uses.
    """
    draft_range = draft.falsifiable_ic_range or (0.0, 0.0)
    draft_identity = canonical_source_identity(draft.source_type, draft.source)
    if draft_identity is None:
        # contract/source conflict (C1) never matches an existing contract
        return False
    for hypothesis in registry.all():
        hypothesis_identity = canonical_source_identity(
            hypothesis.source_type, hypothesis.source
        )
        if (
            hypothesis_identity is not None
            and hypothesis_identity == draft_identity
            and hypothesis.expected_direction == draft.expected_direction
            and hypothesis.effective_regime == draft.effective_regime
            and hypothesis.falsifiable_ic_range == draft_range
            and hypothesis.invalidation_condition == draft.invalidation_condition
        ):
            return True
    return False


def _generate_batch(
    directive: "ResearchDirective",
    registry: HypothesisRegistry,
    evaluation: EvaluationLedger | None,
    cycle_id: str,
    round_index: int,
    seed: int | None,
) -> tuple:
    """Shared pure generate + pre-screen step (no persistence, no validation).

    Used by run_round (persists + approves + validates) and
    simulate_experiment (--dry-run, zero writes). Memory injection, candidate
    generation, G1-G5 pre-screen and the replay/resume contract-skip all live
    here — one implementation, never copied.
    """
    memories = build_memory_view(registry, evaluation_ledger=evaluation)
    drafts = asyncio.run(
        generate_drafts(directive, memories=memories, seed=seed, use_llm=False)
    )
    batch_id = _batch_id(cycle_id, round_index, directive, seed)
    result = process_batch(
        drafts, directive=directive, memories=memories, batch_id=batch_id
    )
    survivors = [d for d in result.survivors if not _contract_exists(d, registry)]
    eliminated = [d for d in result.eliminated if not _contract_exists(d, registry)]
    skipped = len(result.survivors) + len(result.eliminated) - len(survivors) - len(eliminated)
    return memories, drafts, batch_id, survivors, eliminated, skipped

def run_round(
    *,
    directive: "ResearchDirective",
    registry: HypothesisRegistry,
    evaluation: EvaluationLedger,
    config: ExperimentConfig,
    store: DraftStore,
    cycle_id: str = "B3C-1",
    round_index: int = 1,
    seed: int | None = None,
    approval_callback: "Callable[['DraftHypothesis'], 'DraftDecision'] | None" = None,
    ics_provider: "Callable[[str], list[float]] | None" = None,
    window_returns: "list[float] | None" = None,
    validate_hook: "Callable[['AlphaHypothesis'], 'ValidationRun'] | None" = None,
) -> RoundResult:
    """Run one experiment round: generate -> G1-G5 -> queue -> (approve -> validate).

    W2 (ADR-0501): this function never calls approve_draft. When
    approval_callback is provided it is the HUMAN's approval channel (the
    caller simulates or represents the reviewer); machine automation stops at
    the queue otherwise. Auto-validation only touches hypotheses the callback
    approved, and requires ics_provider + window_returns. Round index is
    bounded by config.max_rounds (rejected before any write). Drafts whose V1
    contract is already a registered hypothesis are skipped on replay/resume
    (BE-6) — not re-saved, not re-approved, not re-validated.
    """
    if round_index < 1 or round_index > config.max_rounds:
        raise ValueError(
            f"round_index {round_index} out of range for max_rounds={config.max_rounds}"
        )
    if approval_callback is not None and (ics_provider is None or window_returns is None):
        raise ValueError("approval_callback requires ics_provider and window_returns")

    # Round-start frozen candidate snapshot (ADR-0507 AD-3): built BEFORE
    # generation; eligible backlog hypotheses only; each candidate validated at
    # most once this round; skips (deferred / unsupported / guardrail) are
    # counted, never written, never kill (B2/B3/B4).
    plan = _snapshot_plan(registry)
    approved_ids: list[str] = []
    validated_ids: list[str] = []
    auto_validated_ids: list[str] = []
    per_candidate: list[dict] = []
    hook_errors: dict[str, str] = {}
    if validate_hook is not None:
        for hypothesis in plan.candidates:
            try:
                run = validate_hook(hypothesis)
            except Exception as exc:  # B1: hook_error isolated per candidate
                hook_errors[hypothesis.hypothesis_id] = f"{type(exc).__name__}: {exc}"
                per_candidate.append(
                    {
                        "hypothesis_id": hypothesis.hypothesis_id,
                        "gate_status": "skipped",
                        "skipped_reason": "hook_error",
                    }
                )
                continue
            per_candidate.append(run.to_dict())
            if run.gate_status != "skipped":
                # auto_validated counts verdict-producing runs only (skips stay
                # visible in per_candidate); B6 conservation holds when every
                # executed candidate yields a terminal verdict.
                auto_validated_ids.append(hypothesis.hypothesis_id)
                validated_ids.append(hypothesis.hypothesis_id)

    _memories, drafts, batch_id, survivors, eliminated, skipped = _generate_batch(
        directive, registry, evaluation, cycle_id, round_index, seed
    )
    for draft in (*survivors, *eliminated):
        store.save(draft)

    if approval_callback is not None:
        for draft in survivors:
            decision = approval_callback(draft)
            if decision.action == "approved" and decision.hypothesis_id:
                approved_ids.append(decision.hypothesis_id)
        if validate_hook is None:
            # Legacy deprecated path (B7): in-round validation via validate_step.
            for hypothesis_id in approved_ids:
                validate_step(
                    registry,
                    evaluation,
                    hypothesis_id,
                    ics=ics_provider(hypothesis_id),
                    window_returns=window_returns,
                )
                validated_ids.append(hypothesis_id)

    final_memories = build_memory_view(registry, evaluation_ledger=evaluation)
    return RoundResult(
        cycle_id=cycle_id,
        round_index=round_index,
        batch_id=batch_id,
        generated=len(drafts),
        filtered=len(eliminated),
        skipped=skipped,
        queued=len(survivors),
        eliminated_reasons=_aggregate_reasons(tuple(eliminated)),
        queue_ids=tuple(d.draft_id for d in survivors),
        approved_ids=tuple(approved_ids),
        validated_ids=tuple(validated_ids),
        # cycle_start = last terminal event BEFORE this round (boundary), so the
        # digest counts this round's outcomes and excludes prior-cycle history.
        digest=cycle_digest(
            final_memories, cycle_start=cycle_start_from_memories(_memories)
        ),
        snapshot_total=plan.total,
        auto_validated=len(auto_validated_ids),
        deferred=plan.counts["deferred"],
        unsupported=plan.counts["unsupported"],
        guardrail_skipped=plan.counts["guardrail_skipped"],
        hook_errors=tuple(hook_errors.items()),
        per_candidate=tuple(per_candidate),
    )


def resume_state(registry: HypothesisRegistry, store: DraftStore) -> dict:
    """Derived experiment resume view (BE-6): Ledger (via registry) + DraftStore only.

    Never reads run memory. approved = registered hypotheses; terminal =
    passed/killed; validating = in-flight; pending_queue = PENDING drafts.
    """
    approved = sorted(h.hypothesis_id for h in registry.all())
    terminal = sorted(h.hypothesis_id for h in registry.all() if h.status in ("passed", "killed"))
    validating = sorted(h.hypothesis_id for h in registry.all() if h.status == "validating")
    pending_queue = tuple(
        d.draft_id for d in store.all() if d.review_state.value == "pending"
    )
    return {
        "approved": approved,
        "terminal": terminal,
        "validating": validating,
        "pending_queue": pending_queue,
    }


def validate_cycle_id(cycle_id: str) -> int:
    """Cycle id format check (BE-4): B3C-<n> with n a positive integer.

    ALWAYS enforced (hard); returns n on success, raises ValueError otherwise.
    """
    match = _CYCLE_RE.match(cycle_id)
    if match is None:
        raise ValueError(f"cycle_id must match B3C-<n>, got {cycle_id!r}")
    n = int(match.group(1))
    if n < 1:
        raise ValueError(f"cycle_id must be B3C-<n> with n >= 1, got {cycle_id!r}")
    return n


def check_cycle_monotonic(cycle_id: str, *, floor_n: int | None = None) -> str | None:
    """Advisory monotonicity (BE-4 / BF-1 方案 A): NEVER blocks.

    Returns a warning when declared n <= operator-provided floor_n; the global
    cycle cursor is owned by B4, so B3 only warns. Format is always validated.
    """
    n = validate_cycle_id(cycle_id)
    if floor_n is not None and n <= floor_n:
        return (
            f"cycle {cycle_id} is not greater than reference floor B3C-{floor_n}; "
            "cross-run monotonicity is operator-governed (global cycle cursor is B4)"
        )
    return None


def _iso_to_dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


@dataclass(frozen=True)
class ScheduleVerdict:
    """Outcome of the frequency / concurrency gates (BE-3). Pure; no side effects."""

    passed: bool
    reason: str | None = None

    def to_dict(self) -> dict:
        return {"passed": self.passed, "reason": self.reason}


def evaluate_schedule(
    config: ExperimentConfig,
    *,
    active_runs: int = 0,
    last_run_at: str | None = None,
    now: str | None = None,
) -> ScheduleVerdict:
    """Frequency / concurrency gates (BE-3, I6). Zero side effects.

    - concurrency: active_runs >= config.max_concurrent_cycles (frozen at 1)
      -> reject.
    - frequency: now - last_run_at < min_interval_seconds -> reject.
    """
    if active_runs >= config.max_concurrent_cycles:
        return ScheduleVerdict(
            False, f"concurrency limit: {active_runs} active runs"
        )
    if config.min_interval_seconds > 0 and last_run_at is not None:
        now_dt = _iso_to_dt(now or datetime.now(timezone.utc).isoformat())
        gap = (now_dt - _iso_to_dt(last_run_at)).total_seconds()
        if gap < config.min_interval_seconds:
            return ScheduleVerdict(
                False, f"frequency limit: {gap:.1f}s < {config.min_interval_seconds}s"
            )
    return ScheduleVerdict(True)


@dataclass(frozen=True)
class ExperimentResult:
    """Outcome of one experiment run (schedule verdict + rounds + advisory warnings)."""

    cycle_id: str
    schedule: dict
    rounds: tuple[RoundResult, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "cycle_id": self.cycle_id,
            "schedule": dict(self.schedule),
            "warnings": list(self.warnings),
            "rounds": [r.to_dict() for r in self.rounds],
        }


def run_experiment(
    *,
    directive: "ResearchDirective",
    registry: HypothesisRegistry,
    evaluation: EvaluationLedger,
    config: ExperimentConfig,
    store: DraftStore,
    cycle_id: str,
    seed: int | None = None,
    approval_callback: "Callable[['DraftHypothesis'], 'DraftDecision'] | None" = None,
    ics_provider: "Callable[[str], list[float]] | None" = None,
    window_returns: "list[float] | None" = None,
    validate_hook: "Callable[['AlphaHypothesis'], 'ValidationRun'] | None" = None,
    active_runs: int = 0,
    last_run_at: str | None = None,
    now: str | None = None,
    cycle_floor: int | None = None,
) -> ExperimentResult:
    """Multi-round experiment entry point with gates (BE-3 / BE-4, I6).

    Cycle id format is enforced before anything else. The schedule gate
    (frequency / concurrency) rejects BEFORE any write — zero side effects.
    Rounds loop up to config.max_rounds; cycle_floor drives the advisory
    monotonicity warning (operator-provided reference, BF-1 方案 A).
    """
    validate_cycle_id(cycle_id)
    schedule = evaluate_schedule(
        config, active_runs=active_runs, last_run_at=last_run_at, now=now
    )
    warnings: list[str] = []
    advisory = check_cycle_monotonic(cycle_id, floor_n=cycle_floor)
    if advisory is not None:
        warnings.append(advisory)
    if not schedule.passed:
        return ExperimentResult(
            cycle_id=cycle_id,
            schedule=schedule.to_dict(),
            rounds=(),
            warnings=tuple(warnings),
        )

    rounds: list[RoundResult] = []
    for round_index in range(1, config.max_rounds + 1):
        rounds.append(
            run_round(
                directive=directive,
                registry=registry,
                evaluation=evaluation,
                config=config,
                store=store,
                cycle_id=cycle_id,
                round_index=round_index,
                seed=seed,
                approval_callback=approval_callback,
                ics_provider=ics_provider,
                window_returns=window_returns,
                validate_hook=validate_hook,
            )
        )
    return ExperimentResult(
        cycle_id=cycle_id,
        schedule=schedule.to_dict(),
        rounds=tuple(rounds),
        warnings=tuple(warnings),
    )


def simulate_experiment(
    *,
    directive: "ResearchDirective",
    registry: HypothesisRegistry,
    config: ExperimentConfig,
    cycle_id: str,
    seed: int | None = None,
    evaluation: EvaluationLedger | None = None,
    active_runs: int = 0,
    last_run_at: str | None = None,
    now: str | None = None,
    cycle_floor: int | None = None,
) -> ExperimentResult:
    """Read-only scheduling simulation (BE-6 --dry-run): ZERO writes.

    Same gates + generation/pre-screen preview as run_experiment, but nothing
    is persisted (no DraftStore save, no approval, no validation, no Ledger /
    EvaluationLedger writes). Dry-run callers must pass evaluation=None to
    avoid creating an EvaluationLedger file.
    """
    validate_cycle_id(cycle_id)
    schedule = evaluate_schedule(
        config, active_runs=active_runs, last_run_at=last_run_at, now=now
    )
    warnings: list[str] = []
    advisory = check_cycle_monotonic(cycle_id, floor_n=cycle_floor)
    if advisory is not None:
        warnings.append(advisory)
    if not schedule.passed:
        return ExperimentResult(
            cycle_id=cycle_id,
            schedule=schedule.to_dict(),
            rounds=(),
            warnings=tuple(warnings),
        )

    rounds: list[RoundResult] = []
    # Dry-run snapshot PLAN mode (ADR-0507 B5): candidates + resolution +
    # skip preview only; validate_hook is never called, no measurement, zero
    # writes (evaluation=None guarantees no EvaluationLedger file is created).
    plan = _snapshot_plan(registry)
    for round_index in range(1, config.max_rounds + 1):
        _memories, drafts, batch_id, survivors, eliminated, skipped = _generate_batch(
            directive, registry, evaluation, cycle_id, round_index, seed
        )
        final_memories = build_memory_view(registry, evaluation_ledger=evaluation)
        rounds.append(
            RoundResult(
                cycle_id=cycle_id,
                round_index=round_index,
                batch_id=batch_id,
                generated=len(drafts),
                filtered=len(eliminated),
                skipped=skipped,
                queued=len(survivors),
                eliminated_reasons=_aggregate_reasons(tuple(eliminated)),
                queue_ids=tuple(d.draft_id for d in survivors),
                approved_ids=(),
                validated_ids=(),
                digest=cycle_digest(
                    final_memories, cycle_start=cycle_start_from_memories(_memories)
                ),
                snapshot_total=plan.total,
                auto_validated=0,
                deferred=plan.counts["deferred"],
                unsupported=plan.counts["unsupported"],
                guardrail_skipped=plan.counts["guardrail_skipped"],
                per_candidate=tuple(
                    {
                        "hypothesis_id": h.hypothesis_id,
                        "gate_status": "planned",
                        "skipped_reason": "",
                    }
                    for h in plan.candidates
                ),
            )
        )
    return ExperimentResult(
        cycle_id=cycle_id,
        schedule=schedule.to_dict(),
        rounds=tuple(rounds),
        warnings=tuple(warnings),
    )
