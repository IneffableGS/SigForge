"""P0-E: canonical TradeIntent provenance contract (dependency-free).

``DecisionProvenance`` is the single canonical audit block carried by a
TradeIntent; ``strategy_source`` remains a legacy carrier and gains no new
writers. ``UniverseRef`` is the lightweight, contract-layer projection of the
P0-C ``UniverseProvenance`` (adapters map at assembly time; contracts never
depend on layer2).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class UniverseRef(BaseModel):
    universe_version: str
    fingerprint: str
    exchange: str
    market_type: str
    fresh: bool = False


class DecisionProvenance(BaseModel):
    """Canonical decision-chain provenance block (versioned, additive-only)."""

    version: Literal["1"] = "1"
    decision_id: str | None = None
    strategy_id: str | None = None
    hypothesis_id: str | None = None
    agent_id: str | None = None
    alpha_ref: str | None = None
    expected_edge_bps: float | None = None
    regime: str | None = None
    candidate_rank: int | None = None
    selection_reason: str | None = None
    universe_provenance: UniverseRef | None = None
    # P0-D fills these later; P0-E only defines the schema (v1 = None).
    direction_reason: str | None = None
    sizing_rationale: dict[str, Any] | None = None
    data_provenance: dict[str, Any] = Field(default_factory=dict)
    model_version: str | None = None


class ProvenanceVerdict(BaseModel):
    """Structural (P0-E) or full (P0-H preview) validation outcome."""

    passed: bool
    mode: str
    reasons: list[str] = Field(default_factory=list)
