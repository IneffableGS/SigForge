"""Canonical immutable Strategy Definition contract (CORE-CONVERGENCE SG-02)."""

from __future__ import annotations

from typing import Any, Mapping

from pydantic import BaseModel, ConfigDict, field_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    coerce,
    fingerprint,
)

STRATEGY_DEFINITION_CONTRACT_VERSION = "strategy-definition-v1"


class CanonicalStrategyDefinition(BaseModel):
    """Strategy logic and dependencies, independent from runtime state."""

    model_config = ConfigDict(frozen=True)

    strategy_lineage_id: str
    strategy_version: str
    decision_definition: Mapping[str, Any]
    parameters: Mapping[str, Any] = {}
    feature_dependency_identity: str
    model_dependency_identity: str = ""
    definition_contract_version: str = STRATEGY_DEFINITION_CONTRACT_VERSION
    source_hypothesis_ref: str = ""

    @field_validator(
        "strategy_lineage_id",
        "strategy_version",
        "feature_dependency_identity",
        "definition_contract_version",
        mode="before",
    )
    @classmethod
    def _identifier(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="strategy_definition")

    @field_validator("model_dependency_identity", "source_hypothesis_ref", mode="before")
    @classmethod
    def _optional_identifier(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_identifier, value, field="strategy_definition")

    @field_validator("decision_definition", "parameters")
    @classmethod
    def _mapping(cls, value: Mapping[str, Any]) -> Mapping[str, Any]:
        if not isinstance(value, Mapping) or not value:
            raise ValueError("strategy definition mappings must be non-empty")
        return dict(value)

    def identity_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": "strategy_definition_identity_v1",
            "definition_contract_version": self.definition_contract_version,
            "strategy_lineage_id": self.strategy_lineage_id,
            "decision_definition": dict(self.decision_definition),
            "parameters": dict(self.parameters),
            "feature_dependency_identity": self.feature_dependency_identity,
            "model_dependency_identity": self.model_dependency_identity,
            "source_hypothesis_ref": self.source_hypothesis_ref,
        }

    @property
    def strategy_identity(self) -> str:
        return fingerprint(self.identity_payload())

    @property
    def strategy_version_ref(self) -> str:
        return fingerprint(
            {
                "fingerprint_target": "strategy_version_ref_v1",
                "strategy_identity": self.strategy_identity,
                "strategy_version": self.strategy_version,
            }
        )

    def canonical_payload(self) -> dict[str, Any]:
        return {
            **self.identity_payload(),
            "strategy_identity": self.strategy_identity,
            "strategy_version": self.strategy_version,
            "strategy_version_ref": self.strategy_version_ref,
        }

    @property
    def record_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())
