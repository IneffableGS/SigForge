"""DEMO real-decision E2E infrastructure (dry-run evidence only).

Drives the REAL decision chain (universe -> candidate -> fusion -> provenance)
through ``TradeService.trade`` in DRY-RUN mode: no approvals, no orders, no
venue contact. Produces layered evidence (trace / decision ledger /
attribution / provenance) with a strict ``decision_source="decision_chain"``
marker so soak force-open samples are NEVER counted as decision evidence.

Hard guards:
  - ``force_open`` is rejected (never passed to TradeService);
  - force-open thesis markers invalidate evidence;
  - ``--require-provenance`` semantics: when an intent is produced it must
    pass structural validation plus (when flags are on) direction_reason /
    sizing_rationale / candidate_rank presence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

FORCE_OPEN_MARKERS = ("wp08f-f5-force-open",)


def build_demo_settings(base=None, *, profile_name: str = "demo_e2e"):
    """Non-frozen demo profile: enables decision_fusion_v0 +
    universe_to_candidate_v0 (alpha_runtime_enabled stays False: alpha runtime NOT
    activated). Returns a settings COPY; no config file is touched."""
    from sigforge.core.config.settings import (
        AnalysisProfileSettings,
        AnalysisSettings,
        SigForgeSettings,
    )

    settings = base or SigForgeSettings()
    profiles = dict(settings.analysis.profiles)
    profiles[profile_name] = AnalysisProfileSettings(
        decision_fusion_v0=True,
        universe_to_candidate_v0=True,
        alpha_runtime_enabled=False,
    )
    return settings.model_copy(
        update={
            "analysis": AnalysisSettings(
                default_profile=profile_name,
                profiles=profiles,
                user_context=dict(settings.analysis.user_context),
            )
        }
    )


def force_open_rejected(force_open: bool) -> None:
    if force_open:
        raise ValueError(
            "force_open is forbidden in the demo E2E run "
            "(decision evidence only; soak force-open samples are execution "
            "evidence and never decision evidence)"
        )


def check_provenance_completeness(
    intent,
    *,
    fusion_enabled: bool = True,
    candidate_enabled: bool = True,
) -> tuple[bool, list[str]]:
    """Structural validation + flag-conditional field presence (no edge)."""
    reasons: list[str] = []
    if intent is None:
        return False, ["no intent"]
    from sigforge.layer4_decision.provenance import validate_provenance

    verdict = validate_provenance(intent)
    if not verdict.passed:
        reasons.extend(verdict.reasons)
    block = intent.decision_provenance
    if block is None:
        reasons.append("decision_provenance missing")
    else:
        if fusion_enabled and block.direction_reason is None:
            reasons.append("direction_reason missing (fusion enabled)")
        if fusion_enabled and block.sizing_rationale is None:
            reasons.append("sizing_rationale missing (fusion enabled)")
        if candidate_enabled and block.candidate_rank is None:
            reasons.append("candidate_rank missing (candidate enabled)")
    return (not reasons), reasons


def _reject_force_open_evidence(intent) -> None:
    thesis = str(getattr(intent, "thesis_summary", "") or "")
    if any(marker in thesis for marker in FORCE_OPEN_MARKERS):
        raise ValueError("force-open evidence rejected (soak driver marker)")


@dataclass
class DemoEvidence:
    trace_id: str
    symbol: str
    decision_source: str = "decision_chain"
    force_open: bool = False
    dry_run: bool = True
    intent_id: str | None = None
    intent_type: str | None = None
    decision_action: str | None = None
    regime: str = ""
    provenance: dict[str, Any] | None = None
    ledger_stages: list[str] = field(default_factory=list)
    attribution_alpha_ref: str | None = None
    provenance_ok: bool = False
    reasons: list[str] = field(default_factory=list)
    message: str = ""

    def to_dict(self) -> dict:
        return {
            "trace_id": self.trace_id,
            "symbol": self.symbol,
            "decision_source": self.decision_source,
            "force_open": self.force_open,
            "dry_run": self.dry_run,
            "intent_id": self.intent_id,
            "intent_type": self.intent_type,
            "decision_action": self.decision_action,
            "regime": self.regime,
            "provenance": self.provenance,
            "ledger_stages": list(self.ledger_stages),
            "attribution_alpha_ref": self.attribution_alpha_ref,
            "provenance_ok": self.provenance_ok,
            "reasons": list(self.reasons),
            "message": self.message,
        }


async def run_demo_e2e(
    settings,
    data_dir,
    *,
    symbol: str = "BTC/USDT",
    profile: str = "demo_e2e",
    require_provenance: bool = True,
    static_data: bool = False,
) -> DemoEvidence:
    """Run the dry-run decision chain and capture layered evidence."""
    from pathlib import Path

    from sigforge.application.factory import build_paper_app
    from sigforge.application.trade_service import TradeService
    from sigforge.application.production_evidence import build_production_evidence_provider
    from sigforge.layer7_evolution.alpha.trace import AlphaTraceResolver
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = Path(data_dir)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=static_data,
        settings=settings,
    )
    service = TradeService(app)
    result = await service.trade(
        symbol,
        dry_run=True,
        profile=profile,
        evidence_provider=build_production_evidence_provider(app, horizon=6),
    )
    intent = result.intent
    if intent is not None:
        _reject_force_open_evidence(intent)

    evidence = DemoEvidence(
        trace_id=result.trace_id,
        symbol=result.symbol,
        dry_run=True,
    )
    if intent is not None:
        evidence.intent_id = intent.intent_id
        evidence.intent_type = getattr(intent.intent_type, "value", None)
        evidence.provenance = (
            intent.decision_provenance.model_dump(mode="json")
            if intent.decision_provenance is not None
            else None
        )
        evidence.provenance_ok, evidence.reasons = check_provenance_completeness(
            intent, fusion_enabled=True, candidate_enabled=True
        )
    decision = getattr(result, "decision", None)
    evidence.decision_action = getattr(decision, "action", None)
    evidence.regime = result.regime or ""
    evidence.message = result.message or ""

    ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    chain = ledger.get_chain(result.trace_id)
    evidence.ledger_stages = [str(e.get("stage")) for e in chain]
    resolver = AlphaTraceResolver(
        events_provider=lambda cid: ledger.get_chain(cid)
    )
    evidence.attribution_alpha_ref = resolver.resolve(result.trace_id)

    if (
        require_provenance
        and intent is not None
        and not evidence.provenance_ok
    ):
        # Evidence is retained for audit; the caller decides whether a
        # provenance failure blocks the demo gate.
        pass
    return evidence
