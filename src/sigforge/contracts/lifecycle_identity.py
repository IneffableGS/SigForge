"""HG-13 LifecycleIdentity — objective, hypothesis-agnostic lifecycle identity.

Frozen contract (Human Gate A1 / section 3.1): the canonical inputs are
``lifecycle_grouping_rule_ref`` · ``symbol`` · ``side`` · ``entry_components`` ·
``exit_components``. Nothing research- or economics-specific enters this
identity: the same objective lifecycle yields the same identity under any
hypothesis, dataset or economic unit version.

``lifecycle identity`` is NOT a time-interval identity: two independent
positions may overlap in time and still have different identities (their
components differ). Overlap is never a duplicate.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_identifier_tuple,
    canonical_text,
    coerce,
    fingerprint,
)

FINGERPRINT_TARGET: Literal["lifecycle_identity_v1"] = "lifecycle_identity_v1"
LIFECYCLE_IDENTITY_VERSION = "lifecycle-identity-v1"

LIFECYCLE_SIDES = ("long", "short")


class LifecycleIdentity(BaseModel):
    """Immutable objective lifecycle identity."""

    model_config = ConfigDict(frozen=True)

    lifecycle_grouping_rule_ref: str
    symbol: str
    side: Literal["long", "short"]
    entry_components: tuple[str, ...]
    exit_components: tuple[str, ...]

    @field_validator("lifecycle_grouping_rule_ref", "symbol", mode="before")
    @classmethod
    def _identifier(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="lifecycle_identity")

    @field_validator("side", mode="before")
    @classmethod
    def _side(cls, value: Any) -> str:
        text = coerce(canonical_text, value, field="side")
        if text not in LIFECYCLE_SIDES:
            raise ValueError(f"side must be one of {LIFECYCLE_SIDES}")
        return text

    @field_validator("entry_components", "exit_components", mode="before")
    @classmethod
    def _components(cls, value: Any) -> tuple[str, ...]:
        return coerce(
            lambda v, field="": canonical_identifier_tuple(v, field=field),
            value,
            field="components",
        )

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "version": LIFECYCLE_IDENTITY_VERSION,
            "lifecycle_grouping_rule_ref": self.lifecycle_grouping_rule_ref,
            "symbol": self.symbol,
            "side": self.side,
            "entry_components": list(self.entry_components),
            "exit_components": list(self.exit_components),
        }

    @property
    def identity(self) -> str:
        """``lifecycle_identity`` — objective, hypothesis-agnostic."""
        return fingerprint(self.canonical_payload())
