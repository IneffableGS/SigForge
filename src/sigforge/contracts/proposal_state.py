from __future__ import annotations

from enum import Enum


class ProposalStage(str, Enum):
    ANALYSIS_INTENT = "TRADE_INTENT_DRAFT"
    LEGACY_INTENT_PROJECTION = "TRADE_INTENT"
    AUTHORIZED_PROPOSAL = "PROPOSAL_AUTHORIZED"


def intent_stage_for(authorized: bool) -> str:
    """Return the ledger stage for an intent-like projection.

    The legacy TRADE_INTENT stage is retained for compatibility, but the
    authorized production proposal is represented by PROPOSAL_AUTHORIZED.
    """

    if authorized:
        return ProposalStage.AUTHORIZED_PROPOSAL.value
    return ProposalStage.ANALYSIS_INTENT.value

