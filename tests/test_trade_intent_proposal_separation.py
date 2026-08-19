from __future__ import annotations

from sigforge.contracts.proposal_state import (
    ProposalStage,
    intent_stage_for,
)


def test_analysis_intent_uses_draft_stage():
    assert intent_stage_for(False) == "TRADE_INTENT_DRAFT"


def test_authorized_proposal_uses_proposal_stage():
    assert intent_stage_for(True) == "PROPOSAL_AUTHORIZED"


def test_proposal_stage_enum_values_are_distinct():
    values = {stage.value for stage in ProposalStage}
    assert "TRADE_INTENT_DRAFT" in values
    assert "TRADE_INTENT" in values
    assert "PROPOSAL_AUTHORIZED" in values

