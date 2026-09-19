"""HG-13 CanonicalSequence + EventPartitionProof (A4/A9 / sections 7, 8, 13, 16).

The sequence is the run-scoped, deterministically ordered set of economic
samples plus the event-partition proof that no raw execution event is consumed
twice.

``BLOCK`` is a run-level integrity failure: a blocked sequence carries **no**
samples and exposes **no** ``n``. The only canonical artifact a blocked run may
produce is a clearly non-canonical block record (see ``ResearchRunStore``).
"""

from __future__ import annotations

from typing import Any, Iterable, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_identifier_tuple,
    coerce,
    fingerprint,
    is_hex64,
)
from sigforge.contracts.economic_sample import EconomicSample

ORDERING_VERSION = "entry-exit-sample-v1"
SEQUENCE_KIND = "canonical_sequence"
SEQUENCE_BLOCK_KIND = "canonical_sequence_block"

BLOCK_DUPLICATE_SAMPLE_ID = "DUPLICATE_ECONOMIC_SAMPLE_ID"
BLOCK_DUPLICATE_LIFECYCLE = "DUPLICATE_LIFECYCLE_IN_RUN"
BLOCK_DUPLICATED_EVENT = "DUPLICATED_EVENT_OWNERSHIP"
BLOCK_ORPHAN_EVENT = "ORPHAN_SOURCE_EVENT"
BLOCK_NON_MONOTONIC = "NON_MONOTONIC_SOURCE_ORDER"
BLOCK_IDENTITY_INVALID = "SEQUENCE_IDENTITY_INVALID"


class CanonicalSequenceBlockedError(RuntimeError):
    """Run-level integrity failure: no canonical sequence is produced."""

    def __init__(self, reasons: tuple[str, ...], detail: str = "") -> None:
        super().__init__(";".join(reasons) + (f":{detail}" if detail else ""))
        self.reasons = tuple(reasons)
        self.detail = detail


class EventPartitionProof(BaseModel):
    """Proof that every raw event is consumed at most once."""

    model_config = ConfigDict(frozen=True)

    total_source_events: int
    consumed_events: int
    excluded_events: int
    duplicated_events: tuple[str, ...] = ()
    orphan_events: tuple[str, ...] = ()

    @field_validator("total_source_events", "consumed_events", "excluded_events")
    @classmethod
    def _non_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("partition counts cannot be negative")
        return value

    @field_validator("duplicated_events", "orphan_events", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> tuple[str, ...]:
        if value is None:
            return ()
        return coerce(
            lambda v, field="": canonical_identifier_tuple(v, field=field, allow_empty=True),
            value,
            field="event_partition",
        )

    @property
    def reasons(self) -> tuple[str, ...]:
        out: list[str] = []
        if self.duplicated_events:
            out.append(BLOCK_DUPLICATED_EVENT)
        if self.orphan_events:
            out.append(BLOCK_ORPHAN_EVENT)
        if self.consumed_events + self.excluded_events != self.total_source_events:
            out.append(BLOCK_ORPHAN_EVENT)
        return tuple(dict.fromkeys(out))

    @property
    def ok(self) -> bool:
        return not self.reasons

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "total_source_events": self.total_source_events,
            "consumed_events": self.consumed_events,
            "excluded_events": self.excluded_events,
            "duplicated_events": list(self.duplicated_events),
            "orphan_events": list(self.orphan_events),
        }

    @property
    def partition_hash(self) -> str:
        return fingerprint(self.canonical_payload())


