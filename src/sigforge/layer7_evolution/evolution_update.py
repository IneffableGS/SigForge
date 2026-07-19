"""EvolutionUpdate / EvolutionProposal contracts (Design §5.5 / C-M5-11…14)."""

from __future__ import annotations

from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class EvolutionClass(StrEnum):
    RESEARCH = "RESEARCH"
    PRODUCTION = "PRODUCTION"


class ProposalKind(StrEnum):
    WEIGHT_TUNE = "WEIGHT_TUNE"
    PROMPT_NOTE = "PROMPT_NOTE"
    SEMANTIC_UPSERT = "SEMANTIC_UPSERT"
    MODEL_SUGGEST = "MODEL_SUGGEST"
    RISK_RULE_SUGGEST = "RISK_RULE_SUGGEST"
    PORTFOLIO_CONSTRAINT_SUGGEST = "PORTFOLIO_CONSTRAINT_SUGGEST"
    EXECUTION_PARAM_SUGGEST = "EXECUTION_PARAM_SUGGEST"
    LIVE_CONFIG_SUGGEST = "LIVE_CONFIG_SUGGEST"


class EvolutionProposal(BaseModel):
    """Sole external change shape from Evolution (C-M5-12)."""

    kind: ProposalKind
    target: str
    payload: dict = Field(default_factory=dict)
    touches_hard_risk: bool = False
    touches_portfolio_constraint: bool = False
    touches_execution_param: bool = False
    touches_live_config: bool = False
    touches_approval_or_oms: bool = False


class EvolutionUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    update_id: str = Field(default_factory=lambda: f"eu-{uuid4().hex[:12]}")
    version: str
    parent_version: str | None = None
    class_: EvolutionClass = Field(alias="class", default=EvolutionClass.RESEARCH)
    proposals: list[EvolutionProposal] = Field(default_factory=list)
    dry_run: bool = True
    requires_human_ack: bool = False
    evidence_refs: list[str] = Field(default_factory=list)
    schema_version: str = "m5.v0"
    message: str = ""
