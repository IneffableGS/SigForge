"""Wave L Phase 1 - Closed-Loop Outcome -> Learning assessment core.

Read-only assembly of attribution + validation + health + decay into per-alpha
learning assessments. Reuses G4 attribution, G1 trace resolver, H2 health, H3
decay, EvaluationLedger / DecisionLedger / H1 registry. Never writes; never
auto-suspends / retires / promotes. Fail-closed: no evidence -> no_data.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


def _is_stale(
    as_of: str | None,
    window_days: int,
    now: str | None = None,
) -> bool:
    """Fail-closed staleness: missing or unparseable as_of is treated as due."""
    if not as_of:
        return True
    try:
        as_of_dt = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
        now_dt = (
            datetime.fromisoformat(now.replace("Z", "+00:00"))
            if now
            else datetime.now(timezone.utc)
        )
        if as_of_dt.tzinfo is None:
            as_of_dt = as_of_dt.replace(tzinfo=timezone.utc)
        if now_dt.tzinfo is None:
            now_dt = now_dt.replace(tzinfo=timezone.utc)
        return (now_dt - as_of_dt).days > window_days
    except Exception:  # noqa: BLE001 - fail-closed
        return True


def _validation_by_hypothesis(eval_ledger: Any) -> dict[str, dict[str, Any]]:
    """Measured alpha_validation payloads keyed by hypothesis_id (read-only)."""
    out: dict[str, dict[str, Any]] = {}
    try:
        rows = eval_ledger.by_kind("alpha_validation")
    except Exception:  # noqa: BLE001 - fail-closed
        return out
    for row in rows:
        payload = row.get("payload") or {}
        if payload.get("measurement_source") != "measured":
            continue
        hypothesis_id = payload.get("hypothesis_id")
        if hypothesis_id:
            out[hypothesis_id] = payload
    return out


def _validation_for(
    registry: Any,
    validation_by_hyp: dict[str, dict[str, Any]],
    alpha_ref: str,
) -> dict[str, Any] | None:
    """Validation evidence for an alpha (via its H1 hypothesis binding)."""
    try:
        records = registry.history(alpha_ref)
    except Exception:  # noqa: BLE001 - fail-closed
        return None
    if not records:
        return None
    payload = validation_by_hyp.get(records[-1].hypothesis_id)
    if not payload:
        return None
    return {
        key: payload[key]
        for key in (
            "ic_mean",
            "ic_ir",
            "stability",
            "walk_forward_passed",
            "decay",
            "sample_n",
            "timestamp",
        )
        if payload.get(key) is not None
    }


@dataclass(frozen=True)
class LearningAssessment:
    """Advisory per-alpha learning signal (read-only, never executed)."""

    alpha_ref: str
    trades: int
    wins: int
    win_rate: float | None
    total_pnl_pct: float | None
    avg_pnl_pct: float | None
    coverage_ratio: float | None
    validation: dict[str, Any]
    health_state: str
    health_score: float | None
    decay: float | None
    decay_breach: bool
    recommend_suspend: bool
    recommend_retire: bool
    revalidation_due: bool
    no_data: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "trades": self.trades,
            "wins": self.wins,
            "win_rate": self.win_rate,
            "total_pnl_pct": self.total_pnl_pct,
            "avg_pnl_pct": self.avg_pnl_pct,
            "coverage_ratio": self.coverage_ratio,
            "validation": dict(self.validation),
            "health_state": self.health_state,
            "health_score": self.health_score,
            "decay": self.decay,
            "decay_breach": self.decay_breach,
            "recommend_suspend": self.recommend_suspend,
            "recommend_retire": self.recommend_retire,
            "revalidation_due": self.revalidation_due,
            "no_data": self.no_data,
            "reasons": list(self.reasons),
        }


@dataclass(frozen=True)
class LearningLoopReport:
    """Read-only loop assessment over all alphas with outcomes."""

    assessments: tuple[LearningAssessment, ...]
    total_trades: int
    coverage_ratio: float | None
    unmatched_trades: int
    no_data: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "assessments": [a.to_dict() for a in self.assessments],
            "total_trades": self.total_trades,
            "coverage_ratio": self.coverage_ratio,
            "unmatched_trades": self.unmatched_trades,
            "no_data": self.no_data,
            "reasons": list(self.reasons),
        }


def build_learning_assessment(
    *,
    alpha_ref: str,
    attribution: dict[str, Any] | None = None,
    coverage_ratio: float | None = None,
    validation: dict[str, Any] | None = None,
    decay: float | None = None,
    decay_threshold: float = 0.5,
    decay_trend: str | None = None,
    as_of: str | None = None,
    revalidation_window_days: int = 30,
    now: str | None = None,
) -> LearningAssessment:
    """Pure per-alpha assessment (H2 health + H3 decay + freshness)."""
    from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
        assess_alpha_decay,
    )
    from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
        build_alpha_health,
    )

    attribution = dict(attribution or {})
    validation = dict(validation or {}) if validation else {}
    trades = int(attribution.get("trades") or 0)
    wins = int(attribution.get("wins") or 0)
    win_rate = attribution.get("win_rate")
    total_pnl_pct = attribution.get("total_pnl_pct")
    avg_pnl_pct = attribution.get("avg_pnl_pct")
    runtime = None
    if win_rate is not None or coverage_ratio is not None:
        runtime = {"win_rate": win_rate, "coverage_ratio": coverage_ratio}
    health = build_alpha_health(
        alpha_ref=alpha_ref,
        validation=validation,
        runtime=runtime,
        decay=decay,
    )
    decay_assessment = assess_alpha_decay(
        alpha_ref=alpha_ref,
        decay=decay,
        threshold=decay_threshold,
        trend=decay_trend,
        health_state=health.state,
    )
    revalidation_due = _is_stale(as_of, revalidation_window_days, now)
    no_data = not attribution and not validation and decay is None
    reasons: list[str] = []
    if no_data:
        reasons.append("no attribution/validation/decay evidence (fail-closed)")
    if revalidation_due:
        reasons.append("validation stale or missing (revalidation due)")
    if decay_assessment.recommend_suspend:
        reasons.append(
            "decay breach or unhealthy health (suspend recommended, advisory)"
        )
    if decay_assessment.recommend_retire:
        reasons.append("persistent rising decay (retire recommended, advisory)")
    return LearningAssessment(
        alpha_ref=alpha_ref,
        trades=trades,
        wins=wins,
        win_rate=win_rate,
        total_pnl_pct=total_pnl_pct,
        avg_pnl_pct=avg_pnl_pct,
        coverage_ratio=coverage_ratio,
        validation=validation,
        health_state=health.state,
        health_score=health.score,
        decay=decay,
        decay_breach=decay_assessment.breach,
        recommend_suspend=decay_assessment.recommend_suspend,
        recommend_retire=decay_assessment.recommend_retire,
        revalidation_due=revalidation_due,
        no_data=no_data,
        reasons=tuple(reasons),
    )


def assess_learning_loop(
    *,
    eval_ledger: Any,
    dec_ledger: Any,
    registry: Any | None = None,
    alpha_refs: list[str] | tuple[str, ...] | None = None,
    kinds: tuple[str, ...] = ("live_alpha", "paper_alpha"),
    revalidation_window_days: int = 30,
    now: str | None = None,
) -> LearningLoopReport:
    """Production assembly: ledger outcomes -> attribution -> per-alpha health/
    decay assessments (read-only). Reuses G4/G1 and runtime_factory providers.
    """
    from sigforge.layer7_evolution.alpha.attribution import (
        build_alpha_attribution,
    )
    from sigforge.layer7_evolution.alpha.trace import AlphaTraceResolver

    records: list[dict] = []
    for kind in kinds:
        records.extend(eval_ledger.by_kind(kind))
    resolver = AlphaTraceResolver(
        events_provider=lambda cid: dec_ledger.get_chain(cid)
    )
    attribution_report = build_alpha_attribution(
        records,
        alpha_refs=None,
        alpha_ref_resolver=resolver.resolve,
    )
    validation_by_hyp = _validation_by_hypothesis(eval_ledger)

    if alpha_refs is None:
        alpha_refs = sorted(attribution_report.per_alpha)
    assessments: list[LearningAssessment] = []
    for ref in alpha_refs:
        validation = None
        if registry is not None:
            validation = _validation_for(registry, validation_by_hyp, ref)
        attr = attribution_report.per_alpha.get(ref)
        attr_dict = attr.to_dict() if attr is not None else None
        decay = validation.get("decay") if validation else None
        as_of = validation.get("timestamp") if validation else None
        assessments.append(
            build_learning_assessment(
                alpha_ref=ref,
                attribution=attr_dict,
                coverage_ratio=attribution_report.coverage_ratio,
                validation=validation,
                decay=decay,
                as_of=as_of,
                revalidation_window_days=revalidation_window_days,
                now=now,
            )
        )
    no_data = not assessments and attribution_report.total_trades == 0
    reasons: tuple[str, ...] = ()
    if no_data:
        reasons = ("no outcome/validation evidence (fail-closed)",)
    return LearningLoopReport(
        assessments=tuple(assessments),
        total_trades=attribution_report.total_trades,
        coverage_ratio=attribution_report.coverage_ratio,
        unmatched_trades=attribution_report.unmatched_trades,
        no_data=no_data,
        reasons=reasons,
    )