class CanonicalSequence(BaseModel):
    """Run-scoped, canonically ordered economic samples."""

    model_config = ConfigDict(frozen=True)

    research_run_id: str
    ordering_version: str = ORDERING_VERSION
    samples: tuple[EconomicSample, ...] = ()
    event_partition_proof: EventPartitionProof
    blocked: bool = False
    block_reasons: tuple[str, ...] = ()

    @field_validator("research_run_id", mode="before")
    @classmethod
    def _run(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("research_run_id must be 64-char lowercase hex")
        return value

    @field_validator("ordering_version", mode="before")
    @classmethod
    def _ordering(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="ordering_version")

    @field_validator("block_reasons", mode="before")
    @classmethod
    def _block_reasons(cls, value: Any) -> tuple[str, ...]:
        if value is None:
            return ()
        return coerce(
            lambda v, field="": canonical_identifier_tuple(v, field=field, allow_empty=True),
            value,
            field="block_reasons",
        )

    @model_validator(mode="after")
    def _block_consistency(self) -> "CanonicalSequence":
        if self.blocked:
            if self.samples:
                raise ValueError("a blocked sequence must not carry samples")
            if not self.block_reasons:
                raise ValueError("a blocked sequence must record block_reasons")
        elif self.block_reasons:
            raise ValueError("a non-blocked sequence must not carry block_reasons")
        return self

    # -- identity -------------------------------------------------------------

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": "canonical_sequence_v1",
            "research_run_id": self.research_run_id,
            "ordering_version": self.ordering_version,
            "sample_ids": [sample.economic_sample_id for sample in self.samples],
            "sample_states": [sample.state for sample in self.samples],
            "blocked": self.blocked,
            "block_reasons": list(self.block_reasons),
            "partition_hash": self.event_partition_proof.partition_hash,
        }

    @property
    def sequence_id(self) -> str:
        return fingerprint(self.canonical_payload())

    @property
    def sequence_fingerprint(self) -> str:
        return self.sequence_id

    @property
    def is_canonical(self) -> bool:
        return not self.blocked

    # -- counts ---------------------------------------------------------------

    @property
    def state_counts(self) -> dict[str, int]:
        counts = {state: 0 for state in ("COMPLETE", "INVALID", "EXCLUDE", "FAIL", "BLOCK")}
        for sample in self.samples:
            counts[sample.state] += 1
        return counts

    @property
    def complete_count(self) -> int:
        """``n`` — count of COMPLETE samples (the ONLY canonical definition)."""
        if self.blocked:
            raise CanonicalSequenceBlockedError(
                self.block_reasons, "a blocked sequence exposes no n"
            )
        return self.state_counts["COMPLETE"]


def order_samples(samples: Iterable[EconomicSample]) -> tuple[EconomicSample, ...]:
    """Canonical ordering: (entry_event_ts, exit_event_ts, economic_sample_id)."""
    return tuple(
        sorted(
            samples,
            key=lambda sample: (
                sample.entry_event.event_ts,
                sample.exit_event.event_ts if sample.exit_event else "",
                sample.economic_sample_id,
            ),
        )
    )


def build_canonical_sequence(
    *,
    research_run_id: str,
    samples: Iterable[EconomicSample],
    event_partition_proof: EventPartitionProof,
    source_ordered: bool = True,
) -> CanonicalSequence:
    """Build the canonical sequence, or a non-canonical BLOCK record.

    Returns a ``CanonicalSequence`` with ``blocked=False`` when every integrity
    condition holds. When any run-level condition fails, returns a
    ``CanonicalSequence`` with ``blocked=True``, ``samples=()`` and the recorded
    ``block_reasons`` — it carries no samples and exposes no ``n``, and the
    store refuses to persist it as a canonical sequence.
    """
    ordered = order_samples(samples)
    reasons: list[str] = list(event_partition_proof.reasons)

    if not source_ordered:
        reasons.append(BLOCK_NON_MONOTONIC)

    sample_ids = [sample.economic_sample_id for sample in ordered]
    if len(set(sample_ids)) != len(sample_ids):
        reasons.append(BLOCK_DUPLICATE_SAMPLE_ID)

    lifecycle_ids = [sample.lifecycle_identity.identity for sample in ordered]
    if len(set(lifecycle_ids)) != len(lifecycle_ids):
        reasons.append(BLOCK_DUPLICATE_LIFECYCLE)

    seen: dict[str, str] = {}
    seen_components: dict[str, str] = {}
    for sample in ordered:
        for event_id in _sample_event_ids(sample):
            if event_id in seen:
                reasons.append(BLOCK_DUPLICATED_EVENT)
            seen[event_id] = sample.economic_sample_id
        components = list(sample.entry_event.components)
        if sample.exit_event is not None:
            components.extend(sample.exit_event.components)
        if len(set(components)) != len(components):
            # the same raw component inside one lifecycle (entry ∩ exit)
            reasons.append(BLOCK_DUPLICATED_EVENT)
        for component in components:
            if component in seen_components:
                # a raw fill/component consumed by two different samples
                reasons.append(BLOCK_DUPLICATED_EVENT)
            seen_components[component] = sample.economic_sample_id

    if any(sample.state == "BLOCK" for sample in ordered):
        reasons.append(BLOCK_IDENTITY_INVALID)

    unique_reasons = tuple(dict.fromkeys(reasons))
    if unique_reasons:
        return CanonicalSequence(
            research_run_id=research_run_id,
            samples=(),
            event_partition_proof=event_partition_proof,
            blocked=True,
            block_reasons=unique_reasons,
        )
    return CanonicalSequence(
        research_run_id=research_run_id,
        samples=ordered,
        event_partition_proof=event_partition_proof,
    )


def _sample_event_ids(sample: EconomicSample) -> tuple[str, ...]:
    ids = [sample.entry_event.event_id]
    if sample.exit_event is not None:
        ids.append(sample.exit_event.event_id)
    return tuple(ids)
