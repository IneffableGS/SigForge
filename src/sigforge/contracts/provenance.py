"""Canonical TradeIntent provenance contract (dependency-free).

``DecisionProvenance`` is the single canonical audit block carried by a
TradeIntent; ``strategy_source`` remains a legacy carrier and gains no new
writers. ``UniverseRef`` is the lightweight, contract-layer projection of the
P0-C ``UniverseProvenance`` (adapters map at assembly time; contracts never
depend on layer2).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from sigforge.contracts.canonical_serialization import is_hex64


class UniverseRef(BaseModel):
    universe_version: str
    fingerprint: str
    exchange: str
    market_type: str
    fresh: bool = False


class DecisionProvenance(BaseModel):
    """Canonical decision-chain provenance block (versioned, additive-only)."""

    version: Literal["1", "2"] = "1"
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
    # v2 (T6 / ADR-0515): additive decision-level provenance fields. Filled by
    # build_provenance_v2 from deterministic sources only; any field that
    # cannot be reliably provided stays None and is listed in missing_fields
    # (PARTIAL is explicit, never fabricated).
    dataset_identity: dict[str, Any] | None = None
    feature_version: str | None = None
    model_artifact_hash: str | None = None
    regime_version: str | None = None
    config_hash: str | None = None
    code_version: str | None = None
    dependency_fingerprint: str | None = None
    random_seed: int | None = None
    timezone: str | None = None
    input_snapshot_hash: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    # Decision→intent adapter: the typed canonical StrategyDecision -> TradeIntent carrier. These
    # fields are additive so legacy provenance remains readable, but the
    # canonical adapter requires every field below to be present.
    strategy_decision_id: str | None = None
    strategy_decision_fingerprint: str | None = None
    authority_id: str | None = None
    candidate_id: str | None = None
    certification_decision_ref: str | None = None
    certification_decision_fingerprint: str | None = None
    strategy_identity: str | None = None
    strategy_version: str | None = None

    @property
    def is_canonical_strategy_decision(self) -> bool:
        return self.version == "2" and is_hex64(
            self.strategy_decision_id or ""
        ) and is_hex64(self.strategy_decision_fingerprint or "") and is_hex64(
            self.certification_decision_fingerprint or ""
        ) and all(
            value
            for value in (
                self.strategy_decision_id,
                self.strategy_decision_fingerprint,
                self.authority_id,
                self.candidate_id,
                self.certification_decision_ref,
                self.certification_decision_fingerprint,
                self.strategy_identity,
                self.strategy_version,
            )
        )


class ProvenanceVerdict(BaseModel):
    """Structural or full (P0-H preview) validation outcome."""

    passed: bool
    mode: str
    reasons: list[str] = Field(default_factory=list)
