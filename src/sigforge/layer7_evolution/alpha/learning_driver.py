"""Wave L Phase 3 - Loop Driver Wiring + H4 human consumption entry.

Controlled on-demand/scheduled invocation of the learning loop
(``run_learning_loop_triggers``) with fail-closed enable + throttle guard, and
read-only status of existing ``alpha_learning_trigger`` advisory records
(HUMAN ACTION REQUIRED). Never auto-suspends / retires / promotes / retrains.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from sigforge.layer7_evolution.alpha.learning_triggers import (
    TriggerRunReport,
    run_learning_loop_triggers,
)

HUMAN_ACTION_REQUIRED_MARKER = "HUMAN ACTION REQUIRED"

_H4_HINTS: dict[str, str] = {
    "suspend": (
        "alpha-lifecycle {alpha_ref} --to suspended --human-approve "
        "(H4 human action, advisory)"
    ),
    "retire": (
        "alpha-lifecycle {alpha_ref} --to retired --human-approve "
        "(H4 human action, advisory)"
    ),
    "revalidate": (
        "model-revalidation-status --model-id <model_id> "
        "(S21 read-only, human review)"
    ),
    "retrain": (
        "run forecast retrain CLI (prediction_retrain, human-triggered only)"
    ),
}


def h4_action_hint(kind: str, alpha_ref: str = "<alpha_ref>") -> str:
    """Advisory command hint for a human (H4/S21) - never executed here."""
    template = _H4_HINTS.get(kind)
    if template is None:
        return ""
    return template.format(alpha_ref=alpha_ref)


@dataclass(frozen=True)
class LearningLoopDriverConfig:
    enabled: bool = False
    min_interval_sec: float = 3600.0
    operator: str = "ops"
    kinds: tuple[str, ...] = ("live_alpha", "paper_alpha")
    max_interval_days: int = 30
    trace_id: str = "learning-loop"


@dataclass(frozen=True)
class DriverRunResult:
    skipped: bool
    reason: str
    report: TriggerRunReport | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "skipped": self.skipped,
            "reason": self.reason,
            "report": self.report.to_dict() if self.report is not None else None,
        }


def _last_trigger_at(eval_ledger: Any) -> datetime | None:
    try:
        rows = eval_ledger.by_kind("alpha_learning_trigger")
    except Exception:  # noqa: BLE001 - fail-closed
        return None
    times: list[datetime] = []
    for row in rows:
        created_at = row.get("created_at")
        if not created_at:
            continue
        try:
            times.append(datetime.fromisoformat(created_at.replace("Z", "+00:00")))
        except Exception:  # noqa: BLE001 - unparseable marker ignored
            continue
    return max(times) if times else None


def _parse_now(now: str | None) -> datetime:
    if now:
        return datetime.fromisoformat(now.replace("Z", "+00:00"))
    from datetime import timezone

    return datetime.now(timezone.utc)


def run_learning_loop_driver(
    *,
    eval_ledger: Any,
    dec_ledger: Any,
    registry: Any | None = None,
    config: LearningLoopDriverConfig | None = None,
    force: bool = False,
    now: str | None = None,
) -> DriverRunResult:
    """Controlled driver: disabled -> skip; throttled -> skip; else run."""
    cfg = config or LearningLoopDriverConfig()
    if not cfg.enabled and not force:
        return DriverRunResult(
            skipped=True,
            reason="driver not enabled (fail-closed)",
        )
    if not force and cfg.min_interval_sec > 0:
        last = _last_trigger_at(eval_ledger)
        if last is not None:
            now_dt = _parse_now(now)
            if (now_dt - last).total_seconds() < cfg.min_interval_sec:
                return DriverRunResult(
                    skipped=True,
                    reason=(
                        f"throttled: last advisory trigger within "
                        f"{cfg.min_interval_sec:.0f}s"
                    ),
                )
    report = run_learning_loop_triggers(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        operator=cfg.operator,
        trace_id=cfg.trace_id,
        kinds=cfg.kinds,
        max_interval_days=cfg.max_interval_days,
        now=now,
    )
    return DriverRunResult(skipped=False, reason="", report=report)


def run_production_learning_driver(
    *,
    data_dir: str | Path,
    config: LearningLoopDriverConfig | None = None,
    force: bool = False,
    now: str | None = None,
) -> DriverRunResult:
    """Wave N P4: production driver over a profile data_dir (reuse Wave L)."""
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
    return run_learning_loop_driver(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        config=config,
        force=force,
        now=now,
    )


def list_h4_action_items(
    *,
    data_dir: str | Path,
) -> tuple[dict[str, Any], ...]:
    """Wave N P4: read-only H4 action items from advisory trigger records."""
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    data_dir = Path(data_dir)
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    items: list[dict[str, Any]] = []
    try:
        rows = eval_ledger.by_kind("alpha_learning_trigger")
    except Exception:  # noqa: BLE001 - fail-closed
        return ()
    for row in rows:
        payload = row.get("payload") or {}
        kind = str(payload.get("kind", ""))
        alpha_ref = str(payload.get("alpha_ref", ""))
        advisory = bool(payload.get("advisory_only", True))
        items.append(
            {
                "alpha_ref": alpha_ref,
                "kind": kind,
                "created_at": row.get("created_at"),
                "advisory_only": advisory,
                "marker": (
                    HUMAN_ACTION_REQUIRED_MARKER if advisory else "informational"
                ),
                "hint": h4_action_hint(kind, alpha_ref=alpha_ref or "<alpha_ref>"),
            }
        )
    return tuple(items)
