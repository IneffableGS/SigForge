"""Replay Manifest contract (C-L1-09 + Q-06).

A governed replay must be able to answer: which dataset, which provider, which
byte identity, which normalization version, which clock semantics, which state.
A replay source is a LOCAL artifact path list -- never a network address, so a
replay can never silently re-acquire data.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_identifier_tuple,
    canonical_timestamp,
    coerce,
)

REPLAY_KIND = "l1_replay_manifest"
REPLAY_VERSION = "l1-replay-manifest-v1"
REASON_REPLAY_SOURCE_NOT_LOCAL = "REPLAY_SOURCE_MUST_BE_LOCAL"
REASON_REPLAY_SOURCE_EMPTY = "REPLAY_SOURCE_REQUIRED"


class ReplayManifest(BaseModel):
    """Immutable binding of one replay to the dataset it replays."""

    model_config = ConfigDict(frozen=True)

    kind: str = REPLAY_KIND
    version: str = REPLAY_VERSION
    replay_ref: str
    dataset_ref: str
    dataset_byte_identity: str | None = None
    dataset_logical_identity: str | None = None
    provider_id: str | None = None
    normalization_version: str | None = None
    clock_semantics: str | None = None
    state_ref: str | None = None
    requirement_ref: str | None = None
    replay_source: tuple[str, ...]
    produced_at_utc: str
    producer_identity: str

    @field_validator("replay_ref", "dataset_ref", "producer_identity", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="replay_manifest.id")

    @field_validator("produced_at_utc", mode="before")
    @classmethod
    def _produced(cls, value: Any) -> str:
        return coerce(canonical_timestamp, value, field="produced_at_utc")

    @field_validator(
        "provider_id",
        "normalization_version",
        "clock_semantics",
        "state_ref",
        "requirement_ref",
        mode="before",
    )
    @classmethod
    def _optional(cls, value: Any) -> str | None:
        if value in (None, ""):
            return None
        return coerce(canonical_identifier, value, field="replay_manifest")

    @field_validator("dataset_byte_identity", "dataset_logical_identity", mode="before")
    @classmethod
    def _hex(cls, value: Any) -> str | None:
        if value in (None, ""):
            return None
        text = str(value)
        if len(text) != 64 or any(c not in "0123456789abcdef" for c in text):
            raise ValueError("replay identity references must be 64-char hex")
        return text

    @field_validator("replay_source", mode="before")
    @classmethod
    def _source(cls, value: Any) -> tuple[str, ...]:
        if value in (None, (), []):
            raise ValueError(REASON_REPLAY_SOURCE_EMPTY)
        return coerce(
            lambda v, field="": canonical_identifier_tuple(
                v, field=field, allow_empty=False
            ),
            value,
            field="replay_source",
        )

    @model_validator(mode="after")
    def _source_is_local(self) -> "ReplayManifest":
        for entry in self.replay_source:
            if "://" in entry:
                raise ValueError(
                    f"{REASON_REPLAY_SOURCE_NOT_LOCAL}: a replay never re-acquires "
                    f"data over the network ({entry})"
                )
        return self

    def to_payload(self) -> dict[str, Any]:
        payload = self.model_dump(mode="json")
        payload["replay_source"] = list(self.replay_source)
        return payload


__all__ = [
    "REASON_REPLAY_SOURCE_EMPTY",
    "REASON_REPLAY_SOURCE_NOT_LOCAL",
    "REPLAY_KIND",
    "REPLAY_VERSION",
    "ReplayManifest",
]
