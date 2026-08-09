"""Sprint 11: model validation evidence bound to model_id + manifest_fingerprint.

Unifies OOS / walk-forward / IC / stability / degradation / risk metrics into
one auditable ModelValidationReport and emits Sprint 8 EvidenceEnvelopes
(oos_ic / governance_pass) that the Promotion Gate can consume directly.

This module only binds and persists already-computed metrics - it never
re-implements scoring, promotion, or safety judgment. Simulated input must be
marked ``simulated=True`` and is then emitted research_only (never usable for
small_live).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.contracts.evidence_envelope import EvidenceEnvelope, make_envelope


@dataclass(frozen=True)
class ModelValidationReport:
    model_id: str
    manifest_fingerprint: str
    symbol: str
    horizon: int
    oos_ic_mean: float | None = None
    oos_ic_ir: float | None = None
    walk_forward_passed: bool | None = None
    stability: float | None = None
    decay: float | None = None
    risk: dict[str, Any] = field(default_factory=dict)
    governance_verdict: str = "backlog"
    simulated: bool = False
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "manifest_fingerprint": self.manifest_fingerprint,
            "symbol": self.symbol,
            "horizon": int(self.horizon),
            "oos_ic_mean": self.oos_ic_mean,
            "oos_ic_ir": self.oos_ic_ir,
            "walk_forward_passed": self.walk_forward_passed,
            "stability": self.stability,
            "decay": self.decay,
            "risk": dict(self.risk),
            "governance_verdict": self.governance_verdict,
            "simulated": bool(self.simulated),
            "generated_at": self.generated_at,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ModelValidationReport":
        return cls(
            model_id=str(payload["model_id"]),
            manifest_fingerprint=str(payload["manifest_fingerprint"]),
            symbol=str(payload["symbol"]),
            horizon=int(payload["horizon"]),
            oos_ic_mean=payload.get("oos_ic_mean"),
            oos_ic_ir=payload.get("oos_ic_ir"),
            walk_forward_passed=payload.get("walk_forward_passed"),
            stability=payload.get("stability"),
            decay=payload.get("decay"),
            risk=dict(payload.get("risk") or {}),
            governance_verdict=str(payload.get("governance_verdict", "backlog")),
            simulated=bool(payload.get("simulated", False)),
            generated_at=str(payload.get("generated_at", "")),
        )


@dataclass(frozen=True)
class JointModelValidationReport:
    """Sprint 18: multi-horizon validation bound to a joint model identity."""

    model_id: str
    manifest_fingerprint: str
    symbol: str
    horizons: tuple[int, ...]
    per_horizon: dict[str, dict[str, Any]]
    governance_verdict: str = "backlog"
    simulated: bool = False
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "manifest_fingerprint": self.manifest_fingerprint,
            "symbol": self.symbol,
            "horizons": [int(h) for h in self.horizons],
            "per_horizon": {
                str(h): dict(v) for h, v in sorted(self.per_horizon.items())
            },
            "governance_verdict": self.governance_verdict,
            "simulated": bool(self.simulated),
            "generated_at": self.generated_at,
            "joint": True,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "JointModelValidationReport":
        return cls(
            model_id=str(payload["model_id"]),
            manifest_fingerprint=str(payload["manifest_fingerprint"]),
            symbol=str(payload["symbol"]),
            horizons=tuple(int(h) for h in payload["horizons"]),
            per_horizon={
                str(h): dict(v) for h, v in payload.get("per_horizon", {}).items()
            },
            governance_verdict=str(payload.get("governance_verdict", "backlog")),
            simulated=bool(payload.get("simulated", False)),
            generated_at=str(payload.get("generated_at", "")),
        )


def build_joint_validation_report(
    *,
    model_id: str,
    manifest_fingerprint: str,
    symbol: str,
    horizons: tuple[int, ...] | list[int],
    per_horizon: dict[int | str, dict[str, Any]],
    governance_verdict: str = "backlog",
    simulated: bool = False,
    generated_at: str | None = None,
) -> JointModelValidationReport:
    return JointModelValidationReport(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        symbol=symbol,
        horizons=tuple(int(h) for h in horizons),
        per_horizon={
            str(h): dict(v) for h, v in per_horizon.items()
        },
        governance_verdict=governance_verdict,
        simulated=bool(simulated),
        generated_at=generated_at or datetime.now(timezone.utc).isoformat(),
    )


def from_multi_horizon_metrics(
    metrics: dict[int | str, dict[str, Any]],
    *,
    model_id: str,
    manifest_fingerprint: str,
    symbol: str,
    horizons: tuple[int, ...] | list[int],
    generated_at: str | None = None,
) -> JointModelValidationReport:
    """Adapter: bind per-horizon OOS/walk-forward metrics to a joint identity."""
    return build_joint_validation_report(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        symbol=symbol,
        horizons=horizons,
        per_horizon=metrics,
        generated_at=generated_at,
    )


def emit_joint_validation_envelopes(
    report: JointModelValidationReport,
    *,
    stage: str,
    evidence_dir: str | Path,
    produced_at: str | None = None,
) -> dict[str, str]:
    """Write joint oos_ic + governance_pass envelopes (name -> fingerprint)."""
    from sigforge.layer7_evolution.promotion.evidence import write_evidence_envelope

    data = {
        "joint": True,
        "horizons": [int(h) for h in report.horizons],
        "per_horizon": {
            str(h): dict(v) for h, v in sorted(report.per_horizon.items())
        },
        "simulated": report.simulated,
    }
    oos_env = make_envelope(
        model_id=report.model_id,
        manifest_fingerprint=report.manifest_fingerprint,
        evidence_name="oos_ic",
        stage=stage,
        scope="model",
        data=data,
        research_only=report.simulated,
        produced_at=produced_at,
    )
    gov_env = make_envelope(
        model_id=report.model_id,
        manifest_fingerprint=report.manifest_fingerprint,
        evidence_name="governance_pass",
        stage=stage,
        scope="model",
        data={
            "status": report.governance_verdict,
            "joint": True,
            "horizons": [int(h) for h in report.horizons],
            "per_horizon": {
                str(h): dict(v) for h, v in sorted(report.per_horizon.items())
            },
        },
        research_only=report.simulated,
        produced_at=produced_at,
    )
    paths = {
        "oos_ic": write_evidence_envelope(oos_env, evidence_dir),
        "governance_pass": write_evidence_envelope(gov_env, evidence_dir),
    }
    return {name: _read_fingerprint(path) for name, path in paths.items()}


def build_model_validation_report(
    *,
    model_id: str,
    manifest_fingerprint: str,
    symbol: str,
    horizon: int,
    oos_ic_mean: float | None = None,
    oos_ic_ir: float | None = None,
    walk_forward_passed: bool | None = None,
    stability: float | None = None,
    decay: float | None = None,
    risk: dict[str, Any] | None = None,
    governance_verdict: str = "backlog",
    simulated: bool = False,
    generated_at: str | None = None,
) -> ModelValidationReport:
    return ModelValidationReport(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        symbol=symbol,
        horizon=int(horizon),
        oos_ic_mean=oos_ic_mean,
        oos_ic_ir=oos_ic_ir,
        walk_forward_passed=walk_forward_passed,
        stability=stability,
        decay=decay,
        risk=dict(risk or {}),
        governance_verdict=governance_verdict,
        simulated=bool(simulated),
        generated_at=generated_at or datetime.now(timezone.utc).isoformat(),
    )


def from_alpha_scorecard(
    card: Any,
    *,
    model_id: str,
    manifest_fingerprint: str,
    symbol: str,
    horizon: int,
    verdict: Any = None,
    generated_at: str | None = None,
) -> ModelValidationReport:
    """Adapter: bind an AlphaScorecard (hypothesis-keyed) to a model identity."""
    card_data = (
        card.model_dump(mode="json")
        if hasattr(card, "model_dump")
        else dict(vars(card))
    )
    verdict_status = "backlog"
    if verdict is not None:
        verdict_status = str(getattr(verdict, "status", "backlog"))
    return build_model_validation_report(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        symbol=symbol,
        horizon=horizon,
        oos_ic_mean=card_data.get("ic_mean"),
        oos_ic_ir=card_data.get("ic_ir"),
        stability=card_data.get("stability"),
        decay=card_data.get("decay"),
        governance_verdict=verdict_status,
        generated_at=generated_at,
    )


def from_factor_ic(
    result: Any,
    *,
    model_id: str,
    manifest_fingerprint: str,
    symbol: str,
    horizon: int,
    generated_at: str | None = None,
) -> ModelValidationReport:
    """Adapter: bind a FactorICResult (factor-keyed) to a model identity."""
    data = result.model_dump(mode="json") if hasattr(result, "model_dump") else dict(vars(result))
    return build_model_validation_report(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        symbol=symbol,
        horizon=horizon,
        oos_ic_mean=data.get("ic_mean"),
        oos_ic_ir=data.get("ic_ir"),
        generated_at=generated_at,
    )


def from_walk_forward(
    wf_report: Any,
    *,
    model_id: str,
    manifest_fingerprint: str,
    symbol: str,
    horizon: int,
    generated_at: str | None = None,
) -> ModelValidationReport:
    """Adapter: bind a walk-forward report (passed / std_win_rate / mean return)."""
    if isinstance(wf_report, dict):
        data = dict(wf_report)
    elif hasattr(wf_report, "to_dict"):
        data = dict(wf_report.to_dict())
    elif hasattr(wf_report, "model_dump"):
        data = dict(wf_report.model_dump(mode="json"))
    else:
        data = dict(vars(wf_report))
    return build_model_validation_report(
        model_id=model_id,
        manifest_fingerprint=manifest_fingerprint,
        symbol=symbol,
        horizon=horizon,
        walk_forward_passed=bool(data.get("passed")),
        generated_at=generated_at,
    )


def from_risk_evidence(
    report: ModelValidationReport,
    *,
    risk: dict[str, Any],
) -> ModelValidationReport:
    """Merge risk evidence metrics into the model-bound report (read-only)."""
    return build_model_validation_report(
        model_id=report.model_id,
        manifest_fingerprint=report.manifest_fingerprint,
        symbol=report.symbol,
        horizon=report.horizon,
        oos_ic_mean=report.oos_ic_mean,
        oos_ic_ir=report.oos_ic_ir,
        walk_forward_passed=report.walk_forward_passed,
        stability=report.stability,
        decay=report.decay,
        risk={**dict(report.risk), **dict(risk)},
        governance_verdict=report.governance_verdict,
        simulated=report.simulated,
        generated_at=report.generated_at,
    )


def emit_validation_envelopes(
    report: ModelValidationReport,
    *,
    stage: str,
    evidence_dir: str | Path,
    produced_at: str | None = None,
) -> dict[str, str]:
    """Write model-bound oos_ic + governance_pass envelopes (name -> fingerprint)."""
    from sigforge.layer7_evolution.promotion.evidence import write_evidence_envelope

    data = {
        "oos_ic_mean": report.oos_ic_mean,
        "oos_ic_ir": report.oos_ic_ir,
        "walk_forward_passed": report.walk_forward_passed,
        "stability": report.stability,
        "decay": report.decay,
        "risk": dict(report.risk),
        "simulated": report.simulated,
    }
    oos_env = make_envelope(
        model_id=report.model_id,
        manifest_fingerprint=report.manifest_fingerprint,
        evidence_name="oos_ic",
        stage=stage,
        scope="model",
        data=data,
        research_only=report.simulated,
        produced_at=produced_at,
    )
    gov_env = make_envelope(
        model_id=report.model_id,
        manifest_fingerprint=report.manifest_fingerprint,
        evidence_name="governance_pass",
        stage=stage,
        scope="model",
        data={
            "status": report.governance_verdict,
            "model_metrics": {
                "oos_ic_mean": report.oos_ic_mean,
                "oos_ic_ir": report.oos_ic_ir,
                "stability": report.stability,
                "decay": report.decay,
            },
        },
        research_only=report.simulated,
        produced_at=produced_at,
    )
    paths = {
        "oos_ic": write_evidence_envelope(oos_env, evidence_dir),
        "governance_pass": write_evidence_envelope(gov_env, evidence_dir),
    }
    return {name: _read_fingerprint(path) for name, path in paths.items()}


def _read_fingerprint(path: Path) -> str:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return str(payload["envelope_fingerprint"])
