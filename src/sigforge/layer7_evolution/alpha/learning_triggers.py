"""Wave L Phase 2 - Lifecycle Trigger Seam + Revalidation/Retrain triggers.

Advisory triggers derived from ``LearningAssessment`` (Wave L Phase 1). Records
go to the EXISTING evaluation ledger (kind ``alpha_learning_trigger``) for H4
human consumption. Reuses S21 ``revalidation.revalidation_due`` for freshness
alignment. Never auto-suspends / retires / promotes / retrains.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer7_evolution.alpha.learning_loop import (
    LearningAssessment,
    assess_learning_loop,
)

TRIGGER_KINDS = ("suspend", "retire", "revalidate", "retrain")
_UNHEALTHY_STATES = ("marginal", "unhealthy")


def align_revalidation_due(
    *,
    as_of: str | None,
    max_interval_days: int = 30,
    now: str | None = None,
) -> bool:
    """Literal reuse of S21 ``revalidation.revalidation_due`` semantics."""
    from sigforge.layer2_forecast.revalidation import revalidation_due

    return revalidation_due(
        last_revalidated_at=as_of,
        max_interval_days=max_interval_days,
        now=now,
    )


@dataclass(frozen=True)
class LearningTrigger:
    """Advisory trigger for a human (H4) to act on - never auto-executed."""

    alpha_ref: str
    kind: str
    advisory_only: bool = True
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    assessment: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "kind": self.kind,
            "advisory_only": self.advisory_only,
            "created_at": self.created_at,
            "assessment": dict(self.assessment),
        }


@dataclass(frozen=True)
class TriggerRunReport:
    """Read-only report of one learning-loop trigger run."""

    triggers: tuple[LearningTrigger, ...]
    recorded_ids: tuple[int, ...]
    total_trades: int
    coverage_ratio: float | None
    no_data: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "triggers": [t.to_dict() for t in self.triggers],
            "recorded_ids": list(self.recorded_ids),
            "total_trades": self.total_trades,
            "coverage_ratio": self.coverage_ratio,
            "no_data": self.no_data,
            "reasons": list(self.reasons),
        }


def build_learning_triggers(
    assessment: LearningAssessment,
    *,
    max_interval_days: int = 30,
    now: str | None = None,
) -> tuple[LearningTrigger, ...]:
    """Map an assessment into advisory trigger kinds (no duplicates)."""
    kinds: list[str] = []
    if assessment.recommend_suspend:
        kinds.append("suspend")
    if assessment.recommend_retire:
        kinds.append("retire")
    due = align_revalidation_due(
        as_of=assessment.validation.get("timestamp"),
        max_interval_days=max_interval_days,
        now=now,
    )
    if due:
        kinds.append("revalidate")
    if due and (
        assessment.decay_breach
        or assessment.health_state in _UNHEALTHY_STATES
    ):
        kinds.append("retrain")
    evidence = assessment.to_dict()
    return tuple(
        LearningTrigger(
            alpha_ref=assessment.alpha_ref,
            kind=kind,
            assessment=evidence,
        )
        for kind in kinds
    )


def record_learning_triggers(
    eval_ledger: Any,
    triggers: tuple[LearningTrigger, ...] | list[LearningTrigger],
    *,
    trace_id: str = "learning-loop",
    symbol: str = "",
    operator: str = "ops",
) -> tuple[int, ...]:
    """Record advisory triggers into the EXISTING evaluation ledger."""
    ids: list[int] = []
    for trigger in triggers:
        payload = trigger.to_dict()
        payload["operator"] = operator
        ids.append(
            eval_ledger.append(
                trace_id=trace_id,
                symbol=symbol,
                kind="alpha_learning_trigger",
                payload=payload,
            )
        )
    return tuple(ids)


def run_learning_loop_triggers(
    *,
    eval_ledger: Any,
    dec_ledger: Any,
    registry: Any | None = None,
    alpha_refs: list[str] | tuple[str, ...] | None = None,
    kinds: tuple[str, ...] = ("live_alpha", "paper_alpha"),
    operator: str = "ops",
    trace_id: str = "learning-loop",
    now: str | None = None,
    max_interval_days: int = 30,
) -> TriggerRunReport:
    """Production path: assess loop -> build triggers -> record (advisory)."""
    loop = assess_learning_loop(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        alpha_refs=alpha_refs,
        kinds=kinds,
        revalidation_window_days=max_interval_days,
        now=now,
    )
    triggers = tuple(
        trigger
        for assessment in loop.assessments
        for trigger in build_learning_triggers(
            assessment,
            max_interval_days=max_interval_days,
            now=now,
        )
    )
    recorded_ids = record_learning_triggers(
        eval_ledger,
        triggers,
        trace_id=trace_id,
        operator=operator,
    )
    return TriggerRunReport(
        triggers=triggers,
        recorded_ids=recorded_ids,
        total_trades=loop.total_trades,
        coverage_ratio=loop.coverage_ratio,
        no_data=loop.no_data,
        reasons=loop.reasons,
    )


def run_production_learning_closure(
    *,
    data_dir: str | Path,
    kinds: tuple[str, ...] = ("live_alpha", "paper_alpha"),
    max_interval_days: int = 30,
    now: str | None = None,
) -> Any:
    """Wave N P3: production outcome closure over a profile data_dir.

    Builds the profile EvaluationLedger / DecisionLedger / H1 registry and runs
    the read-only attribution -> learning assessment loop. Never executes
    lifecycle actions.
    """
    from pathlib import Path

    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = Path(data_dir)
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    registry_db = data_dir / "model_governance" / "alpha_registry.db"
    registry = (
        AlphaLifecycleRegistry(registry_db) if registry_db.exists() else None
    )
    return assess_learning_loop(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        kinds=kinds,
        revalidation_window_days=max_interval_days,
        now=now,
    )
