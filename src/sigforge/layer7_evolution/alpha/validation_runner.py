"""EP1 Phase 1 - production wiring harness for the factor path.

Wires the generic IC measurement bridge (``measure_ic_series``, factor branch)
into the validation chain:

    SourceSpec -> measure (factor panel) -> scorecard -> spec gate -> evidence
    -> lifecycle transition

Validation-engine components (build_scorecard / evaluate_hypothesis_gate /
record_validation_evidence / registry transitions) are REUSED unchanged
(ADR-EP1 + B1-B5 zero-change freeze). This module adds only the measurement
adapter and the Phase-1 guardrails.

Phase-1 guardrails (docs/audit/migration-impact-ep1-production-wiring.md D2-B):
- Factor hypotheses with effective_regime != "all" are NOT auto-validated
  (the factor panel has no regime slicing yet) - skipped, no writes.
- Hypotheses already in a terminal state (passed / killed) are not re-validated
  by default (allow_terminal_revalidation=False) - skipped, no writes, avoiding
  terminal-state churn under continuous validation.
- No IC points measured -> skipped, no writes (backlog protection).

Two entry points:
- run_validation: measure + gate + evidence + lifecycle in one call (Phase-1
  harness entry; also the future CLI / scheduler primitive).
- provider_for: PURE measurement provider satisfying experiment.run_round's
  ics_provider contract (Callable[[str], list[float]]); run_round owns the
  validation step, so the provider never writes.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Literal

from sigforge.layer7_evolution.alpha.governance import evaluate_hypothesis_gate
from sigforge.layer7_evolution.alpha.measure import measure_ic_series
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.alpha.scorecard import build_scorecard
from sigforge.layer7_evolution.alpha.spec import SourceSpec, ValidationSpec

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
    from sigforge.layer7_evolution.ledger import EvaluationLedger

_TERMINAL_STATUSES = frozenset({"passed", "killed"})

# Killed-reason mapping shared with experiment.py (B3 parity): sample-class
# failures -> SAMPLE_INSUFFICIENT; everything else -> IC_BELOW_RANGE.
_SAMPLE_CLASS_CHECKS = frozenset({"sample_n", "sample_quality"})


@dataclass(frozen=True)
class ValidationRun:
    """Outcome of one production-wiring validation attempt.

    skipped_reason is non-empty when the run did NOT touch any store
    (guardrail rejection or no measured IC points).
    """

    hypothesis_id: str
    measured: int
    gate_status: Literal["passed", "killed", "backlog", "skipped"]
    judgment: str | None
    ic_mean: float | None
    normalized_ic_mean: float | None
    sample_n: int
    status_after: str | None
    reason_primary: str | None
    skipped_reason: str = ""

    def to_dict(self) -> dict:
        return {
            "hypothesis_id": self.hypothesis_id,
            "measured": self.measured,
            "gate_status": self.gate_status,
            "judgment": self.judgment,
            "ic_mean": self.ic_mean,
            "normalized_ic_mean": self.normalized_ic_mean,
            "sample_n": self.sample_n,
            "status_after": self.status_after,
            "reason_primary": self.reason_primary,
            "skipped_reason": self.skipped_reason,
        }


def _killed_reason(failed_checks: list[str]) -> str:
    if any(check in _SAMPLE_CLASS_CHECKS for check in failed_checks):
        return "SAMPLE_INSUFFICIENT"
    return "IC_BELOW_RANGE"


def build_ics(
    source_spec: SourceSpec,
    *,
    factor_store,
    exchange: str = "binance",
) -> list[float]:
    """Measure an IC series for a factor SourceSpec via the generic bridge.

    Returns [] when no IC points could be measured (insufficient data).
    """
    points = measure_ic_series(source_spec, factor_store=factor_store, exchange=exchange)
    return [p.ic for p in points]


def can_auto_validate(
    *,
    effective_regime: str,
    current_status: str,
    allow_terminal_revalidation: bool = False,
) -> tuple[bool, str]:
    """Phase-1 guardrails. Returns (ok, skip_reason)."""
    if current_status in _TERMINAL_STATUSES and not allow_terminal_revalidation:
        return False, "already_terminal"
    if effective_regime != "all":
        return False, "regime_slicing_not_supported_phase1"
    return True, ""


def run_validation(
    registry: "HypothesisRegistry",
    evaluation: "EvaluationLedger",
    *,
    hypothesis_id: str,
    source_spec: SourceSpec,
    factor_store,
    window_returns: list[float] | None = None,
    exchange: str = "binance",
    trace_id: str = "",
    is_oos: str = "OOS",
    allow_terminal_revalidation: bool = False,
) -> ValidationRun:
    """One production-wiring validation run (measure -> gate -> evidence -> state).

    Only effective_regime == "all" factor hypotheses are validated in Phase 1
    (regime slicing lands in Phase 2). Writes mirror experiment.validate_step:
    backlog verdicts record evidence and move the hypothesis to validating;
    passed / killed additionally append a terminal lifecycle event.
    """
    hypothesis = registry.get(hypothesis_id)
    if hypothesis is None:
        raise RuntimeError(f"hypothesis {hypothesis_id} not registered")
    ok, skip_reason = can_auto_validate(
        effective_regime=hypothesis.effective_regime,
        current_status=hypothesis.status,
        allow_terminal_revalidation=allow_terminal_revalidation,
    )
    if not ok:
        return ValidationRun(
            hypothesis_id=hypothesis_id, measured=0, gate_status="skipped",
            judgment=None, ic_mean=None, normalized_ic_mean=None, sample_n=0,
            status_after=hypothesis.status, reason_primary=None,
            skipped_reason=skip_reason,
        )
    ics = build_ics(source_spec, factor_store=factor_store, exchange=exchange)
    if not ics:
        return ValidationRun(
            hypothesis_id=hypothesis_id, measured=0, gate_status="skipped",
            judgment=None, ic_mean=None, normalized_ic_mean=None, sample_n=0,
            status_after=hypothesis.status, reason_primary=None,
            skipped_reason="no_ic_points",
        )
    spec = ValidationSpec(
        hypothesis=hypothesis, source_spec=source_spec, policy=ValidationPolicy()
    )
    card = build_scorecard(
        hypothesis_id=hypothesis_id,
        ics=ics,
        window_returns=window_returns or [],
        is_oos=is_oos,
    )
    verdict = evaluate_hypothesis_gate(card, spec)
    evidence = ValidationEvidence.from_validation(
        hypothesis=hypothesis, card=card, verdict=verdict, spec=spec
    )
    record_validation_evidence(
        evaluation, evidence, trace_id=trace_id or f"val-{hypothesis_id}",
        regime=hypothesis.effective_regime,
    )

    registry.update_status(
        hypothesis_id, "validating", reason_primary="SAMPLE_INSUFFICIENT",
        evidence="validation started",
    )
    reason_primary: str | None = None
    if verdict.status == "passed":
        registry.update_status(
            hypothesis_id, "passed", reason_primary="GATE_PASSED",
            evidence="gate verdict=passed",
        )
        reason_primary = "GATE_PASSED"
    elif verdict.status == "killed":
        reason = _killed_reason(verdict.failed_checks)
        registry.update_status(
            hypothesis_id, "killed", reason_primary=reason,
            evidence="gate verdict=killed",
        )
        reason_primary = reason
    after = registry.get(hypothesis_id)
    return ValidationRun(
        hypothesis_id=hypothesis_id,
        measured=len(ics),
        gate_status=verdict.status,
        judgment=verdict.judgment,
        ic_mean=card.ic_mean,
        normalized_ic_mean=evidence.normalized_ic_mean,
        sample_n=card.sample_n,
        status_after=after.status if after else None,
        reason_primary=reason_primary,
    )


def provider_for(
    registry: "HypothesisRegistry",
    factor_store,
    *,
    exchange: str = "binance",
) -> Callable[[str], list[float]]:
    """Return a PURE measurement ics_provider for experiment.run_round.

    Contract: Callable[[str], list[float]] - hypothesis_id -> IC series.
    Measurement only, zero writes: run_round owns the validation step, so the
    provider never appends evidence or lifecycle events.
    """
    def provider(hypothesis_id: str) -> list[float]:
        hypothesis = registry.get(hypothesis_id)
        if hypothesis is None:
            raise RuntimeError(f"hypothesis {hypothesis_id} not registered")
        return build_ics(
            SourceSpec.for_factor(hypothesis.source),
            factor_store=factor_store,
            exchange=exchange,
        )

    return provider