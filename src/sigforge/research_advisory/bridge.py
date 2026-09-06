"""Research Advisory bridge: sole valid producer of RESEARCH_ADVISORY intents."""

from __future__ import annotations

from decimal import Decimal

from sigforge.application.strategy_engine.contract import ExitPlan
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.provenance import DecisionProvenance
from sigforge.contracts.research_signal_proposal import (
    ResearchSignalProposal,
    is_expired,
    proposal_fingerprint,
)
from sigforge.research_advisory.eligibility import ADVISORY_ELIGIBLE_ARTIFACTS


def guard_research_advisory_intent(
    intent: TradeIntent, approval: dict | None = None
) -> list[str]:
    """Structural advisory guard.

    Checks advisory source/provenance and a structurally valid approval
    parameter. It does NOT prove approval persistence; persistence is a
    Store/exec-path property and binding is enforced by the bridge.
    """
    reasons: list[str] = []
    if intent.intent_source is not IntentSource.RESEARCH_ADVISORY:
        reasons.append("intent_source must be RESEARCH_ADVISORY")
    if intent.alpha_ref is not None:
        reasons.append("advisory intent must not carry alpha_ref")
    if intent.signal_ref is not None:
        reasons.append("advisory intent must not carry signal_ref")
    if intent.prediction_ref is not None:
        reasons.append("advisory intent must not carry prediction_ref")
    if not (0.0 <= intent.confidence <= 1.0):
        reasons.append("confidence out of range")
    if intent.entry is None or intent.exit is None:
        reasons.append("advisory intent requires entry and exit")
    prov = intent.decision_provenance
    dp = (prov.data_provenance if prov is not None else {}) or {}
    if dp.get("advisory") is not True:
        reasons.append("missing advisory provenance flag")
    if not dp.get("advisory_proposal_id"):
        reasons.append("missing advisory_proposal_id")
    if not dp.get("advisory_artifact_fingerprint"):
        reasons.append("missing advisory_artifact_fingerprint")
    if prov is None or prov.decision_id != dp.get("advisory_proposal_id"):
        reasons.append("decision_id must equal advisory_proposal_id")
    if approval is None:
        reasons.append(
            "missing approval (store-backed approval required; "
            "guard does not verify persistence)"
        )
    else:
        fp = approval.get("proposal_fingerprint")
        if not fp or len(fp) != 64 or any(c not in "0123456789abcdef" for c in fp):
            reasons.append("invalid approval fingerprint")
        if approval.get("version") is None:
            reasons.append("missing approval version")
    return reasons


class ResearchAdvisoryBridge:
    def __init__(self, defaults: dict) -> None:
        self.defaults = defaults

    def build_intent(
        self,
        proposal: ResearchSignalProposal,
        approval: dict | None,
        *,
        equity_usdt: Decimal,
        exit_plan: ExitPlan,
        reference_price: Decimal | None = None,
    ) -> TradeIntent | None:
        """Build a RESEARCH_ADVISORY intent; None on any violation."""
        if proposal.advisory is not True:
            return None
        if proposal.analysis_id not in ADVISORY_ELIGIBLE_ARTIFACTS:
            return None
        if is_expired(proposal):
            return None
        if approval is None:
            return None
        if approval.get("proposal_fingerprint") != proposal_fingerprint(proposal):
            return None
        if approval.get("version") != proposal.version:
            return None
        if proposal.symbol not in self.defaults["symbol_allowlist"]:
            return None
        if int(self.defaults.get("leverage", 1)) != 1:
            return None
        if not (0.0 <= proposal.confidence <= 1.0):
            return None
        if not exit_plan.validate()[0]:
            return None
        cap = Decimal(str(self.defaults["notional_cap_usdt"]))
        notional = min(equity_usdt * Decimal("0.05"), cap)
        stop = exit_plan.stop_distance_pct
        take = exit_plan.take_profit_pct
        intent_type = (
            IntentType.OPEN_LONG
            if proposal.direction == "long"
            else IntentType.OPEN_SHORT
            if proposal.direction == "short"
            else IntentType.CLOSE
        )
        prov = DecisionProvenance(
            decision_id=proposal.proposal_id,
            hypothesis_id=proposal.unit_ref,
            data_provenance={
                "advisory": True,
                "advisory_proposal_id": proposal.proposal_id,
                "advisory_artifact_fingerprint": proposal.artifact_fingerprint,
                "artifact_type": proposal.artifact_type,
                "analysis_id": proposal.analysis_id,
            },
        )
        return TradeIntent(
            intent_id=f"adv-{proposal.proposal_id}",
            symbol=proposal.symbol,
            intent_type=intent_type,
            intent_source=IntentSource.RESEARCH_ADVISORY,
            confidence=proposal.confidence,
            entry=EntrySpec(
                type="market",
                price=reference_price,
                size_pct_equity=Decimal("0.05"),
                notional_usdt=notional,
                risk_budget_pct=exit_plan.risk_budget_pct,
            ),
            exit=ExitSpec(stop_loss_pct=stop, take_profit_pct=take),
            valid_until=proposal.expires_at_utc,
            agent_votes={},
            dissent=[],
            thesis_summary=proposal.rationale,
            leverage=1,
            decision_provenance=prov,
        )
