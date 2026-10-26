"""Research-unit layer ResearchUnit identity binding (verification + carry, no issuance).

Generic research-unit layer surface: resolve a caller-declared ResearchUnit governance triple
(research_unit_ref + admission_path + lock_path) through the existing
read-only resolver semantics and carry the verified identity into canonical
research entry.

This module creates nothing: no admission, no lock, no registry, no database,
no CLI, no Human Gate automation, no R1-R5 evaluation, no promotion. Every
hash rule and comparison delegates to
sigforge.application.research_unit_resolver; unknown or mismatched input
fails closed via ResearchUnitResolutionError.

A missing triple is explicitly legacy (see is_legacy_unit_reference) and is
never verified here. Historical placeholder paths live outside this module
and are never accepted as verified identity.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sigforge.application.research_unit_resolver import (
    ResearchUnitResolutionError,
    artifact_fingerprint,
    load_admission_document,
    resolve_research_unit,
)

BINDING_VERSION = "l2-research-unit-binding-v1"

REASON_UNIT_REF_MISSING = "UNIT_BINDING_UNIT_REF_MISSING"
REASON_ADMISSION_PATH_MISSING = "UNIT_BINDING_ADMISSION_MISSING"
REASON_LOCK_PATH_MISSING = "UNIT_BINDING_LOCK_MISSING"
REASON_UNIT_REF_MISMATCH = "UNIT_BINDING_UNIT_REF_MISMATCH"
REASON_CALLER_LOCK_MISMATCH = "UNIT_BINDING_CALLER_LOCK_MISMATCH"
REASON_CLASSIFICATION_MISSING = "UNIT_BINDING_CLASSIFICATION_MISSING"


@dataclass(frozen=True)
class VerifiedResearchUnitBinding:
    """Verified governance identity carried into canonical research entry."""

    research_unit_ref: str
    admission_sha256: str
    identity_sha256: str
    lock_sha256: str
    classification: str
    evidence: tuple[str, ...] = ()


def is_legacy_unit_reference(
    *,
    research_unit_ref: str | None,
    admission_path: str | Path | None,
    lock_path: str | Path | None,
) -> bool:
    """True when the caller supplied no verifiable unit triple.

    Legacy input stays usable on historical paths but must never be presented
    as verified, canonical, promoted, or eligible.
    """
    if not research_unit_ref or not str(research_unit_ref).strip():
        return True
    if admission_path is None or not str(admission_path):
        return True
    if lock_path is None or not str(lock_path):
        return True
    return False


def bind_research_unit(
    *,
    research_unit_ref: str,
    admission_path: str | Path,
    lock_path: str | Path,
    caller_lock_sha256: str | None = None,
) -> VerifiedResearchUnitBinding:
    """Verify the governance triple and carry the verified identity.

    Fail-closed: a missing triple, a tampered lock, an admission/lock
    mismatch, or a caller-supplied lock SHA that differs from the verified
    lock SHA all raise ResearchUnitResolutionError. The caller-supplied SHA,
    when present, is cross-checked only and never trusted as truth.
    """
    if not research_unit_ref or not str(research_unit_ref).strip():
        raise ResearchUnitResolutionError(REASON_UNIT_REF_MISSING)
    if admission_path is None or not str(admission_path):
        raise ResearchUnitResolutionError(REASON_ADMISSION_PATH_MISSING)
    if lock_path is None or not str(lock_path):
        raise ResearchUnitResolutionError(REASON_LOCK_PATH_MISSING)

    unit = resolve_research_unit(lock_path, admission_path=admission_path)

    if unit.research_unit_ref != str(research_unit_ref):
        raise ResearchUnitResolutionError(REASON_UNIT_REF_MISMATCH)

    if (
        caller_lock_sha256 is not None
        and str(caller_lock_sha256)
        and str(caller_lock_sha256) != unit.research_unit_lock_sha256
    ):
        raise ResearchUnitResolutionError(REASON_CALLER_LOCK_MISMATCH)

    if not unit.classification:
        raise ResearchUnitResolutionError(REASON_CLASSIFICATION_MISSING)

    admission = load_admission_document(admission_path)
    admission_sha = str(admission.get("admission_sha256") or "")
    recomputed = artifact_fingerprint(
        {key: value for key, value in admission.items() if key != "admission_sha256"}
    )
    if recomputed != admission_sha:
        raise ResearchUnitResolutionError("ADMISSION_FINGERPRINT_MISMATCH")

    return VerifiedResearchUnitBinding(
        research_unit_ref=unit.research_unit_ref,
        admission_sha256=admission_sha,
        identity_sha256=unit.research_unit_identity_sha256,
        lock_sha256=unit.research_unit_lock_sha256,
        classification=unit.classification,
        evidence=(
            "ADMISSION_FINGERPRINT=VERIFIED",
            "IDENTITY_FINGERPRINT=VERIFIED",
            "LOCK_FINGERPRINT=VERIFIED",
            "ADMISSION_LOCK_BINDING=VERIFIED",
            "CLASSIFICATION_PRESENT=VERIFIED",
        ),
    )


__all__ = [
    "BINDING_VERSION",
    "VerifiedResearchUnitBinding",
    "bind_research_unit",
    "is_legacy_unit_reference",
]
